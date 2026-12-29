"""Add the requested robots to the running Fortress server."""

import os
from pathlib import Path

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription, LaunchService
from launch.actions import GroupAction, IncludeLaunchDescription, RegisterEventHandler
from launch.event_handlers import OnProcessExit
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node, PushRosNamespace, SetParameter
from launch_ros.parameter_descriptions import ParameterValue
from nav2_common.launch import ReplaceString
import xacro


def share(package, path):
    return str(Path(get_package_share_directory(package)) / path)


def include(package, filename, **arguments):
    return IncludeLaunchDescription(
        PythonLaunchDescriptionSource(share(package, 'launch/' + filename)),
        launch_arguments=arguments.items(),
    )


def andino(world_name, team, z):
    # The upstream bridge hardcodes gazebo_world in joint and sensor topics.
    config = ReplaceString(
        source_file=share('andino_gz', 'config/bridge_config.yaml'),
        replacements={'<entity>': 'andino1', '/world/gazebo_world/': f'/world/{world_name}/'},
    )
    return GroupAction(actions=[
        PushRosNamespace('andino1'),
        include('andino_gz', 'include/spawn_robot.launch.py',
                entity='andino1', initial_pose_y='3.0' if team else '0.0',
                initial_pose_z=z, use_sim_time='true'),
        Node(package='ros_gz_bridge', executable='parameter_bridge',
             name='andino_bridge', parameters=[{'config_file': config}]),
    ])


def leo(world_name, z):
    # leo_gz_bringup's spawn launch fixes the drop height at 1.65 m.
    # Start close to the floor and keep TF and static TF in Leo's namespace.
    description = xacro.process_file(
        share('leo_description', 'urdf/leo_sim.urdf.xacro'),
        mappings={'robot_ns': 'leo1'},
    ).toxml()
    return GroupAction(actions=[
        Node(package='robot_state_publisher', executable='robot_state_publisher',
             namespace='leo1', remappings=[('/tf', 'tf'), ('/tf_static', 'tf_static')],
             parameters=[{'robot_description': ParameterValue(description, value_type=str)}]),
        Node(package='ros_gz_sim', executable='create', namespace='leo1',
             arguments=['-world', world_name, '-name', 'leo_rover_leo1',
                        '-topic', '/leo1/robot_description', '-z', z]),
        Node(package='ros_gz_bridge', executable='parameter_bridge', name='leo_bridge',
             arguments=[
                 '/leo1/cmd_vel@geometry_msgs/msg/Twist]ignition.msgs.Twist',
                 '/leo1/odom@nav_msgs/msg/Odometry[ignition.msgs.Odometry',
                 '/leo1/tf@tf2_msgs/msg/TFMessage[ignition.msgs.Pose_V',
                 '/leo1/joint_states@sensor_msgs/msg/JointState[ignition.msgs.Model',
                 '/leo1/imu/data_raw@sensor_msgs/msg/Imu[ignition.msgs.IMU',
                 '/leo1/camera/camera_info@sensor_msgs/msg/CameraInfo[ignition.msgs.CameraInfo',
             ]),
        Node(package='ros_gz_image', executable='image_bridge', name='leo_camera',
             arguments=['/leo1/camera/image_raw']),
    ])


def rosbot(xl, team, arm, z):
    # The Husarion launch includes ros2_control, localization and sensor bridges.
    # Its root namespace matches the existing trajectory driver's topics.
    # Keep this include last and unscoped. The delayed controller spawner
    # still needs the mecanum launch argument after its parent has returned.
    return include('rosbot_gazebo', 'spawn_robot.launch.py',
                   robot_model='rosbot_xl' if xl else 'rosbot', namespace='',
                   mecanum=str(xl), configuration='manipulation' if arm else 'basic',
                   arm_activate=str(arm), x='-3.0' if team else '0.0', y='0.0', z=z)


def check_child(event, context):
    # The create and spawner nodes finish normally after initialization.
    if event.returncode and not context.is_shutdown:
        raise RuntimeError(f'{event.process_name} exited with code {event.returncode}')


def generate_launch_description():
    scene = os.environ['LAB_GROUND_SCENE']
    world_name = os.environ['WORLD_NAME']
    team = scene == 'team'
    if scene not in ('andino', 'leo', 'rosbot', 'rosbot-xl', 'team'):
        raise ValueError(f'Unsupported ground scene {scene!r}')
    arm = os.getenv('ROSBOT_ARM', '0')
    if arm not in ('0', '1'):
        raise ValueError('ROSBOT_ARM must be 0 or 1')
    if arm == '1' and scene not in ('rosbot-xl', 'team'):
        raise ValueError('The manipulator requires rosbot-xl or team')
    # The Leo Marsyard 2020 mesh is about 0.85 m high at the origin.
    z = '0.98' if os.environ['LAB_GROUND_WORLD'] == 'mars' else '0.08'
    actions = [RegisterEventHandler(OnProcessExit(on_exit=check_child)),
               SetParameter(name='use_sim_time', value=True)]
    if scene == 'andino' or team:
        actions.append(andino(world_name, team, z))
    if scene == 'leo' or team:
        actions.append(leo(world_name, z))
    if scene in ('rosbot', 'rosbot-xl') or team:
        actions.append(rosbot(scene != 'rosbot', team, arm == '1', z))
    return LaunchDescription(actions)


if __name__ == '__main__':
    # The supervisor already signals every process in the group on shutdown.
    service = LaunchService(noninteractive=False)
    service.include_launch_description(generate_launch_description())
    raise SystemExit(service.run())
