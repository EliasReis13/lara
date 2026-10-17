#!/bin/bash

# Define timestamp para organizar os testes
TIMESTAMP=$(date +"%Y%m%d_%H%M%S")
BAG_NAME="multimodal_test_${TIMESTAMP}"

echo "Iniciando gravacao do ROSBAG:"

# ros2 bag record -o ${BAG_NAME} \
#     /camera/depth/image_raw \
#     /camera/color/image_raw \
#     /audio/mic_raw \
#     /nlp/whisper_transcription \
#     /vision/pose_estimations \
#     /mission_control/state \
#     /cmd_vel \
#     /odom \
#     /amcl_pose \
#     /tf /tf_static \
#     /behavior_server/transition_event

# ART LATENCY TEST
# extrair tempo de resposta (foco nas mensagens semânticas e cinemáticas)
ros2 bag record -o art_latency_test${TIMESTAMP} \
    /nlp/whisper_transcription \
    /vision/pose_estimations \
    /cmd_vel