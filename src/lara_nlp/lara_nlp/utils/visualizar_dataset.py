"""Imprime o último exemplo de ``dataset_robocup_bill.jsonl`` formatado.

Útil para inspecionar rapidamente instruction, gabarito YASMIN e BT após
geração ou limpeza.

Environment:
    LARA_WORKSPACE: Raiz do workspace (default ``/root/lara``).
"""
import json
import os
from pathlib import Path


def visualizar() -> None:
    """Mostra contagem total e o último registro com JSONs indentados.

    Se o arquivo não existir ou faltar chave obrigatória, imprime aviso e
    retorna sem levantar exceção.
    """
    workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
    path = str(
        workspace / "src" / "lara_nlp" / "data" / "dataset_robocup_bill.jsonl")
    if not os.path.exists(path):
        print("Arquivo não encontrado!")
        return

    with open(path, "r", encoding="utf-8") as f:
        linhas = f.readlines()

    print(f"--- Dataset do BILL: {len(linhas)} exemplos encontrados ---\n")

    ultimo = json.loads(linhas[-1])
    print(f"📌 COMANDO: {ultimo.get('instruction', '(sem instruction)')}")

    yas_raw = ultimo.get("output_yasmin")
    bt_raw = ultimo.get("output_bt")
    if yas_raw is None:
        print("\n⚠️ Campo output_yasmin ausente.")
        return
    print("\n🤖 LÓGICA YASMIN (FSM):")
    try:
        print(json.dumps(json.loads(yas_raw), indent=2))
    except (json.JSONDecodeError, TypeError):
        print(yas_raw)

    if bt_raw is None:
        print("\n⚠️ Campo output_bt ausente.")
        return
    print("\n🌳 LÓGICA BEHAVIOR TREE:")
    try:
        print(json.dumps(json.loads(bt_raw), indent=2))
    except (json.JSONDecodeError, TypeError):
        print(bt_raw)


if __name__ == "__main__":
    visualizar()
