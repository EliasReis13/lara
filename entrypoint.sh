#!/bin/bash
set -e

source /opt/ros/humble/setup.bash
if [ -f "/root/tcc_ws/install/setup.bash" ]; then
    source /root/tcc_ws/install/setup.bash
fi

exec "$@"
