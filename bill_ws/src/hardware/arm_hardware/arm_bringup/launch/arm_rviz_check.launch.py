import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.conditions import IfCondition, UnlessCondition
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

    arm_only_arg = DeclareLaunchArgument(
        "arm_only",
        default_value="true",
        description="Whether to launch only the navigation URDF",
    )
    arm_only = LaunchConfiguration("arm_only")

    pkg_dir = get_package_share_directory("arm_description")
    xacro_file = os.path.join(pkg_dir, "urdf", "bill_arm.xacro")

    gui_arg = DeclareLaunchArgument(
        name="gui",
        default_value="true",
        description="Flag to enable joint state publisher GUI",
    )

    robot_description_content = ParameterValue(
        Command(
            [
                "xacro ",
                xacro_file,
                " is_ignition:=false",
                " is_gazebo:=",
                is_gazebo,
                " arm_only:=",
                arm_only,
            ]
        ),
        value_type=str,
    )

    robot_state_publisher_node = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        name="robot_state_publisher",
        output="screen",
        parameters=[{"robot_description": robot_description_content}],
    )

    joint_state_publisher_node = Node(
        package="joint_state_publisher",
        executable="joint_state_publisher",
        name="joint_state_publisher",
        condition=UnlessCondition(LaunchConfiguration("gui")),
    )

    joint_state_publisher_gui_node = Node(
        package="joint_state_publisher_gui",
        executable="joint_state_publisher_gui",
        name="joint_state_publisher_gui",
        condition=IfCondition(LaunchConfiguration("gui")),
    )

    rviz_node = Node(
        package="rviz2",
        executable="rviz2",
        name="rviz2",
        output="screen",
        arguments=["-d", os.path.join(pkg_dir, "rviz", "arm_rviz_config.rviz")],
    )

    return LaunchDescription(
        [
            is_gazebo_arg,
            arm_only_arg,
            gui_arg,
            robot_state_publisher_node,
            joint_state_publisher_node,
            joint_state_publisher_gui_node,
            rviz_node,
        ]
    )
