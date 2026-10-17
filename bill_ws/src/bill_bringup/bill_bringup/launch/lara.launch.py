"""Launch opcional do pipeline LARA no bill_ws (robô BILL / Dell G15).

Sobe interpretation_node + orchestrator_node + behavior_tree_executor com
orçamento de VRAM/CPU calibrado para partilhar a RTX 3050 6 GB com Whisper,
YOLO/dlib, Piper e Ollama.

Uso (não entra no bill.launch.py padrão)::

    ros2 launch bill_bringup lara.launch.py
    ros2 launch bill_bringup lara.launch.py kb_validation:=true
    ros2 launch bill_bringup lara.launch.py pipeline_trace:=1 metrics:=1
    ros2 launch bill_bringup lara.launch.py sim_input:=true

Pré-requisito: pesos LoRA em ``$LARA_MODEL_PATH`` (ou
``$LARA_WORKSPACE/models/lara_lora_v2``) e ``scripts/setup_lara_deps.sh``
já executado (CommandGenerator).

Com ``sim_input:=true``, sobe também o ``sim_gateway`` que aceita texto em
``/lara/text_command`` e encadeia interpret → orchestrate.
"""
import os
from pathlib import Path

from launch import LaunchDescription
from launch.actions import DeclareLaunchArgument, LogInfo, OpaqueFunction
from launch.substitutions import LaunchConfiguration
from launch_ros.actions import Node


def _detect_lara_workspace() -> str:
    """Resolve o workspace LARA: env → container → host → sibling em src."""
    env = os.environ.get("LARA_WORKSPACE", "").strip()
    if env and Path(env).is_dir():
        return env

    candidates = [
        Path("/bill/bill_ws/src/lara"),
        Path("/home/elias/billeagle/bill_ws/src/lara"),
        # launch file: .../bill_bringup/bill_bringup/launch/lara.launch.py
        # parents[4] = bill_ws/src
        Path(__file__).resolve().parents[4] / "lara",
    ]
    for path in candidates:
        if path.is_dir():
            return str(path)
    return str(candidates[0])


def _detect_lara_model_path(lara_workspace: str) -> str:
    """Resolve pesos LoRA: env → .lara_models → workspace/models."""
    env = os.environ.get("LARA_MODEL_PATH", "").strip()
    if env and Path(env).is_dir():
        return env

    candidates = [
        Path("/bill/.lara_models/lara_lora_v2"),
        Path("/home/elias/billeagle/.lara_models/lara_lora_v2"),
        # repo root: .../bill_ws/src/bill_bringup/... → parents[5] = repo
        Path(__file__).resolve().parents[5] / ".lara_models" / "lara_lora_v2",
        Path(lara_workspace) / "models" / "lara_lora_v2",
    ]
    for path in candidates:
        if path.is_dir():
            return str(path)
    return str(candidates[-1])


_DEFAULT_LARA_WORKSPACE = _detect_lara_workspace()
_DEFAULT_LARA_MODEL_PATH = _detect_lara_model_path(_DEFAULT_LARA_WORKSPACE)


def _launch_setup(context, *args, **kwargs):
    """Constrói os nós; ativa metrics_collector e força pipeline_trace se metrics:=1."""
    log_level = LaunchConfiguration('log_level').perform(context)
    pipeline_trace = LaunchConfiguration('pipeline_trace').perform(context)
    metrics_flag = LaunchConfiguration('metrics').perform(context).strip().lower()
    metrics_on = metrics_flag in ('1', 'true', 'yes', 'on')
    if metrics_on and pipeline_trace in ('', '0', 'false', 'no', 'off'):
        pipeline_trace = '1'

    use_sim_time_flag = LaunchConfiguration('use_sim_time').perform(context).strip().lower()
    use_sim_time = use_sim_time_flag in ('1', 'true', 'yes', 'on')

    lara_workspace = LaunchConfiguration('lara_workspace').perform(context)
    lara_model_path = LaunchConfiguration('lara_model_path').perform(context)
    metrics_dir = LaunchConfiguration('metrics_dir').perform(context)
    if not metrics_dir:
        metrics_dir = f'{lara_workspace}/outputs/metrics'

    common_env = {
        'LARA_WORKSPACE': lara_workspace,
        'LARA_PIPELINE_TRACE': pipeline_trace,
        'LARA_GPU_MEM_FRACTION': LaunchConfiguration('gpu_mem_fraction').perform(context),
        'LARA_CPU_THREADS': LaunchConfiguration('cpu_threads').perform(context),
        # 1024 cabe na RTX 3050 Laptop (~4 GB CUDA); 1536 + Gazebo/Nav2 estoura VRAM.
        'LARA_MAX_SEQ_LENGTH': LaunchConfiguration('max_seq_length').perform(context),
    }

    nodes = [
        Node(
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
                'LARA_MODEL_PATH': lara_model_path,
                'LARA_MAX_NEW_TOKENS': LaunchConfiguration('max_new_tokens').perform(context),
            },
        ),
        Node(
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
                'LARA_KB_VALIDATION': LaunchConfiguration('kb_validation').perform(context),
            },
        ),
    ]

    bt_executor_flag = LaunchConfiguration('bt_executor').perform(context).strip().lower()
    if bt_executor_flag in ('1', 'true', 'yes', 'on'):
        nodes.append(
            Node(
                package='lara_nlp',
                executable='behavior_tree_executor',
                name='behavior_tree_executor',
                output='screen',
                emulate_tty=True,
                respawn=True,
                respawn_delay=2.0,
                arguments=['--ros-args', '--log-level', log_level],
                # Com use_sim_time=True e sem /clock, o timer de tick nunca dispara.
                parameters=[{'use_sim_time': use_sim_time}],
                additional_env={
                    'LARA_BT_TICK_PERIOD_S': LaunchConfiguration('tick_period_s').perform(context),
                    'LARA_BT_MISSION_TIMEOUT_S': LaunchConfiguration(
                        'mission_timeout_s').perform(context),
                    'LARA_BT_PREEMPT': LaunchConfiguration('preempt').perform(context),
                },
            )
        )

    if metrics_on:
        nodes.append(
            Node(
                package='lara_nlp',
                executable='metrics_collector',
                name='metrics_collector',
                output='screen',
                emulate_tty=True,
                respawn=True,
                respawn_delay=2.0,
                arguments=['--ros-args', '--log-level', log_level],
                additional_env={
                    'LARA_WORKSPACE': lara_workspace,
                    'LARA_METRICS_DIR': metrics_dir,
                    'LARA_PIPELINE_TRACE': pipeline_trace,
                    # Comando com 2 navegações em sim passa de 6 min
                    'LARA_METRICS_RUN_TIMEOUT_S': '720',
                },
            )
        )

    sim_input_flag = LaunchConfiguration('sim_input').perform(context).strip().lower()
    if sim_input_flag in ('1', 'true', 'yes', 'on'):
        nodes.append(
            Node(
                package='lara_nlp',
                executable='sim_gateway',
                name='lara_sim_gateway',
                output='screen',
                emulate_tty=True,
                respawn=True,
                respawn_delay=2.0,
                arguments=['--ros-args', '--log-level', log_level],
            )
        )

    return nodes


