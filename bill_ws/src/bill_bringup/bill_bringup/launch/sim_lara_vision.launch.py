"""Sim + Nav2 + LARA + mission_control com visão oráculo num único launch.

Quem executa o plano é o ``mission_control`` (missão ``SimOperatorCommand``),
o mesmo código do robô real: NAVIGATE vai ao Nav2 via ``go_to_location`` e
VISION_SEARCH / COUNT_ENTITIES chamam ``recognize_object`` /
``recognize_faces``, servidos aqui pelo ``oracle_vision`` (gabarito do mundo
em ``vision/oracle_world.yaml``). O ``behavior_tree_executor`` não sobe, para
o plano não ser executado duas vezes.

Uso::

    ros2 launch bill_bringup sim_lara_vision.launch.py
    ros2 launch bill_bringup sim_lara_vision.launch.py rviz:=false speech_seconds_per_word:=0.0
    ros2 launch bill_bringup sim_lara_vision.launch.py rviz:=false headless:=true  # baterias longas

Enviar comando::

    ros2 topic pub --once /lara/text_command std_msgs/msg/String \\
      "{data: 'go to the shelf and identify the items on it'}"

Acompanhar::

    ros2 topic echo /sim/speech                    # o que o robô "fala"
    ros2 topic echo /mission_control/lara_status   # cada ação e o resultado
    ros2 topic echo /bt_status                     # STARTED / SUCCESS / FAILURE
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, TimerAction
from launch.conditions import IfCondition, UnlessCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PythonExpression
from launch_ros.actions import Node


def generate_launch_description():
    pkg_bill_bringup = get_package_share_directory("bill_bringup")

    use_sim_time = LaunchConfiguration("use_sim_time")
    real_speech = LaunchConfiguration("real_speech")
    oracle_world_file = LaunchConfiguration("oracle_world_file")

    args = [
        DeclareLaunchArgument("use_sim_time", default_value="true"),
        DeclareLaunchArgument("rviz", default_value="true", description="Open RViz with Nav2 config"),
        DeclareLaunchArgument("world", default_value="arena_env.world", description="Gazebo world file name"),
        DeclareLaunchArgument(
            "headless", default_value="false",
            description="Gazebo sem GUI (economiza ~2,5 GB de RAM em baterias longas)",
        ),
        DeclareLaunchArgument("kb_validation", default_value="false"),
        DeclareLaunchArgument("metrics", default_value="1", description="Sobe metrics_collector (JSONL + relatório)"),
        DeclareLaunchArgument(
            "real_speech", default_value="false",
            description="true = nó speech real (Piper + aplay); false = sim_speech (só registra o texto)",
        ),
        DeclareLaunchArgument("speech_seconds_per_word", default_value="0.3"),
        DeclareLaunchArgument(
            "oracle_world_file", default_value="",
            description="YAML do gabarito de objetos/pessoas (vazio = share/vision/oracle_world.yaml)",
        ),
        DeclareLaunchArgument("oracle_latency_min_s", default_value="0.5"),
        DeclareLaunchArgument("oracle_latency_max_s", default_value="2.5"),
        DeclareLaunchArgument("oracle_detection_probability", default_value="1.0"),
        DeclareLaunchArgument("oracle_seed", default_value="-1"),
    ]

    sim_lara_nav = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_bill_bringup, "launch", "sim_lara_nav.launch.py")
        ),
        launch_arguments={
            "use_sim_time": use_sim_time,
            "rviz": LaunchConfiguration("rviz"),
            "world": LaunchConfiguration("world"),
            "camera_on": "false",
            "headless": LaunchConfiguration("headless"),
        }.items(),
    )

    lara = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_bill_bringup, "launch", "lara.launch.py")
        ),
        launch_arguments={
            "bt_executor": "false",
            "sim_input": "false",
            "use_sim_time": use_sim_time,
            "kb_validation": LaunchConfiguration("kb_validation"),
            "pipeline_trace": "1",
            "metrics": LaunchConfiguration("metrics"),
        }.items(),
    )

    oracle_params = {
        "use_sim_time": use_sim_time,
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
            {"use_sim_time": use_sim_time},
        ],
    )

    return LaunchDescription(
        args
        + [
            sim_lara_nav,
            oracle_vision,
            oracle_vision_custom_world,
            sim_speech,
            speech,
            # LARA após Gazebo + go_to_location (~30 s); o mission_control
            # espera os serviços da LARA antes de aceitar comandos.
            TimerAction(period=30.0, actions=[lara, mission_control]),
        ]
    )
