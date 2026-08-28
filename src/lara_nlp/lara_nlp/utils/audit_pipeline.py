#!/usr/bin/env python3
"""Gera relatório de auditoria cruzando datasets, outputs e métricas."""
from __future__ import annotations

import csv
import json
import subprocess
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional


def _workspace() -> Path:
    import os
    env = os.environ.get("LARA_WORKSPACE", "").strip()
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parents[4]


def _load_jsonl(path: Path) -> List[Dict[str, Any]]:
    rows: List[Dict[str, Any]] = []
    if not path.is_file():
        return rows
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError:
                continue
    return rows


def _entity_fill_rate(rows: List[Dict[str, Any]]) -> Dict[str, float]:
    if not rows:
        return {"any_entity": 0.0, "all_null": 0.0}
    any_ent = 0
    all_null = 0
    for row in rows:
        out = row.get("output_yasmin", "")
        try:
            plan = json.loads(out) if isinstance(out, str) else out
        except json.JSONDecodeError:
            continue
        if isinstance(plan, dict) and "plans" in plan:
            slots = plan["plans"]
        else:
            slots = [plan]
        for p in slots:
            if not isinstance(p, dict):
                continue
            ents = [
                p.get("source_location"),
                p.get("destination_location"),
                p.get("target_person"),
                p.get("target_object"),
            ]
            if any(e is not None for e in ents):
                any_ent += 1
            if all(e is None for e in ents):
                all_null += 1
    n = len(rows)
    return {
        "any_entity": any_ent / n,
        "all_null": all_null / n,
    }


def _csv_metrics(path: Path) -> Dict[str, Any]:
    if not path.is_file():
        return {}
    with path.open(encoding="utf-8") as handle:
        rows = list(csv.DictReader(handle))
    if not rows:
        return {}
    gab = [r for r in rows if r.get("has_gabarito") == "1"]
    if not gab:
        return {"rows": len(rows)}
    def avg(col: str) -> float:
        vals = [float(r[col]) for r in gab if r.get(col)]
        return sum(vals) / len(vals) if vals else 0.0
    return {
        "rows": len(rows),
        "gabarito_rows": len(gab),
        "intent_match": avg("intent_match"),
        "exact_match": avg("exact_match"),
        "exact_match_tolerante": avg("exact_match_tolerante"),
        "slot_f1": avg("slot_f1"),
        "intent_errors": sum(1 for r in gab if r.get("intent_match") == "0"),
    }


def _run_colcon_test(workspace: Path) -> str:
    try:
        result = subprocess.run(
            ["colcon", "test", "--packages-select", "lara_nlp"],
            cwd=workspace,
            capture_output=True,
            text=True,
            timeout=120,
        )
        return (
            f"exit_code={result.returncode}\n"
            f"{result.stdout[-2000:]}\n{result.stderr[-1000:]}"
        )
    except (FileNotFoundError, subprocess.TimeoutExpired) as exc:
        return f"colcon test não executado: {exc}"


def generate_report(workspace: Optional[Path] = None) -> Path:
    """Escreve ``outputs/auditoria_lara_2026.md`` e devolve o caminho."""
    root = workspace or _workspace()
    data = root / "src" / "lara_nlp" / "data"
    outputs = root / "outputs"
    outputs.mkdir(parents=True, exist_ok=True)
    out_path = outputs / "auditoria_lara_2026.md"

    train_rows = _load_jsonl(data / "dataset_lara.jsonl")
    holdout_rows = _load_jsonl(data / "dataset_validacao.jsonl")
    robocup_rows = _load_jsonl(data / "dataset_robocup_novo.jsonl")

    train_fill = _entity_fill_rate(train_rows)
    holdout_fill = _entity_fill_rate(holdout_rows)
    csv_metrics = _csv_metrics(outputs / "resultados_validacao.csv")

    intent_dist = Counter()
    for row in holdout_rows:
        try:
            plan = json.loads(row.get("output_yasmin", "{}"))
            intent_dist[plan.get("intent", "?")] += 1
        except json.JSONDecodeError:
            pass

    leakage = "não verificado"
    try:
        proc = subprocess.run(
            [
                sys.executable,
                str(root / "src" / "lara_nlp" / "verificar_validacao_sem_treino.py"),
                "--validacao", str(data / "dataset_validacao.jsonl"),
                "--treino", str(data / "dataset_lara.jsonl"),
            ],
            capture_output=True,
            text=True,
            timeout=30,
        )
        leakage = "0 overlap" if proc.returncode == 0 else proc.stdout + proc.stderr
    except Exception as exc:
        leakage = str(exc)

    lines = [
        "# Auditoria LARA — 2026",
        "",
        "## Resumo executivo",
        "",
        "| Fonte | Métrica | Valor atual |",
        "|-------|---------|-------------|",
        f"| Holdout (30) | intent_match | {csv_metrics.get('intent_match', 0):.1%} |",
        f"| Holdout (30) | exact_match | {csv_metrics.get('exact_match', 0):.1%} |",
        f"| Holdout (30) | slot_f1 | {csv_metrics.get('slot_f1', 0):.1%} |",
        f"| Treino | linhas | {len(train_rows)} |",
        f"| Treino | % com ≥1 entidade | {train_fill.get('any_entity', 0):.1%} |",
        f"| Holdout gabarito | % slots preenchidos | {holdout_fill.get('any_entity', 0):.1%} |",
        f"| RoboCup novo | linhas | {len(robocup_rows)} |",
        "",
        "## Monografia vs código atual",
        "",
        "- Tabela 3 (monografia): Exact Match 94%/90% em 100 comandos com schema legado.",
        "- Referência atual: holdout 30 com schema estrito de 9 intents.",
        "- Tabela 5 (monografia): JSON com `task`/`command` — substituído por `intent` + 4 slots.",
        "",
        "## Distribuição de intents (holdout)",
        "",
    ]
    for intent, count in sorted(intent_dist.items()):
        lines.append(f"- {intent}: {count}")
    lines.extend([
        "",
        "## Leakage treino ↔ validação",
        "",
        leakage,
        "",
        "## Gaps priorizados (P0/P1)",
        "",
        "| ID | Gap | Impacto |",
        "|----|-----|---------|",
        "| P0 | Treino sem entidades (weak_label) | slot_f1 baixo |",
        "| P0 | Contexto arena não injetado na inferência | alucinação de entidades |",
        "| P0 | BRING ignora target_person | NAVIGATE a nome de pessoa |",
        "| P1 | Comandos compostos (um JSON) | segunda missão perdida |",
        "| P1 | Gate só valida completude | intent errado passa |",
        "",
        "## Métricas detalhadas (resultados_validacao.csv)",
        "",
        json.dumps(csv_metrics, indent=2),
        "",
        "## Colcon test",
        "",
        _run_colcon_test(root),
    ])
    out_path.write_text("\n".join(lines), encoding="utf-8")
    return out_path


def main() -> int:
    path = generate_report()
    print(f"Relatório gravado em: {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
