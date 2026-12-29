#!/bin/bash
set -eo pipefail
export DEBIAN_FRONTEND=noninteractive
echo 'Acquire::Retries "4";' > /etc/apt/apt.conf.d/80-lab-retries
apt-get update
apt-get install -y --no-install-recommends \
  ca-certificates curl git unzip tini procps python3-yaml python3-aiohttp python3-numpy \
  python3-colcon-common-extensions python3-vcstool python3-rosdep build-essential \
  ros-humble-ros-gz ros-humble-rviz2 ros-humble-teleop-twist-keyboard \
  ros-humble-xacro ros-humble-robot-state-publisher ros-humble-ros2controlcli \
  mesa-utils libgl1-mesa-dri libglx-mesa0 \
  tigervnc-standalone-server openbox x11-utils x11-xserver-utils xauth fonts-dejavu-core novnc
source /opt/ros/humble/setup.bash
ign gazebo --versions | grep -E '^6\.'
ros2 pkg prefix ros_gz_bridge
rm -rf /var/lib/apt/lists/*
