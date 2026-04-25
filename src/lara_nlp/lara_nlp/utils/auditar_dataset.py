"""Auditoria estrutural de ``dataset_robocup_bill.jsonl`` (chaves e JSON por linha).

Conta linhas íntegras para treino e falhas de sintaxe ou schema mínimo.

Environment:
    LARA_WORKSPACE: Raiz do workspace (default ``/root/lara``).
"""
import json
import os
from pathlib import Path


def main() -> None:
    """Lê o dataset, valida chaves obrigatórias e imprime estatísticas."""
    workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
    caminho = str(
        workspace / "src" / "lara_nlp" / "data" / "dataset_robocup_bill.jsonl")
    linhas_validas = 0
    erros = 0
    total_linhas = 0

    print(f"\n🧐 Auditando dataset do BILL: {caminho}")

    try:
        with open(caminho, 'r', encoding="utf-8") as f:
            for i, linha in enumerate(f, 1):
                total_linhas = i
                if not linha.strip():
                    continue
                try:
                    data = json.loads(linha)
                    if all(
                            k in data
                            for k in ("instruction", "output_yasmin", "output_bt")):
                        linhas_validas += 1
                    else:
                        print(
                            f"⚠️ Linha {i}: JSON válido, mas faltam chaves obrigatórias.")
                        erros += 1
                except json.JSONDecodeError as e:
                    print(f"❌ Erro de sintaxe na linha {i}: {e}")
                    erros += 1

        print("-" * 40)
        print(f"✅ Exemplos íntegros para o treino: {linhas_validas}")
        print(f"⚠️ Exemplos com problemas: {erros}")
        print(f"📊 Total de linhas processadas: {total_linhas}")
        print("-" * 40)

        if erros == 0 and linhas_validas >= 45:
            print("🚀 STATUS: PRONTO PARA O TREINAMENTO V2!")
        else:
            print("🚧 STATUS: REVISÃO NECESSÁRIA ANTES DO TREINO.")

    except FileNotFoundError:
        print(f"❌ Erro: O arquivo {caminho} não foi encontrado!")


if __name__ == "__main__":
    main()
