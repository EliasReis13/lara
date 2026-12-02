#!/usr/bin/env python3
"""Gera relatório Markdown e JSON agregado a partir de ``metrics_runs.jsonl``.

Uso::

    python3 -m lara_nlp.metrics_report
    # ou via entry point / chamada pelo metrics_collector
"""
from __future__ import annotations

import json
import os
from collections import Counter
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional


def default_metrics_dir() -> Path:
    """Resolve o diretório de métricas (``LARA_METRICS_DIR`` ou workspace)."""
    env = os.environ.get('LARA_METRICS_DIR', '').strip()
    if env:
        return Path(env)
    workspace = Path(os.environ.get('LARA_WORKSPACE', '/bill/bill_ws/src/lara'))
    return workspace / 'outputs' / 'metrics'


def load_runs(jsonl_path: Path) -> List[Dict[str, Any]]:
    """Carrega linhas JSONL, ignorando linhas inválidas."""
    runs: List[Dict[str, Any]] = []
    if not jsonl_path.is_file():
        return runs
    with open(jsonl_path, 'r', encoding='utf-8') as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                runs.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return runs


def _fmt_ms(seconds: Optional[float]) -> str:
    if seconds is None:
        return '—'
    return f'{seconds * 1000:.0f}'


def _fmt_s(seconds: Optional[float]) -> str:
    if seconds is None:
        return '—'
    return f'{seconds:.2f}'


def _md_table(headers: List[str], rows: List[List[str]]) -> str:
    sep = '| ' + ' | '.join('---' for _ in headers) + ' |'
    head = '| ' + ' | '.join(headers) + ' |'
    body = '\n'.join('| ' + ' | '.join(r) + ' |' for r in rows)
    return '\n'.join([head, sep, body]) if rows else head + '\n' + sep


def _md_cell(text: Any, limit: int = 80) -> str:
    s = str(text).replace('|', '/').replace('\n', ' ')
    return s if len(s) <= limit else s[:limit - 1] + '…'


def nav_failure_reason(ev: Dict[str, Any]) -> Optional[str]:
    """Motivo de falha de um evento de ``go_to_location`` (None se sucesso)."""
    if ev.get('success'):
        return None
    gt = ev.get('ground_truth') or {}
    if gt.get('tipped'):
        return 'ROBOT_TIPPED'
    if ev.get('failure_reason'):
        return str(ev['failure_reason'])
    if ev.get('error_msg'):
        return str(ev['error_msg'])
    result = ev.get('result') or 'FAILED'
    if result not in ('FAILED', 'INVALID'):
        return str(result)
    # Runs antigos não gravavam o erro do Nav2.
    return f'{result} (sem motivo registrado)'


def nav_mode_label(ev: Dict[str, Any]) -> str:
    """Modo da navegação: oracle_nav (sem física) ou Nav2 real."""
    return 'oracle (sem física)' if ev.get('nav_mode') == 'oracle' else 'real'


def is_oracle_nav_run(r: Dict[str, Any]) -> bool:
    """True se alguma navegação do run veio do oracle_nav."""
    return any(ev.get('nav_mode') == 'oracle' for ev in r.get('navegacao') or [])


def run_tipped(r: Dict[str, Any]) -> bool:
    """True se alguma navegação do run terminou com o robô tombado."""
    return any(
        (ev.get('ground_truth') or {}).get('tipped')
        or ev.get('failure_reason') == 'ROBOT_TIPPED'
        for ev in r.get('navegacao') or []
    )


def plano_publicado(r: Dict[str, Any]) -> bool:
    """O orquestrador publicou o plano em ``/plano_execucao_fisica``."""
    if 'plano_publicado' in r:
        return bool(r['plano_publicado'])
    # O mission_control só inicia depois da publicação, mesmo sem o trace J.
    return bool((r.get('stages_ok') or {}).get('J_plano_execucao_fisica')) or exec_started(r)


def lara_pipeline_ok(r: Dict[str, Any]) -> bool:
    """LARA interpretou, validou e publicou o plano (sem rejeição)."""
    if 'lara_pipeline_ok' in r:
        return bool(r['lara_pipeline_ok'])
    return (
        plano_publicado(r)
        and r.get('status') != 'REJECTED'
        and r.get('bt_status') != 'REJECTED'
        and not r.get('violations')
    )


