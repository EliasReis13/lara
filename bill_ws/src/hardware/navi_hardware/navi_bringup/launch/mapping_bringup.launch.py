import os

from ament_index_python.packages import (
    get_package_share_directory,
    get_package_share_path,
)
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, TimerAction
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node


def generate_launch_description():

    pkg_bill_navigation = get_package_share_directory("navi_navigation")

    rviz_launch_arg = DeclareLaunchArgument(
        "rviz", default_value="true", description="Open RViz"
    )

    rviz_config_arg = DeclareLaunchArgument(
        "rviz_config", default_value="mapping.rviz", description="RViz config file"
    )

    sim_time_arg = DeclareLaunchArgument(
        "use_sim_time", default_value="False", description="Flag to enable use_sim_time"
    )

    navi_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(
                get_package_share_path("navi_bringup"), "launch", "real_bill.launch.py"
            )
        ),
    )

    lidar_driver_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(
                get_package_share_path("lslidar_driver"), "launch", "lslidar_launch.py"
            )
        ),
    )

    rf2o_laser_odometry_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(
                get_package_share_path("rf2o_laser_odometry"),
                "launch",
                "rf2o_laser_odometry.launch.py",
            )
        ),
    )

    robot_localization_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(
                get_package_share_path("navi_navigation"),
                "launch",
                "robot_localization.launch.py",
            )
        ),
    )

    bill_mapping_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(
                get_package_share_path("navi_navigation"), "launch", "mapping.launch.py"
            )
        ),
    )

    # Launch rviz
    rviz_node = Node(
        package="rviz2",
        executable="rviz2",
        arguments=[
            "-d",
            PathJoinSubstitution(
                [pkg_bill_navigation, "rviz", LaunchConfiguration("rviz_config")]
            ),
        ],
        condition=IfCondition(LaunchConfiguration("rviz")),
        parameters=[
            {"use_sim_time": LaunchConfiguration("use_sim_time")},
        ],
    )

    return LaunchDescription(
        [
            navi_launch,
            sim_time_arg,
            rviz_launch_arg,
            rviz_config_arg,
            rviz_node,
            TimerAction(period=5.0, actions=[lidar_driver_launch]),
            TimerAction(period=7.0, actions=[rf2o_laser_odometry_launch]),
            TimerAction(period=8.5, actions=[robot_localization_launch]),
            TimerAction(period=10.0, actions=[bill_mapping_launch]),
        ]
    )
