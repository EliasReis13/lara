"""Gerador legado de exemplos JSONL para RoboCup @Home via API Google Genai.

Acrescenta blocos de linhas JSONL ao dataset ``dataset_robocup_bill.jsonl``,
com retentativa em caso de cota (HTTP 429).

Environment:
    GOOGLE_API_KEY: Autenticação do cliente ``genai.Client``.
    LARA_WORKSPACE: Raiz do workspace (default ``/root/lara``).
"""

import os
import re
import time
from pathlib import Path
from google import genai

client = genai.Client(api_key=os.environ.get("GOOGLE_API_KEY"))

prompt = """Gere 10 novos comandos de robótica para a RoboCup @Home.
Siga o formato JSONL (uma linha por instrução):
{"instruction": "descrição", "output_yasmin": "código", "output_bt": "código"}
Apenas as 10 linhas puras, sem markdown."""

def gerar() -> None:
    """Chama a API até obter texto JSONL limpo e anexa ao arquivo de dataset."""
    workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
    output_path = workspace / "src" / "lara_nlp" / "data" / "dataset_robocup_bill.jsonl"
    while True:
        try:
            print("Tentando conexao com a API...")
            # Usando o flash-lite que costuma ter cota mais livre
            response = client.models.generate_content(
                model="gemini-2.0-flash-lite", 
                contents=prompt
            )
            
            texto = response.text.strip()
            texto_limpo = re.sub(r'^```(jsonl|json)?|```$', '', texto, flags=re.MULTILINE).strip()
            
            with open(output_path, "a", encoding="utf-8") as f:
                f.write("\n" + texto_limpo + "\n")
                
            print("Sucesso ao gerar exemplos.")
            break
        except Exception as e:
            if "429" in str(e):
                print("Cota temporaria atingida. Aguardando 10 segundos...")
                time.sleep(10)
            else:
                print(f"Erro inesperado: {e}")
                break

if __name__ == "__main__":
    gerar()