def exec_started(r: Dict[str, Any]) -> bool:
    """O mission_control publicou STARTED para o plano."""
    if 'exec_started' in r:
        return bool(r['exec_started'])
    return r.get('bt_mission_id') is not None or (r.get('tempos') or {}).get('dur_bt_s') is not None


def _close_suffix(r: Dict[str, Any]) -> str:
    close_reason = r.get('close_reason')
    return f'; run {close_reason}' if close_reason and close_reason != 'complete' else ''


def lara_failure_reason(r: Dict[str, Any]) -> Optional[str]:
    """Motivo de falha do lado da LARA (None se o pipeline entregou o plano)."""
    if 'lara_failure_reason' in r:
        return r['lara_failure_reason']
    if lara_pipeline_ok(r):
        return None
    if r.get('status') == 'REJECTED' or r.get('bt_status') == 'REJECTED' or r.get('violations'):
        missing = sorted({
            m for v in r.get('violations') or [] for m in (v.get('missing') or [])
        })
        return 'validation gate' + (f" (falta {', '.join(missing)})" if missing else '')
    stages = r.get('stages_ok') or {}
    failed = next((k for k, ok in stages.items() if not ok), None)
    if failed:
        return f'falha em {failed}' + _close_suffix(r)
    last = next(reversed(stages), '—') if stages else '—'
    return f'pipeline incompleto (último: {last})' + _close_suffix(r)


def exec_failure_reason(r: Dict[str, Any], after_tip: Optional[bool] = None) -> Optional[str]:
    """Motivo de a missão não completar, com a LARA OK (None se SUCCESS ou LARA falhou).

    ``HERDADO:`` marca falhas após um tombo no run anterior; ``HANDOFF:`` marca
    planos publicados que o mission_control não chegou a iniciar.
    """
    if 'exec_failure_reason' in r:
        return r['exec_failure_reason']
    if not lara_pipeline_ok(r) or r.get('bt_status') == 'SUCCESS':
        return None
    if not exec_started(r):
        return 'HANDOFF: plano publicado, execução não iniciada' + _close_suffix(r)
    if after_tip is None:
        after_tip = bool(r.get('after_tip'))
    prefix = 'HERDADO: ' if after_tip else ''
    for ev in r.get('navegacao') or []:
        reason = nav_failure_reason(ev)
        if reason:
            return f'{prefix}NAV: {reason}'
    for a in r.get('acoes') or []:
        if not a.get('success'):
            return f"{prefix}{a.get('action') or '?'}: {a.get('detail') or 'falhou'}"
    close_reason = r.get('close_reason')
    if close_reason and close_reason != 'complete':
        return f'{prefix}run {close_reason}'
    return prefix + str(r.get('bt_status') or r.get('status') or '?')


def pipeline_fields(r: Dict[str, Any], after_tip: bool) -> Dict[str, Any]:
    """Campos de camada (LARA / handoff / execução) gravados em cada run do JSONL."""
    return {
        'lara_pipeline_ok': lara_pipeline_ok(r),
        'plano_publicado': plano_publicado(r),
        'exec_started': exec_started(r),
        'after_tip': bool(after_tip),
        'lara_failure_reason': lara_failure_reason(r),
        'exec_failure_reason': exec_failure_reason(r, after_tip=after_tip),
    }


def after_tip_flags(runs: List[Dict[str, Any]]) -> List[bool]:
    """``after_tip`` por run; runs antigos sem o campo herdam do run anterior."""
    flags: List[bool] = []
    prev_tipped = False
    for r in runs:
        flags.append(bool(r['after_tip']) if 'after_tip' in r else prev_tipped)
        prev_tipped = run_tipped(r)
    return flags


def run_tag(r: Dict[str, Any]) -> str:
    """Rótulo da bateria/bloco (``LARA_METRICS_TAG``), vazio se não houver."""
    return str((r.get('ambiente') or {}).get('LARA_METRICS_TAG') or '')


def block_summary_rows(
    runs: List[Dict[str, Any]], tip_flags: List[bool],
) -> List[List[str]]:
    """Uma linha por ``LARA_METRICS_TAG``, na ordem em que aparecem."""
    groups: Dict[str, List[tuple]] = {}
    for r, after_tip in zip(runs, tip_flags):
        tag = run_tag(r)
        if tag:
            groups.setdefault(tag, []).append((r, after_tip))
    rows = []
    for tag, items in groups.items():
        rs = [r for r, _ in items]
        nav_real = [r for r in rs if r.get('navegacao') and not is_oracle_nav_run(r)]
        nav_txt = (
            f'{sum(1 for r in nav_real if r.get("nav_success"))}/{len(nav_real)}'
            if nav_real else '—'
        )
        rows.append([
            tag,
            str(len(rs)),
            str(sum(1 for r in rs if lara_pipeline_ok(r))),
            str(sum(1 for r in rs if exec_started(r))),
            str(sum(1 for r in rs if (r.get('bt_status') or r.get('status')) == 'SUCCESS')),
            nav_txt,
            str(sum(1 for r in rs if run_tipped(r))),
            str(sum(1 for _, t in items if t)),
        ])
    return rows


