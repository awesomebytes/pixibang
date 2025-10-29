#!/usr/bin/env -S pixi exec --spec ros-jazzy-ros-base --spec ros-jazzy-rviz2 --spec ros-jazzy-rqt-gui --spec ros-jazzy-rqt-common-plugins --spec ros-jazzy-plotjuggler-ros -c conda-forge -c robostack-jazzy -- bash
# This script allows to run a ROS2 tool from an ephemereal pixi environment

source $CONDA_PREFIX/setup.bash

# Get argument tool to run
tool=$1

if [ -z "$tool" ]; then
    echo "Usage: $0 <tool>"
    echo "Available tools: rviz2, rqt-gui, plotjuggler"
    exit 1
fi

ros2 run $tool $tool
