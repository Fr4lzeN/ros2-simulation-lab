"""One launch service owns Gazebo, its bridges and the AS2 flight stack."""

import os
from pathlib import Path
import sys

from ament_index_python.packages import get_package_share_directory
from as2_gazebo_assets.bridges import bridges as gz
from launch import LaunchDescription, LaunchService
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


def generate_launch_description(engine=()):
    gazebo = [ExecuteProcess(cmd=["ign", "gazebo", "-s", "-r", *engine, "/tmp/as2-world.sdf"],
                             output="screen")]
    if os.environ["MODE"] != "headless":
        gazebo.append(ExecuteProcess(cmd=["ign", "gazebo", "-g", *engine], output="screen"))

    # One source of odometry. Only the AS2 estimator should publish the drone's TF.
    bridges = [
        gz.clock(), gz.odom("drone0"), gz.imu(os.environ["WORLD"], "drone0", "imu", "internal"),
        gz.cmd_vel("drone0"), gz.arm("drone0", "velocity_controller"),
    ]
    pid_file = str(Path(__file__).with_name("pid.yaml"))

    return LaunchDescription([
        RegisterEventHandler(OnProcessExit(on_exit=process_exited)),
        *gazebo,
        Node(
            package="ros_gz_bridge", executable="parameter_bridge", namespace="drone0",
            arguments=[bridge.argument() for bridge in bridges],
            remappings=[bridge.remapping() for bridge in bridges],
            output="screen",
        ),
        subsystem("as2_platform_gazebo", "platform_gazebo_launch.py",
                  create_bridges="false", cmd_freq="50.0"),
        subsystem("as2_state_estimator", "state_estimator_launch.py", plugin_name="raw_odometry"),
        subsystem("as2_motion_controller", "controller_launch.py",
                  plugin_name="pid_speed_controller", plugin_config_file=pid_file,
                  cmd_freq="50.0", tf_timeout_threshold="0.1"),
        subsystem("as2_behaviors_motion", "motion_behaviors_launch.py",
                  takeoff_plugin_name="takeoff_plugin_position",
                  land_plugin_name="land_plugin_speed",
                  go_to_plugin_name="go_to_plugin_position",
                  follow_path_plugin_name="follow_path_plugin_position"),
    ])


if __name__ == "__main__":
    # The lab supervisor sends SIGINT to the whole process group even without a TTY.
    # Avoid forwarding a second SIGINT to nodes while they are cleaning up.
    service = LaunchService(noninteractive=False)
    service.include_launch_description(generate_launch_description(sys.argv[1:]))
    raise SystemExit(service.run())
