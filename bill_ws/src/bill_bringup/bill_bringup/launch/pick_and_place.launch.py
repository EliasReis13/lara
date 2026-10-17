import os

from ament_index_python import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node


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
                        package="navigation",
                        executable="go_to_location",
                    ),
                    Node(package="mission_control", executable="mission_control", name="mission_control", output="screen", parameters=[{"mission": "PickPlace"}, {"num_threads": 4}]),
                ],
            ),
        ]
    )
