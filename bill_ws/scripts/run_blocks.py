"""Roda uma bateria grande de comandos em blocos, reiniciando a simulação entre eles.

Para cada bloco: sobe o launch, espera "LARA pronta", roda o ``smoke_driver.py``
com os comandos do bloco, derruba tudo e passa ao próximo. Se o driver abortar
(missão STUCK) ou cair, a simulação é reiniciada e o bloco continua do comando
seguinte. O progresso fica em ``state.json``: rodar de novo o mesmo comando
retoma de onde parou.

Uso (dentro do container, com ROS e o workspace "sourced")::

    python3 run_blocks.py cmds.txt                       # física, blocos de 200
    python3 run_blocks.py cmds.txt --block-size 100
    python3 run_blocks.py cmds.txt --launch lara_only.launch.py   # oracle

Saída em ``<lara>/outputs/baterias/<nome>/`` (``--name``, padrão = nome do
arquivo de comandos):

    state.json          progresso (retomada)
    results.tsv         uma linha por comando: bloco, índice, resultado, tempo, comando
    resumo.txt          contagem de resultados por bloco
    bloco_NN_launch_K.log / bloco_NN_driver.log
    metrics/            metrics_runs.jsonl + metrics_report.md só desta bateria

Cada execução nas métricas leva ``ambiente.LARA_METRICS_TAG = <nome>_bNN``;
o relatório ganha a tabela "Por bloco".
"""
from __future__ import annotations

import argparse
import json
import os
import re
import signal
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
DRIVER = SCRIPT_DIR / 'smoke_driver.py'
DEFAULT_OUT_ROOT = SCRIPT_DIR.parent / 'src' / 'lara' / 'outputs' / 'baterias'
SIM_LAUNCH = 'sim_lara_vision.launch.py'
SIM_LAUNCH_ARGS = 'headless:=true rviz:=false speech_seconds_per_word:=0.0'
OTHER_LAUNCH_ARGS = 'speech_seconds_per_word:=0.0'
READY_MARKER = 'LARA pronta'

# Processos que às vezes sobrevivem ao fim do launch e quebram o bloco seguinte
# (Gazebo duplicado, LLM segurando VRAM).
LEFTOVER_PATTERNS = [
    'gz sim', 'parameter_bridge', 'interpretation_node', 'orchestrator_node',
    'metrics_collector', 'mission_control', 'oracle_vision', 'oracle_nav',
    'sim_speech', 'slam_toolbox', 'bt_navigator', 'controller_server',
    'planner_server', 'behavior_server', 'smoother_server', 'velocity_smoother',
    'waypoint_follower', 'lifecycle_manager', 'robot_state_publisher', 'go_to_location',
]

_RESULT_RE = re.compile(r'^\[\s*(.+?)\]\s+([\d.]+)s\s')

_current_launch: subprocess.Popen | None = None


def log(msg: str) -> None:
    print(f'[{time.strftime("%Y-%m-%d %H:%M:%S")}] {msg}', flush=True)


def load_commands(path: Path) -> list[str]:
    with open(path, encoding='utf-8') as f:
        return [ln.strip() for ln in f if ln.strip() and not ln.lstrip().startswith('#')]


def load_state(path: Path, cmds_file: Path, n_cmds: int, block_size: int) -> dict:
    if path.is_file():
        state = json.loads(path.read_text(encoding='utf-8'))
        if state.get('block_size') != block_size or state.get('n_cmds') != n_cmds:
            sys.exit(
                f'Erro: {path} é de outra configuração '
                f'(block_size={state.get("block_size")}, n_cmds={state.get("n_cmds")}). '
                'Use --name para uma bateria nova.'
            )
        return state
    return {'cmds_file': str(cmds_file), 'n_cmds': n_cmds, 'block_size': block_size, 'blocks': {}}


def save_state(path: Path, state: dict) -> None:
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(state, indent=2, ensure_ascii=False), encoding='utf-8')
    tmp.replace(path)


def start_launch(launch: str, launch_args: list[str], log_path: Path, env: dict) -> subprocess.Popen:
    cmd = ['ros2', 'launch', 'bill_bringup', launch, *launch_args]
    log(f'Subindo: {" ".join(cmd)}  (log: {log_path.name})')
    f = open(log_path, 'w', encoding='utf-8')
    return subprocess.Popen(
        cmd, stdout=f, stderr=subprocess.STDOUT, env=env, start_new_session=True,
    )


def wait_ready(proc: subprocess.Popen, log_path: Path, timeout_s: float) -> bool:
    deadline = time.time() + timeout_s
    while time.time() < deadline:
        if proc.poll() is not None:
            log(f'Launch terminou sozinho (código {proc.returncode}).')
            return False
        try:
            if READY_MARKER in log_path.read_text(encoding='utf-8', errors='replace'):
                return True
        except OSError:
            pass
        time.sleep(5.0)
    log(f'Launch não ficou pronto em {timeout_s:.0f} s.')
    return False


