import os

from ament_index_python.packages import (
    get_package_share_directory,
    get_package_share_path,
)
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import Command, LaunchConfiguration
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():

    is_gazebo_arg = DeclareLaunchArgument(
        "is_gazebo",
        default_value="true",
        description="Whether to load Gazebo-specific extensions",
    )
    is_gazebo = LaunchConfiguration("is_gazebo")

    navigation_only_arg = DeclareLaunchArgument(
        "navigation_only",
        default_value="true",
        description="Whether to load Gazebo-specific extensions",
    )
    navigation_only = LaunchConfiguration("navigation_only")

    desc_pkg = get_package_share_directory("navi_description")

    urdf_file_path = os.path.join(desc_pkg, "urdf", "bill_navigation.xacro")

    rviz_config_path = os.path.join(
        get_package_share_path("navi_description"), "rviz", "rviz_config.rviz"
    )

    robot_description = ParameterValue(
        Command(
            [
                "xacro ",
                urdf_file_path,
                " is_gazebo:=",
                is_gazebo,
                " navigation_only:=",
                navigation_only,
            ]
        ),
        value_type=str,
    )

    return LaunchDescription(
        [
            is_gazebo_arg,
            navigation_only_arg,
            Node(
                package="robot_state_publisher",
                executable="robot_state_publisher",
                parameters=[
                    {"robot_description": robot_description, "use_sim_time": is_gazebo}
                ],
                output="screen",
            ),
            Node(
                package="joint_state_publisher_gui",
                executable="joint_state_publisher_gui",
            ),
            Node(
                package="rviz2",
                executable="rviz2",
                output="screen",
                arguments=["-d", rviz_config_path],
            ),
        ]
    )
