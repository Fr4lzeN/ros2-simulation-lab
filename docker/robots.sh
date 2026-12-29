#!/bin/bash
set -eo pipefail
export DEBIAN_FRONTEND=noninteractive
source /opt/ros/humble/setup.bash
apt-get update
apt-get install -y --no-install-recommends \
    ros-humble-gripper-controllers ros-humble-joint-trajectory-controller \
    python3-pyudev ros-humble-ign-ros2-control
mkdir -p /opt/ground/src
cd /opt/ground
git clone --branch humble --depth 1 https://github.com/husarion/rosbot_ros.git src/rosbot_ros
test "$(git -C src/rosbot_ros rev-parse HEAD)" = fe7ad11b665a8b6412aeed7475247114b3d09b7b
vcs import --shallow --retry 3 src < src/rosbot_ros/rosbot/rosbot_simulation.repos
sed 's/version: humble$/version: 4f8605c97aa576878bf7ccb2886bcdf73998a7c7/' \
    src/rosbot_ros/rosbot/manipulator.repos | vcs import --shallow --retry 3 src
if [ ! -f /etc/ros/rosdep/sources.list.d/20-default.list ]; then rosdep init; fi
rosdep update --rosdistro humble
mapfile -t paths < <(colcon list --packages-up-to rosbot --paths-only)
# The vendor component catalog also lists sensors and arms outside these configurations.
rosdep install --from-paths "${paths[@]}" --ignore-src --rosdistro humble \
    -t build -t buildtool -t build_export -t buildtool_export -t exec \
    --skip-keys 'python3-pyftdi-pip depthai_descriptions kortex_description realsense2_description robotiq_description ur_description zed_msgs' -y
MAKEFLAGS=-j2 CMAKE_BUILD_PARALLEL_LEVEL=2 colcon build --executor sequential \
    --packages-up-to rosbot --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF
source install/setup.bash
for pkg in rosbot_gazebo open_manipulator_x_description; do
    ros2 pkg prefix "$pkg"
done
rm -rf build log src /var/lib/apt/lists/*
