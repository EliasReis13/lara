#!/bin/bash
set -e

source /opt/ros/jazzy/setup.bash

if [ -f "/root/lara/install/setup.bash" ]; then
    source /root/lara/install/setup.bash
fi

exec "$@"