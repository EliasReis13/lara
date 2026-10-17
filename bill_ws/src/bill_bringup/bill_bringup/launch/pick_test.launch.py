import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, TimerAction
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from moveit_configs_utils import MoveItConfigsBuilder


def get_keepout_launch():
    sub_launch_path = os.path.join(get_package_share_directory("navi_bringup"), "launch", "keepout_bringup.launch.py")

    return IncludeLaunchDescription(PythonLaunchDescriptionSource(sub_launch_path))


def generate_launch_description():

    is_gazebo_arg = DeclareLaunchArgument("is_gazebo", default_value="true", description="Indica se o MoveIt deve carregar o modelo com hardware falso ou real")

    is_ignition_arg = DeclareLaunchArgument(
        "is_ignition", default_value="false", description="Indica se o MoveIt esta rodando no simulador Gazebo Ignition"  #  False como padrão para simulador, para usar hardware real utilizar true
    )

    b26_demo_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(get_package_share_directory("arm_moveit_config"), "launch", "b26_demo.launch.py")), launch_arguments={"is_gazebo": "false"}.items()
    )

    moveit_config = (
        MoveItConfigsBuilder("b26_arm", package_name="arm_moveit_config")
        .robot_description(mappings={"is_gazebo": LaunchConfiguration("is_gazebo"), "is_ignition": LaunchConfiguration("is_ignition")})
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

    mission_control_node = Node(package="mission_control", executable="mission_control", name="mission_control", output="screen", parameters=[{"mission": "TestPickAndPlace"}, {"num_threads": 4}])

    return LaunchDescription([is_gazebo_arg, is_ignition_arg, get_keepout_launch(), TimerAction(period=14.0, actions=[b26_demo_launch, pick_and_place_node, mission_control_node])])
