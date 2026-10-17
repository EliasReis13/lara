"""Sim + SLAM + Nav2 + go_to_location for LARA navigation tests.

Does NOT start LARA / mission_control (run those in separate terminals).

Usage:
  ros2 launch bill_bringup sim_lara_nav.launch.py
  ros2 launch bill_bringup sim_lara_nav.launch.py rviz:=false
  ros2 launch bill_bringup sim_lara_nav.launch.py world:=empty.world camera_on:=false
  ros2 launch bill_bringup sim_lara_nav.launch.py rviz:=false headless:=true
"""
import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    TimerAction,
)
from launch.conditions import IfCondition
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node, SetParameter
from nav2_common.launch import RewrittenYaml


def generate_launch_description():
    use_sim_time = LaunchConfiguration('use_sim_time')
    rviz = LaunchConfiguration('rviz')
    world = LaunchConfiguration('world')
    camera_on = LaunchConfiguration('camera_on')

    pkg_simulation_bringup = get_package_share_directory('simulation_bringup')
    pkg_navi_navigation = get_package_share_directory('navi_navigation')
    pkg_nav2_bringup = get_package_share_directory('nav2_bringup')

    use_sim_time_arg = DeclareLaunchArgument(
        'use_sim_time',
        default_value='true',
        description='Use Gazebo /clock for all nodes',
    )
    rviz_arg = DeclareLaunchArgument(
        'rviz',
        default_value='true',
        description='Open RViz with Nav2 config',
    )
    world_arg = DeclareLaunchArgument(
        'world',
        default_value='arena_env.world',
        description='Gazebo world (empty.world = much higher RTF than arena meshes).',
    )
    camera_on_arg = DeclareLaunchArgument(
        'camera_on',
        default_value='false',
        description='Sim RGB-D camera (off saves GPU/CPU for Nav2 + LARA).',
    )
    headless_arg = DeclareLaunchArgument(
        'headless',
        default_value='false',
        description='Gazebo without GUI (saves ~2.5 GB RAM in long batteries).',
    )

    # use_stamped_vel e speeds estão no navigation.yaml (RewrittenYaml
    # não aplica dotted paths tipo controller_server.ros__parameters.*).
    navigation_params = RewrittenYaml(
        source_file=os.path.join(pkg_navi_navigation, 'config', 'navigation.yaml'),
        root_key='',
        param_rewrites={
            'use_sim_time': use_sim_time,
            # Sim só para visualizar o LARA: poses ESTIMATE ficam perto de
            # paredes e o footprint+inflação não alcança os 0.25 m do real.
            'xy_goal_tolerance': '0.5',
            # Encostado na shelf o robô não consegue girar até o yaw final
            # (collision_monitor "approach") e ficava >10 min oscilando.
            'yaw_goal_tolerance': '1.2',
            # Caminho completo: só reescreve chaves que já existem no YAML.
            'global_costmap.global_costmap.ros__parameters.rolling_window': 'true',
            # PolygonStop (0.6 m à frente) trava o robô de vez encostado nas
            # paredes da arena: "stop" bloqueia até a ré. FootprintApproach e
            # PolygonSlow continuam ativos.
            'collision_monitor.ros__parameters.PolygonStop.min_points': '100000',
            # Recuperação sem Spin e com ré curta: as manobras padrão tombavam o robô.
            'bt_navigator.ros__parameters.default_nav_to_pose_bt_xml': os.path.join(
                pkg_navi_navigation, 'config', 'behavior_trees', 'navigate_to_pose_sim_safe.xml'
            ),
        },
        convert_types=True,
    )

    simulate_bill = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_simulation_bringup, 'launch', 'simulate_bill.launch.py')
        ),
        launch_arguments={
            'world': world,
            'camera_on': camera_on,
            'headless': LaunchConfiguration('headless'),
        }.items(),
    )

    mapping = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_navi_navigation, 'launch', 'mapping.launch.py')
        ),
        launch_arguments={
            'use_sim_time': use_sim_time,
            'slam_params_file': os.path.join(
                pkg_navi_navigation, 'config', 'slam_toolbox_mapping.yaml'
            ),
        }.items(),
    )

    navigation = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            os.path.join(pkg_nav2_bringup, 'launch', 'navigation_launch.py')
        ),
        launch_arguments={
            'use_sim_time': use_sim_time,
            'params_file': navigation_params,
            'autostart': 'True',
            'use_composition': 'False',
        }.items(),
    )

    # Sem name=: o remap __node afetaria também o BasicNavigator (mesmo processo).
    go_to_location = Node(
        package='navigation',
        executable='go_to_location',
        output='screen',
        parameters=[{
            'use_sim_time': use_sim_time,
            'nav2_localizer': 'slam_toolbox',
            'nav_ready_timeout_s': 300.0,
        }],
    )

    rviz_node = Node(
        package='rviz2',
        executable='rviz2',
        name='rviz2',
        output='screen',
        condition=IfCondition(rviz),
        arguments=[
            '-d',
            os.path.join(pkg_navi_navigation, 'rviz', 'navigation.rviz'),
        ],
        parameters=[{'use_sim_time': use_sim_time}],
    )

    # Timing: Gazebo+spawn (~8s) + controllers (~5s more) before SLAM/Nav2.
    return LaunchDescription([
        use_sim_time_arg,
        rviz_arg,
        world_arg,
        camera_on_arg,
        headless_arg,
        SetParameter(name='use_sim_time', value=use_sim_time),
        simulate_bill,
        TimerAction(period=18.0, actions=[mapping]),
        TimerAction(period=22.0, actions=[navigation, go_to_location]),
        TimerAction(period=24.0, actions=[rviz_node]),
    ])