def _signal_group(proc: subprocess.Popen, sig: int) -> None:
    try:
        os.killpg(proc.pid, sig)
    except ProcessLookupError:
        pass


def teardown(proc: subprocess.Popen | None, cooldown_s: float, kill_leftovers: bool) -> None:
    if proc is not None and proc.poll() is None:
        log('Derrubando o launch...')
        for sig, wait_s in ((signal.SIGINT, 30.0), (signal.SIGTERM, 15.0), (signal.SIGKILL, 5.0)):
            _signal_group(proc, sig)
            try:
                proc.wait(timeout=wait_s)
                break
            except subprocess.TimeoutExpired:
                continue
    if proc is not None:
        # Filhos que mudaram de grupo continuam vivos mesmo com o launch morto.
        _signal_group(proc, signal.SIGKILL)
    if kill_leftovers:
        for pattern in LEFTOVER_PATTERNS:
            subprocess.run(['pkill', '-9', '-f', pattern], check=False,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    time.sleep(cooldown_s)


def run_driver(cmds: list[str], rem_path: Path, driver_log: Path, timeout_s: float,
               hard_cap_s: float, on_result) -> int:
    rem_path.write_text('\n'.join(cmds) + '\n', encoding='utf-8')
    cmd = [sys.executable, '-u', str(DRIVER), str(rem_path), str(timeout_s), str(hard_cap_s)]
    with open(driver_log, 'a', encoding='utf-8') as f:
        f.write(f'\n# {time.strftime("%Y-%m-%d %H:%M:%S")} {len(cmds)} comandos\n')
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
        assert proc.stdout is not None
        for line in proc.stdout:
            f.write(line)
            f.flush()
            m = _RESULT_RE.match(line)
            if m:
                on_result(m.group(1).strip(), float(m.group(2)))
        return proc.wait()


def write_summary(out_dir: Path, results_path: Path) -> str:
    per_block: dict[str, Counter] = {}
    if results_path.is_file():
        for ln in results_path.read_text(encoding='utf-8').splitlines()[1:]:
            parts = ln.split('\t')
            if len(parts) >= 3:
                per_block.setdefault(parts[0], Counter())[parts[2].split(' ')[0]] += 1
    total: Counter = Counter()
    lines = []
    for block in sorted(per_block):
        c = per_block[block]
        total.update(c)
        lines.append(f'bloco {block}: {sum(c.values())} comandos  {dict(c)}')
    lines.append(f'TOTAL: {sum(total.values())} comandos  {dict(total)}')
    text = '\n'.join(lines) + '\n'
    (out_dir / 'resumo.txt').write_text(text, encoding='utf-8')
    return text


def _parse_args(argv: list[str] | None) -> argparse.Namespace:
    p = argparse.ArgumentParser(description=__doc__.split('\n\n')[0])
    p.add_argument('cmds_file', type=Path)
    p.add_argument('--block-size', type=int, default=200)
    p.add_argument('--name', default=None, help='Nome da bateria (padrão: nome do arquivo)')
    p.add_argument('--out-root', type=Path, default=DEFAULT_OUT_ROOT)
    p.add_argument('--launch', default=SIM_LAUNCH)
    p.add_argument('--launch-args', default=None,
                   help=f'Padrão: "{SIM_LAUNCH_ARGS}" (física) ou "{OTHER_LAUNCH_ARGS}"')
    p.add_argument('--timeout', type=float, default=300.0, help='timeout_s do driver')
    p.add_argument('--hard-cap', type=float, default=900.0, help='hard_cap_s do driver')
    p.add_argument('--ready-timeout', type=float, default=900.0,
                   help='Tempo máximo para o launch ficar pronto')
    p.add_argument('--max-attempts', type=int, default=5,
                   help='Reinícios por bloco antes de desistir do resto dele')
    p.add_argument('--max-launch-failures', type=int, default=3,
                   help='Falhas seguidas ao subir o launch antes de parar tudo')
    p.add_argument('--cooldown', type=float, default=15.0,
                   help='Espera após derrubar (liberar VRAM/portas)')
    p.add_argument('--no-kill-leftovers', action='store_true',
                   help='Não usar pkill nos processos que sobram do launch')
    return p.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    global _current_launch
    args = _parse_args(argv)
    cmds_file = args.cmds_file.resolve()
    cmds = load_commands(cmds_file)
    if not cmds:
        sys.exit(f'Erro: nenhum comando em {cmds_file}')
    block_size = max(1, args.block_size)
    blocks = [cmds[i:i + block_size] for i in range(0, len(cmds), block_size)]

    name = args.name or cmds_file.stem
    out_dir = (args.out_root / name).resolve()
    metrics_dir = out_dir / 'metrics'
    metrics_dir.mkdir(parents=True, exist_ok=True)
    state_path = out_dir / 'state.json'
    results_path = out_dir / 'results.tsv'
    state = load_state(state_path, cmds_file, len(cmds), block_size)
    if not results_path.is_file():
        results_path.write_text('bloco\tindice\tresultado\ttempo_s\tcomando\n', encoding='utf-8')

    launch_args_str = args.launch_args
    if launch_args_str is None:
        launch_args_str = SIM_LAUNCH_ARGS if args.launch == SIM_LAUNCH else OTHER_LAUNCH_ARGS
    launch_args = launch_args_str.split() + [f'metrics_dir:={metrics_dir}']
    kill_leftovers = not args.no_kill_leftovers

    def _on_signal(signum, _frame):
        log(f'Sinal {signum}: derrubando e salvando o progresso.')
        teardown(_current_launch, 0.0, kill_leftovers)
        save_state(state_path, state)
        write_summary(out_dir, results_path)
        sys.exit(130)

    signal.signal(signal.SIGINT, _on_signal)
    signal.signal(signal.SIGTERM, _on_signal)

    log(f'Bateria "{name}": {len(cmds)} comandos em {len(blocks)} blocos de até {block_size}. '
        f'Saída: {out_dir}')

    launch_failures = 0
    for b_idx, block in enumerate(blocks, start=1):
        key = f'{b_idx:02d}'
        st = state['blocks'].setdefault(key, {'done': 0, 'attempts': 0, 'status': 'pendente'})
        if st['done'] >= len(block):
            continue
        if st['status'] == 'incompleto':
            log(f'Bloco {key}: marcado incompleto numa execução anterior; pulando.')
            continue
        log(f'Bloco {key}/{len(blocks):02d}: comandos {st["done"] + 1}..{len(block)} '
            f'(índices globais {(b_idx - 1) * block_size + st["done"] + 1}..'
            f'{(b_idx - 1) * block_size + len(block)})')

        env = dict(os.environ, LARA_METRICS_TAG=f'{name}_b{key}')
        attempts_here = 0
        while st['done'] < len(block):
            if attempts_here >= args.max_attempts:
                log(f'Bloco {key}: {attempts_here} tentativas sem terminar; '
                    f'pulando {len(block) - st["done"]} comandos.')
                st['status'] = 'incompleto'
                break
            attempts_here += 1
            st['attempts'] += 1
            st['status'] = 'rodando'
            save_state(state_path, state)

            launch_log = out_dir / f'bloco_{key}_launch_{st["attempts"]}.log'
            _current_launch = start_launch(args.launch, launch_args, launch_log, env)
            if not wait_ready(_current_launch, launch_log, args.ready_timeout):
                teardown(_current_launch, args.cooldown, kill_leftovers)
                _current_launch = None
                launch_failures += 1
                if launch_failures >= args.max_launch_failures:
                    log(f'{launch_failures} falhas seguidas ao subir o launch; parando. '
                        f'Veja {launch_log}. Rodar de novo retoma daqui.')
                    st['status'] = 'pendente'
                    save_state(state_path, state)
                    write_summary(out_dir, results_path)
                    return 1
                continue
            launch_failures = 0
            log(f'Bloco {key}: pronto; rodando {len(block) - st["done"]} comandos.')

            base_global = (b_idx - 1) * block_size

            def _on_result(result: str, dt: float, _block=block, _st=st, _key=key,
                           _base=base_global) -> None:
                i = _st['done']
                with open(results_path, 'a', encoding='utf-8') as f:
                    f.write(f'{_key}\t{_base + i + 1}\t{result}\t{dt:.1f}\t{_block[i]}\n')
                _st['done'] = i + 1
                save_state(state_path, state)
                log(f'  [{_key} {i + 1}/{len(_block)}] {result} {dt:.1f}s')

            rc = run_driver(
                block[st['done']:], out_dir / f'bloco_{key}_pendentes.txt',
                out_dir / f'bloco_{key}_driver.log', args.timeout, args.hard_cap, _on_result,
            )
            teardown(_current_launch, args.cooldown, kill_leftovers)
            _current_launch = None
            if st['done'] < len(block):
                log(f'Bloco {key}: driver saiu com código {rc} em {st["done"]}/{len(block)}; '
                    'reiniciando a simulação.')

        if st['done'] >= len(block):
            st['status'] = 'concluido'
        save_state(state_path, state)
        print(write_summary(out_dir, results_path), end='', flush=True)

    log('Bateria terminada.')
    print(write_summary(out_dir, results_path), end='', flush=True)
    log(f'Relatório de métricas: {metrics_dir / "metrics_report.md"}')
    return 0


if __name__ == '__main__':
    sys.exit(main())
