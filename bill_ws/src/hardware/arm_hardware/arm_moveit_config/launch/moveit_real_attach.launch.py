import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, ExecuteProcess, TimerAction
from launch.conditions import IfCondition
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node
from moveit_configs_utils import MoveItConfigsBuilder


def generate_launch_description():
    """
    Variante do moveit_real.launch.py para uso quando o keepout_bringup
    (ou qualquer outro launch que inclua real_bill.launch.py) já está rodando.

    Diferenças em relação ao moveit_real.launch.py:
      - NÃO sobe ros2_control_node  (já está rodando via keepout_bringup)
      - NÃO sobe robot_state_publisher (já está rodando via real_bill.launch.py)
      - NÃO sobe joint_state_broadcaster (já está ativo)
      - Faz spawn de arm_controller e gripper_controller no CM existente
      - Sobe move_group e b26_bridge normalmente
    """
    use_rviz = LaunchConfiguration("use_rviz")
    declare_use_rviz = DeclareLaunchArgument("use_rviz", default_value="false")

    moveit_config = (
        MoveItConfigsBuilder("b26_arm", package_name="arm_moveit_config")
        .robot_description(
            mappings={"use_fake_hardware": "false", "is_gazebo": "false"}
        )
        .to_moveit_configs()
    )

    # --- Spawners com timeout generoso para evitar race condition ---
    # Usamos TimerAction com delays em vez de OnProcessExit para evitar que o
    # gripper_controller seja configurado enquanto o CM ainda está processando
    # a ativação do arm_controller.

    arm_controller_spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=[
            "arm_controller",
            "--controller-manager",
            "/controller_manager",
            "--controller-manager-timeout",
            "30",
        ],
        emulate_tty=True,
        output="screen",
    )

    gripper_controller_spawner = Node(
        package="controller_manager",
        executable="spawner",
        arguments=[
            "gripper_controller",
            "--controller-manager",
            "/controller_manager",
            "--controller-manager-timeout",
            "30",
        ],
        emulate_tty=True,
        output="screen",
    )

    # --- MoveIt move_group ---
    move_group_node = Node(
        package="moveit_ros_move_group",
        executable="move_group",
        output="screen",
        parameters=[
            moveit_config.to_dict(),
            {"use_sim_time": False},
            {"capabilities": "move_group/ExecuteTaskSolutionCapability"},
        ],
        remappings=[("/robot_description", "/robot_description")],
        emulate_tty=True,
    )

    # --- RViz (opcional) ---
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

    # --- Bridge de manipulação ---
    b26_bridge_node = Node(
        package="manipulation",
        executable="b26point",
        name="b26_manipulation",
        output="screen",
        emulate_tty=True,
    )

    # --- Pose Home: aguarda controllers ativos antes de chamar ---
    home_service_call = ExecuteProcess(
        cmd=[
            [
                "ros2 service call /execute_b26_trajectory bill_interfaces/srv/ExecuteTrajectorySrv ",
                '"{joint_positions: [0.0, 1.5707, 0.0, -2.6207, 0.0, 1.5, 0.0]}"',
            ]
        ],
        shell=True,
    )

    return LaunchDescription(
        [
            declare_use_rviz,
            # arm_controller: sobe imediatamente, CM já deve estar ativo
            arm_controller_spawner,
            # gripper_controller: aguarda 3s para o CM terminar de processar o arm
            TimerAction(period=3.0, actions=[gripper_controller_spawner]),
            # move_group e bridge: aguardam 5s (controllers precisam estar ativos)
            TimerAction(period=5.0, actions=[move_group_node, b26_bridge_node]),
            # Home pose: aguarda 8s (move_group precisa estar pronto para aceitar goals)
            TimerAction(period=8.0, actions=[home_service_call]),
            rviz_node,
        ]
    )
