"""Modulo visualizar_dataset.

Este modulo faz parte da implementacao do projeto LARA.
"""
import json
import os
from pathlib import Path

def visualizar():
    """Executa visualizar.
    
    Returns:
        Retorno da funcao, quando aplicavel.
    """
    workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
    path = str(workspace / "src" / "lara_nlp" / "data" / "dataset_robocup_bill.jsonl")
    if not os.path.exists(path):
        print("Arquivo não encontrado!")
        return

    with open(path, "r", encoding="utf-8") as f:
        linhas = f.readlines()
        
    print(f"--- Dataset do BILL: {len(linhas)} exemplos encontrados ---\n")
    
    # Mostra apenas o último para validação
    ultimo = json.loads(linhas[-1])
    print(f"📌 COMANDO: {ultimo['instruction']}")
    print(f"\n🤖 LÓGICA YASMIN (FSM):")
    print(json.dumps(json.loads(ultimo['output_yasmin']), indent=2))
    print(f"\n🌳 LÓGICA BEHAVIOR TREE:")
    print(json.dumps(json.loads(ultimo['output_bt']), indent=2))

if __name__ == "__main__":
    visualizar()