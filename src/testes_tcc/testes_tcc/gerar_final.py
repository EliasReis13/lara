import os
import re
import time
from google import genai

client = genai.Client(api_key=os.environ.get("GOOGLE_API_KEY"))

prompt = """Gere 10 novos comandos de robótica para a RoboCup @Home.
Siga o formato JSONL (uma linha por instrução):
{"instruction": "descrição", "output_yasmin": "código", "output_bt": "código"}
Apenas as 10 linhas puras, sem markdown."""

def gerar():
    while True:
        try:
            print("🛰️ Tentando conexão com a API...")
            # Usando o flash-lite que costuma ter cota mais livre
            response = client.models.generate_content(
                model="gemini-2.0-flash-lite", 
                contents=prompt
            )
            
            texto = response.text.strip()
            texto_limpo = re.sub(r'^```(jsonl|json)?|```$', '', texto, flags=re.MULTILINE).strip()
            
            with open("/root/tcc_ws/src/testes_tcc/dataset_robocup_bill.jsonl", "a") as f:
                f.write("\n" + texto_limpo + "\n")
                
            print("✅ SUCESSO! O BILL completou os 50 exemplos.")
            break
        except Exception as e:
            if "429" in str(e):
                print("⚠️ Cota temporária atingida. Aguardando 10 segundos para o resfriamento...")
                time.sleep(10)
            else:
                print(f"❌ Erro inesperado: {e}")
                break

if __name__ == "__main__":
    gerar()
