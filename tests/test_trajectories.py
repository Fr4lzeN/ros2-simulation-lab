"""Offline checks: python3 -m unittest -v. No ROS installation required."""

import contextlib
import io
import math
import os
from pathlib import Path
import shutil
import signal
import subprocess
import sys
import tempfile
import time
import types
import unittest
from unittest import mock

DRIVERS = Path(__file__).resolve().parents[1] / "scripts" / "trajectories"
sys.path.insert(0, str(DRIVERS))
from trajectory_core import (
    Command, Config, Follower, OdomGuard, Pose, SlewLimiter,
    quaternion_yaw, relative_path, world_to_body, wrap,
)
import trajectory_driver


def quaternion(roll=0.0, pitch=0.0, yaw=0.0):
    cr, sr = math.cos(roll/2), math.sin(roll/2)
    cp, sp = math.cos(pitch/2), math.sin(pitch/2)
    cy, sy = math.cos(yaw/2), math.sin(yaw/2)
    return (sr*cp*cy-cr*sp*sy, cr*sp*cy+sr*cp*sy,
            cr*cp*sy-sr*sp*cy, cr*cp*cy+sr*sp*sy)


def integrate_body(command, roll, pitch, yaw, dt):
    # Independent Euler-angle plant, not the controller's quaternion conversion.
    cr, sr, cp, sp, cy, sy = (math.cos(roll), math.sin(roll),
                             math.cos(pitch), math.sin(pitch),
                             math.cos(yaw), math.sin(yaw))
    vx = cy*cp*command.x + (cy*sp*sr-sy*cr)*command.y + (cy*sp*cr+sy*sr)*command.z
    vy = sy*cp*command.x + (sy*sp*sr+cy*cr)*command.y + (sy*sp*cr-cy*sr)*command.z
    vz = -sp*command.x + cp*sr*command.y + cp*cr*command.z
    return vx*dt, vy*dt, vz*dt


class GeometryTests(unittest.TestCase):
    def test_world_to_body_yaw_signs(self):
        for yaw, expected in ((0, (1, 0, 0)), (math.pi/2, (0, -1, 0)),
                              (-math.pi/2, (0, 1, 0)), (math.pi, (-1, 0, 0))):
            with self.subTest(yaw=yaw):
                for actual, value in zip(world_to_body((1, 0, 0), quaternion(yaw=yaw)), expected):
                    self.assertAlmostEqual(actual, value, places=12)

    def test_full_attitude_conversion(self):
        roll, pitch, yaw = 0.4, -0.3, 0.8
        vector = (0.2, -0.1, 0.15)
        body = world_to_body(vector, quaternion(roll, pitch, yaw))
        recovered = integrate_body(Command(*body), roll, pitch, yaw, 1.0)
        for actual, expected in zip(recovered, vector):
            self.assertAlmostEqual(actual, expected, places=12)

    def test_angles_and_normalization(self):
        self.assertAlmostEqual(wrap(math.radians(-179)-math.radians(179)), math.radians(2))
        q = tuple(v*7 for v in quaternion(yaw=0.6))
        self.assertAlmostEqual(quaternion_yaw(q), 0.6)
        huge_q = tuple(v*1e300 for v in quaternion(yaw=0.6))
        self.assertAlmostEqual(quaternion_yaw(huge_q), 0.6)

    def test_invalid_pose(self):
        for q in ((0, 0, 0, 0), (0, 0, math.nan, 1)):
            with self.assertRaises(ValueError):
                Pose(0, 0, 0, q, 1)
        with self.assertRaises(ValueError):
            Pose(math.inf, 0, 0, quaternion(), 1)
        with self.assertRaises(ValueError):
            Command(math.nan)

    def test_paths_closed_and_spatial(self):
        for pattern in ("circle", "figure8", "rectangle", "orbit3d"):
            cfg = Config("air", pattern=pattern)
            points = relative_path(cfg)
            with self.subTest(pattern=pattern):
                self.assertEqual(points[0], points[-1])
                self.assertTrue(all(math.isfinite(v) for point in points for v in point))
                self.assertGreater(len(points), 4)
                if pattern == "orbit3d":
                    self.assertGreater(max(p[2] for p in points), 0.1)
                    self.assertLess(min(p[2] for p in points), -0.1)
                else:
                    self.assertTrue(all(p[2] == 0 for p in points))

    def test_anchor_rotation(self):
        initial = Pose(10, -3, 0, quaternion(yaw=math.pi/2), 1)
        follower = Follower(Config("holonomic", pattern="rectangle", size=1), initial)
        self.assertAlmostEqual(follower.points[1][0], 10)
        self.assertAlmostEqual(follower.points[1][1], -2)

    def test_invalid_config_and_cli(self):
        for kwargs in (dict(size=math.nan), dict(speed=-1), dict(speed=2),
                       dict(laps=-1), dict(tolerance=0.9), dict(height=math.inf)):
            with self.assertRaises(ValueError):
                Config("holonomic", **kwargs)
        with self.assertRaises(ValueError):
            Config("differential", pattern="orbit3d")
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            trajectory_driver.arguments(["--robot", "leo", "--speed", "nan"])


