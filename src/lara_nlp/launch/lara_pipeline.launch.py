"""Launch unificado da pipeline LARA -> YASMIN -> Behavior Tree.

Sobe os três nós em ordem, com ``respawn=True`` para resiliência em arena
(se o LARA cair por OOM no LLM, ele volta sozinho após ``respawn_delay``).
Expõe argumentos de linha de comando para tunar latência da BT, timeout de
missão, modo *preempt* e tamanho máximo do JSON do LLM sem editar código.

Uso típico::

    ros2 launch lara_nlp lara_pipeline.launch.py

Com tuning::

    ros2 launch lara_nlp lara_pipeline.launch.py \\
        max_new_tokens:=128 mission_timeout_s:=45 tick_period_s:=0.25 \\
        log_level:=debug
"""
from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, LogInfo
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def generate_launch_description() -> LaunchDescription:
    """Descreve a árvore de processos da pipeline LARA + YASMIN + BT."""

    arg_max_new_tokens = DeclareLaunchArgument(
        'max_new_tokens',
        default_value='160',
        description='Limite de tokens gerados pelo LLM (LARA_MAX_NEW_TOKENS).',
    )
    arg_tick_period = DeclareLaunchArgument(
        'tick_period_s',
        default_value='0.5',
        description='Período entre ticks da BT em segundos.',
    )
    arg_mission_timeout = DeclareLaunchArgument(
        'mission_timeout_s',
        default_value='60',
        description='Timeout duro por missão (segundos) — força FAIL acima disso.',
    )
    arg_preempt = DeclareLaunchArgument(
        'preempt',
        default_value='true',
        description='Se "true", novos planos preemptam a missão em andamento.',
    )
    arg_log_level = DeclareLaunchArgument(
        'log_level',
        default_value='info',
        description='Nível de log dos nós (debug, info, warn, error, fatal).',
    )
    arg_trace = DeclareLaunchArgument(
        'pipeline_trace',
        default_value='0',
        description='Se "1", ativa rastreio estruturado em /pipeline/trace.',
    )
    arg_warmup = DeclareLaunchArgument(
        'orchestrator_warmup_s',
        default_value='5.0',
        description='Atraso antes de iniciar o orquestrador (s).',
    )
    arg_bt_warmup = DeclareLaunchArgument(
        'bt_warmup_s',
        default_value='7.0',
        description='Atraso antes de iniciar o executor de BT (s).',
    )
    arg_kb_validation = DeclareLaunchArgument(
        'kb_validation',
        default_value='false',
        description='Se "true", o orquestrador confere entidades contra o '
                    'vocabulário GPSR (CommandGenerator/data/).',
    )

    log_level = LaunchConfiguration('log_level')
    pipeline_trace = LaunchConfiguration('pipeline_trace')

    common_env = {
        'LARA_PIPELINE_TRACE': pipeline_trace,
    }

    node_interpretation = Node(
        package='lara_nlp',
        executable='interpretation_node',
        name='lara_interpretation_node',
        output='screen',
        emulate_tty=True,
        respawn=True,
        respawn_delay=5.0,
        arguments=['--ros-args', '--log-level', log_level],
        additional_env={
            **common_env,
            'LARA_MAX_NEW_TOKENS': LaunchConfiguration('max_new_tokens'),
        },
    )

    node_orchestrator = Node(
        package='lara_nlp',
        executable='orchestrator_node',
        name='yasmin_orchestrator',
        output='screen',
        emulate_tty=True,
        respawn=True,
        respawn_delay=2.0,
        arguments=['--ros-args', '--log-level', log_level],
        additional_env={
            **common_env,
            'LARA_KB_VALIDATION': LaunchConfiguration('kb_validation'),
        },
    )

    node_bt_executor = Node(
        package='lara_nlp',
        executable='behavior_tree_executor',
        name='behavior_tree_executor',
        output='screen',
        emulate_tty=True,
        respawn=True,
        respawn_delay=2.0,
        arguments=['--ros-args', '--log-level', log_level],
        additional_env={
            'LARA_BT_TICK_PERIOD_S': LaunchConfiguration('tick_period_s'),
            'LARA_BT_MISSION_TIMEOUT_S': LaunchConfiguration('mission_timeout_s'),
            'LARA_BT_PREEMPT': LaunchConfiguration('preempt'),
        },
    )

    return LaunchDescription([
        arg_max_new_tokens,
        arg_tick_period,
        arg_mission_timeout,
        arg_preempt,
        arg_log_level,
        arg_trace,
        arg_warmup,
        arg_bt_warmup,
        arg_kb_validation,
        LogInfo(msg='[lara_pipeline] subindo: interpretation -> orchestrator -> bt_executor'),
        node_interpretation,
        node_orchestrator,
        node_bt_executor,
    ])
