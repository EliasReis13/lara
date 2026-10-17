from launch import LaunchDescription 
import os
from ament_index_python.packages import get_package_share_directory
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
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


def get_ASUS_visualization_launch():
    sub_launch_path = os.path.join(
        get_package_share_directory('asus_xtion_visualization'),
        'launch',
        'rviz2.launch.py'
    )

    return IncludeLaunchDescription(
        PythonLaunchDescriptionSource(sub_launch_path)
    )


def get_real_robot_launch():
    sub_launch_path = os.path.join(
        get_package_share_directory('braco_moveit_config'),
        'launch',
        'run_real_robot.launch.py'
    )

    return IncludeLaunchDescription(
        PythonLaunchDescriptionSource(sub_launch_path)
    )


def generate_launch_description():
    return LaunchDescription([
        Node(
            package='vision',
            executable='camera',
        ),
        Node(
            package='speech',
            executable='speech',
        ),
        Node(
            package='hearing',
            executable='hearing',
        ),
        Node(
            package='vision',
            executable='face_recognition',
        ),
        Node(
            package='vision',
            executable='object_recognition',
        ),
        # Node(
        #     package='vision',
        #     executable='EmptySeatRecognitionNode',
        # ),
        Node(
            package='vision',
            executable='object_position',
        ),
        Node(
            package='mission_control',
            executable='mission_control',
        ),
        Node(
            package='navigation',
            executable='system_manager',
        ),
        Node(
            package='manipulation',
            executable='point',
        ),
        Node(
            package='navigation',
            executable='execute_spin',
        ),
        # Node(
        #     package='navigation',
        #     executable='init_pose',
        # ),
        # Node(
        #     package='navigation',
        #     executable='waypoint_follower',
        # ),
        # Node(
        #     package='navigation',
        #     executable='spin_navigator',
        # ),

        get_real_robot_launch(),

        get_ASUS_launch(),
        get_ASUS_visualization_launch()

    ])