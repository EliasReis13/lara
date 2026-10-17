from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, RegisterEventHandler
from launch.event_handlers import OnProcessExit
from launch.substitutions import (
    Command,
    FindExecutable,
    LaunchConfiguration,
    PathJoinSubstitution,
)
from launch_ros.actions import Node
from launch_ros.parameter_descriptions import ParameterValue
from launch_ros.substitutions import FindPackageShare


def generate_launch_description():
    # --- Configurações e Caminhos ---

    # Argumento para a porta serial (caso precise mudar na hora de lançar)
    serial_port_arg = DeclareLaunchArgument(
        "serial_port", default_value="/dev/ttyUSB0", description="Porta serial do ESP32"
    )

    # Definir pacotes
    simulation_description_pkg = FindPackageShare("simulation_description")
    control_pkg = FindPackageShare("navi_control")  # Onde está o .yaml

    # Caminho para o URDF/Xacro com ros2_control
    xacro_file = PathJoinSubstitution(
        [simulation_description_pkg, "urdf", "b26_structure.xacro"]
    )

    # Caminho para o arquivo de configuração dos controladores
    controller_params_file = PathJoinSubstitution(
        [control_pkg, "ros2_control", "navi_controllers.yaml"]
    )

    # --- Processamento do Robot Description ---

    # Processa o Xacro e passa o argumento da porta serial para o URDF
    robot_description_content = Command(
        [
            FindExecutable(name="xacro"),
            " ",
            xacro_file,
            " ",
            "serial_port:=",
            LaunchConfiguration("serial_port"),
        ]
    )

    robot_description = {
        "robot_description": ParameterValue(robot_description_content, value_type=str)
    }

    # --- Nós ---

    # 1. Robot State Publisher (Publica o TF estático e geometria)
    node_robot_state_publisher = Node(
        package="robot_state_publisher",
        executable="robot_state_publisher",
        output="both",
        parameters=[robot_description],
    )

    # 2. Controller Manager (O coração do ros2_control)
    # Ele carrega o plugin do Hardware Interface e gerencia os loops
    node_controller_manager = Node(
        package="controller_manager",
        executable="ros2_control_node",
        parameters=[robot_description, controller_params_file],
        output="both",
        remappings=[
            # Remapeia o tópico de saída do controlador para /cmd_vel se necessário
            ("/navi_base_controller/cmd_vel_unstamped", "/cmd_vel"),
        ],
    )

    # 3. Spawner do Joint State Broadcaster (Publica estados dos encoders para o TF)
    spawn_joint_state_broadcaster = Node(
        package="controller_manager",
        executable="spawner",
        arguments=[
            "joint_state_broadcaster",
            "--controller-manager",
            "/controller_manager",
        ],
        output="screen",
    )

    # 4. Spawner do Base Controller (Mecanum Drive)
    spawn_base_controller = Node(
        package="controller_manager",
        executable="spawner",
        arguments=[
            "navi_base_controller",
            "--controller-manager",
            "/controller_manager",
        ],
        output="screen",
    )

    # Delay para iniciar o base controller depois do joint state broadcaster
    delayed_base_controller = RegisterEventHandler(
        event_handler=OnProcessExit(
            target_action=spawn_joint_state_broadcaster,
            on_exit=[spawn_base_controller],
        )
    )

    return LaunchDescription(
        [
            serial_port_arg,
            node_robot_state_publisher,
            node_controller_manager,
            spawn_joint_state_broadcaster,
            delayed_base_controller,
            # rviz_node,
        ]
    )
