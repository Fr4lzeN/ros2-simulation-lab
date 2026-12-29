"""Measure simulated time and exercise every mobile base or flight controller."""
import fcntl
import json
import math
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import time

from teleop import TOPICS, available

ODOM = {"rosbot": "/odometry/wheels", "rosbot-xl": "/odometry/wheels",
        "andino": "/andino1/odom", "leo": "/leo1/odom", "x3": "/x3/odom", "x4": "/x4/odom"}


def sample():
    try:
        cpu = dict(line.split() for line in Path("/sys/fs/cgroup/cpu.stat").read_text().splitlines())
        memory = int(Path("/sys/fs/cgroup/memory.current").read_text()) / 2**20
        return int(cpu["usage_usec"]) / 1e6, memory
    except (OSError, KeyError, ValueError):
        return None, None


def seconds(stamp):
    return stamp.sec + stamp.nanosec * 1e-9


def check(scene, action):
    import rclpy
    from rclpy.qos import qos_profile_sensor_data
    from geometry_msgs.msg import Twist
    from nav_msgs.msg import Odometry
    from rosgraph_msgs.msg import Clock
    from std_msgs.msg import Bool
    rclpy.init(args=[])
    node = rclpy.create_node("simulation_check")
    readings, publishers, enables = {}, {}, {}
    sim = [0.]

    def receive(robot, msg):
        p = msg.pose.pose.position
        readings[robot] = (seconds(msg.header.stamp), (p.x, p.y, p.z))

    def until(condition, message, timeout=60, command=None):
        deadline = time.monotonic() + timeout
        next_send = 0.
        while not condition():
            if time.monotonic() >= deadline:
                raise TimeoutError(message)
            if command and time.monotonic() >= next_send:
                command()
                next_send = time.monotonic() + .05
            rclpy.spin_once(node, timeout_sec=.03)

    def send(z=0., x=0.):
        for key, pub in publishers.items():
            value = Twist()
            if key in enables:
                if z:
                    enables[key].publish(Bool(data=True))
                value.linear.z = z
            else:
                value.linear.x = x
            pub.publish(value)

    def phase(duration, z=0., x=0.):
        end = sim[0] + duration
        until(lambda: sim[0] >= end, "Simulation paused or too slow", command=lambda: send(z, x))
        send()
        until(lambda: all(stamp >= end - .08 for stamp, _ in readings.values()),
              "Stale odometry: " + ", ".join(readings), timeout=12)

    def positions():
        return {key: value[1] for key, value in readings.items()}

    try:
        node.create_subscription(Clock, "/clock", lambda msg: sim.__setitem__(0, seconds(msg.clock)),
                                 qos_profile_sensor_data)
        until(lambda: sim[0] > 0, "No /clock")
        if action == "bench":
            cpu, _ = sample()
            t, initial = time.monotonic(), sim[0]
            until(lambda: time.monotonic() - t >= 10, "Clock probe timeout", timeout=15)
            elapsed = time.monotonic() - t
            end_cpu, memory = sample()
            metrics = dict(scene=scene, mode=os.getenv("MODE"), arch=platform.machine(),
                           quality=os.getenv("QUALITY"), wall_seconds=round(elapsed, 2),
                           rtf=round((sim[0]-initial)/elapsed, 3), memory_mib=memory)
            if cpu is not None and end_cpu is not None:
                metrics["cpu_cores"] = round((end_cpu-cpu)/elapsed, 2)
            if shutil.which("nvidia-smi"):
                gpu = subprocess.run(["nvidia-smi", "--query-gpu=name,utilization.gpu,memory.used",
                                      "--format=csv"], capture_output=True, text=True, timeout=5)
                if gpu.returncode == 0:
                    metrics["gpu_device_wide"] = gpu.stdout.strip()
            print(json.dumps(metrics))
            if sim[0] <= initial:
                raise RuntimeError("The simulation clock did not advance")
            return

        for key in available(scene):
            node.create_subscription(Odometry, ODOM[key], lambda msg, k=key: receive(k, msg),
                                     qos_profile_sensor_data)
            publishers[key] = node.create_publisher(Twist, TOPICS[key], 1)
            if key in ("x3", "x4"):
                enables[key] = node.create_publisher(Bool, f"/{key}/enable", 1)
        until(lambda: all(k in readings for k in publishers)
              and all(pub.get_subscription_count() for pub in [*publishers.values(), *enables.values()]),
              "Expected odometry and command topics for " + ", ".join(publishers), timeout=100)
        phase(1.)
        initial = positions()
        phase(1.4, .55, .16)
        phase(1.)
        moved = positions()
        phase(.6)
        for key, before in initial.items():
            after = moved[key]
            delta = after[2]-before[2] if key in enables else math.dist(before[:2], after[:2])
            drift = math.dist(after, positions()[key])
            print(f"{key}: moved {delta:.3f} m, drift after stop {drift:.3f} m")
            if not (delta > (.3 if key in enables else .05) and drift < .1):
                raise RuntimeError(f"Motion or stop failed for {key}")
        if enables:
            phase(1.4, -.55)
            phase(1.)
            for key in enables:
                if not positions()[key][2] < moved[key][2] - .2:
                    raise RuntimeError(f"Descent failed for {key}")
        print("PASS", scene)
    finally:
        if rclpy.ok():
            for _ in range(3):
                send()
                time.sleep(.04)
            node.destroy_node()
            rclpy.shutdown()


if __name__ == "__main__":
    scene = os.environ["SCENE"]
    action = sys.argv[1]
    if action == "test" and scene == "aerostack":
        os.execlp("bash", "bash", "/lab/scenes/aerostack/mission.sh")
    with open("/tmp/lab-pilot.lock", "a") as lease:
        if action == "test":
            fcntl.flock(lease, fcntl.LOCK_EX | fcntl.LOCK_NB)
        check(scene, action)
