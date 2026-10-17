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


def generate_launch_description():
    return LaunchDescription(
        [
            get_keepout_launch(),
            TimerAction(
                period=16.0,
                actions=[
                    # get_ASUS_launch(),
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
                        executable="pose_estimation",
                        parameters=[{"pose_model": "real_pose"}],
                    ),
                    Node(
                        package="vision",
                        executable="object_position",
                    ),
                    Node(package="navigation", executable="go_to_location"),
                    Node(
                        package="navigation",
                        executable="go_to_person",
                    ),
                    Node(package="navigation", executable="execute_follow_person"),
                    Node(
                        package="mission_control",
                        executable="mission_control",
                        name="mission_control",
                        output="screen",
                        parameters=[
                            {"mission": "MultimodalNavigation"},
                            {"num_threads": 4},
                            {"voice_context": ["stop", "follow", "living", "bedroom", "kitchen", "here"]},
                        ],
                    ),
                ],
            ),
        ],
    )