def run_failure_reason(r: Dict[str, Any]) -> Optional[str]:
    """Primeiro motivo de falha do run (None se SUCCESS)."""
    status = r.get('status')
    if status == 'SUCCESS':
        return None
    if status == 'REJECTED' or r.get('violations'):
        missing = sorted({
            m for v in r.get('violations') or [] for m in (v.get('missing') or [])
        })
        return 'REJECTED: validation gate' + (f" (falta {', '.join(missing)})" if missing else '')
    for ev in r.get('navegacao') or []:
        reason = nav_failure_reason(ev)
        if reason:
            return f'NAVIGATE: {reason}'
    for a in r.get('acoes') or []:
        if not a.get('success'):
            return f"{a.get('action') or '?'}: {a.get('detail') or 'falhou'}"
    close_reason = r.get('close_reason')
    if close_reason and close_reason != 'complete':
        return f'run {close_reason}'
    return str(status or '?')


def build_report_markdown(runs: List[Dict[str, Any]]) -> str:
    """Monta o Markdown com tabelas de métricas."""
    lines: List[str] = [
        '# Métricas LARA por execução',
        '',
        f'Gerado em: {datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S UTC")}',
        f'Total de execuções: **{len(runs)}**',
        '',
    ]

    if not runs:
        lines.append('_Nenhuma execução registrada ainda._')
        return '\n'.join(lines)

    # Ambiente (última execução)
    last = runs[-1]
    env = last.get('ambiente') or {}
    lines.extend([
        '## Ambiente / config (última execução)',
        '',
        _md_table(
            ['Chave', 'Valor'],
            [[str(k), str(v)] for k, v in env.items()] or [['—', '—']],
        ),
        '',
    ])

    # Tempos
    tempo_rows = []
    for r in runs:
        t = r.get('tempos') or {}
        tempo_rows.append([
            str(r.get('run_id', '')),
            (r.get('comando') or '')[:60],
            _fmt_ms(t.get('lat_inferencia_s')),
            _fmt_ms(t.get('lat_pos_s')),
            _fmt_ms(t.get('lat_orquestracao_s')),
            _fmt_s(t.get('dur_bt_s')),
            _fmt_s(t.get('total_s')),
        ])
    lines.extend([
        '## Tempos por fase',
        '',
        _md_table(
            [
                'run_id', 'comando', 'inferência (ms)', 'pós (ms)',
                'orquestração (ms)', 'BT (s)', 'total (s)',
            ],
            tempo_rows,
        ),
        '',
    ])

    # Pipeline por execução: LARA / handoff / missão em colunas separadas
    tip_flags = after_tip_flags(runs)
    pipeline_rows = []
    for r, after_tip in zip(runs, tip_flags):
        pipeline_rows.append([
            str(r.get('run_id', '')),
            _md_cell(r.get('comando') or '', 50),
            str(r.get('intent') or ''),
            'sim' if lara_pipeline_ok(r) else 'NÃO',
            'sim' if plano_publicado(r) else 'NÃO',
            'sim' if exec_started(r) else 'não',
            str(r.get('bt_status') or r.get('status') or '?'),
            _md_cell(lara_failure_reason(r) or '—'),
            _md_cell(exec_failure_reason(r, after_tip=after_tip) or '—'),
            'sim' if after_tip else 'não',
        ])
    lines.extend([
        '## Pipeline por execução',
        '',
        '_LARA OK = plano publicado sem rejeição; exec. iniciada = mission_control '
        'publicou STARTED; missão = resultado final em /bt_status._',
        '',
        _md_table(
            [
                'run_id', 'comando', 'intent', 'LARA OK', 'plano pub.',
                'exec. iniciada', 'missão', 'motivo LARA', 'motivo execução', 'after_tip',
            ],
            pipeline_rows,
        ),
        '',
    ])

    # Warnings / KB
    warn_rows = []
    for r in runs:
        warnings = r.get('kb_warnings') or []
        violations = r.get('violations') or []
        if not warnings and not violations:
            warn_rows.append([
                str(r.get('run_id', '')), '—', '—', '—', 'nenhum',
            ])
            continue
        for w in warnings:
            warn_rows.append([
                str(r.get('run_id', '')),
                'warning',
                str(w.get('field', '')),
                str(w.get('value', '')),
                str(w.get('kb_category', w.get('detail', ''))),
            ])
        for v in violations:
            warn_rows.append([
                str(r.get('run_id', '')),
                'violation',
                str(v.get('rule', '')),
                ','.join(v.get('missing', []) or []),
                'F5 gate',
            ])
    lines.extend([
        '## Warnings / validação KB',
        '',
        _md_table(
            ['run_id', 'tipo', 'campo/regra', 'valor', 'detalhe'],
            warn_rows,
        ),
        '',
    ])

    # Divergência BT vs mission_control
    div_rows = []
    for r in runs:
        divergences = r.get('divergencias') or []
        bt_status = r.get('bt_status') or '—'
        if not divergences:
            div_rows.append([
                str(r.get('run_id', '')), bt_status, '—', '—', 'alinhado',
            ])
            continue
        for d in divergences:
            div_rows.append([
                str(r.get('run_id', '')),
                bt_status,
                str(d.get('action', '')),
                str(d.get('mc_outcome', '')),
                str(d.get('detail', '')),
            ])
    lines.extend([
        '## Divergência BT (stubs) vs mission_control',
        '',
        _md_table(
            ['run_id', 'bt_status', 'ação', 'mc_outcome', 'detalhe'],
            div_rows,
        ),
        '',
    ])

    # Navegação (go_to_location)
    nav_rows = []
    for r in runs:
        nav_list = r.get('navegacao') or []
        if not nav_list:
            nav_rows.append([
                str(r.get('run_id', '')),
                '—',
                '—',
                str(r.get('nav_success')),
                _fmt_s(r.get('nav_duration_s')),
                str(r.get('nav_final_error_m') if r.get('nav_final_error_m') is not None else '—'),
                '—',
                '—',
                '—',
            ])
            continue
        for ev in nav_list:
            nav_rows.append([
                str(r.get('run_id', '')),
                str(ev.get('location') or ''),
                nav_mode_label(ev),
                'ok' if ev.get('success') else 'fail',
                _fmt_s(ev.get('duration_s')),
                str(ev.get('final_error_m') if ev.get('final_error_m') is not None else '—'),
                str(ev.get('path_length_m') if ev.get('path_length_m') is not None else '—'),
                str(ev.get('result') or ''),
                _md_cell(nav_failure_reason(ev) or '—'),
            ])
    lines.extend([
        '## Navegação (go_to_location)',
        '',
        _md_table(
            [
                'run_id', 'location', 'modo', 'sucesso', 'duração (s)',
                'erro final (m)', 'path (m)', 'result', 'motivo',
            ],
            nav_rows,
        ),
        '',
    ])

    # Ações executadas pelo mission_control (tempo e resultado por ação)
    action_rows = []
    for r in runs:
        for a in r.get('acoes') or []:
            detected = a.get('detected')
            action_rows.append([
                str(r.get('run_id', '')),
                str(a.get('action') or ''),
                str(a.get('skill') or ''),
                'ok' if a.get('success') else 'fail',
                _fmt_s(a.get('duration_s')),
                str(a.get('target') or '—'),
                ', '.join(detected) if detected else '—',
                str(a.get('count') if a.get('count') is not None else '—'),
                _md_cell(a.get('detail') or '—'),
            ])
    if action_rows:
        lines.extend([
            '## Ações executadas (mission_control)',
            '',
            _md_table(
                [
                    'run_id', 'ação', 'skill', 'sucesso', 'duração (s)',
                    'alvo', 'detectado', 'contagem', 'detalhe',
                ],
                action_rows,
            ),
            '',
        ])

    # GPU
    gpu_rows = []
    for r in runs:
        g = r.get('gpu') or {}
        gpu_rows.append([
            str(r.get('run_id', '')),
            f"{g.get('util_peak_pct', '—')}",
            f"{g.get('util_mean_pct', '—')}",
            f"{g.get('mem_peak_mib', '—')}",
            f"{g.get('mem_mean_mib', '—')}",
            f"{g.get('mem_total_mib', '—')}",
            f"{g.get('power_peak_w', '—')}",
            f"{g.get('power_mean_w', '—')}",
            str(g.get('samples', 0)),
        ])
    lines.extend([
        '## GPU / VRAM',
        '',
        _md_table(
            [
                'run_id', 'util pico %', 'util média %',
                'VRAM pico MiB', 'VRAM média MiB', 'VRAM total MiB',
                'W pico', 'W média', 'amostras',
            ],
            gpu_rows,
        ),
        '',
        '_Nota: `nvidia-smi` mede a GPU inteira (todos os processos), não só o LARA._',
        '',
    ])

    # Resumo
    intents = Counter(r.get('intent') or '?' for r in runs)
    with_div = sum(1 for r in runs if r.get('divergencias'))
    with_warn = sum(1 for r in runs if r.get('kb_warnings'))
    nav_all = [r for r in runs if r.get('navegacao')]
    oracle_runs = [r for r in nav_all if is_oracle_nav_run(r)]
    oracle_ok = sum(1 for r in oracle_runs if r.get('nav_success'))
    # Erro/duração médios só da navegação real: o oráculo não tem física.
    nav_runs = [r for r in nav_all if not is_oracle_nav_run(r)]
    nav_ok = sum(1 for r in nav_runs if r.get('nav_success'))
    tipped_by_id = {id(r): t for r, t in zip(runs, tip_flags)}
    nav_clean = [r for r in nav_runs if not tipped_by_id[id(r)]]
    nav_clean_ok = sum(1 for r in nav_clean if r.get('nav_success'))
    nav_tipped = sum(1 for r in nav_runs if run_tipped(r))
    nav_errs = [
        float(r['nav_final_error_m'])
        for r in nav_runs
        if r.get('nav_final_error_m') is not None
    ]
    nav_durs = [
        float(r['nav_duration_s'])
        for r in nav_runs
        if r.get('nav_duration_s') is not None
    ]
    mean_err = (
        f'{sum(nav_errs) / len(nav_errs):.3f} m' if nav_errs else '—'
    )
    mean_dur = (
        f'{sum(nav_durs) / len(nav_durs):.2f} s' if nav_durs else '—'
    )
    vis_runs = [r for r in runs if r.get('vision_calls')]
    vis_ok = sum(1 for r in vis_runs if r.get('vision_success'))
    n_lara_ok = sum(1 for r in runs if lara_pipeline_ok(r))
    n_started = sum(1 for r in runs if exec_started(r))
    n_success = sum(1 for r in runs if (r.get('bt_status') or r.get('status')) == 'SUCCESS')
    lara_fail_counts = Counter(
        reason for reason in (lara_failure_reason(r) for r in runs) if reason
    )
    exec_fail_counts: Counter = Counter()
    exec_fail_tip: Counter = Counter()
    for r, after_tip in zip(runs, tip_flags):
        reason = exec_failure_reason(r, after_tip=after_tip)
        if not reason:
            continue
        key = reason.removeprefix('HERDADO: ')
        exec_fail_counts[key] += 1
        if after_tip:
            exec_fail_tip[key] += 1
    lines.extend([
        '## Resumo',
        '',
        f'- Pipeline LARA OK (plano publicado, sem REJECTED): {n_lara_ok}/{len(runs)}',
        f'- Execução iniciada (mission_control STARTED): {n_started}/{len(runs)}',
        f'- Missão completa (bt_status SUCCESS): {n_success}/{len(runs)}',
        '',
        f'- Intents: {dict(intents)}',
        f'- Execuções com warning KB: {with_warn}/{len(runs)}',
        f'- Execuções com divergência BT↔MC: {with_div}/{len(runs)}',
        f'- Navegação real: sucesso {nav_ok}/{len(nav_runs)} '
        f'(erro final médio {mean_err}, duração média {mean_dur})',
        f'- Navegação real sem after_tip: sucesso {nav_clean_ok}/{len(nav_clean)}; '
        f'execuções com tombamento: {nav_tipped}',
        f'- Navegação oracle (sem física): sucesso {oracle_ok}/{len(oracle_runs)}',
        f'- Visão: sucesso {vis_ok}/{len(vis_runs)}',
        '',
        '### Falhas da LARA (pipeline não OK)',
        '',
        _md_table(
            ['motivo LARA', 'execuções'],
            [[_md_cell(k, 120), str(v)] for k, v in lara_fail_counts.most_common()],
        ),
        '',
        '### Falhas de execução (LARA OK, missão ≠ SUCCESS)',
        '',
        _md_table(
            ['motivo execução', 'execuções', 'after_tip'],
            [
                [_md_cell(k, 120), str(v), str(exec_fail_tip.get(k, 0))]
                for k, v in exec_fail_counts.most_common()
            ],
        ),
        '',
    ])

    block_rows = block_summary_rows(runs, tip_flags)
    if block_rows:
        lines.extend([
            '### Por bloco (LARA_METRICS_TAG)',
            '',
            _md_table(
                [
                    'bloco', 'execuções', 'LARA OK', 'exec. iniciada', 'SUCCESS',
                    'nav real ok', 'tombamentos', 'after_tip',
                ],
                block_rows,
            ),
            '',
        ])
    return '\n'.join(lines)


