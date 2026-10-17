#!/usr/bin/env python3
"""Coletor passivo de métricas do pipeline LARA por execução.

Assina ``/pipeline/trace``, ``/bt_status``, ``/plano_execucao_fisica``,
``/plano_rejeitado`` e ``/mission_control/lara_status``. Amostra GPU via
``nvidia-smi`` enquanto a missão está ativa. Grava uma linha JSONL por
execução e regenera o relatório Markdown + JSON do Canvas.

Pré-requisito: ``LARA_PIPELINE_TRACE=1`` (launch ``pipeline_trace:=1``).

Uso::

    ros2 run lara_nlp metrics_collector
    # ou via launch: metrics:=1

Modo lote (regressão)::

    # terminal 1
    ros2 launch bill_bringup lara.launch.py pipeline_trace:=1 kb_validation:=true metrics:=1
    # terminal 2
    ros2 run lara_nlp validation_runner
"""
from __future__ import annotations

import json
import os
import subprocess
import time
import uuid
from dataclasses import dataclass, field
from typing import Any, Dict, List, Optional

from lara_nlp.metrics_report import (
    default_metrics_dir,
    pipeline_fields,
    run_tipped,
    write_reports,
)
from lara_nlp.schema import ALLOWED_INTENTS, STRICT_KEYS

try:
    import rclpy
    from rclpy.node import Node
    from std_msgs.msg import String
except ImportError:  # pragma: no cover — ambiente sem ROS (testes de helpers)
    rclpy = None  # type: ignore
    Node = object  # type: ignore
    String = None  # type: ignore

TRACE_TOPIC = '/pipeline/trace'
BT_STATUS_TOPIC = '/bt_status'
PLANO_TOPIC = '/plano_execucao_fisica'
REJEICAO_TOPIC = '/plano_rejeitado'
MC_STATUS_TOPIC = '/mission_control/lara_status'
GOTO_RESULT_TOPIC = '/go_to_location/result'

DEFAULT_RUN_TIMEOUT_S = float(os.environ.get('LARA_METRICS_RUN_TIMEOUT_S', '360'))
GPU_SAMPLE_PERIOD_S = float(os.environ.get('LARA_METRICS_GPU_PERIOD_S', '0.5'))
MC_SETTLE_S = float(os.environ.get('LARA_METRICS_MC_SETTLE_S', '1.5'))


def _schema_valido(plan: Optional[Dict[str, Any]]) -> bool:
    if not isinstance(plan, dict):
        return False
    for key in STRICT_KEYS:
        if key not in plan:
            return False
    return plan.get('intent') in ALLOWED_INTENTS


def sample_gpu() -> Optional[Dict[str, float]]:
    """Uma amostra ``nvidia-smi`` (util %, MiB, W) ou None se indisponível."""
    try:
        out = subprocess.check_output(
            [
                'nvidia-smi',
                '--query-gpu=utilization.gpu,memory.used,memory.total,power.draw',
                '--format=csv,noheader,nounits',
            ],
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=2.0,
        )
    except (OSError, subprocess.SubprocessError):
        return None
    line = out.strip().splitlines()[0] if out.strip() else ''
    parts = [p.strip() for p in line.split(',')]
    if len(parts) < 4:
        return None
    try:
        return {
            'util_pct': float(parts[0]),
            'mem_used_mib': float(parts[1]),
            'mem_total_mib': float(parts[2]),
            'power_w': float(parts[3]),
        }
    except ValueError:
        return None


def summarize_gpu(samples: List[Dict[str, float]]) -> Dict[str, Any]:
    if not samples:
        return {
            'util_peak_pct': None,
            'util_mean_pct': None,
            'mem_peak_mib': None,
            'mem_mean_mib': None,
            'mem_total_mib': None,
            'power_peak_w': None,
            'power_mean_w': None,
            'samples': 0,
        }

    def peak(key: str) -> float:
        return max(s[key] for s in samples)

    def mean(key: str) -> float:
        return round(sum(s[key] for s in samples) / len(samples), 1)

    return {
        'util_peak_pct': peak('util_pct'),
        'util_mean_pct': mean('util_pct'),
        'mem_peak_mib': peak('mem_used_mib'),
        'mem_mean_mib': mean('mem_used_mib'),
        'mem_total_mib': samples[-1]['mem_total_mib'],
        'power_peak_w': peak('power_w'),
        'power_mean_w': mean('power_w'),
        'samples': len(samples),
    }


