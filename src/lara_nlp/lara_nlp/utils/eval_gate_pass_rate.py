#!/usr/bin/env python3
"""Avalia taxa de passagem no Validation Gate (offline, sem ROS).

Carrega um checkpoint LoRA, interpreta cada comando de um ficheiro .txt
com o mesmo prompt de produção, aplica
:func:`complete_perception_slots` e mede quantos planos passam em
:func:`_validate_completeness`.

Uso::

    python3 -m lara_nlp.utils.eval_gate_pass_rate \\
        --model models/lara_lora_v3 \\
        --commands src/lara_nlp/data/comandos_validacao.txt \\
        --limit 30 \\
        --report outputs/eval_gate_v3.md

Recorte dos 501 rejeitados da E3 (sem ``--limit``)::

    python3 -m lara_nlp.utils.eval_gate_pass_rate \\
        --model models/lara_lora_v3 \\
        --commands src/lara_nlp/data/comandos_e3_rejeitados.txt \\
        --report outputs/eval_gate_e3_rejeitados_v3.md
"""
from __future__ import annotations

import argparse
import json
import os
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence

import torch
from unsloth import FastLanguageModel

from lara_nlp.entity_extraction import (
    PERSON_TOKEN,
    complete_perception_slots,
    load_vocabulary,
)
from lara_nlp.hardware_profile import MAX_SEQ_LENGTH, apply_hardware_limits
from lara_nlp.orchestration import _validate_completeness
from lara_nlp.prompt import (
    build_prompt,
    extract_json_block,
    set_world_context,
    split_response,
    truncate_inputs_keep_suffix,
)
from lara_nlp.robocup_competition_context import (
    build_competition_context,
    build_llm_world_context_text,
)
from lara_nlp.schema import to_strict_plan
from lara_nlp.intent_refinement import refine_intent


def _workspace() -> Path:
    return Path(os.environ.get("LARA_WORKSPACE", "/root/lara")).resolve()


def _load_commands(path: Path, limit: Optional[int]) -> List[str]:
    cmds: List[str] = []
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            cmds.append(line)
            if limit is not None and len(cmds) >= limit:
                break
    return cmds


def _interpret_one(
    model: Any,
    tokenizer: Any,
    command: str,
    vocab: Dict[str, Any],
    max_new_tokens: int = 160,
) -> Dict[str, Any]:
    prompt = build_prompt(command)
    max_input_tokens = max(256, MAX_SEQ_LENGTH - max_new_tokens)
    raw_inputs = tokenizer([prompt], return_tensors="pt")
    clipped = truncate_inputs_keep_suffix(raw_inputs, max_input_tokens)
    inputs = {k: v.to("cuda") for k, v in clipped.items()}
    with torch.no_grad():
        outputs = model.generate(
            **inputs,
            max_new_tokens=max_new_tokens,
            do_sample=False,
            use_cache=True,
        )
    decoded = tokenizer.batch_decode(outputs)[0]
    response = split_response(decoded)
    block = extract_json_block(response)
    if block is None:
        return {
            "command": command,
            "ok_parse": False,
            "ok_gate": False,
            "intent": None,
            "plan": None,
            "violations": [{"rule": "parse", "missing": ["json"]}],
            "rules": [],
        }
    raw = json.loads(block)
    plan = to_strict_plan(raw)
    refined, _rule = refine_intent(command, plan["intent"], plan)
    plan["intent"] = refined
    plan, slot_rules = complete_perception_slots(command, plan, vocab)
    if plan.get("intent") in ("ESCORT", "ANSWER_QUESTION") and not plan.get(
        "target_person"
    ):
        plan = {**plan, "target_person": PERSON_TOKEN}
        slot_rules = list(slot_rules) + ["escort_generic_person_min"]
    violations = _validate_completeness(plan["intent"], {
        "source_location": plan.get("source_location"),
        "destination_location": plan.get("destination_location"),
        "target_person": plan.get("target_person"),
        "target_object": plan.get("target_object"),
    })
    return {
        "command": command,
        "ok_parse": True,
        "ok_gate": not violations,
        "intent": plan["intent"],
        "plan": plan,
        "violations": violations,
        "rules": slot_rules,
    }