def build_canvas_data(runs: List[Dict[str, Any]]) -> Dict[str, Any]:
    """Estrutura JSON consumível pelo Canvas (dados embutidos)."""
    intent_counts = Counter(r.get('intent') or '?' for r in runs)
    latency_series = []
    for r in runs:
        t = r.get('tempos') or {}
        latency_series.append({
            'run_id': r.get('run_id'),
            'comando': (r.get('comando') or '')[:40],
            'inferencia_ms': round((t.get('lat_inferencia_s') or 0) * 1000, 1),
            'pos_ms': round((t.get('lat_pos_s') or 0) * 1000, 1),
            'orquestracao_ms': round((t.get('lat_orquestracao_s') or 0) * 1000, 1),
            'bt_s': round(t.get('dur_bt_s') or 0, 2),
            'total_s': round(t.get('total_s') or 0, 2),
        })

    gpu_series = []
    for r in runs:
        g = r.get('gpu') or {}
        if g.get('samples', 0):
            gpu_series.append({
                'run_id': r.get('run_id'),
                'util_peak_pct': g.get('util_peak_pct'),
                'mem_peak_mib': g.get('mem_peak_mib'),
                'mem_total_mib': g.get('mem_total_mib'),
                'power_peak_w': g.get('power_peak_w'),
            })

    divergence_rows = []
    for r in runs:
        for d in r.get('divergencias') or []:
            divergence_rows.append({
                'run_id': r.get('run_id'),
                'comando': (r.get('comando') or '')[:40],
                'bt_status': r.get('bt_status'),
                **d,
            })

    return {
        'generated_at': datetime.now(timezone.utc).isoformat(),
        'total_runs': len(runs),
        'intent_counts': dict(intent_counts),
        'runs': runs,
        'latency_series': latency_series,
        'gpu_series': gpu_series,
        'divergence_rows': divergence_rows,
        'nav_series': [
            {
                'run_id': r.get('run_id'),
                'comando': (r.get('comando') or '')[:40],
                'nav_success': r.get('nav_success'),
                'nav_final_error_m': r.get('nav_final_error_m'),
                'nav_duration_s': r.get('nav_duration_s'),
                'goals': len(r.get('navegacao') or []),
            }
            for r in runs
            if r.get('navegacao')
        ],
        'ambiente': (runs[-1].get('ambiente') if runs else {}),
    }


