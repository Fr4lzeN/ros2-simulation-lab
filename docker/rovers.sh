#!/bin/bash
set -eo pipefail
export DEBIAN_FRONTEND=noninteractive
source /opt/ros/humble/setup.bash
mkdir -p /opt/rovers/src
cd /opt/rovers
fetch() {
    local package=$1 revision=$2
    mkdir -p "src/$package"
    curl -fsSL --retry 5 --connect-timeout 20 "https://codeload.github.com/$package/tar.gz/$revision" |
        tar xz --strip-components=1 -C "src/$package"
}
fetch Ekumen-OS/andino_gz 4dabcb2fbd2c8c91e7e63b9fbcfad34ece524c7f
fetch LeoRover/leo_simulator-ros2 129ec2b6f5f9582f7136d14531ea515026ef36dc
apt-get update
apt-get install -y --no-install-recommends \
    ros-humble-andino-description ros-humble-leo-description ros-humble-nav2-common \
    ros-humble-ros-gz-image libignition-gazebo6-dev libignition-plugin-dev
CMAKE_BUILD_PARALLEL_LEVEL=2 colcon build --merge-install --packages-up-to leo_simulator andino_gz \
    --cmake-args -DCMAKE_BUILD_TYPE=Release -DBUILD_TESTING=OFF
source install/setup.bash
ros2 pkg prefix andino_gz
ros2 pkg prefix leo_gz_bringup
rm -rf build log src /var/lib/apt/lists/*
