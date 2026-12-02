#!/usr/bin/env python3
"""Exporta comandos com ``lara_pipeline_ok=false`` da bateria E3 para .txt.

Uso (cwd = workspace LARA, tipicamente ``/root/lara``)::

    python3 -m lara_nlp.utils.export_e3_rejeitados
    python3 -m lara_nlp.utils.export_e3_rejeitados \\
        --metrics outputs/baterias/fisica_1000/metrics/metrics_data.json \\
        --out src/lara_nlp/data/comandos_e3_rejeitados.txt
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Optional, Sequence


def _workspace() -> Path:
    env = os.environ.get("LARA_WORKSPACE", "").strip()
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parents[4]


def export_rejeitados(metrics_path: Path, out_path: Path) -> int:
    """Escreve um comando por linha; devolve a quantidade exportada."""
    data = json.loads(metrics_path.read_text(encoding="utf-8"))
    runs = data.get("runs") or []
    cmds = []
    for run in runs:
        if run.get("lara_pipeline_ok"):
            continue
        cmd = (run.get("comando") or "").strip()
        if cmd:
            cmds.append(cmd)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(cmds) + ("\n" if cmds else ""), encoding="utf-8")
    return len(cmds)


def main(argv: Optional[Sequence[str]] = None) -> int:
    ws = _workspace()
    parser = argparse.ArgumentParser(
        description="Exporta comandos rejeitados da E3 (lara_pipeline_ok=false).",
    )
    parser.add_argument(
        "--metrics",
        type=Path,
        default=ws / "outputs" / "baterias" / "fisica_1000" / "metrics" / "metrics_data.json",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=ws / "src" / "lara_nlp" / "data" / "comandos_e3_rejeitados.txt",
    )
    args = parser.parse_args(argv)

    if not args.metrics.is_file():
        print(f"metrics não encontrado: {args.metrics}", file=sys.stderr)
        return 2

    n = export_rejeitados(args.metrics, args.out)
    print(f"{n} comandos -> {args.out}")
    print()
    print("# Reinterpretar com LoRA v3 + fallback + Validation Gate (GPU):")
    print("python3 -m lara_nlp.utils.eval_gate_pass_rate \\")
    print("  --model models/lara_lora_v3 \\")
    print(f"  --commands {args.out} \\")
    print("  --report outputs/eval_gate_e3_rejeitados_v3.md")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
