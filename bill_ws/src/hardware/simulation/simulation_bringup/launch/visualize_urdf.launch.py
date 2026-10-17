from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import Command, LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue


def generate_launch_description():

    pkg_share = get_package_share_directory("simulation_description")

    # Argumento para escolher o arquivo xacro
    urdf_file = LaunchConfiguration("urdf_file")

    declare_urdf_arg = DeclareLaunchArgument(
        "urdf_file",
        default_value=PathJoinSubstitution([pkg_share, "urdf", "b26_structure.xacro"]),
        description="URDF/Xacro file to load",
    )

    # robot_description corretamente com argumento is_ignition
    robot_description = ParameterValue(
        Command(["xacro ", urdf_file, " is_ignition:=false"]), value_type=str
    )

    robot_state_publisher = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        parameters=[{"robot_description": robot_description}],
        output="screen",
    )

    joint_state_publisher_gui = Node(
        package="joint_state_publisher_gui",
        executable="joint_state_publisher_gui",
        output="screen",
    )

    rviz_config = PathJoinSubstitution([pkg_share, "rviz", "rviz_config.rviz"])

    rviz = Node(
        package="rviz2",
        executable="rviz2",
        arguments=["-d", rviz_config],
        output="screen",
    )

    return LaunchDescription(
        [declare_urdf_arg, robot_state_publisher, joint_state_publisher_gui, rviz]
    )
