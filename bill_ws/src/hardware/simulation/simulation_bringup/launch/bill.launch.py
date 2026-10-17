import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    RegisterEventHandler,
    TimerAction,
)
from launch.event_handlers import OnProcessExit
from launch.substitutions import (
    Command,
    LaunchConfiguration,
)
from launch_ros.actions import Node, SetParameter
from launch_ros.parameter_descriptions import ParameterValue  # <--- Importante


def generate_launch_description():

    is_gazebo_arg = DeclareLaunchArgument(
        "is_gazebo",
        default_value="true",
        description="Whether to load Gazebo-specific extensions",
    )
    is_gazebo = LaunchConfiguration("is_gazebo")

    camera_on_arg = DeclareLaunchArgument(
        "camera_on",
        default_value="true",
        description="Whether to load the camera in Gazebo",
    )
    camera_on = LaunchConfiguration("camera_on")

    use_tray_arg = DeclareLaunchArgument(
        "use_tray",
        default_value="false",
        description="Whether to load the tray into the URDF",
    )
    use_tray = LaunchConfiguration("use_tray")

    pkg_description = get_package_share_directory("simulation_description")

    urdf_file = os.path.join(pkg_description, "urdf", "b26_structure.xacro")

    # A CORREÇÃO ESTÁ AQUI:
    # Envolvemos o Command em um ParameterValue com value_type=str
    robot_description_content = ParameterValue(
        Command(
            [
                "xacro ",
                urdf_file,
                " is_gazebo:=",
                is_gazebo,
                " camera_on:=",
                camera_on,
                " use_tray:=",
                use_tray,
            ]
        ),
        value_type=str,
    )

    node_robot_state_publisher = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        output="screen",
        parameters=[
            {
                "robot_description": robot_description_content,
                "publish_frequency": 100.0,
                "use_sim_time": True,  # Sempre use True em simulação
            }
        ],
    )

    # ... restante dos spawners (spawn_entity, joint_broad_spawner, etc) seguem iguais ...

    spawn_entity = Node(
        package="ros_gz_sim",
        executable="create",
        output="screen",
        arguments=[
            "-topic",
            "robot_description",
            "-name",
            "bill_robot",
            "-x",
            "0.0",
            "-y",
            "0.0",
            "-z",
            "0.15",
            "-Y",
            "1.57",
        ],
    )

    joint_broad_spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=["joint_state_broadcaster"],
    )

    # ... (navi_cont_spawner, hri_cont_spawner, cam_cont_spawner) ...
    # Mantenha os seus spawners e event handlers como estavam

    navi_cont_spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=[
            "mecanum_drive_controller",
            # ros2_controllers publica odom→base_footprint em ~/tf_odometry
            # (SystemDefaultsQoS = VOLATILE); SLAM/Nav2/RViz só escutam /tf.
            "--controller-ros-args",
            "-r ~/tf_odometry:=/tf",
        ],
    )

    hri_cont_spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=["hri_controllers"],
    )

    arm_cont_spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=["arm_controller", "--controller-manager", "/controller_manager"],
    )

    gripper_cont_spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=["gripper_controller", "--controller-manager", "/controller_manager"],
    )

    cam_cont_spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=["cam_position_controller"],
    )

    load_joint_state_broadcaster = RegisterEventHandler(
        event_handler=OnProcessExit(
            target_action=spawn_entity,
            on_exit=[TimerAction(period=5.0, actions=[joint_broad_spawner])],
        )
    )

    load_controllers = RegisterEventHandler(
        event_handler=OnProcessExit(
            target_action=joint_broad_spawner,
            on_exit=[
                navi_cont_spawner,
                hri_cont_spawner,
                arm_cont_spawner,
                gripper_cont_spawner,
                cam_cont_spawner,
            ],
        )
    )

    node_twist_stamper = Node(
        package="twist_stamper",
        executable="twist_stamper",
        parameters=[{"use_sim_time": True}],
        remappings=[
            ("cmd_vel_in", "/cmd_vel"),
            ("cmd_vel_out", "/mecanum_drive_controller/reference"),
        ],
    )

    return LaunchDescription(
        [
            is_gazebo_arg,
            camera_on_arg,
            use_tray_arg,
            # Define use_sim_time globalmente para todos os nós
            SetParameter(name="use_sim_time", value=True),
            node_robot_state_publisher,
            spawn_entity,
            load_joint_state_broadcaster,
            load_controllers,
            node_twist_stamper,
        ]
    )
