import os

from ament_index_python import get_package_share_directory
from launch import LaunchDescription
from launch.actions import IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch_ros.actions import Node
from launch_xml.launch_description_sources import XMLLaunchDescriptionSource


def get_ASUS_launch():
    sub_launch_path = os.path.join(get_package_share_directory("asus_xtion"), "launch", "asus_xtion.launch.py")
    return IncludeLaunchDescription(PythonLaunchDescriptionSource(sub_launch_path))


def get_octomap_launch():
    sub_launch_path = os.path.join(get_package_share_directory("octomap_server"), "launch", "octomap_mapping.launch.xml")
    return IncludeLaunchDescription(XMLLaunchDescriptionSource(sub_launch_path))


def get_ASUS_visualization_launch():
    sub_launch_path = os.path.join(get_package_share_directory("asus_xtion_visualization"), "launch", "rviz2.launch.py")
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
                    Node(
                        package="speech",
                        executable="speech",
                    ),
                    Node(
                        package="vision",
                        executable="object_recognition",
                    ),
                    Node(
                        package="vision",
                        executable="object_position",
                    ),
                    #  Node(
                    #      package='vision',
                    #      executable='camera',
                    #  ),
                    Node(package="navigation", executable="go_to_location"),
                    Node(
                        package="hri",
                        executable="camera_base_node",
                        parameters=[
                            {
                                "serial_port": "/dev/ttyUSB4",
                                "baud_rate": 115200,
                            }
                        ],
                    ),
                    Node(package="mission_control", executable="mission_control", name="mission_control", output="screen", parameters=[{"mission": "ObjectRecognition"}, {"num_threads": 4}]),
                ],
            ),
            TimerAction(
                period=3.0,
                actions=[
                    # get_ASUS_visualization_launch(),
                    get_ASUS_launch(),
                    get_octomap_launch(),
                ],
            ),
        ]
    )
