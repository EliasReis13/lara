from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    # Caminhos
    nav_pkg = FindPackageShare("navi_navigation")

    slam_params_file = LaunchConfiguration("slam_params_file")
    use_sim_time = LaunchConfiguration("use_sim_time")

    # Argumentos
    declare_slam_params = DeclareLaunchArgument(
        "slam_params_file",
        default_value=PathJoinSubstitution(
            [nav_pkg, "config", "slam_toolbox_mapping.yaml"]
        ),
        description="Caminho para o arquivo de parâmetros do SLAM",
    )

    declare_use_sim_time = DeclareLaunchArgument(
        "use_sim_time", default_value="false", description="Use simulation/Gazebo clock"
    )

    declare_use_saved_map = DeclareLaunchArgument(
        "use_saved_map",
        default_value="false",
        description="Se deve carregar um mapa salvo (false para mapear do zero)",
    )

    # 1. Nó do SLAM (Lifecycle Node)
    # Importante: name='slam_toolbox' deve bater com o YAML "slam_toolbox:"
    slam_node = Node(
        package="slam_toolbox",
        executable="async_slam_toolbox_node",
        name="slam_toolbox",
        output="screen",
        parameters=[slam_params_file, {"use_sim_time": use_sim_time}],
    )

    # 2. Lifecycle Manager — Configure -> Activate do slam_toolbox.
    # Bond DESATIVADO (bond_timeout=0): em simulação com use_sim_time o
    # heartbeat do bond falha sob carga (Ceres + 1º scan) e o manager entra
    # em loop configure/activate/deactivate, destruindo o mapa.
    lifecycle_manager = Node(
        package="nav2_lifecycle_manager",
        executable="lifecycle_manager",
        name="lifecycle_manager_slam",
        output="screen",
        parameters=[
            {"use_sim_time": use_sim_time},
            {"autostart": True},
            {"node_names": ["slam_toolbox"]},
            {"bond_timeout": 0.0},
            {"attempt_respawn_reconnection": False},
        ],
    )

    return LaunchDescription(
        [
            declare_slam_params,
            declare_use_sim_time,
            declare_use_saved_map,
            slam_node,
            lifecycle_manager,
        ]
    )
