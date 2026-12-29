FROM docker.io/library/ros:humble-ros-base-jammy AS base
ARG DEBIAN_FRONTEND=noninteractive
ENV HUSARION_ROS_BUILD_TYPE=simulation
WORKDIR /lab
COPY docker/base.sh /tmp/base.sh
RUN bash /tmp/base.sh
CMD ["bash"]

FROM base AS robots
COPY docker/robots.sh /tmp/robots.sh
RUN bash /tmp/robots.sh
