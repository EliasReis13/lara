from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from moveit_configs_utils import MoveItConfigsBuilder


def generate_launch_description():

    is_gazebo_arg = DeclareLaunchArgument(
        "is_gazebo",
        default_value="true",
        description="Indica se o MoveIt deve carregar o modelo com hardware falso ou real",
    )

    moveit_config = (
        MoveItConfigsBuilder("b26_arm", package_name="arm_moveit_config")
        .robot_description(mappings={"is_gazebo": LaunchConfiguration("is_gazebo")})
        .to_dict()
    )

    pick_and_place_node = Node(
        package="arm_mtc",
        executable="pick_and_place_node",
        output="screen",
        parameters=[
            moveit_config,
        ],
    )

    return LaunchDescription([is_gazebo_arg, pick_and_place_node])
