#!/usr/bin/env bash
set -euo pipefail

# Gazebo and the one shared /clock bridge are already running.
: "${WORLD_NAME:?missing SDF world name}"
export LAB_GROUND_SCENE="${1:?missing scene}"
export LAB_GROUND_WORLD="${2:?missing world}"
exec ros2 launch "$(dirname "$0")/ground.launch.py"
