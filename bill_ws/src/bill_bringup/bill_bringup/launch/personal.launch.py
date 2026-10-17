import os

from ament_index_python import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node


def get_ASUS_launch():
    sub_launch_path = os.path.join(get_package_share_directory("asus_xtion"), "launch", "asus_xtion.launch.py")

    return IncludeLaunchDescription(PythonLaunchDescriptionSource(sub_launch_path))


def get_ASUS_visualization():
    sub_launch_visu = os.path.join(get_package_share_directory("asus_xtion_visualization"), "launch", "rviz2.launch.py")
    return IncludeLaunchDescription(PythonLaunchDescriptionSource(sub_launch_visu))


def get_b26_arm_launch():
    # Usa moveit_real_attach quando o keepout_bringup já está rodando,
    # pois esse launch NÃO sobe um segundo ros2_control_node (controller_manager).
    # Use moveit_real.launch.py apenas quando rodar o braço SOZINHO.
    sub_launch_path = os.path.join(get_package_share_directory("arm_moveit_config"), "launch", "moveit_real_attach.launch.py")
    return IncludeLaunchDescription(PythonLaunchDescriptionSource(sub_launch_path), launch_arguments={"use_rviz": "false"}.items())


def get_keepout_launch():
    sub_launch_path = os.path.join(get_package_share_directory("navi_bringup"), "launch", "keepout_bringup.launch.py")

    return IncludeLaunchDescription(PythonLaunchDescriptionSource(sub_launch_path))


def generate_launch_description():
    return LaunchDescription(
        [
            get_keepout_launch(),
            TimerAction(
                period=16.0,
                actions=[
                    Node(
                        package="speech",
                        executable="speech",
                    ),
                    Node(
                        package="hearing",
                        executable="hearing",
                    ),
                    # Node(
                    #     package='vision',
                    #     executable='camera',
                    # ),
                    Node(
                        package="vision",
                        executable="face_recognition",
                    ),
                    Node(
                        package="vision",
                        executable="object_position",
                    ),
                    Node(
                        package="navigation",
                        executable="execute_spin",
                    ),
                    Node(package="mission_control", executable="mission_control", name="mission_control", output="screen", parameters=[{"mission": "PeopleRecognition"}, {"num_threads": 4}]),
                ],
            ),
            TimerAction(
                period=4.0,
                actions=[
                    # get_ASUS_launch(),
                    # get_ASUS_visualization(),
                    get_b26_arm_launch(),
                ],
            ),
        ]
    )
