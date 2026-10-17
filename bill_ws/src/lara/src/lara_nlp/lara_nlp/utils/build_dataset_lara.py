#!/usr/bin/env python3
"""Gera ``dataset_lara.jsonl`` por supervisão fraca, excluindo o holdout.

Lê as baterias de comandos (por defeito ``dataset_robocup_novo.jsonl``),
descarta qualquer ``instruction`` presente em ``dataset_validacao.jsonl``
(para não vazar o conjunto de teste) e preenche ``output_yasmin``:

* se a linha já tiver um plano estrito válido, ele é apenas normalizado;
* caso contrário, um rotulador por palavras-chave +
  :func:`lara_nlp.intent_refinement.refine_intent` produz o intent, e as
  entidades ficam ``null`` (supervisão fraca só no rótulo da ação).

O JSON gerado usa o mesmo schema de :mod:`lara_nlp.schema` e o mesmo
prompt de :mod:`lara_nlp.prompt` que a inferência, para o SFT ver em
treino exatamente o formato de produção.

Uso (na raiz do workspace)::

    python3 -m lara_nlp.utils.build_dataset_lara
    python3 -m lara_nlp.utils.build_dataset_lara --dry-run
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Set, Tuple

from lara_nlp.entity_extraction import (
    build_compound_plans,
    build_plan_from_command,
    load_vocabulary,
)
from lara_nlp.intent_refinement import refine_intent
from lara_nlp.schema import ALLOWED_INTENTS, to_strict_plan

#: Regras físicas em ordem; em comandos compostos GPSR a **última** que
#: casar vence ("look for X then give it to Y" -> BRING, não FIND).
_PHYSICAL_RULES: Tuple[Tuple[str, str], ...] = (
    (r"\b(follow|escort|guide|accompany|lead)\b", "ESCORT"),
    (r"\b(bring|give|deliver|hand(?:\s+over)?|put(?:\s+it)?)\b", "BRING"),
    (r"\b(grasp|pick(?:\s+up)?|grab|fetch|take)\b", "GRASP"),
    (r"\b(navigate|go\s+to|move\s+to)\b", "NAVIGATE"),
    (r"\b(find|look\s+for|locate|search|meet|identify)\b", "FIND"),
    (r"\b(greet|salute|introduce)\b", "INTERACT"),
)

_PHYSICAL_INTENTS = frozenset({
    "NAVIGATE", "BRING", "ESCORT", "GRASP",
})


def _workspace(cli_value: Optional[str] = None) -> Path:
    """Resolve a raiz do workspace a partir do CLI, do env ou deste ficheiro."""
    if cli_value:
        return Path(cli_value).resolve()
    import os
    env = os.environ.get("LARA_WORKSPACE", "").strip()
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parents[4]


def _load_instructions(path: Path) -> Set[str]:
    """Conjunto de ``instruction`` (strip) de um JSONL."""
    found: Set[str] = set()
    if not path.is_file():
        return found
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            inst = str(obj.get("instruction", "")).strip()
            if inst:
                found.add(inst)
    return found


def _iter_source_rows(path: Path) -> Iterable[Dict[str, Any]]:
    """Percorre linhas JSONL de uma bateria de origem."""
    if not path.is_file():
        return
    with path.open(encoding="utf-8") as handle:
        for line in handle:
            line = line.strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(obj, dict) and obj.get("instruction"):
                yield obj


def _existing_plan(raw: Any) -> Optional[Dict[str, Any]]:
    """Devolve um plano estrito se ``raw`` já tiver intent canónico."""
    parsed: Any = raw
    if isinstance(raw, str):
        text = raw.strip()
        if not text or text == "{}":
            return None
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return None
    if not isinstance(parsed, dict):
        return None
    plan = to_strict_plan(parsed)
    if plan.get("intent") in ALLOWED_INTENTS and parsed.get("intent"):
        return plan
    return None


def classify_intent(command: str) -> str:
    """Rotula o intent por palavras-chave + refinamento simbólico.

    Palavras de ação física são varridas na ordem de
    :data:`_PHYSICAL_RULES`; o último casamento prevalece. O resultado
    passa por :func:`refine_intent` apenas quando ainda é ``FIND`` ou
    ``INTERACT``.
    """
    last = "INTERACT"
    last_pos = -1
    for pattern, intent in _PHYSICAL_RULES:
        for match in re.finditer(pattern, command, flags=re.IGNORECASE):
            if match.start() >= last_pos:
                last_pos = match.start()
                last = intent
    refined, _rule = refine_intent(command, last, {})
    if last in _PHYSICAL_INTENTS:
        return last
    return refined


def weak_label(command: str, existing: Any = None) -> Dict[str, Any]:
    """Produz um plano estrito para ``command``.

    Args:
        command: Instrução em linguagem natural.
        existing: Valor cru de ``output_yasmin``, se houver.

    Returns:
        Plano com as cinco chaves de :mod:`lara_nlp.schema`, ou envelope
        ``plans`` quando o comando é composto.
    """
    reused = _existing_plan(existing)
    if reused is not None:
        return reused

    vocab = load_vocabulary()
    compound = build_compound_plans(command, classify_intent, vocab)
    if compound is not None:
        primary = compound[0]
        out = {key: primary[key] for key in primary}
        out["plans"] = compound
        return out

    intent = classify_intent(command)
    return build_plan_from_command(command, intent, vocab)


def _serialize_plan(plan: Dict[str, Any]) -> str:
    """Serializa plano simples ou composto para ``output_yasmin``."""
    if "plans" in plan and isinstance(plan.get("plans"), list):
        return json.dumps({"plans": plan["plans"]}, ensure_ascii=False)
    keys = (
        "intent", "source_location", "destination_location",
        "target_person", "target_object",
    )
    return json.dumps({k: plan[k] for k in keys}, ensure_ascii=False)


def build_rows(
    sources: Sequence[Path],
    holdout: Set[str],
) -> List[Dict[str, str]]:
    """Monta as linhas de treino a partir das baterias, sem leakage.

    Args:
        sources: JSONLs de origem.
        holdout: Instruções do conjunto de validação a excluir.

    Returns:
        Lista de ``{"instruction", "output_yasmin"}`` prontas para gravar.
    """
    seen: Set[str] = set()
    rows: List[Dict[str, str]] = []
    for source in sources:
        for obj in _iter_source_rows(source):
            instruction = str(obj.get("instruction", "")).strip()
            if not instruction or instruction in holdout or instruction in seen:
                continue
            seen.add(instruction)
            plan = weak_label(instruction, obj.get("output_yasmin"))
            rows.append({
                "instruction": instruction,
                "output_yasmin": _serialize_plan(plan),
            })
    return rows


def main(argv: Optional[Sequence[str]] = None) -> int:
    """Ponto de entrada CLI. Devolve 0 em sucesso, 2 se o holdout faltar."""
    parser = argparse.ArgumentParser(
        description="Gera dataset_lara.jsonl sem vazar o holdout de validação.",
    )
    parser.add_argument(
        "--workspace",
        default=None,
        help="Raiz do workspace (default: LARA_WORKSPACE ou detecção).",
    )
    parser.add_argument(
        "--holdout",
        type=Path,
        default=None,
        help="JSONL de validação a excluir (default: data/dataset_validacao.jsonl).",
    )
    parser.add_argument(
        "--source",
        type=Path,
        action="append",
        default=None,
        help="JSONL de origem (repetível). Default: dataset_robocup_novo.jsonl.",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=None,
        help="Destino (default: data/dataset_lara.jsonl).",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Não grava o ficheiro; só imprime o resumo.",
    )
    args = parser.parse_args(argv)

    workspace = _workspace(args.workspace)
    data_dir = workspace / "src" / "lara_nlp" / "data"
    holdout_path = args.holdout or (data_dir / "dataset_validacao.jsonl")
    sources = args.source or [data_dir / "dataset_robocup_novo.jsonl"]
    output = args.output or (data_dir / "dataset_lara.jsonl")

    if not holdout_path.is_file():
        print(f"Erro: holdout não encontrado: {holdout_path}", file=sys.stderr)
        return 2

    holdout = _load_instructions(holdout_path)
    rows = build_rows(sources, holdout)
    if not rows:
        print("Aviso: nenhuma linha de treino gerada.", file=sys.stderr)
        return 1

    filled = 0
    for r in rows:
        p = json.loads(r["output_yasmin"])
        plans = p.get("plans", [p])
        for sub in plans:
            if any(sub.get(k) for k in (
                "source_location", "destination_location",
                "target_person", "target_object",
            )):
                filled += 1
                break

    if not args.dry_run:
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("w", encoding="utf-8") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False) + "\n")

    print(
        f"{'Dry-run: ' if args.dry_run else ''}"
        f"{len(rows)} exemplos "
        f"({filled}/{len(rows)} com ≥1 entidade; "
        f"holdout excluído: {len(holdout)}). "
        f"Saída: {output}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
