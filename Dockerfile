FROM docker.io/library/ros:humble-ros-base-jammy AS base
ARG DEBIAN_FRONTEND=noninteractive
ENV HUSARION_ROS_BUILD_TYPE=simulation
WORKDIR /lab
COPY docker/base.sh /tmp/base.sh
RUN bash /tmp/base.sh
CMD ["bash"]

FROM base AS rovers
COPY docker/rovers.sh /tmp/rovers.sh
RUN bash /tmp/rovers.sh

FROM rovers AS robots
COPY docker/robots.sh /tmp/robots.sh
RUN bash /tmp/robots.sh

FROM robots AS flight
RUN apt-get update && apt-get install -y --no-install-recommends \
    python3-scipy python3-jinja2 python3-pydantic \
    'ros-humble-as2-gazebo-assets=1.1.3-*' 'ros-humble-as2-platform-gazebo=1.1.3-*' \
    'ros-humble-as2-state-estimator=1.1.3-*' 'ros-humble-as2-motion-controller=1.1.3-*' \
    'ros-humble-as2-behaviors-motion=1.1.3-*' 'ros-humble-as2-python-api=1.1.3-*' \
    && rm -rf /var/lib/apt/lists/*
COPY docker/assets.sh /tmp/assets.sh
RUN bash /tmp/assets.sh
COPY docker/web.sh /tmp/web.sh
RUN bash /tmp/web.sh

FROM flight AS lab
COPY worlds worlds
RUN python3 worlds/valley.py
COPY scenes scenes
RUN python3 scenes/ground/tune_mecanum.py /opt/ground/install/rosbot_description/share/rosbot_description/urdf/rosbot_xl/wheel.urdf.xacro
COPY web web
COPY scripts scripts
COPY docker/env.sh docker/entrypoint.sh docker/
ENTRYPOINT ["/usr/bin/tini", "--", "/bin/bash", "/lab/docker/entrypoint.sh"]
CMD []