def generate_launch_description() -> LaunchDescription:
    """Descreve os três nós da pipeline LARA com perfil embarcado G15."""

    arg_lara_workspace = DeclareLaunchArgument(
        'lara_workspace',
        default_value=_DEFAULT_LARA_WORKSPACE,
        description='Raiz do workspace LARA (dados GPSR, outputs).',
    )
    arg_lara_model_path = DeclareLaunchArgument(
        'lara_model_path',
        default_value=_DEFAULT_LARA_MODEL_PATH,
        description='Diretório dos pesos LoRA (LARA_MODEL_PATH).',
    )
    arg_max_new_tokens = DeclareLaunchArgument(
        'max_new_tokens',
        default_value='160',
        description='Limite de tokens gerados pelo LLM (LARA_MAX_NEW_TOKENS).',
    )
    arg_gpu_fraction = DeclareLaunchArgument(
        'gpu_mem_fraction',
        default_value='0.90',
        description='Fração de VRAM do processo LARA (0.90 na 3050 Laptop; 0 = sem teto).',
    )
    arg_max_seq_length = DeclareLaunchArgument(
        'max_seq_length',
        default_value='1024',
        description='Contexto do LLM (LARA_MAX_SEQ_LENGTH). Usar 1024 na 3050; 1536 só com VRAM livre.',
    )
    arg_cpu_threads = DeclareLaunchArgument(
        'cpu_threads',
        default_value='3',
        description='Threads CPU do processo LARA (perfil embarcado G15).',
    )
    arg_tick_period = DeclareLaunchArgument(
        'tick_period_s',
        default_value='0.5',
        description='Período entre ticks da BT em segundos.',
    )
    arg_mission_timeout = DeclareLaunchArgument(
        'mission_timeout_s',
        default_value='300',
        description='Timeout duro por missão (segundos). 300s cobre Nav2 em sim com RTF baixo.',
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
    arg_kb_validation = DeclareLaunchArgument(
        'kb_validation',
        default_value='false',
        description='Se "true", confere entidades contra o vocabulário GPSR.',
    )
    arg_metrics = DeclareLaunchArgument(
        'metrics',
        default_value='0',
        description='Se "1", sobe metrics_collector (força pipeline_trace:=1).',
    )
    arg_metrics_dir = DeclareLaunchArgument(
        'metrics_dir',
        default_value='',
        description='Diretório de saída das métricas (default: $LARA_WORKSPACE/outputs/metrics).',
    )
    arg_sim_input = DeclareLaunchArgument(
        'sim_input',
        default_value='false',
        description='Se "true", sobe sim_gateway (/lara/text_command → interpret → orchestrate).',
    )
    arg_use_sim_time = DeclareLaunchArgument(
        'use_sim_time',
        default_value='false',
        description='Se "true", o BT usa /clock do Gazebo (só com simulação a correr).',
    )
    arg_bt_executor = DeclareLaunchArgument(
        'bt_executor',
        default_value='true',
        description='Se "false", não sobe o behavior_tree_executor (quem executa é o mission_control).',
    )

    return LaunchDescription([
        arg_lara_workspace,
        arg_lara_model_path,
        arg_max_new_tokens,
        arg_gpu_fraction,
        arg_max_seq_length,
        arg_cpu_threads,
        arg_tick_period,
        arg_mission_timeout,
        arg_preempt,
        arg_log_level,
        arg_trace,
        arg_kb_validation,
        arg_metrics,
        arg_metrics_dir,
        arg_sim_input,
        arg_use_sim_time,
        arg_bt_executor,
        LogInfo(msg='[bill_bringup/lara] LARA embarcado — serviços /lara_nlp/interpret + /lara_nlp/orchestrate'),
        OpaqueFunction(function=_launch_setup),
    ])
