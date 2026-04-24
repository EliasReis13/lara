#!/bin/bash
set -e

source /opt/ros/jazzy/setup.bash

# Garante CommandGenerator no runtime mesmo com bind mount de ./src
COMMAND_GENERATOR_DIR="/root/lara/src/lara_nlp/CommandGenerator"
if [ ! -d "$COMMAND_GENERATOR_DIR" ]; then
    echo "[entrypoint] CommandGenerator ausente, clonando..."
    mkdir -p "/root/lara/src/lara_nlp"
    git clone https://github.com/RoboCupAtHomeLatinAmerica/CommandGenerator.git "$COMMAND_GENERATOR_DIR"
fi

if [ -f "/root/lara/install/setup.bash" ]; then
    source /root/lara/install/setup.bash
fi

exec "$@"