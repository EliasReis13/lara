import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, RegisterEventHandler
from launch.conditions import IfCondition
from launch.event_handlers import OnProcessExit
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from moveit_configs_utils import MoveItConfigsBuilder


def generate_launch_description():
    use_rviz = LaunchConfiguration("use_rviz")
    declare_use_rviz = DeclareLaunchArgument("use_rviz", default_value="true")

    moveit_config = (
        MoveItConfigsBuilder("b26_arm", package_name="arm_moveit_config")
        .robot_description(
            mappings={"use_fake_hardware": "false", "is_gazebo": "false"}
        )
        .to_moveit_configs()
    )

    base_to_arm_tf = Node(
        package="tf2_ros",
        executable="static_transform_publisher",
        name="base_to_arm_tf",
        arguments=["0.1", "0.0", "0.4", "0.0", "0.0", "0.0", "base_link", "base_arm"],
    )

    base_to_camera_tf = Node(
        package="tf2_ros",
        executable="static_transform_publisher",
        name="base_to_camera_tf",
        arguments=[
            "0.15",
            "0.0",
            "1.0",
            "0.0",
            "0.0",
            "0.0",
            "base_link",
            "camera_link",
        ],
    )

    robot_state_publisher = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        parameters=[moveit_config.robot_description, {"use_sim_time": False}],
        remappings=[("/robot_description", "/arm_robot_description")],
        emulate_tty=True,
    )

    ros2_control_node = Node(
        package="controller_manager",
        executable="ros2_control_node",
        parameters=[
            moveit_config.robot_description,
            os.path.join(
                get_package_share_directory("arm_moveit_config"),
                "config",
                "ros2_controllers.yaml",
            ),
        ],
        remappings=[("/robot_description", "/arm_robot_description")],
        output="screen",
        emulate_tty=True,
    )

    joint_state_broadcaster_spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=["joint_state_broadcaster"],
        emulate_tty=True,
    )

    arm_controller_spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=["arm_controller"],
        emulate_tty=True,
    )

    gripper_controller_spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=["gripper_controller"],
        emulate_tty=True,
    )

    # Chain spawners so each waits for the previous to finish before starting
    # This prevents race conditions with controller_manager initialization
    arm_controller_after_jsb = RegisterEventHandler(
        event_handler=OnProcessExit(
            target_action=joint_state_broadcaster_spawner,
            on_exit=[arm_controller_spawner],
        )
    )

    gripper_controller_after_arm = RegisterEventHandler(
        event_handler=OnProcessExit(
            target_action=arm_controller_spawner,
            on_exit=[gripper_controller_spawner],
        )
    )

    move_group_node = Node(
        package="moveit_ros_move_group",
        executable="move_group",
        output="screen",
        parameters=[
            moveit_config.to_dict(),
            {"use_sim_time": False},
            {"capabilities": "move_group/ExecuteTaskSolutionCapability"},
        ],
        remappings=[("/robot_description", "/arm_robot_description")],
        emulate_tty=True,
    )

    rviz_config_file = os.path.join(
        get_package_share_directory("arm_moveit_config"), "config", "moveit.rviz"
    )
    rviz_node = Node(
        package="rviz2",
        executable="rviz2",
        arguments=["-d", rviz_config_file],
        parameters=[
            moveit_config.robot_description,
            moveit_config.robot_description_semantic,
            moveit_config.planning_pipelines,
            moveit_config.robot_description_kinematics,
            {"use_sim_time": False},
        ],
        condition=IfCondition(use_rviz),
        emulate_tty=True,
    )

    b26_bridge_node = Node(
        package="manipulation",
        executable="b26point",
        name="b26_manipulation",
        output="screen",
        emulate_tty=True,
    )

    home_service_call = ExecuteProcess(
        cmd=[
            [
                "sleep 2; ",
                "ros2 service call /execute_b26_trajectory bill_interfaces/srv/ExecuteTrajectorySrv ",
                '"{joint_positions: [0.0, 1.5707, 0.0, -2.6207, 0.0, 1.5, 0.0]}"',  # homeleft do grupo arm
            ]
        ],
        shell=True,
    )

    load_home_pose = RegisterEventHandler(
        event_handler=OnProcessExit(
            target_action=gripper_controller_spawner, on_exit=[home_service_call]
        )
    )

    return LaunchDescription(
        [
            declare_use_rviz,
            base_to_arm_tf,
            base_to_camera_tf,
            robot_state_publisher,
            ros2_control_node,
            joint_state_broadcaster_spawner,  # starts immediately
            arm_controller_after_jsb,  # starts arm_controller after joint_state_broadcaster
            gripper_controller_after_arm,  # starts gripper_controller after arm_controller
            move_group_node,
            rviz_node,
            b26_bridge_node,
            load_home_pose,
        ]
    )
