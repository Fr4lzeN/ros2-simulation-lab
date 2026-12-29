"""One launch service owns Gazebo, its bridges and the AS2 flight stack."""

import os
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from as2_gazebo_assets.bridges.bridges import clock
from as2_gazebo_assets.models.drone import Drone
from launch import LaunchDescription
from launch.actions import (
    ExecuteProcess, GroupAction, IncludeLaunchDescription, RegisterEventHandler, Shutdown,
)
from launch.event_handlers import OnProcessExit
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node


def subsystem(package, filename, **arguments):
    path = Path(get_package_share_directory(package)) / "launch" / filename
    # AS2 reuses plugin_name and config_file in different launch files.
    return GroupAction(scoped=True, actions=[
        IncludeLaunchDescription(
            PythonLaunchDescriptionSource(str(path)),
            launch_arguments=dict(namespace="drone0", use_sim_time="true", **arguments).items(),
        )
    ])


def process_exited(event, context):
    # All processes in this scene must stay alive, including the AS2 control nodes.
    if context.is_shutdown:
        return
    if event.returncode:
        raise RuntimeError(f"A required Aerostack2 process exited with code {event.returncode}")
    return [Shutdown(reason="Aerostack2 scene closed")]


def generate_launch_description():
    command = ["ign", "gazebo", "-r"]
    if os.environ["MODE"] == "headless":
        command.append("-s")
    command.append("/tmp/as2-world.sdf")

    drone = Drone(model_name="drone0", model_type="quadrotor_base")
    bridges, custom_nodes = drone.bridges(os.environ["WORLD"])
    # The AS2 estimator already publishes earth -> ... -> drone0/base_link.
    # Gazebo's pose streams give that frame a second, disconnected parent.
    bridges = [bridge for bridge in bridges if bridge.ros_topic != "/tf"]
    bridges.append(clock())
    pid_file = str(Path(__file__).with_name("pid.yaml"))

    return LaunchDescription([
        RegisterEventHandler(OnProcessExit(on_exit=process_exited)),
        ExecuteProcess(cmd=command, output="screen"),
        Node(
            package="ros_gz_bridge", executable="parameter_bridge", namespace="drone0",
            arguments=[bridge.argument() for bridge in bridges],
            remappings=[bridge.remapping() for bridge in bridges],
            output="screen",
        ),
        *custom_nodes,
        subsystem("as2_platform_gazebo", "platform_gazebo_launch.py", create_bridges="false"),
        subsystem("as2_state_estimator", "state_estimator_launch.py", plugin_name="ground_truth"),
        subsystem("as2_motion_controller", "controller_launch.py",
                  plugin_name="pid_speed_controller", plugin_config_file=pid_file),
        subsystem("as2_behaviors_motion", "motion_behaviors_launch.py",
                  takeoff_plugin_name="takeoff_plugin_position",
                  land_plugin_name="land_plugin_speed",
                  go_to_plugin_name="go_to_plugin_position",
                  follow_path_plugin_name="follow_path_plugin_position"),
    ])
