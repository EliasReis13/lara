"""LARA + mission_control sem Gazebo/Nav2: navegação e visão oráculo.

Valida o pipeline da LARA (texto → interpretação → orquestração →
mission_control → skills → métricas) sem física: ``go_to_location`` é servido
pelo ``oracle_nav`` (sucesso após ``nav_duration_s``), ``recognize_object`` /
``recognize_faces`` pelo ``oracle_vision`` e ``speak`` pelo ``sim_speech``.
As execuções ficam marcadas com ``nav_mode: oracle`` no relatório de métricas.

Uso::

    ros2 launch bill_bringup lara_only.launch.py speech_seconds_per_word:=0.0

Enviar comando::

    ros2 topic pub --once /lara/text_command std_msgs/msg/String \\
      "{data: 'go to the shelf and identify the items on it'}"
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.conditions import IfCondition, UnlessCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node


def generate_launch_description():
    pkg_bill_bringup = get_package_share_directory("bill_bringup")

    real_speech = LaunchConfiguration("real_speech")
    oracle_world_file = LaunchConfiguration("oracle_world_file")

    args = [
        DeclareLaunchArgument("kb_validation", default_value="false"),
        DeclareLaunchArgument("metrics", default_value="1", description="Sobe metrics_collector (JSONL + relatório)"),
        DeclareLaunchArgument(
            "real_speech", default_value="false",
            description="true = nó speech real (Piper + aplay); false = sim_speech (só registra o texto)",
        ),
        DeclareLaunchArgument("speech_seconds_per_word", default_value="0.3"),
        DeclareLaunchArgument("nav_duration_s", default_value="1.0"),
        DeclareLaunchArgument("nav_success_rate", default_value="1.0"),
        DeclareLaunchArgument(
            "oracle_world_file", default_value="",
            description="YAML do gabarito de objetos/pessoas (vazio = share/vision/oracle_world.yaml)",
        ),
        DeclareLaunchArgument("oracle_latency_min_s", default_value="0.5"),
        DeclareLaunchArgument("oracle_latency_max_s", default_value="2.5"),
        DeclareLaunchArgument("oracle_detection_probability", default_value="1.0"),
        DeclareLaunchArgument("oracle_seed", default_value="-1"),
    ]

    lara = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_bill_bringup, "launch", "lara.launch.py")
        ),
        launch_arguments={
            "bt_executor": "false",
            "sim_input": "false",
            "use_sim_time": "false",
            "kb_validation": LaunchConfiguration("kb_validation"),
            "pipeline_trace": "1",
            "metrics": LaunchConfiguration("metrics"),
        }.items(),
    )

    oracle_nav = Node(
        package="navigation",
        executable="oracle_nav",
        name="oracle_nav",
        output="screen",
        parameters=[{
            "nav_duration_s": LaunchConfiguration("nav_duration_s"),
            "success_rate": LaunchConfiguration("nav_success_rate"),
            "seed": LaunchConfiguration("oracle_seed"),
        }],
    )

    oracle_params = {
        "use_sim_time": False,
        "latency_min_s": LaunchConfiguration("oracle_latency_min_s"),
        "latency_max_s": LaunchConfiguration("oracle_latency_max_s"),
        "detection_probability": LaunchConfiguration("oracle_detection_probability"),
        "seed": LaunchConfiguration("oracle_seed"),
    }
    oracle_vision = Node(
        package="vision",
        executable="oracle_vision",
        name="oracle_vision",
        output="screen",
        parameters=[oracle_params],
        condition=IfCondition(PythonExpression(["'", oracle_world_file, "' == ''"])),
    )
    oracle_vision_custom_world = Node(
        package="vision",
        executable="oracle_vision",
        name="oracle_vision",
        output="screen",
        parameters=[{**oracle_params, "world_file": oracle_world_file}],
        condition=IfCondition(PythonExpression(["'", oracle_world_file, "' != ''"])),
    )

    sim_speech = Node(
        package="speech",
        executable="sim_speech",
        name="speech",
        output="screen",
        parameters=[{"seconds_per_word": LaunchConfiguration("speech_seconds_per_word")}],
        condition=UnlessCondition(real_speech),
    )
    speech = Node(
        package="speech",
        executable="speech",
        output="screen",
        condition=IfCondition(real_speech),
    )

    mission_control = Node(
        package="mission_control",
        executable="mission_control",
        name="mission_control",
        output="screen",
        parameters=[
            {"mission": "SimOperatorCommand"},
            {"num_threads": 4},
            {"use_sim_time": False},
        ],
    )

    return LaunchDescription(
        args
        + [
            oracle_nav,
            oracle_vision,
            oracle_vision_custom_world,
            sim_speech,
            speech,
            lara,
            mission_control,
        ]
    )
