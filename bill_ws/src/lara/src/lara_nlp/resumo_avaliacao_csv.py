"""Resumo numérico do CSV do avaliador (sem matplotlib).

Imprime taxa de JSON válido, ``sucesso_planejamento``, timeouts e estatísticas
de latência; opcionalmente grava um ficheiro de texto em ``outputs/``.

Uso::

    python3 src/lara_nlp/resumo_avaliacao_csv.py
    python3 src/lara_nlp/resumo_avaliacao_csv.py --csv outputs/resultados_validacao.csv

Environment:
    LARA_WORKSPACE: Raiz do workspace (opcional).
    LARA_ANALISE_CSV: Nome do CSV em ``outputs/`` (mesma convenção de
        ``analisar_resultados.py`` se ``--csv`` for omitido).
"""
from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

import pandas as pd


def _workspace() -> Path:
    if os.environ.get("LARA_WORKSPACE"):
        return Path(os.environ["LARA_WORKSPACE"])
    if Path("/root/lara").exists():
        return Path("/root/lara")
    return Path(__file__).resolve().parents[2]


def _default_csv(workspace: Path) -> Path:
    name = os.environ.get("LARA_ANALISE_CSV", "").strip()
    out = workspace / "outputs"
    if name:
        return out / Path(name).name
    v = out / "resultados_validacao.csv"
    if v.is_file():
        return v
    return out / "resultados_tcc_lara.csv"


def _json_valid(s: str) -> bool:
    if s == "TIMEOUT" or not isinstance(s, str):
        return False
    try:
        json.loads(s)
        return True
    except (json.JSONDecodeError, TypeError, ValueError):
        return False


def main() -> None:
    p = argparse.ArgumentParser(description="Resumo estatístico do CSV do avaliador.")
    p.add_argument(
        "--csv",
        type=Path,
        default=None,
        help="Caminho do CSV (default: LARA_ANALISE_CSV ou validacao/tcc).",
    )
    p.add_argument(
        "--out-txt",
        type=Path,
        default=None,
        help="Se definido, grava o mesmo resumo neste ficheiro.",
    )
    args = p.parse_args()
    ws = _workspace()
    csv_path = args.csv.resolve() if args.csv else _default_csv(ws)

    if not csv_path.is_file():
        print(f"Erro: CSV não encontrado: {csv_path}", file=sys.stderr)
        sys.exit(1)

    df = pd.read_csv(csv_path)
    n = len(df)
    timeouts = (df["json_gerado"] == "TIMEOUT").sum() if "json_gerado" in df.columns else 0
    json_ok = df["json_gerado"].apply(_json_valid).sum() if "json_gerado" in df.columns else 0
    sp = (
        float(df["sucesso_planejamento"].mean())
        if n and "sucesso_planejamento" in df.columns
        else float("nan"))
    lat = df["latencia_ms"] if "latencia_ms" in df.columns else pd.Series(dtype=float)
    if "json_gerado" in df.columns:
        lat_no_timeout = lat[df["json_gerado"] != "TIMEOUT"]
    else:
        lat_no_timeout = lat

    lines = [
        f"CSV: {csv_path}",
        f"Linhas: {n}",
        f"Timeouts: {int(timeouts)} ({100 * timeouts / n:.1f}%)" if n else "Timeouts: 0",
        f"JSON gerado válido (parse): {int(json_ok)} ({100 * json_ok / n:.1f}%)" if n else "",
    ]
    if n and "sucesso_planejamento" in df.columns:
        lines.append(f"Media sucesso_planejamento: {sp:.3f}")
    if len(lat_no_timeout) > 0:
        lines.append(
            f"Latencia_ms (sem timeout): p50={float(lat_no_timeout.median()):.2f} "
            f"p95={float(lat_no_timeout.quantile(0.95)):.2f} "
            f"media={float(lat_no_timeout.mean()):.2f}"
        )
    else:
        lines.append("Latencia_ms: n/d")
    if n and "match_gabarito" in df.columns:
        mg = df["match_gabarito"]
        labelled = mg[(mg == 0) | (mg == 1)]
        if len(labelled) > 0:
            acc = float((mg == 1).sum()) / len(labelled)
            lines.append(
                f"match_gabarito (gabarito nao vazio): acertos={int((mg == 1).sum())} "
                f"total={len(labelled)} taxa={100 * acc:.1f}%"
            )
        else:
            lines.append("match_gabarito: sem linhas com gabarito (esperado vazio)")
    text = "\n".join(lines)
    print(text)

    if args.out_txt:
        args.out_txt.parent.mkdir(parents=True, exist_ok=True)
        args.out_txt.write_text(text + "\n", encoding="utf-8")
        print(f"Resumo escrito em: {args.out_txt.resolve()}")
    else:
        tag = csv_path.stem.replace("resultados_", "") or "run"
        default_txt = ws / "outputs" / f"resumo_{tag}.txt"
        default_txt.parent.mkdir(parents=True, exist_ok=True)
        default_txt.write_text(text + "\n", encoding="utf-8")
        print(f"Resumo escrito em: {default_txt.resolve()}")


if __name__ == "__main__":
    main()
