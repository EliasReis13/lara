"""Benchmark legado: comandos fixos traduzidos para JSON YASMIN e BT via Gemini.

Imprime tabela de sucesso/falha com base em parse JSON da resposta.

Environment:
    GEMINI_API_KEY: Configurada antes de ``genai.GenerativeModel``.
"""
import os
import json
import sys
import google.generativeai as genai

# Configuração do Ambiente
CHAVE_API = os.environ.get("GEMINI_API_KEY")
genai.configure(api_key=CHAVE_API)
modelo = genai.GenerativeModel('gemini-2.5-flash')

# 10 Comandos de Teste
COMANDOS = [
    "Vá para a cozinha.",
    "Procure alguém na cozinha e diga oi.",
    "Vá para a cozinha, se não encontrar ninguém, volte para a base.",
    "Diga oi e depois vá para a cozinha.",
    "Vá para a base se falhar ao navegar para a cozinha.",
    "Verifique se há pessoas na cozinha. Se sim, cumprimente. Se não, retorne.",
    "Navegue para a cozinha. Se chegar, procure pessoa. Se não chegar, base.",
    "Diga oi, verifique pessoa e volte para a base, tudo em sequência.",
    "Tente ir para a cozinha. Se der erro, apenas volte.",
    "Vá para a cozinha, diga oi apenas se vir alguém, e sempre termine na base."
]

def avaliar_prompt(arquitetura, comando):
    """Pede ao modelo JSON para a arquitetura alvo e valida com ``json.loads``.

    Args:
        arquitetura: Rótulo inserido no prompt (ex.: ``YASMIN (FSM)``).
        comando: Comando em linguagem natural.

    Returns:
        ``"SUCESSO"`` se o JSON for válido; ``"FALHA"`` caso contrário.
    """
    prompt_base = f"""
    Ações: "NavegarCozinha", "VerificarPessoa", "DizerOla", "VoltarBase".
    Converta o comando abaixo em um JSON para {arquitetura}.
    Comando: "{comando}"
    Retorne APENAS o JSON puro.
    """
    
    try:
        response = modelo.generate_content(prompt)
        raw = response.text.replace('```json', '').replace('```', '').strip()
        json.loads(raw)
        return "SUCESSO"
    except Exception as e:
        print(f"\n[ERRO] Comando: {comando}\n[RESPOSTA DO LLM]: {response.text}\n")
        return "FALHA"

def main():
    """Executa avaliação para cada entrada em ``COMANDOS`` e imprime a tabela."""
    print(f"{'Comando':<50} | {'YASMIN':<15} | {'Behavior Tree':<15}")
    print("-" * 85)

    for cmd in COMANDOS:
        res_yasmin = avaliar_prompt("YASMIN (FSM)", cmd)
        res_bt = avaliar_prompt("Behavior Tree", cmd)
        print(f"{cmd[:48]:<50} | {res_yasmin:<15} | {res_bt:<15}")

if __name__ == "__main__":
    main()