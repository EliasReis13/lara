import os 
from ament_index_python import get_package_share_directory 
from launch.actions import IncludeLaunchDescription 
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration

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
    sub_launch_path = os.path.join(
        get_package_share_directory('arm_moveit_config'), 
        'launch',
        'b26_demo.launch.py' 
    )
    return IncludeLaunchDescription(
        PythonLaunchDescriptionSource(sub_launch_path),
        launch_arguments={
            'is_gazebo': 'false',
            'use_rviz': 'false'
        }.items()
    )

def generate_launch_description():
    return LaunchDescription([
        Node(
            package='vision',
            executable='object_position',
        ),
        Node(
            package='vision',
            executable='object_recognition',
        ),
        Node(
            package='mission_control',
            executable='mission_control',
            name='mission_control',
            output='screen',
            parameters=[{'mission': 'TestEmptySeatSkill'}, {'num_threads': 4}]
        ),

        #get_b26_arm_launch(),
        get_ASUS_launch()
    ])