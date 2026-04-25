"""Valida sintaxe JSON dos campos ``output_yasmin`` e ``output_bt`` do dataset.

Percorre todas as linhas de ``dataset_robocup_bill.jsonl`` e reporta erros de
parse por exemplo.

Environment:
    LARA_WORKSPACE: Raiz do workspace (default ``/root/lara``).
"""
import json
import os
from pathlib import Path


def testar_amostra() -> None:
    """Carrega o JSONL e verifica se cada exemplo contém JSON válido nos gabaritos."""
    workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
    caminho = str(
        workspace / "src" / "lara_nlp" / "data" / "dataset_robocup_bill.jsonl")

    if not os.path.exists(caminho):
        print("Arquivo não encontrado!")
        return

    with open(caminho, "r", encoding="utf-8") as f:
        exemplos = [json.loads(linha) for linha in f]

    print(f"--- Testando {len(exemplos)} Gabaritos do BILL ---")

    for i, ex in enumerate(exemplos):
        print(f"\n[{i + 1}] Comando: {ex['instruction']}")
        try:
            json.loads(ex['output_yasmin'])
            json.loads(ex['output_bt'])
            print("  ✅ JSONs de YASMIN e BT: Válidos!")
        except (json.JSONDecodeError, KeyError, TypeError) as e:
            print(f"  ❌ Erro no JSON do exemplo {i + 1}: {e}")


if __name__ == "__main__":
    testar_amostra()
