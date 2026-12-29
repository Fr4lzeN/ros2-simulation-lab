#!/usr/bin/env python3
"""Closed routes for the five-robot ROS 2 Humble team."""

from __future__ import annotations

import argparse
import math
import signal
import sys
import time

from trajectory_core import Command, Config, Follower, OdomGuard, Pose, SlewLimiter


PROFILES = {
    "rosbot": dict(mode="holonomic", cmd="/cmd_vel", odom="/odometry/wheels",
                   pattern="rectangle", size=0.9, speed=0.15),
    "leo": dict(mode="differential", cmd="/leo1/cmd_vel", odom="/leo1/odom",
                pattern="figure8", size=0.7, speed=0.15),
    "andino": dict(mode="differential", cmd="/andino1/cmd_vel", odom="/andino1/odom",
                   pattern="circle", size=0.55, speed=0.15),
    "x3": dict(mode="air", cmd="/x3/cmd_vel", odom="/x3/odom",
               pattern="rectangle", size=0.8, speed=0.25),
    "x4": dict(mode="air", cmd="/x4/cmd_vel", odom="/x4/odom",
               pattern="orbit3d", size=0.8, speed=0.25),
}


def arguments(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--robot", choices=PROFILES, required=True)
    parser.add_argument("--pattern", choices=("circle", "figure8", "rectangle", "orbit3d"))
    parser.add_argument("--size", type=float, help="радиус / размер фигуры, м")
    parser.add_argument("--speed", type=float, help="максимальная горизонтальная скорость, м/с")
    parser.add_argument("--height", type=float, default=1.2,
                        help="подъём дрона относительно его начальной высоты, м")
    parser.add_argument("--vertical-speed", type=float, default=0.20)
    parser.add_argument("--yaw-speed", type=float, default=0.6)
    parser.add_argument("--tolerance", type=float, default=0.06)
    parser.add_argument("--laps", type=int, default=3, help="число кругов; 0 — бесконечно")
    parser.add_argument("--cmd-topic")
    parser.add_argument("--odom-topic")
    parser.add_argument("--enable-topic")
    parser.add_argument("--odom-timeout", type=float, default=5.0,
                        help="таймаут поступления / продвижения odom в реальных секундах")
    parser.add_argument("--sim-timeout", type=float, default=0.75)
    parser.add_argument("--wait-timeout", type=float, default=45.0,
                        help="ожидание первого движения, реальные секунды; 0 — без ограничения")
    args = parser.parse_args(argv)
    profile = PROFILES[args.robot]
    try:
        args.config = Config(
            mode=profile["mode"], pattern=args.pattern or profile["pattern"],
            size=profile["size"] if args.size is None else args.size,
            speed=profile["speed"] if args.speed is None else args.speed,
            vertical_speed=args.vertical_speed, yaw_speed=args.yaw_speed,
            tolerance=args.tolerance, height=args.height, laps=args.laps)
        OdomGuard(args.odom_timeout, args.sim_timeout)
        if not math.isfinite(args.wait_timeout) or args.wait_timeout < 0:
            raise ValueError("wait-timeout должен быть конечным и >= 0")
        args.enable_topic = args.enable_topic or f"/{args.robot}/enable"
        args.cmd_topic = args.cmd_topic or profile["cmd"]
        args.odom_topic = args.odom_topic or profile["odom"]
        for topic in (args.cmd_topic, args.odom_topic, args.enable_topic):
            if not topic.startswith("/") or any(c.isspace() for c in topic):
                raise ValueError("Топики должны быть абсолютными, без пробелов")
    except ValueError as error:
        parser.error(str(error))
    return args


def run(args):
    try:
        import rclpy
        from rclpy.clock import Clock, ClockType
        from rclpy.node import Node
        from rclpy.parameter import Parameter
        from rclpy.qos import qos_profile_sensor_data
        from rclpy.signals import SignalHandlerOptions
        from geometry_msgs.msg import Twist
        from nav_msgs.msg import Odometry
        from std_msgs.msg import Bool
    except ImportError:
        print("Запускайте в Ubuntu WSL с ROS 2: source /opt/ros/humble/setup.bash",
              file=sys.stderr)
        return 2

    class Driver(Node):
        def __init__(self):
            super().__init__("trajectory_driver_" + args.robot,
                             parameter_overrides=[Parameter("use_sim_time", value=True)])
            self.publisher = self.create_publisher(Twist, args.cmd_topic, 1)
            self.subscription = self.create_subscription(
                Odometry, args.odom_topic, self.on_odom, qos_profile_sensor_data)
            self.enable_publisher = self.create_publisher(Bool, args.enable_topic, 1) \
                if args.config.mode == "air" else None
            self.guard = OdomGuard(args.odom_timeout, args.sim_timeout)
            self.limiter = SlewLimiter()
            self.pose = self.follower = None
            self.sequence = self.used_sequence = 0
            self.last_control_stamp = None
            self.last_command = Command()
            self.stop_requested = False
            self.exit_code = 0
            self.created_at = time.monotonic()
            self.last_status = None
            self.stable_since = None
            self.last_reported_lap = 0
            self.reported_done = False
            self.air_enabled = False
            self.last_enable = 0.0
            self.steady_clock = Clock(clock_type=ClockType.STEADY_TIME)
            self.timer = self.create_timer(0.05, self.tick, clock=self.steady_clock)
            self.get_logger().info(
                f"{args.robot}: {args.cmd_topic}, odom={args.odom_topic}, "
                f"маршрут={args.config.pattern}; Ctrl+C — нулевая команда и выход")

        def on_odom(self, message):
            position, rotation = message.pose.pose.position, message.pose.pose.orientation
            velocity = message.twist.twist.linear
            try:
                pose = Pose(position.x, position.y, position.z,
                            (rotation.x, rotation.y, rotation.z, rotation.w),
                            message.header.stamp.sec + message.header.stamp.nanosec*1e-9,
                            math.sqrt(velocity.x**2 + velocity.y**2 + velocity.z**2))
            except (ValueError, OverflowError) as error:
                self.guard.reject(str(error))
                return
            if self.guard.observe(pose.stamp, time.monotonic()):
                self.pose = pose
                self.sequence += 1

        def publish(self, command):
            message = Twist()
            message.linear.x, message.linear.y, message.linear.z = command.x, command.y, command.z
            message.angular.z = command.yaw
            self.publisher.publish(message)

        def zero(self):
            self.last_command = Command()
            self.limiter.reset()
            self.last_control_stamp = None
            self.publish(Command())

        def status(self, message):
            if message != self.last_status:
                self.get_logger().info(message)
                self.last_status = message

        def tick(self):
            if self.stop_requested:
                self.zero()
                return
            wall_now = time.monotonic()
            ros_now = self.get_clock().now().nanoseconds*1e-9
            reason = self.guard.status(ros_now, wall_now)
            if reason is None and self.publisher.get_subscription_count() == 0:
                reason = f"Нет подписчика {args.cmd_topic}; проверьте контроллер / bridge"
            if (reason is None and self.follower is None and self.enable_publisher is not None
                    and self.enable_publisher.get_subscription_count() == 0):
                reason = f"Нет подписчика {args.enable_topic}; проверьте bridge включения дрона"
            if reason is not None:
                self.zero()
                self.stable_since = None
                self.status(reason)
                if self.guard.fault:
                    self.exit_code, self.stop_requested = 2, True
                return self.check_initial_timeout(wall_now)
            if self.follower is None:
                if args.config.mode == "air":
                    if self.pose.speed > 0.05:
                        self.stable_since = None
                    elif self.stable_since is None:
                        self.stable_since = self.pose.stamp
                    if self.stable_since is None or self.pose.stamp-self.stable_since < 0.5:
                        self.zero()
                        self.status("Дрон: ожидание неподвижной начальной позы")
                        return self.check_initial_timeout(wall_now)
                self.follower = Follower(args.config, self.pose)
                self.get_logger().info(
                    f"Старт ({self.pose.x:.2f}, {self.pose.y:.2f}, {self.pose.z:.2f}); "
                    f"точек {len(self.follower.points)}, кругов {args.config.laps or 'без ограничения'}")
                if self.enable_publisher is not None:
                    self.enable_publisher.publish(Bool(data=True))
                    self.air_enabled = True
                    self.last_enable = wall_now
            self.status("Движение по маршруту")
            if self.air_enabled and wall_now-self.last_enable < 0.6:
                # Repeat during initial DDS/Gazebo discovery; never disable in flight.
                self.enable_publisher.publish(Bool(data=True))
            if self.sequence != self.used_sequence:
                self.used_sequence = self.sequence
                desired = self.follower.step(self.pose)
                dt = 0.0 if self.last_control_stamp is None \
                    else self.pose.stamp-self.last_control_stamp
                self.last_control_stamp = self.pose.stamp
                self.last_command = self.limiter.apply(desired, dt)
                if self.follower.completed_laps != self.last_reported_lap:
                    self.last_reported_lap = self.follower.completed_laps
                    self.get_logger().info(f"Завершён круг {self.last_reported_lap}")
                if self.follower.finished and not self.reported_done:
                    self.reported_done = True
                    if args.config.mode == "air":
                        self.get_logger().info("Маршрут завершён: удерживаю точку. Ctrl+C завершит удержание.")
                    else:
                        self.get_logger().info("Маршрут завершён: остановка")
                        self.stop_requested = True
                        self.zero()
                        return
            self.publish(self.last_command)

        def check_initial_timeout(self, wall_now):
            if (self.follower is None and args.wait_timeout and
                    wall_now-self.created_at > args.wait_timeout):
                self.get_logger().error("Истёк срок ожидания: проверьте /clock, odom и топик команд")
                self.exit_code, self.stop_requested = 2, True

    rclpy.init(args=[], signal_handler_options=SignalHandlerOptions.NO)
    node = None
    previous_handlers = {}
    try:
        node = Driver()

        def request_stop(_signum, _frame):
            node.stop_requested = True

        for sig in (signal.SIGINT, signal.SIGTERM):
            previous_handlers[sig] = signal.signal(sig, request_stop)
        while rclpy.ok() and not node.stop_requested:
            rclpy.spin_once(node, timeout_sec=0.1)
        return node.exit_code
    except Exception as error:
        print(f"Ошибка контроллера: {error}", file=sys.stderr)
        return 2
    finally:
        if node is not None:
            node.stop_requested = True
            # Keep the context alive while delivering repeated zero commands.
            until = time.monotonic() + 0.8
            while rclpy.ok() and time.monotonic() < until:
                try:
                    node.zero()
                    rclpy.spin_once(node, timeout_sec=0.02)
                except Exception:
                    break
                time.sleep(0.03)
            node.destroy_node()
        rclpy.try_shutdown()
        for sig, previous in previous_handlers.items():
            signal.signal(sig, previous)


if __name__ == "__main__":
    raise SystemExit(run(arguments()))