def main(argv: Optional[Sequence[str]] = None) -> int:
    apply_hardware_limits()
    ws = _workspace()
    parser = argparse.ArgumentParser(description="Gate pass-rate offline.")
    parser.add_argument(
        "--model",
        type=Path,
        default=ws / "models" / "lara_lora_v3",
    )
    parser.add_argument(
        "--commands",
        type=Path,
        default=ws / "src" / "lara_nlp" / "data" / "comandos_validacao.txt",
    )
    parser.add_argument("--limit", type=int, default=30)
    parser.add_argument(
        "--report",
        type=Path,
        default=ws / "outputs" / "eval_gate_v3.md",
    )
    args = parser.parse_args(argv)

    data_dir = ws / "src" / "lara_nlp" / "data"
    ctx = build_competition_context(
        names_file=str(data_dir / "names" / "names.md"),
        rooms_file=str(data_dir / "maps" / "room_names.md"),
        locations_file=str(data_dir / "maps" / "location_names.md"),
        objects_file=str(data_dir / "objects" / "objects.md"),
    )
    set_world_context(build_llm_world_context_text(ctx))
    vocab = load_vocabulary(ws)

    print(f"Carregando {args.model} ...")
    model, tokenizer = FastLanguageModel.from_pretrained(
        model_name=str(args.model),
        max_seq_length=MAX_SEQ_LENGTH,
        load_in_4bit=True,
    )
    FastLanguageModel.for_inference(model)

    commands = _load_commands(args.commands, args.limit)
    print(f"Avaliando {len(commands)} comandos...")
    rows: List[Dict[str, Any]] = []
    t0 = time.time()
    for i, cmd in enumerate(commands, 1):
        row = _interpret_one(model, tokenizer, cmd, vocab)
        rows.append(row)
        mark = "OK" if row["ok_gate"] else "FAIL"
        print(f"[{i}/{len(commands)}] {mark} intent={row['intent']} | {cmd[:70]}")
    elapsed = time.time() - t0

    n = len(rows)
    gate_ok = sum(1 for r in rows if r["ok_gate"])
    parse_ok = sum(1 for r in rows if r["ok_parse"])
    by_intent = Counter(r["intent"] for r in rows if r["intent"])
    fail_intent = Counter(
        r["intent"] for r in rows if r["intent"] and not r["ok_gate"]
    )

    lines = [
        "# Avaliação offline — taxa de passagem no Validation Gate",
        "",
        f"- Modelo: `{args.model}`",
        f"- Comandos: `{args.commands}` (n={n})",
        f"- Tempo: {elapsed:.1f}s ({elapsed/max(n,1):.2f}s/cmd)",
        f"- Parse OK: **{parse_ok}/{n}** ({parse_ok/n:.1%})",
        f"- Gate OK: **{gate_ok}/{n}** ({gate_ok/n:.1%})",
        "",
        "## Intents gerados",
        "",
        "| Intent | N | Falhas no gate |",
        "|---|---:|---:|",
    ]
    for intent, count in sorted(by_intent.items()):
        lines.append(f"| `{intent}` | {count} | {fail_intent.get(intent, 0)} |")

    lines.extend(["", "## Falhas", ""])
    for r in rows:
        if r["ok_gate"]:
            continue
        lines.append(f"- `{r['intent']}` — {r['command']}")
        lines.append(f"  - plan: `{json.dumps(r['plan'], ensure_ascii=False)}`")
        lines.append(f"  - violations: `{r['violations']}`")

    args.report.parent.mkdir(parents=True, exist_ok=True)
    args.report.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(
        f"Gate OK={gate_ok}/{n} ({gate_ok/n:.1%})  "
        f"relatório={args.report}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