def flatten_bt_actions(node: Any) -> List[Dict[str, Any]]:
    if not isinstance(node, dict):
        return []
    tipo = str(node.get('type', '')).upper()
    if tipo == 'ACTION':
        return [{
            'name': str(node.get('name', '')).upper(),
            'params': node.get('params') or {},
        }]
    out: List[Dict[str, Any]] = []
    if tipo in ('SEQUENCE', 'SELECTOR', 'PARALLEL'):
        for child in node.get('children', []) or []:
            out.extend(flatten_bt_actions(child))
    elif tipo in ('RETRY', 'TIMEOUT'):
        child = node.get('child')
        if isinstance(child, dict):
            out.extend(flatten_bt_actions(child))
    return out


def bt_actions_from_plano(plano: Optional[Dict[str, Any]]) -> List[Dict[str, Any]]:
    if not isinstance(plano, dict):
        return []
    return flatten_bt_actions(plano.get('behavior_tree') or {})


def build_divergences(
    bt_status: Optional[str],
    bt_actions: List[Dict[str, Any]],
    mc_events: List[Dict[str, Any]],
) -> List[Dict[str, Any]]:
    """Compara sucesso da BT (stubs) com outcomes reais do mission_control.

    Emparelha por nome + ordem (fila por ação), para não misturar dois
    NAVIGATE distintos (ex.: kitchen ok vs bedroom unresolved).
    """
    if bt_status != 'SUCCESS':
        return []

    queues: Dict[str, List[Dict[str, Any]]] = {}
    for ev in mc_events:
        if ev.get('phase') == 'result':
            continue
        key = str(ev.get('action', '')).upper()
        queues.setdefault(key, []).append(ev)

    divergences: List[Dict[str, Any]] = []
    for action in bt_actions:
        name = action['name']
        q = queues.get(name) or []
        if not q:
            continue
        ev = q.pop(0)
        outcome = str(ev.get('outcome', ''))
        if outcome in ('unsupported', 'location_unresolved'):
            divergences.append({
                'action': name,
                'params': action.get('params') or {},
                'bt_status': bt_status,
                'mc_outcome': outcome,
                'detail': ev.get('detail') or '',
            })
    return divergences


