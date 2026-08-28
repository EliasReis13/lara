#!/usr/bin/env python3
"""Avalia offline o weak_label contra o holdout (sem GPU)."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from lara_nlp.metrics import score_plan
from lara_nlp.utils.build_dataset_lara import weak_label


def main() -> int:
    root = Path(__file__).resolve().parents[4]
    holdout = root / "src" / "lara_nlp" / "data" / "dataset_validacao.jsonl"
    if not holdout.is_file():
        print(f"Holdout não encontrado: {holdout}", file=sys.stderr)
        return 2

    intent_ok = 0
    exact_ok = 0
    slot_f1_sum = 0.0
    n = 0
    with holdout.open(encoding="utf-8") as handle:
        for line in handle:
            row = json.loads(line)
            instruction = row["instruction"]
            gold = json.loads(row["output_yasmin"])
            pred = weak_label(instruction, None)
            if "plans" in pred:
                pred = pred["plans"][0]
            scores = score_plan(gold, pred)
            intent_ok += scores["intent_match"]
            exact_ok += scores["exact_match"]
            slot_f1_sum += scores["slot_f1"]
            n += 1

    print(f"Holdout linhas: {n}")
    print(f"weak_label intent_match: {intent_ok/n:.1%}")
    print(f"weak_label exact_match: {exact_ok/n:.1%}")
    print(f"weak_label slot_f1: {slot_f1_sum/n:.1%}")
    out = root / "outputs" / "offline_weak_label_metrics.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(
        json.dumps({
            "intent_match": intent_ok / n,
            "exact_match": exact_ok / n,
            "slot_f1": slot_f1_sum / n,
            "n": n,
        }, indent=2),
        encoding="utf-8",
    )
    print(f"Métricas gravadas em: {out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
