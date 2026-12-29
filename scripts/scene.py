"""Generate one Fortress world and one set of bridges per scene."""
from pathlib import Path
import subprocess
import xml.etree.ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
GROUND = ("andino", "leo", "rosbot", "rosbot-xl")
FLIGHT = {"x3": ("x3",), "x4": ("x4",), "drone": ("x3", "x4"),
          "drone-valley": ("x4",), "team": ("x3", "x4")}
SCENES = (*GROUND, *FLIGHT, "aerostack")


def add_drones(world, targets, example, team):
    for target in targets:
        model = "x3" if target == "x3" else "X4"
        include = next(unit for unit in example.findall("world/include")
                       if unit.findtext("plugin/robotNamespace") == target.upper())
        include.find("uri").text = f"model://{model}"
        pose = include.find("pose")
        if pose is None:
            pose = ET.SubElement(include, "pose")
        x = 3 if team else 0
        y = 4 if target == "x3" and len(targets) > 1 else 0
        pose.text = f"{x} {y} 0.18 0 0 0"
        world.append(include)


def prepare(scene, requested, lite):
    if requested == "default" and scene not in GROUND:
        requested = "drone_valley" if scene == "drone-valley" else "empty"
    if requested in ("empty", "drone_valley"):
        source = ROOT / "worlds" / (requested + ".sdf")
    elif scene in GROUND:
        source = subprocess.check_output(
            ["bash", ROOT / "scenes/ground/world.sh", scene, requested], text=True).strip()
    else:
        raise ValueError(f"{scene} does not support world {requested}")
    sdf = ET.parse(source)
    world = sdf.find("world")
    if scene in FLIGHT:
        add_drones(world, FLIGHT[scene], ET.parse("/opt/models/multicopter.sdf"),
                   scene == "team")
        if scene != "team":
            world.find("physics/max_step_size").text = "0.004"
    if lite:
        for option in ("scene/shadows", "light/cast_shadows"):
            for setting in world.findall(option):
                setting.text = "false"
    sdf.write("/tmp/lab.sdf", encoding="utf-8", xml_declaration=True)
    return world.get("name")


def bridge_cmd(targets):
    topics = ["/clock@rosgraph_msgs/msg/Clock[ignition.msgs.Clock"]
    remaps = []
    for target in targets:
        prefix = target.upper()
        model = "x3" if target == "x3" else "X4"
        for source, mapping, destination in (
            (f"/{prefix}/gazebo/command/twist", "geometry_msgs/msg/Twist]ignition.msgs.Twist", "cmd_vel"),
            (f"/{prefix}/enable", "std_msgs/msg/Bool]ignition.msgs.Boolean", "enable"),
            (f"/model/{model}/odometry", "nav_msgs/msg/Odometry[ignition.msgs.Odometry", "odom"),
        ):
            topics.append(f"{source}@{mapping}")
            remaps.extend(["-r", f"{source}:=/{target}/{destination}"])
    return ["ros2", "run", "ros_gz_bridge", "parameter_bridge", *topics, "--ros-args",
            "-r", "__node:=lab_bridge", *remaps]