class GuardTests(unittest.TestCase):
    def ready_guard(self):
        guard = OdomGuard(5, 0.75)
        for stamp in (1.0, 1.1, 1.2):
            self.assertTrue(guard.observe(stamp, stamp))
        self.assertIsNone(guard.status(1.2, 1.2))
        return guard

    def test_wait_and_stale(self):
        guard = OdomGuard()
        self.assertIsNotNone(guard.status(0, 0))
        self.assertIsNotNone(guard.status(1, 0))
        guard = self.ready_guard()
        self.assertIsNotNone(guard.status(1.2, 7))
        guard.observe(1.3, 7.1)
        self.assertIsNotNone(guard.status(1.3, 7.1))
        guard.observe(1.4, 7.2)
        guard.observe(1.5, 7.3)
        self.assertIsNone(guard.status(1.5, 7.3))

    def test_repeated_stamps_do_not_refresh_progress(self):
        guard = self.ready_guard()
        for wall in range(2, 9):
            guard.observe(1.2, wall)
        self.assertIsNotNone(guard.status(1.2, 8))

    def test_old_future_and_rewound_stamps(self):
        guard = self.ready_guard()
        self.assertIsNotNone(guard.status(2.1, 1.3))
        guard = self.ready_guard()
        guard.observe(5, 1.3)
        self.assertIsNotNone(guard.status(1.3, 1.3))
        guard = self.ready_guard()
        self.assertFalse(guard.observe(0.9, 1.4))
        self.assertIsNotNone(guard.fault)
        guard = self.ready_guard()
        guard.status(0.2, 1.4)
        self.assertIsNotNone(guard.fault)

    def test_invalid_and_recovery(self):
        guard = self.ready_guard()
        guard.reject("invalid quaternion")
        self.assertIsNotNone(guard.status(1.2, 1.2))
        for stamp in (1.3, 1.4, 1.5):
            guard.observe(stamp, stamp)
        self.assertIsNone(guard.status(1.5, 1.5))

    def test_slew_bounds_and_reset(self):
        limiter = SlewLimiter()
        first = limiter.apply(Command(10, -10, 10, 10), 0.1)
        self.assertLessEqual(math.sqrt(first.x**2+first.y**2+first.z**2), 0.03500001)
        self.assertLessEqual(abs(first.yaw), 0.0900001)
        limiter.reset()
        self.assertEqual(limiter.apply(Command(1), 0), Command())


