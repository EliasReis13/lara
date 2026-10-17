"""Verifica se nenhuma instrução de validação aparece no dataset de treino.

Compara o campo ``instruction`` linha a linha entre dois JSONL (normalização:
strip). Útil para garantir que ``dataset_validacao.jsonl`` não vaze para
``dataset_robocup_novo.jsonl`` antes de avaliar ou treinar.

Uso (na raiz do workspace)::

    python3 src/lara_nlp/verificar_validacao_sem_treino.py

Ou com caminhos explícitos::

    python3 src/lara_nlp/verificar_validacao_sem_treino.py \\
        --validacao src/lara_nlp/data/dataset_validacao.jsonl \\
        --treino src/lara_nlp/data/dataset_robocup_novo.jsonl

Código de saída: ``0`` se não houver sobreposição; ``1`` se houver.
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _instrucoes_jsonl(path: Path) -> list[tuple[int, str]]:
    """Carrega (numero_linha, instruction) de um JSONL."""
    linhas: list[tuple[int, str]] = []
    with open(path, "r", encoding="utf-8") as f:
        for i, line in enumerate(f, start=1):
            line = line.strip()
            if not line:
                continue
            obj = json.loads(line)
            inst = str(obj.get("instruction", "")).strip()
            linhas.append((i, inst))
    return linhas


def main() -> None:
    base = Path(__file__).resolve().parent / "data"
    p = argparse.ArgumentParser(
        description="Garante que instruções de validação não estão no treino.",
    )
    p.add_argument(
        "--validacao",
        type=Path,
        default=base / "dataset_validacao.jsonl",
        help="JSONL de validação (default: data/dataset_validacao.jsonl).",
    )
    p.add_argument(
        "--treino",
        type=Path,
        default=base / "dataset_robocup_novo.jsonl",
        help="JSONL de treino (default: data/dataset_robocup_novo.jsonl).",
    )
    args = p.parse_args()

    val_path = args.validacao.resolve()
    treino_path = args.treino.resolve()

    if not val_path.is_file():
        print(f"Erro: arquivo de validação não encontrado: {val_path}", file=sys.stderr)
        sys.exit(2)
    if not treino_path.is_file():
        print(f"Erro: arquivo de treino não encontrado: {treino_path}", file=sys.stderr)
        sys.exit(2)

    treino_linhas = _instrucoes_jsonl(treino_path)
    treino_set = {t for _, t in treino_linhas if t}

    val_linhas = _instrucoes_jsonl(val_path)
    violacoes: list[tuple[int, str]] = [
        (n, t) for n, t in val_linhas if t and t in treino_set
    ]

    print(f"Validação: {val_path} ({len(val_linhas)} linhas)")
    print(f"Treino:    {treino_path} ({len(treino_linhas)} linhas, {len(treino_set)} instruções únicas)")

    if not violacoes:
        print("OK: nenhuma instrução de validação aparece no dataset de treino.")
        sys.exit(0)

    print(
        f"FALHA: {len(violacoes)} instrução(ões) de validação "
        "coincidem com o treino:"
    )
    for num_linha, texto in violacoes:
        print(f"  linha {num_linha}: {texto!r}")
    sys.exit(1)


if __name__ == "__main__":
    main()
