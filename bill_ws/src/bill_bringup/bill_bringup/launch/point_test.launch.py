import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node


def get_keepout_launch():
    sub_launch_path = os.path.join(get_package_share_directory("navi_bringup"), "launch", "keepout_bringup.launch.py")

    return IncludeLaunchDescription(PythonLaunchDescriptionSource(sub_launch_path))


def get_b26_robot_launch():
    sub_launch_path = os.path.join(get_package_share_directory("arm_moveit_config"), "launch", "b26_demo.launch.py")
    return IncludeLaunchDescription(PythonLaunchDescriptionSource(sub_launch_path), launch_arguments={"is_gazebo": "false", "use_rviz": "false"}.items())


def generate_launch_description():
    return LaunchDescription(
        [
            get_keepout_launch(),
            TimerAction(
                period=16.0,
                actions=[
                    Node(package="mission_control", executable="mission_control", name="mission_control", output="screen", parameters=[{"mission": "TestPointEmptySeat"}, {"num_threads": 4}]),
                    get_b26_robot_launch(),
                ],
            ),
        ]
    )
