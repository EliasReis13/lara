import os

from ament_index_python import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node


def get_ASUS_launch():
    sub_launch_path = os.path.join(get_package_share_directory("asus_xtion"), "launch", "asus_xtion.launch.py")

    return IncludeLaunchDescription(PythonLaunchDescriptionSource(sub_launch_path))


def get_keepout_launch():
    sub_launch_path = os.path.join(get_package_share_directory("navi_bringup"), "launch", "keepout_bringup.launch.py")

    return IncludeLaunchDescription(PythonLaunchDescriptionSource(sub_launch_path))


# def get_ASUS_rviz():
#     sub_launch_path = os.path.join(
#         get_package_share_directory('asus_xtion_visualization'),
#         'launch',
#         'rviz2.launch.py'
#     )

#     return IncludeLaunchDescription(
#         PythonLaunchDescriptionSource(sub_launch_path)
#     )


def get_b26_arm_launch():
    sub_launch_path = os.path.join(get_package_share_directory("arm_moveit_config"), "launch", "b26_demo.launch.py")
    return IncludeLaunchDescription(PythonLaunchDescriptionSource(sub_launch_path), launch_arguments={"is_gazebo": "false", "use_rviz": "false"}.items())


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
                    Node(
                        package="vision",
                        executable="camera",
                    ),
                    Node(
                        package="vision",
                        executable="face_recognition",
                    ),
                    Node(
                        package="vision",
                        executable="object_position",
                    ),
                    Node(
                        package="manipulation",
                        executable="b26point",
                        name="b26_manipulation",
                    ),
                    Node(
                        package="vision",
                        executable="object_recognition",
                    ),
                    Node(
                        package="vision",
                        executable="EmptySeatRecognitionNode",
                    ),
                    Node(package="navigation", executable="go_to_location"),
                    Node(package="mission_control", executable="mission_control", name="mission_control", output="screen", parameters=[{"mission": "Receptionist"}, {"num_threads": 4}]),
                ],
            ),
            TimerAction(
                period=2.0,
                actions=[
                    get_b26_arm_launch(),
                    # get_ASUS_launch(),
                    # get_ASUS_rviz(),
                ],
            ),
        ]
    )
