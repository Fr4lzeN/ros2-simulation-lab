#!/bin/bash
source /opt/ros/humble/setup.bash
if [ -f /opt/rovers/install/setup.bash ]; then
    source /opt/rovers/install/setup.bash
fi
if [ -f /opt/ground/install/setup.bash ]; then
    source /opt/ground/install/setup.bash
fi
export IGN_GAZEBO_RESOURCE_PATH="/opt/models:/lab/worlds:/opt/ros/humble/share:/opt/rovers/install/share/leo_gz_worlds/models:/opt/rovers/install/share/andino_gz/models${IGN_GAZEBO_RESOURCE_PATH:+:$IGN_GAZEBO_RESOURCE_PATH}"
export IGN_GAZEBO_SYSTEM_PLUGIN_PATH="/opt/rovers/install/lib:/opt/ros/humble/lib${IGN_GAZEBO_SYSTEM_PLUGIN_PATH:+:$IGN_GAZEBO_SYSTEM_PLUGIN_PATH}"
export GZ_SIM_RESOURCE_PATH="$IGN_GAZEBO_RESOURCE_PATH${GZ_SIM_RESOURCE_PATH:+:$GZ_SIM_RESOURCE_PATH}"
export GZ_SIM_SYSTEM_PLUGIN_PATH="$IGN_GAZEBO_SYSTEM_PLUGIN_PATH${GZ_SIM_SYSTEM_PLUGIN_PATH:+:$GZ_SIM_SYSTEM_PLUGIN_PATH}"
export QT_X11_NO_MITSHM=1
export MODE=${MODE:-web}
if [[ "$MODE" == web ]]; then export DISPLAY=:1; fi
if [[ "${RENDERER:-auto}" == software || ( "$MODE" == web && "${RENDERER:-auto}" == auto ) ]]; then
    export LIBGL_ALWAYS_SOFTWARE=1
fi