class TrackingTests(unittest.TestCase):
    def simulate(self, mode, pattern, laps=1, tilted=False):
        cfg = Config(mode, pattern=pattern, size=0.7, speed=0.25,
                     height=0.7, laps=laps)
        x, y, z, yaw = 3.0, -2.0, 0.2, 0.8
        initial = (x, y, z)
        pose = Pose(x, y, z, quaternion(yaw=yaw), 1.0)
        follower, limiter = Follower(cfg, pose), SlewLimiter()
        positions = []
        last_lap = 0
        for tick in range(20000):
            command = limiter.apply(follower.step(pose), 0.05)
            self.assertTrue(all(math.isfinite(v) for v in
                                (command.x, command.y, command.z, command.yaw)))
            self.assertLessEqual(abs(command.yaw), cfg.yaw_speed+1e-8)
            if mode == "differential":
                self.assertEqual(command.y, 0)
            roll = 0.10*math.sin(tick*0.03) if tilted else 0.0
            pitch = 0.08*math.cos(tick*0.03) if tilted else 0.0
            dx, dy, dz = integrate_body(command, roll, pitch, yaw, 0.05)
            x, y, z = x+dx, y+dy, z+dz
            yaw = wrap(yaw+command.yaw*0.05)
            pose = Pose(x, y, z, quaternion(roll, pitch, yaw), 1+(tick+1)*0.05,
                        math.sqrt(command.x**2+command.y**2+command.z**2))
            positions.append((x, y, z))
            self.assertGreaterEqual(follower.completed_laps, last_lap)
            last_lap = follower.completed_laps
            if follower.finished:
                break
        self.assertTrue(follower.finished, f"Не завершился {mode}/{pattern}; phase={follower.phase}")
        self.assertEqual(follower.completed_laps, laps)
        self.assertLess(math.hypot(x-initial[0], y-initial[1]), cfg.tolerance+0.02)
        expected_z = initial[2]+cfg.height if mode == "air" else initial[2]
        self.assertLess(abs(z-expected_z), 0.1)
        if mode != "air":
            self.assertEqual(follower.step(pose), Command())
        # Completion is latched even if the robot later drifts.
        follower.step(Pose(x+0.2, y, z, pose.q, pose.stamp+1))
        self.assertEqual(follower.completed_laps, laps)
        return positions, follower

    def test_holonomic_circle_and_rectangle(self):
        for pattern in ("circle", "rectangle"):
            with self.subTest(pattern=pattern):
                self.simulate("holonomic", pattern)

    def test_leo_all_ground_patterns(self):
        for pattern in ("circle", "figure8", "rectangle"):
            with self.subTest(pattern=pattern):
                self.simulate("differential", pattern)

    def test_figure8_two_complete_laps(self):
        positions, _ = self.simulate("differential", "figure8", laps=2)
        self.assertGreater(max(p[0] for p in positions)-min(p[0] for p in positions), 0.6)
        self.assertGreater(max(p[1] for p in positions)-min(p[1] for p in positions), 0.6)

    def test_x4_3d_with_roll_and_pitch(self):
        positions, _ = self.simulate("air", "orbit3d", tilted=True)
        self.assertGreater(max(p[2] for p in positions)-min(p[2] for p in positions), 0.7)

    def test_figure8_cannot_finish_at_first_crossing(self):
        initial = Pose(0, 0, 0, quaternion(), 1)
        follower = Follower(Config("holonomic", pattern="figure8"), initial)
        midpoint = len(follower.points)//2
        for index, target in enumerate(follower.points[1:midpoint+1], 1):
            follower.step(Pose(*target, quaternion(), 1+index))
        self.assertFalse(follower.finished)
        self.assertEqual(follower.completed_laps, 0)

    def test_stationary_robot_does_not_advance_route(self):
        pose = Pose(0, 0, 0, quaternion(), 1)
        follower = Follower(Config("differential", pattern="figure8"), pose)
        for _ in range(100):
            follower.step(pose)
        self.assertEqual(follower.index, 1)
        self.assertEqual(follower.completed_laps, 0)

    def test_goal_behind_requires_turning(self):
        pose = Pose(0, 0, 0, quaternion(yaw=math.pi), 1)
        follower = Follower(Config("differential"), Pose(0, 0, 0, quaternion(), 1))
        command = follower.step(pose)
        self.assertEqual(command.x, 0)
        self.assertNotEqual(command.yaw, 0)