def write_reports(
    runs: Optional[List[Dict[str, Any]]] = None,
    metrics_dir: Optional[Path] = None,
) -> Dict[str, Path]:
    """Escreve ``metrics_report.md`` e ``metrics_data.json``.

    Returns:
        Dict com caminhos ``md`` e ``json``.
    """
    metrics_dir = metrics_dir or default_metrics_dir()
    metrics_dir.mkdir(parents=True, exist_ok=True)
    jsonl_path = metrics_dir / 'metrics_runs.jsonl'
    if runs is None:
        runs = load_runs(jsonl_path)

    md_path = metrics_dir / 'metrics_report.md'
    json_path = metrics_dir / 'metrics_data.json'

    md_path.write_text(build_report_markdown(runs), encoding='utf-8')
    json_path.write_text(
        json.dumps(build_canvas_data(runs), ensure_ascii=False, indent=2),
        encoding='utf-8',
    )
    return {'md': md_path, 'json': json_path, 'jsonl': jsonl_path}


def main() -> None:
    """Ponto de entrada CLI: regenera relatório a partir do JSONL existente."""
    paths = write_reports()
    print(f"Report: {paths['md']}")
    print(f"Data:   {paths['json']}")
    print(f"Source: {paths['jsonl']}")


if __name__ == '__main__':
    main()
