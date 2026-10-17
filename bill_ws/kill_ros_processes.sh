#!/bin/bash

echo "Cleaning up ROS 2, Nav2, MoveIt, RViz, and Gazebo processes..."

# Lista de padrões de processos para matar
PROCESSES=(
    "rviz2"
    "gzserver"
    "gzclient"
    "gazebo"
    "component_container"
    "component_container_isolated"
    "robot_state_publisher"
    "joint_state_publisher"
    "spawner"
    "move_group"
    "nav2"
    "rf2o_laser_odometry_node"
    "ekf_node"
    "ros2 run"
    "ros2 launch"
    "realsense2_camera"
    "openni2_camera"
    "astra_camera"
    "depth_image_proc"
    "image_proc"
    "static_transform_publisher"
)

for p in "${PROCESSES[@]}"; do
    # pkill -f procura em toda a linha de comando do processo
    pkill -f "$p" > /dev/null 2>&1
    if [ $? -eq 0 ]; then
        echo "Processos encerrados: $p"
    fi
done

echo "Parando o daemon do ROS 2..."
ros2 daemon stop

echo "Limpeza concluída!"