class RuntimeShutdownTests(unittest.TestCase):
    def exercise_shutdown(self, injected_error=False, enable_wait=False):
        events, context, handlers = [], {"alive": False}, {}
        nodes, publishers = [], {}

        class Twist:
            def __init__(self):
                self.linear = types.SimpleNamespace(x=0.0, y=0.0, z=0.0)
                self.angular = types.SimpleNamespace(x=0.0, y=0.0, z=0.0)

        class Publisher:
            def __init__(self, topic):
                self.count = 0 if topic == "/x4/enable" else 1

            def get_subscription_count(self):
                return self.count

            def publish(self, message):
                self_alive = context["alive"]
                if not hasattr(message, "linear"):
                    events.append(("enable", message.data, self_alive))
                    return
                events.append(("publish", message.linear.x, message.linear.y,
                               message.linear.z, message.angular.z, self_alive))

        class Node:
            def __init__(self, *args, **kwargs):
                nodes.append(self)

            def create_publisher(self, *args):
                publisher = Publisher(args[1])
                publishers[args[1]] = publisher
                return publisher

            def create_subscription(self, *args):
                return object()

            def create_timer(self, *args, **kwargs):
                return object()

            def get_logger(self):
                return types.SimpleNamespace(info=lambda *_: None, error=lambda *_: None)

            def get_clock(self):
                return types.SimpleNamespace(now=lambda: types.SimpleNamespace(nanoseconds=1600000000))

            def destroy_node(self):
                events.append(("destroy",))

        spins = [0]

        def spin_once(node, **kwargs):
            spins[0] += 1
            if spins[0] == 1:
                if enable_wait:
                    for stamp in (1.4, 1.5, 1.6):
                        node.guard.observe(stamp, monotonic())
                    node.pose = Pose(3, 0, 0.2, quaternion(), 1.6)
                    node.stable_since = 1.0
                    node.tick()
                    self.assertIsNone(node.follower)
                    self.assertFalse(any(event[0] == "enable" for event in events))
                    publishers["/x4/enable"].count = 1
                    # The wait resets initial settling, so allow it to settle again.
                    node.stable_since = 1.0
                    node.tick()
                    self.assertIsNotNone(node.follower)
                    self.assertTrue(any(event[:2] == ("enable", True) for event in events))
                moving = Twist()
                moving.linear.x = 0.2
                node.publisher.publish(moving)
                if injected_error:
                    raise RuntimeError("injected failure")
                handlers[signal_number](signal_number, None)

        def set_signal(sig, callback):
            handlers[sig] = callback
            return lambda *_: None

        clock_value = [0.0]

        def monotonic():
            clock_value[0] += 0.1
            return clock_value[0]

        module_names = ["rclpy", "rclpy.clock", "rclpy.node", "rclpy.parameter",
                        "rclpy.qos", "rclpy.signals", "geometry_msgs", "geometry_msgs.msg",
                        "nav_msgs", "nav_msgs.msg", "std_msgs", "std_msgs.msg"]
        modules = {name: types.ModuleType(name) for name in module_names}
        ros = modules["rclpy"]
        ros.init = lambda **_: context.update(alive=True)
        ros.ok = lambda: context["alive"]
        ros.spin_once = spin_once

        def shutdown():
            events.append(("shutdown",))
            context["alive"] = False

        ros.try_shutdown = shutdown
        modules["rclpy.clock"].Clock = lambda **_: object()
        modules["rclpy.clock"].ClockType = types.SimpleNamespace(STEADY_TIME=1)
        modules["rclpy.node"].Node = Node
        modules["rclpy.parameter"].Parameter = lambda *_, **__: object()
        modules["rclpy.qos"].qos_profile_sensor_data = object()
        modules["rclpy.signals"].SignalHandlerOptions = types.SimpleNamespace(NO=0)
        modules["geometry_msgs.msg"].Twist = Twist
        modules["nav_msgs.msg"].Odometry = object
        modules["std_msgs.msg"].Bool = lambda **kwargs: types.SimpleNamespace(**kwargs)
        signal_number = trajectory_driver.signal.SIGINT
        with mock.patch.dict(sys.modules, modules), \
                mock.patch.object(trajectory_driver.signal, "signal", side_effect=set_signal), \
                mock.patch.object(trajectory_driver, "time", types.SimpleNamespace(
                    monotonic=monotonic, sleep=lambda *_: None)), \
                contextlib.redirect_stderr(io.StringIO()):
            robot = "x4" if enable_wait else "leo"
            result = trajectory_driver.run(trajectory_driver.arguments(["--robot", robot]))
        publications = [event for event in events if event[0] == "publish"]
        self.assertGreater(len(publications), 2)
        moving_index = next(i for i, event in enumerate(publications) if event[1] == 0.2)
        self.assertTrue(all(event[1:5] == (0.0, 0.0, 0.0, 0.0)
                            for event in publications[moving_index+1:]))
        self.assertTrue(all(event[-1] for event in publications))
        self.assertEqual(events[-2:], [("destroy",), ("shutdown",)])
        self.assertEqual(result, 2 if injected_error else 0)

    def test_ctrl_c_sends_zero_before_context_shutdown(self):
        self.exercise_shutdown()

    def test_exception_also_sends_zero(self):
        self.exercise_shutdown(injected_error=True)

    def test_x4_waits_for_enable_bridge(self):
        self.exercise_shutdown(enable_wait=True)


