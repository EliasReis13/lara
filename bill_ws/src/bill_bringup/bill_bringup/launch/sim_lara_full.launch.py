"""Sim + Nav2 + LARA + sim_gateway num único launch.

Sobe Gazebo/SLAM/Nav2/go_to_location e o pipeline LARA com entrada de texto
via ``/lara/text_command``. Métricas ligadas por default (TCC).

Uso::

    ros2 launch bill_bringup sim_lara_full.launch.py
    ros2 launch bill_bringup sim_lara_full.launch.py rviz:=false camera_on:=false

Enviar comando::

    ros2 topic pub --once /lara/text_command std_msgs/msg/String \\
      "{data: 'go to the kitchen'}"
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    pkg_bill_bringup = get_package_share_directory("bill_bringup")

    use_sim_time = LaunchConfiguration("use_sim_time")
    rviz = LaunchConfiguration("rviz")
    world = LaunchConfiguration("world")
    camera_on = LaunchConfiguration("camera_on")
    kb_validation = LaunchConfiguration("kb_validation")
    pipeline_trace = LaunchConfiguration("pipeline_trace")
    metrics = LaunchConfiguration("metrics")

    use_sim_time_arg = DeclareLaunchArgument(
        "use_sim_time",
        default_value="true",
        description="Use Gazebo /clock for all nodes",
    )
    rviz_arg = DeclareLaunchArgument(
        "rviz",
        default_value="true",
        description="Open RViz with Nav2 config",
    )
    world_arg = DeclareLaunchArgument(
        "world",
        default_value="arena_env.world",
        description="Gazebo world file name",
    )
    camera_on_arg = DeclareLaunchArgument(
        "camera_on",
        default_value="false",
        description="Sim RGB-D camera (off saves GPU for LARA)",
    )
    kb_validation_arg = DeclareLaunchArgument(
        "kb_validation",
        default_value="false",
        description="Confere entidades contra o vocabulário GPSR",
    )
    pipeline_trace_arg = DeclareLaunchArgument(
        "pipeline_trace",
        default_value="1",
        description="Se 1, ativa /pipeline/trace (necessário para métricas)",
    )
    metrics_arg = DeclareLaunchArgument(
        "metrics",
        default_value="1",
        description="Se 1, sobe metrics_collector (JSONL + relatório TCC)",
    )

    sim_lara_nav = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_bill_bringup, "launch", "sim_lara_nav.launch.py")
        ),
        launch_arguments={
            "use_sim_time": use_sim_time,
            "rviz": rviz,
            "world": world,
            "camera_on": camera_on,
        }.items(),
    )

    # LARA após Gazebo + go_to_location (~30 s). O BT espera o serviço
    # até 120 s se o Nav2 ainda estiver a subir.
    lara = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_bill_bringup, "launch", "lara.launch.py")
        ),
        launch_arguments={
            "sim_input": "true",
            "use_sim_time": use_sim_time,
            "kb_validation": kb_validation,
            "pipeline_trace": pipeline_trace,
            "metrics": metrics,
        }.items(),
    )

    return LaunchDescription(
        [
            use_sim_time_arg,
            rviz_arg,
            world_arg,
            camera_on_arg,
            kb_validation_arg,
            pipeline_trace_arg,
            metrics_arg,
            sim_lara_nav,
            TimerAction(period=30.0, actions=[lara]),
        ]
    )
