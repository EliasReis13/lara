"""Modulo auditar_dataset.

Este modulo faz parte da implementacao do projeto LARA.
"""
import json
import os
from pathlib import Path

workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
caminho = str(workspace / "src" / "lara_nlp" / "data" / "dataset_robocup_bill.jsonl")
linhas_validas = 0
erros = 0

print(f"\n🧐 Auditando dataset do BILL: {caminho}")

try:
    with open(caminho, 'r') as f:
        for i, linha in enumerate(f, 1):
            if not linha.strip():
                continue
            try:
                data = json.loads(linha)
                # Verifica se as chaves básicas existem (importante para o TCC)
                if all(k in data for k in ["instruction", "output_yasmin", "output_bt"]):
                    linhas_validas += 1
                else:
                    print(f"⚠️ Linha {i}: JSON válido, mas faltam chaves obrigatórias.")
                    erros += 1
            except Exception as e:
                print(f"❌ Erro de sintaxe na linha {i}: {e}")
                erros += 1

    print("-" * 40)
    print(f"✅ Exemplos íntegros para o treino: {linhas_validas}")
    print(f"⚠️ Exemplos com problemas: {erros}")
    print(f"📊 Total de linhas processadas: {i}")
    print("-" * 40)

    if erros == 0 and linhas_validas >= 45:
        print("🚀 STATUS: PRONTO PARA O TREINAMENTO V2!")
    else:
        print("🚧 STATUS: REVISÃO NECESSÁRIA ANTES DO TREINO.")

except FileNotFoundError:
    print(f"❌ Erro: O arquivo {caminho} não foi encontrado!")
