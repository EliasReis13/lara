import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, IncludeLaunchDescription, TimerAction
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration, PathJoinSubstitution
from launch_ros.actions import Node


def generate_launch_description():
    # Caminhos dos pacotes
    pkg_navi_bringup = get_package_share_directory("navi_bringup")
    pkg_nav2_bringup = get_package_share_directory("nav2_bringup")
    pkg_navi_navigation = get_package_share_directory("navi_navigation")
    pkg_lslidar_driver = get_package_share_directory("lslidar_driver")
    pkg_rf2o = get_package_share_directory("rf2o_laser_odometry")
    pkg_camera_launch = get_package_share_directory("openni2_camera")

    # Argumentos de Launch
    rviz_launch_arg = DeclareLaunchArgument(
        "rviz", default_value="true", description="Open RViz"
    )

    rviz_config_arg = DeclareLaunchArgument(
        "rviz_config",
        default_value="navigation_keepout.rviz",
        description="RViz config file",
    )

    sim_time_arg = DeclareLaunchArgument(
        "use_sim_time", default_value="False", description="Flag to enable use_sim_time"
    )

    # Configurações de Arquivos
    # Parâmetros do Nav2 (controller, planner, costmaps, etc.)
    nav2_params_file = os.path.join(
        pkg_navi_navigation, "config", "navigation_keepout.yaml"
    )

    # Parâmetros dos servidores de filtro (keepout mask)
    keepout_mask_params_file = os.path.join(
        pkg_navi_navigation, "config", "navigation_keepout-mask.yaml"
    )

    # Parâmetros de localização AMCL
    amcl_keepout_params_file = os.path.join(
        pkg_navi_navigation, "config", "amcl_keepout.yaml"
    )

    # Mapa Principal (para Localização AMCL)
    map_file = os.path.join(pkg_navi_navigation, "maps", "arenaMap_save.yaml")

    # Arquivo da máscara (mapa de keepout)
    mask_map_file = os.path.join(
        pkg_navi_navigation, "maps", "arenaMap_save_keepout.yaml"
    )

    # --- INCLUSÕES DE LAUNCH ---

    # 1. Robô Real (Hardware)
    navi_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_navi_bringup, "launch", "real_bill.launch.py")
        ),
    )

    # 2. Driver do Lidar
    lidar_driver_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_lslidar_driver, "launch", "lslidar_launch.py")
        ),
    )

    # 3. Laser Odom
    rf2o_laser_odometry_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_rf2o, "launch", "rf2o_laser_odometry.launch.py")
        ),
    )

    # 4. Robot Localization (EKF)
    robot_localization_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_navi_navigation, "launch", "robot_localization.launch.py")
        )
    )

    camera_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_camera_launch, "launch", "camera_with_cloud.launch.py")
        )
    )

    # 5. Localização (AMCL) - Agora usando o YAML do Keepout
    localization_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_navi_navigation, "launch", "localization.launch.py")
        ),
        launch_arguments={
            "use_sim_time": LaunchConfiguration("use_sim_time"),
            "params_file": amcl_keepout_params_file,
            "map": map_file,
        }.items(),
    )

    # --- BLOCO DE KEEPOUT E NAVEGAÇÃO ---

    # 6. Servidor do Mapa de Filtro (A Máscara)
    start_lifecycle_manager_cmd = Node(
        package="nav2_lifecycle_manager",
        executable="lifecycle_manager",
        name="lifecycle_manager_costmap_filters",
        output="screen",
        emulate_tty=True,
        parameters=[
            {"use_sim_time": LaunchConfiguration("use_sim_time")},
            {"autostart": True},
            {"node_names": ["filter_mask_server", "costmap_filter_info_server"]},
        ],
    )

    start_map_server_cmd = Node(
        package="nav2_map_server",
        executable="map_server",
        name="filter_mask_server",
        output="screen",
        emulate_tty=True,
        parameters=[
            keepout_mask_params_file,
            {"use_sim_time": LaunchConfiguration("use_sim_time")},
            {"yaml_filename": mask_map_file},
        ],
    )

    start_costmap_filter_info_server_cmd = Node(
        package="nav2_map_server",
        executable="costmap_filter_info_server",
        name="costmap_filter_info_server",
        output="screen",
        emulate_tty=True,
        parameters=[
            {"use_sim_time": LaunchConfiguration("use_sim_time")},
            keepout_mask_params_file,
        ],
    )

    # 7. Navegação (Nav2 Bringup Padrão)
    bill_navigation_launch = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_nav2_bringup, "launch", "navigation_launch.py")
        ),
        launch_arguments={
            "use_sim_time": LaunchConfiguration("use_sim_time"),
            "params_file": nav2_params_file,
            "autostart": "True",
            "use_composition": "False",
        }.items(),
    )

    collision_monitor_node = Node(
        package="nav2_collision_monitor",
        executable="collision_monitor",
        name="collision_monitor",
        output="screen",
        emulate_tty=True,
        parameters=[
            nav2_params_file,
            {"use_sim_time": LaunchConfiguration("use_sim_time")},
        ],
    )

    # Launch RViz
    rviz_node = Node(
        package="rviz2",
        executable="rviz2",
        arguments=[
            "-d",
            PathJoinSubstitution(
                [pkg_navi_navigation, "rviz", LaunchConfiguration("rviz_config")]
            ),
        ],
        condition=IfCondition(LaunchConfiguration("rviz")),
        parameters=[
            {"use_sim_time": LaunchConfiguration("use_sim_time")},
        ],
    )

    return LaunchDescription(
        [
            sim_time_arg,
            rviz_launch_arg,
            rviz_config_arg,
            navi_launch,
            rviz_node,
            TimerAction(period=2.0, actions=[lidar_driver_launch]),
            TimerAction(period=4.0, actions=[rf2o_laser_odometry_launch]),
            TimerAction(period=6.0, actions=[robot_localization_launch]),
            TimerAction(period=8.0, actions=[localization_launch]),
            # Inicia os servidores de filtro antes da navegação
            TimerAction(
                period=9.0,
                actions=[
                    start_map_server_cmd,
                    start_costmap_filter_info_server_cmd,
                    start_lifecycle_manager_cmd,
                ],
            ),
            TimerAction(
                period=10.0, actions=[bill_navigation_launch, collision_monitor_node]
            ),
            TimerAction(period=14.0, actions=[camera_launch]),
        ]
    )