def summarize_actions(mc_events: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
    """Uma linha por ação executada pelo mission_control (eventos ``phase='result'``)."""
    rows: List[Dict[str, Any]] = []
    for ev in mc_events:
        if ev.get('phase') != 'result':
            continue
        rows.append({
            'action': str(ev.get('action', '')).upper(),
            'skill': ev.get('skill'),
            'success': bool(ev.get('success')),
            'duration_s': ev.get('duration_s'),
            'target': ev.get('target'),
            'location': ev.get('location'),
            'detected': ev.get('detected'),
            'matches': ev.get('matches'),
            'count': ev.get('count'),
            'detail': ev.get('detail') or '',
        })
    return rows


def summarize_perception(actions: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Agrega as ações de visão (VISION_SEARCH / COUNT_ENTITIES) de um run."""
    vis = [
        a for a in actions
        if a['action'] in ('VISION_SEARCH', 'COUNT_ENTITIES')
    ]
    durs = [float(a['duration_s']) for a in vis if a.get('duration_s') is not None]
    return {
        'vision_calls': len(vis),
        'vision_success': all(a['success'] for a in vis) if vis else None,
        'vision_duration_s': round(sum(durs), 3) if durs else None,
    }


@dataclass
class RunAccumulator:
    """Estado de uma execução em andamento."""

    run_id: str
    opened_at: float
    comando: str = ''
    stages: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    interpret_trace_id: Optional[str] = None
    orch_trace_id: Optional[str] = None
    plan: Optional[Dict[str, Any]] = None
    plano_execucao: Optional[Dict[str, Any]] = None
    rejection: Optional[Dict[str, Any]] = None
    kb_warnings: List[Dict[str, Any]] = field(default_factory=list)
    violations: List[Dict[str, Any]] = field(default_factory=list)
    bt_mission_id: Optional[int] = None
    bt_started_ts: Optional[float] = None
    bt_ended_ts: Optional[float] = None
    bt_status: Optional[str] = None
    mc_events: List[Dict[str, Any]] = field(default_factory=list)
    nav_events: List[Dict[str, Any]] = field(default_factory=list)
    gpu_samples: List[Dict[str, float]] = field(default_factory=list)
    close_after_ts: Optional[float] = None
    finalized: bool = False


class MetricsCollector(Node):  # type: ignore[misc]
    """Nó ROS passivo que agrega métricas por execução do pipeline."""

    def __init__(self) -> None:
        if rclpy is None:
            raise RuntimeError('rclpy não disponível — rode dentro do ambiente ROS 2')
        super().__init__('metrics_collector')

        self.metrics_dir = default_metrics_dir()
        self.metrics_dir.mkdir(parents=True, exist_ok=True)
        self.jsonl_path = self.metrics_dir / 'metrics_runs.jsonl'
        self.run_timeout_s = DEFAULT_RUN_TIMEOUT_S

        self._current: Optional[RunAccumulator] = None
        self._gpu_timer = None
        # O robô tombado (ou com a localização perdida) contamina o run seguinte.
        self._last_run_tipped = False

        self.create_subscription(String, TRACE_TOPIC, self._on_trace, 50)
        self.create_subscription(String, BT_STATUS_TOPIC, self._on_bt_status, 20)
        self.create_subscription(String, PLANO_TOPIC, self._on_plano, 20)
        self.create_subscription(String, REJEICAO_TOPIC, self._on_rejeicao, 20)
        self.create_subscription(String, MC_STATUS_TOPIC, self._on_mc_status, 50)
        self.create_subscription(String, GOTO_RESULT_TOPIC, self._on_goto_result, 20)

        self.create_timer(0.25, self._tick)

        self.get_logger().info(
            f'Metrics collector ativo. JSONL={self.jsonl_path} '
            f'timeout={self.run_timeout_s}s'
        )

    def _on_trace(self, msg: Any) -> None:
        try:
            ev = json.loads(msg.data)
        except (json.JSONDecodeError, TypeError):
            return
        stage = str(ev.get('stage') or '')
        ts = float(ev.get('ts') or time.time())
        trace_id = ev.get('trace_id')

        if stage in ('A_receive', 'B_LLM'):
            self._open_or_attach(stage, ev, ts, trace_id)
            return

        cur = self._current
        if cur is None or cur.finalized:
            return

        cur.stages[stage] = ev
        if stage in (
            'E_parse_plano', 'F_extracao', 'F5_validation_gate',
            'F6_kb_validation', 'G_kb_stub', 'H_blackboard',
            'I_behavior_tree', 'J_plano_execucao_fisica', 'F5_rejection',
        ):
            if trace_id:
                cur.orch_trace_id = str(trace_id)

        if stage == 'C_grounding' and isinstance(ev.get('saida'), dict):
            cur.plan = ev['saida']
        if stage == 'D_plano_json':
            entrada = ev.get('entrada')
            if isinstance(entrada, str):
                try:
                    cur.plan = json.loads(entrada)
                except (json.JSONDecodeError, TypeError):
                    pass
            elif isinstance(entrada, dict):
                cur.plan = entrada

        if stage == 'F5_validation_gate':
            saida = ev.get('saida') or {}
            if isinstance(saida, dict):
                cur.violations = list(saida.get('violations') or [])
        if stage == 'F6_kb_validation':
            saida = ev.get('saida') or {}
            if isinstance(saida, dict):
                cur.kb_warnings = list(saida.get('warnings') or [])
        if stage == 'F5_rejection':
            cur.bt_status = 'REJECTED'
            cur.close_after_ts = time.time() + 0.2

    def _open_or_attach(
        self,
        stage: str,
        ev: Dict[str, Any],
        ts: float,
        trace_id: Any,
    ) -> None:
        if self._current is not None and not self._current.finalized:
            if trace_id and self._current.interpret_trace_id == str(trace_id):
                self._current.stages[stage] = ev
                if stage == 'A_receive' and isinstance(ev.get('entrada'), str):
                    self._current.comando = ev['entrada']
                return
            self.get_logger().warning(
                'Nova execução detectada antes de fechar a anterior — '
                'finalizando a anterior.'
            )
            self._finalize_current(reason='superseded')

        comando = ''
        if isinstance(ev.get('entrada'), str):
            comando = ev['entrada']

        run = RunAccumulator(
            run_id=str(uuid.uuid4())[:8],
            opened_at=ts,
            comando=comando,
            interpret_trace_id=str(trace_id) if trace_id else None,
        )
        run.stages[stage] = ev
        self._current = run
        self._start_gpu_sampling()
        self.get_logger().info(
            f'Run {run.run_id} aberto ({stage}): {comando[:80]!r}'
        )

    def _on_bt_status(self, msg: Any) -> None:
        cur = self._current
        if cur is None or cur.finalized:
            return
        text = (msg.data or '').strip()
        now = time.time()
        if text.startswith('STARTED'):
            cur.bt_started_ts = now
            parts = text.split('mission_id=')
            if len(parts) == 2:
                try:
                    cur.bt_mission_id = int(parts[1])
                except ValueError:
                    pass
        elif text.startswith('SUCCESS'):
            cur.bt_status = 'SUCCESS'
            cur.bt_ended_ts = now
            cur.close_after_ts = now + MC_SETTLE_S
        elif text.startswith('FAILURE'):
            cur.bt_status = 'FAILURE'
            cur.bt_ended_ts = now
            cur.close_after_ts = now + MC_SETTLE_S

    def _on_plano(self, msg: Any) -> None:
        cur = self._current
        if cur is None or cur.finalized:
            return
        try:
            cur.plano_execucao = json.loads(msg.data)
        except (json.JSONDecodeError, TypeError):
            return
        warnings = cur.plano_execucao.get('warnings') if cur.plano_execucao else None
        if warnings and not cur.kb_warnings:
            cur.kb_warnings = list(warnings)

    def _on_rejeicao(self, msg: Any) -> None:
        cur = self._current
        if cur is None or cur.finalized:
            return
        try:
            cur.rejection = json.loads(msg.data)
        except (json.JSONDecodeError, TypeError):
            cur.rejection = {'raw': msg.data}
        cur.bt_status = 'REJECTED'
        if isinstance(cur.rejection, dict):
            cur.violations = list(cur.rejection.get('violations') or cur.violations)
        cur.close_after_ts = time.time() + 0.2

    def _on_mc_status(self, msg: Any) -> None:
        cur = self._current
        if cur is None or cur.finalized:
            return
        try:
            ev = json.loads(msg.data)
        except (json.JSONDecodeError, TypeError):
            return
        cur.mc_events.append(ev)

    def _on_goto_result(self, msg: Any) -> None:
        cur = self._current
        if cur is None or cur.finalized:
            return
        try:
            ev = json.loads(msg.data)
        except (json.JSONDecodeError, TypeError):
            return
        cur.nav_events.append(ev)
        self.get_logger().info(
            f"Run {cur.run_id}: nav result location={ev.get('location')} "
            f"success={ev.get('success')} err={ev.get('final_error_m')}"
        )

    def _start_gpu_sampling(self) -> None:
        if self._gpu_timer is not None:
            return
        self._gpu_timer = self.create_timer(GPU_SAMPLE_PERIOD_S, self._gpu_tick)

    def _stop_gpu_sampling(self) -> None:
        if self._gpu_timer is not None:
            try:
                self._gpu_timer.cancel()
                self.destroy_timer(self._gpu_timer)
            except Exception:  # noqa: BLE001
                pass
            self._gpu_timer = None

    def _gpu_tick(self) -> None:
        cur = self._current
        if cur is None or cur.finalized:
            self._stop_gpu_sampling()
            return
        sample = sample_gpu()
        if sample is not None:
            cur.gpu_samples.append(sample)

    def _tick(self) -> None:
        cur = self._current
        if cur is None or cur.finalized:
            return
        now = time.time()
        if cur.close_after_ts is not None and now >= cur.close_after_ts:
            self._finalize_current(reason='complete')
            return
        if now - cur.opened_at >= self.run_timeout_s:
            self.get_logger().warning(
                f'Run {cur.run_id} timeout ({self.run_timeout_s}s) — finalizando.'
            )
            self._finalize_current(reason='timeout')

    def _finalize_current(self, reason: str) -> None:
        cur = self._current
        if cur is None or cur.finalized:
            return
        cur.finalized = True
        self._stop_gpu_sampling()

        stages = cur.stages
        t_a = stages.get('A_receive', {}).get('ts')
        t_b = stages.get('B_LLM', {}).get('ts')
        t_d = stages.get('D_plano_json', {}).get('ts')
        t_e = stages.get('E_parse_plano', {}).get('ts')
        t_j = stages.get('J_plano_execucao_fisica', {}).get('ts')

        def delta(a: Any, b: Any) -> Optional[float]:
            if a is None or b is None:
                return None
            return round(float(b) - float(a), 4)

        lat_inferencia = delta(t_a, t_b)
        lat_pos = delta(t_b, t_d)
        lat_orch = delta(t_e, t_j)
        dur_bt = delta(cur.bt_started_ts, cur.bt_ended_ts)

        end_ts = cur.bt_ended_ts or t_j or t_d or time.time()
        start_ts = t_a or cur.opened_at
        total = delta(start_ts, end_ts)

        plan = cur.plan or {}
        if not plan and cur.plano_execucao:
            src = cur.plano_execucao.get('source_plan') or {}
            if isinstance(src, dict):
                plan = src

        actions = bt_actions_from_plano(cur.plano_execucao)
        divergencias = build_divergences(cur.bt_status, actions, cur.mc_events)
        acoes = summarize_actions(cur.mc_events)

        nav_events = list(cur.nav_events)
        nav_success = None
        nav_final_error = None
        nav_duration = None
        if nav_events:
            nav_success = all(bool(e.get('success')) for e in nav_events)
            errs = [
                float(e['final_error_m'])
                for e in nav_events
                if e.get('final_error_m') is not None
            ]
            durs = [
                float(e['duration_s'])
                for e in nav_events
                if e.get('duration_s') is not None
            ]
            nav_final_error = round(sum(errs) / len(errs), 4) if errs else None
            nav_duration = round(sum(durs), 3) if durs else None

        record: Dict[str, Any] = {
            'run_id': cur.run_id,
            'ts_open': cur.opened_at,
            'ts_close': time.time(),
            'close_reason': reason,
            'comando': cur.comando,
            'intent': plan.get('intent'),
            'intent_llm_raw': plan.get('intent_llm_raw'),
            'source_location': plan.get('source_location'),
            'destination_location': plan.get('destination_location'),
            'target_person': plan.get('target_person'),
            'target_object': plan.get('target_object'),
            'schema_valido': _schema_valido(plan),
            'status': cur.bt_status or reason,
            'bt_status': cur.bt_status,
            'bt_mission_id': cur.bt_mission_id,
            'interpret_trace_id': cur.interpret_trace_id,
            'orch_trace_id': cur.orch_trace_id,
            'tempos': {
                'lat_inferencia_s': lat_inferencia,
                'lat_pos_s': lat_pos,
                'lat_orquestracao_s': lat_orch,
                'dur_bt_s': dur_bt,
                'total_s': total,
            },
            'kb_warnings': cur.kb_warnings,
            'violations': cur.violations,
            'bt_actions': actions,
            'mc_events': cur.mc_events,
            'divergencias': divergencias,
            'navegacao': nav_events,
            'nav_success': nav_success,
            'nav_final_error_m': nav_final_error,
            'nav_duration_s': nav_duration,
            'acoes': acoes,
            **summarize_perception(acoes),
            'gpu': summarize_gpu(cur.gpu_samples),
            'ambiente': {
                'LARA_PIPELINE_TRACE': os.environ.get('LARA_PIPELINE_TRACE', ''),
                'LARA_KB_VALIDATION': os.environ.get('LARA_KB_VALIDATION', ''),
                'LARA_WORKSPACE': os.environ.get('LARA_WORKSPACE', ''),
                'LARA_MAX_NEW_TOKENS': os.environ.get('LARA_MAX_NEW_TOKENS', ''),
                'LARA_GPU_MEM_FRACTION': os.environ.get('LARA_GPU_MEM_FRACTION', ''),
                'LARA_METRICS_TAG': os.environ.get('LARA_METRICS_TAG', ''),
                'hostname': os.uname().nodename if hasattr(os, 'uname') else '',
            },
            'stages_ok': {
                k: bool(v.get('ok', True)) for k, v in stages.items()
            },
        }
        record.update(pipeline_fields(record, after_tip=self._last_run_tipped))
        self._last_run_tipped = run_tipped(record)

        self._append_jsonl(record)
        try:
            paths = write_reports(metrics_dir=self.metrics_dir)
            self.get_logger().info(
                f'Run {cur.run_id} gravado ({reason}). '
                f'Relatório: {paths["md"]}'
            )
        except Exception as exc:  # noqa: BLE001
            self.get_logger().error(f'Falha gerando relatório: {exc}')

        self._current = None

    def _append_jsonl(self, record: Dict[str, Any]) -> None:
        self.metrics_dir.mkdir(parents=True, exist_ok=True)
        with open(self.jsonl_path, 'a', encoding='utf-8') as f:
            f.write(json.dumps(record, ensure_ascii=False, default=str) + '\n')


def main(args=None) -> None:
    """Ponto de entrada do executável ``metrics_collector``."""
    if rclpy is None:
        raise SystemExit('rclpy não disponível')
    rclpy.init(args=args)
    node = MetricsCollector()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        if node._current is not None and not node._current.finalized:
            node._finalize_current(reason='shutdown')
        try:
            node.destroy_node()
        except Exception:  # noqa: BLE001
            pass
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
