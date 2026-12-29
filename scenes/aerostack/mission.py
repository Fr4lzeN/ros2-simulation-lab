"""Run a short AS2 mission and verify it against the simulated vehicle's pose."""

import math
import time


class Telemetry:
    def __init__(self):
        self.latest = None

    def observe(self, message):
        stamp = message.header.stamp
        p = message.pose.pose.position
        self.latest = stamp.sec + stamp.nanosec / 1e9, (p.x, p.y, p.z)

    def verify(self, drone, stage, target, flying):
        # Only count new observations. A paused simulator must never pass a hover check.
        deadline = time.monotonic() + 20
        previous = self.latest
        stable_since = None
        while time.monotonic() < deadline:
            time.sleep(0.03)
            sample = self.latest
            if sample == previous:
                continue
            stamp, position = sample
            if previous and not 0 < stamp - previous[0] < 0.5:
                stable_since = None
            previous = sample
            info = drone.info
            ready = info["connected"] and info["armed"] == flying and info["offboard"] == flying
            if not ready or not math.dist(position, target) < 0.35:
                stable_since = None
                continue
            if stable_since is None:
                stable_since = stamp
            if stamp - stable_since >= 1.0:
                print(f"{stage}: t={stamp:.2f} s, xyz={[round(v, 3) for v in position]} m")
                return
        raise TimeoutError(f"{stage}: expected {target}, last measurement {self.latest}, "
                           f"platform {drone.info}")


def require(success, command):
    if not success:
        raise RuntimeError(f"Aerostack2 rejected or failed to complete {command}")


def fly(drone, telemetry):
    origin = [0.0, 0.0, 0.0]
    hover = [0.0, 0.0, 2.0]
    telemetry.verify(drone, "Ready", origin, flying=False)
    require(drone.arm(), "arm")
    if not drone.offboard():
        drone.disarm()
        raise RuntimeError("Could not switch to offboard control")
    try:
        require(drone.takeoff(height=hover[2], speed=0.8), "takeoff")
        telemetry.verify(drone, "Hover", hover, flying=True)
        for stage, point in [("Outbound", [1.5, 0.0, 2.0]), ("Return", hover)]:
            require(drone.go_to.go_to_point(point, speed=0.8), stage)
            telemetry.verify(drone, stage, point, flying=True)
    finally:
        # Land also on a failed waypoint or telemetry check. AS2 disarms on touchdown.
        require(drone.land(speed=0.5), "landing")
        require(drone.manual(), "manual control")
    telemetry.verify(drone, "Landed", origin, flying=False)
    print("Aerostack2 mission passed")


def main():
    import rclpy
    from as2_python_api.behavior_actions.behavior_handler import BehaviorHandler
    from as2_python_api.drone_interface import DroneInterface
    from nav_msgs.msg import Odometry
    from rclpy.qos import qos_profile_sensor_data

    rclpy.init()
    # Discovery in a busy VM can take longer than the AS2 client's one-second default.
    BehaviorHandler.TIMEOUT = 5
    drone = DroneInterface(drone_id="drone0", use_sim_time=True, spin_rate=200.0)
    try:
        telemetry = Telemetry()
        drone.create_subscription(
            Odometry, "sensor_measurements/odom", telemetry.observe, qos_profile_sensor_data
        )
        fly(drone, telemetry)
    finally:
        drone.shutdown()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
