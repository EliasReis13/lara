#!/usr/bin/env python3
"""Mede quantas rejeições do E3 o fallback simbólico recuperaria.

Lê ``metrics_data.json`` de uma bateria, filtra runs com
``status == REJECTED`` e violações do Validation Gate, reaplica
:func:`lara_nlp.entity_extraction.complete_perception_slots` sobre o
plano registado e revalida com
:func:`lara_nlp.orchestration._validate_completeness`.

Uso (cwd = ``src/lara_nlp``)::

    python3 -m lara_nlp.utils.measure_fallback_recovery
    python3 -m lara_nlp.utils.measure_fallback_recovery \\
        --metrics ../../outputs/baterias/fisica_1000/metrics/metrics_data.json \\
        --report ../../outputs/fallback_recovery_e3.md
"""
from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

from lara_nlp.entity_extraction import (
    PERSON_TOKEN,
    complete_perception_slots,
    load_vocabulary,
)
from lara_nlp.orchestration import _validate_completeness


def _workspace() -> Path:
    import os
    env = os.environ.get("LARA_WORKSPACE", "").strip()
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parents[4]


def _plan_from_run(run: Dict[str, Any]) -> Dict[str, Any]:
    return {
        "intent": run.get("intent"),
        "source_location": run.get("source_location"),
        "destination_location": run.get("destination_location"),
        "target_person": run.get("target_person"),
        "target_object": run.get("target_object"),
    }


def _ensure_escort_generic(plan: Dict[str, Any]) -> Dict[str, Any]:
    """Espelha a garantia mínima de ``weak_label`` para ESCORT/ANSWER."""
    intent = plan.get("intent")
    if intent in ("ESCORT", "ANSWER_QUESTION") and not plan.get("target_person"):
        return {**plan, "target_person": PERSON_TOKEN}
    return plan


def measure(
    metrics_path: Path,
    apply_generic: bool = True,
) -> Dict[str, Any]:
    """Calcula recuperação do fallback sobre runs REJECTED."""
    data = json.loads(metrics_path.read_text(encoding="utf-8"))
    runs = data.get("runs") or []
    rejected = [
        r for r in runs
        if r.get("status") == "REJECTED" and r.get("violations")
    ]
    vocab = load_vocabulary(_workspace())

    recovered = 0
    still_fail = 0
    by_intent_before: Counter = Counter()
    by_intent_recovered: Counter = Counter()
    by_rule: Counter = Counter()
    examples: List[Dict[str, Any]] = []

    for run in rejected:
        intent = run.get("intent") or "?"
        by_intent_before[intent] += 1
        command = run.get("comando") or ""
        plan = _plan_from_run(run)
        filled, rules = complete_perception_slots(command, plan, vocab)
        if apply_generic:
            filled = _ensure_escort_generic(filled)
            if filled.get("target_person") == PERSON_TOKEN and "target_person" not in (
                plan.get("target_person"),
            ):
                if "escort_generic_person" not in rules and intent == "ESCORT":
                    rules = list(rules) + ["escort_generic_person_min"]
                elif intent == "ANSWER_QUESTION" and "answer_generic_person" not in rules:
                    rules = list(rules) + ["answer_generic_person_min"]

        violations = _validate_completeness(intent, {
            "source_location": filled.get("source_location"),
            "destination_location": filled.get("destination_location"),
            "target_person": filled.get("target_person"),
            "target_object": filled.get("target_object"),
        })
        for rule in rules:
            by_rule[rule] += 1

        if not violations:
            recovered += 1
            by_intent_recovered[intent] += 1
            if len(examples) < 12:
                examples.append({
                    "comando": command,
                    "intent": intent,
                    "antes": plan,
                    "depois": filled,
                    "rules": rules,
                })
        else:
            still_fail += 1

    total = len(rejected)
    return {
        "total_runs": len(runs),
        "rejected": total,
        "recovered": recovered,
        "still_fail": still_fail,
        "recovery_rate": (recovered / total) if total else 0.0,
        "by_intent_before": dict(by_intent_before),
        "by_intent_recovered": dict(by_intent_recovered),
        "by_rule": dict(by_rule),
        "examples": examples,
    }


def _render_md(result: Dict[str, Any], metrics_path: Path) -> str:
    lines = [
        "# Recuperação offline do fallback simbólico (E3)",
        "",
        f"Fonte: `{metrics_path}`",
        "",
        f"- Runs totais: **{result['total_runs']}**",
        f"- Rejeitados (com violations): **{result['rejected']}**",
        f"- Recuperados pelo fallback: **{result['recovered']}** "
        f"({result['recovery_rate']:.1%})",
        f"- Ainda rejeitados: **{result['still_fail']}**",
        "",
        "## Por intent",
        "",
        "| Intent | Rejeitados | Recuperados | Taxa |",
        "|---|---:|---:|---:|",
    ]
    intents = sorted(
        set(result["by_intent_before"]) | set(result["by_intent_recovered"])
    )
    for intent in intents:
        before = result["by_intent_before"].get(intent, 0)
        rec = result["by_intent_recovered"].get(intent, 0)
        rate = (rec / before) if before else 0.0
        lines.append(f"| `{intent}` | {before} | {rec} | {rate:.0%} |")

    lines.extend(["", "## Regras aplicadas", ""])
    for rule, n in sorted(result["by_rule"].items(), key=lambda x: -x[1]):
        lines.append(f"- `{rule}`: {n}")

    lines.extend(["", "## Exemplos recuperados", ""])
    for ex in result["examples"]:
        lines.append(f"**`{ex['intent']}`** — {ex['comando']}")
        lines.append("```")
        lines.append(f"antes:  {json.dumps(ex['antes'], ensure_ascii=False)}")
        lines.append(f"depois: {json.dumps(ex['depois'], ensure_ascii=False)}")
        lines.append(f"rules:  {ex['rules']}")
        lines.append("```")
        lines.append("")
    return "\n".join(lines) + "\n"


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = argparse.ArgumentParser(
        description="Mede recuperação do fallback sobre rejeições do E3.",
    )
    default_metrics = (
        _workspace()
        / "outputs"
        / "baterias"
        / "fisica_1000"
        / "metrics"
        / "metrics_data.json"
    )
    parser.add_argument("--metrics", type=Path, default=default_metrics)
    parser.add_argument(
        "--report",
        type=Path,
        default=None,
        help="Markdown de saída (default: outputs/fallback_recovery_e3.md).",
    )
    parser.add_argument(
        "--no-generic",
        action="store_true",
        help="Não aplicar PERSON_TOKEN mínimo em ESCORT/ANSWER.",
    )
    args = parser.parse_args(argv)

    if not args.metrics.is_file():
        print(f"metrics não encontrado: {args.metrics}", file=sys.stderr)
        return 2

    result = measure(args.metrics, apply_generic=not args.no_generic)
    report_path = args.report or (_workspace() / "outputs" / "fallback_recovery_e3.md")
    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(_render_md(result, args.metrics), encoding="utf-8")

    print(
        f"Rejeitados={result['rejected']}  "
        f"recuperados={result['recovered']}  "
        f"({result['recovery_rate']:.1%})  "
        f"ainda={result['still_fail']}"
    )
    print(f"Relatório: {report_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
