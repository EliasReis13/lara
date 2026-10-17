import os
from ament_index_python import get_package_share_directory
from launch.actions import IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource

from launch import LaunchDescription
from launch_ros.actions import Node


def get_ASUS_launch():
    sub_launch_path = os.path.join(
        get_package_share_directory('asus_xtion'),
        'launch',
        'asus_xtion.launch.py'
    )

    return IncludeLaunchDescription(
        PythonLaunchDescriptionSource(sub_launch_path)
    )


def get_b26_arm_launch():
    # Usa moveit_real_attach quando o keepout_bringup já está rodando,
    # pois esse launch NÃO sobe um segundo ros2_control_node (controller_manager).
    # Use moveit_real.launch.py apenas quando rodar o braço SOZINHO.
    sub_launch_path = os.path.join(
        get_package_share_directory('arm_moveit_config'),
        'launch',
        'moveit_real_attach.launch.py',
    )
    return IncludeLaunchDescription(
        PythonLaunchDescriptionSource(sub_launch_path),
        launch_arguments={'use_rviz': 'false'}.items(),
    )


def get_lara_launch():
    """Pipeline LARA (interpret + orchestrate) requerida pela missão GeneralPurpose."""
    sub_launch_path = os.path.join(
        get_package_share_directory('bill_bringup'),
        'launch',
        'lara.launch.py',
    )
    return IncludeLaunchDescription(
        PythonLaunchDescriptionSource(sub_launch_path),
        launch_arguments={'kb_validation': 'true'}.items(),
    )


def generate_launch_description():
    return LaunchDescription([
        get_lara_launch(),

        Node(
            package='speech',
            executable='speech',
        ),

        Node(
            package='hearing',
            executable='hearing',
            parameters=[{'model_size': 'Zoont/faster-whisper-large-v3-turbo-int8-ct2'}],
        ),

        Node(
            package='navigation',
            executable='go_to_location',
        ),

        # Node(
        #     package='vision',
        #     executable='camera',
        # ),

        Node(
            package='vision',
            executable='object_recognition',
        ),

        Node(
            package='vision',
            executable='object_position',
        ),

        Node(
            package='vision',
            executable='face_recognition',
        ),

        Node(
            package='mission_control',
            executable='mission_control',
            name='mission_control',
            output='screen',
            parameters=[{'mission': 'GeneralPurpose'}, {'num_threads': 4}],
        ),

        get_b26_arm_launch(),
        get_ASUS_launch(),
    ])