@unittest.skipUnless(shutil.which("bash") and hasattr(os, "killpg"), "requires POSIX bash")
class SupervisorTests(unittest.TestCase):
    def run_case(self, interrupt):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            shutil.copyfile(DRIVERS / "run_demo.sh", folder / "run_demo.sh")
            # Simulate ROS imports/node startup before the driver's signal handlers.
            (folder / "trajectory_driver.py").write_text('''
import os, signal, sys, time
from pathlib import Path
root = Path(__file__).parent
robot = sys.argv[sys.argv.index("--robot") + 1]
(root / (robot + ".pid")).write_text(str(os.getpid()))
if robot == "rosbot" and os.environ.get("TEST_CHILD_EXIT") == "1":
    until = time.monotonic() + 2
    while not all((root / (name + ".pid")).exists() for name in ("leo", "x4")):
        if time.monotonic() > until:
            sys.exit(4)
        time.sleep(0.01)
    sys.exit(3)
time.sleep(3)
(root / (robot + ".late")).write_text("should not start after supervisor stop")
signal.signal(signal.SIGINT, lambda *_: sys.exit(0))
signal.signal(signal.SIGTERM, lambda *_: sys.exit(0))
while True:
    time.sleep(0.1)
''', encoding="utf-8")
            env = dict(os.environ, TEST_CHILD_EXIT="0" if interrupt else "1")
            process = subprocess.Popen(
                ["bash", str(folder / "run_demo.sh")], cwd=folder, env=env,
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
                start_new_session=True)
            try:
                if interrupt:
                    deadline = time.monotonic() + 2
                    while not all((folder / (name + ".pid")).exists()
                                  for name in ("rosbot", "leo", "x4")):
                        self.assertLess(time.monotonic(), deadline)
                        time.sleep(0.01)
                    process.send_signal(signal.SIGINT)
                process.communicate(timeout=2)
                self.assertEqual(process.returncode, 130 if interrupt else 3)
                self.assertFalse(list(folder.glob("*.late")))
            finally:
                if process.poll() is None:
                    os.killpg(process.pid, signal.SIGTERM)
                process.communicate(timeout=3)

    def test_early_ctrl_c_stops_children_before_handlers(self):
        self.run_case(interrupt=True)

    def test_early_child_failure_stops_delayed_companions(self):
        self.run_case(interrupt=False)


if __name__ == "__main__":
    unittest.main()
