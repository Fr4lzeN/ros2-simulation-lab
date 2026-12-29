"""Start the keyboard driver only for a robot that exists in this scene."""
import os
import sys
from scene import FLIGHT

TOPICS = {"leo": "/leo1/cmd_vel", "rosbot": "/cmd_vel", "rosbot-xl": "/cmd_vel",
          "andino": "/andino1/cmd_vel", "x3": "/x3/cmd_vel", "x4": "/x4/cmd_vel"}


def available(scene):
    if scene == "team":
        return ("andino", "leo", "rosbot-xl", "x3", "x4")
    return FLIGHT.get(scene, (scene,))


if __name__ == "__main__":
    target = sys.argv[1]
    if target not in available(os.environ["SCENE"]) or target not in TOPICS:
        sys.exit(f"{target} is not in this scene")
    os.execvp("flock", ["flock", "--no-fork", "-n", "-E", "75", "/tmp/lab-pilot.lock",
                        "ros2", "run", "teleop_twist_keyboard", "teleop_twist_keyboard",
                        "--ros-args", "-r", f"cmd_vel:={TOPICS[target]}"])
