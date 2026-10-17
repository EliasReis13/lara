import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    RegisterEventHandler,
    SetEnvironmentVariable,
)
from launch.event_handlers import OnProcessExit
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import Command, LaunchConfiguration
from launch_ros.actions import Node, SetParameter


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
        description="Whether to launch only the navigation URDF",
    )
    navigation_only = LaunchConfiguration("navigation_only")

    pkg_description = get_package_share_directory("navi_description")
    sim_pkg_description = get_package_share_directory("simulation_description")

    ament_prefix_path = os.environ.get("AMENT_PREFIX_PATH", "")
    gz_paths = [os.path.join(p, "share") for p in ament_prefix_path.split(":") if p]
    gz_resource_path = ":".join(gz_paths)

    # Caminho para o seu arquivo .world
    # Substitua 'seu_mundo.sdf' ou 'seu_mundo.world' pelo nome real do arquivo
    world_file = os.path.join(sim_pkg_description, "worlds", "arena_env.world")

    urdf_file = os.path.join(pkg_description, "urdf", "bill_navigation.xacro")

    robot_description_content = Command(
        [
            "xacro ",
            urdf_file,
            " is_gazebo:=",
            is_gazebo,
            " navigation_only:=",
            navigation_only,
        ]
    )

    node_robot_state_publisher = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        output="screen",
        parameters=[
            {"robot_description": robot_description_content, "publish_frequency": 100.0}
        ],
    )

    # Gazebo alterado para carregar o world_file
    gazebo = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            [
                os.path.join(
                    get_package_share_directory("ros_gz_sim"),
                    "launch",
                    "gz_sim.launch.py",
                )
            ]
        ),
        launch_arguments={"gz_args": f"-r {world_file}"}.items(),
    )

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
            "0.0",  # Posição inicial no eixo X
            "-y",
            "0.0",  # Posição inicial no eixo Y
            "-z",
            "0.1",  # Altura inicial no eixo Z
            "-Y",
            "1.57",  # Orientação inicial no eixo Yaw (valor em Rad)
        ],
    )

    bridge = Node(
        package="ros_gz_bridge",
        executable="parameter_bridge",
        arguments=[
            "/scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan",
            "/odom@nav_msgs/msg/Odometry[gz.msgs.Odometry",
            # '/tf@tf2_msgs/msg/TFMessage[gz.msgs.Pose_V',
            "/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock",
            "/cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist",
            # camera
            "/camera/image@sensor_msgs/msg/Image[gz.msgs.Image",
            "/camera/depth_image@sensor_msgs/msg/Image[gz.msgs.Image",
            "/camera/points@sensor_msgs/msg/PointCloud2[gz.msgs.PointCloudPacked",
            "/camera/camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo",
        ],
        output="screen",
    )

    joint_broad_spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=["joint_state_broadcaster"],
    )

    navi_cont_spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=[
            "mecanum_drive_controller",
            "--controller-ros-args",
            "-r ~/tf_odometry:=/tf",
        ],
    )

    # Espera o robô nascer para carregar o broadcaster
    load_joint_state_broadcaster = RegisterEventHandler(
        event_handler=OnProcessExit(
            target_action=spawn_entity,
            on_exit=[joint_broad_spawner],
        )
    )

    # Espera o broadcaster terminar para carregar TODOS os controladores de movimento
    load_controllers = RegisterEventHandler(
        event_handler=OnProcessExit(
            target_action=joint_broad_spawner,
            on_exit=[navi_cont_spawner],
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
            navigation_only_arg,
            SetEnvironmentVariable("GZ_SIM_RESOURCE_PATH", gz_resource_path),
            SetParameter(name="use_sim_time", value=is_gazebo),
            node_robot_state_publisher,
            gazebo,
            spawn_entity,
            bridge,
            load_joint_state_broadcaster,
            load_controllers,  # Substitui todos os spawners soltos
            node_twist_stamper,
        ]
    )
