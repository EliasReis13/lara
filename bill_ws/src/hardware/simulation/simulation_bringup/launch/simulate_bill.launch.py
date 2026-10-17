import os

from ament_index_python import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration


def generate_launch_description():
    launch_dir = os.path.join(get_package_share_directory("simulation_bringup"), "launch")

    world_arg = DeclareLaunchArgument(
        "world",
        default_value="arena_env.world",
        description="Ficheiro em simulation_description/worlds",
    )
    camera_on_arg = DeclareLaunchArgument(
        "camera_on",
        default_value="true",
        description="Inclui a câmara no URDF",
    )
    headless_arg = DeclareLaunchArgument(
        "headless",
        default_value="false",
        description="Gazebo sem GUI (só o server)",
    )

    bill_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(launch_dir, "bill.launch.py")),
        launch_arguments={"camera_on": LaunchConfiguration("camera_on")}.items(),
    )

    gazebo_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(os.path.join(launch_dir, "gazebo.launch.py")),
        launch_arguments={
            "world": LaunchConfiguration("world"),
            "headless": LaunchConfiguration("headless"),
        }.items(),
    )

    return LaunchDescription(
        [world_arg, camera_on_arg, headless_arg, bill_launch, gazebo_launch]
    )
