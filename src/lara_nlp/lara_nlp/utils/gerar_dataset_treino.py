"""Modulo gerar_dataset_treino.

Este modulo faz parte da implementacao do projeto LARA.
"""
import os
import json
import time
import sys
from dotenv import load_dotenv
from pathlib import Path
from google import genai  # Padrão recomendado para 2026

# O CommandGenerator vive em src/lara_nlp/CommandGenerator/src
workspace_for_import = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
command_generator_src = workspace_for_import / "src" / "lara_nlp" / "CommandGenerator" / "src"
if str(command_generator_src) not in sys.path:
    sys.path.insert(0, str(command_generator_src))

from robocupathome_generator.gpsr_commands import CommandGenerator
from robocupathome_generator.generator import (
    parse_names, parse_locations, parse_rooms, parse_objects, read_data
)

def gerar_json_gabarito(client, comando, arquitetura):
    """
    Gera o JSON para a arquitetura alvo com lógica de retentativa para erro 429.
    """
    prompt = (
        f"Você é um especialista em robótica para o robô BILL na ACSO. "
        f"Converta este comando em um JSON puro para {arquitetura}: '{comando}'. "
        f"Retorne apenas o objeto JSON, sem textos explicativos ou markdown."
    )
    
    for tentativa in range(3):
        try:
            response = client.models.generate_content(
                model='gemini-2.5-flash-lite', 
                contents=prompt
            )
            # Limpa possíveis blocos de código markdown do retorno
            return response.text.replace('```json', '').replace('```', '').strip()
        except Exception as e:
            if "429" in str(e):
                print(f"  [!] Limite de cota atingido. Aguardando 25s para resfriar a API...")
                time.sleep(25)  # Pausa de segurança para o plano gratuito
            else:
                print(f"  [!] Erro na API ao processar {arquitetura}: {e}")
                return None
    return None

def main():
    # 1. Configuração do Cliente e Caminhos
    """Executa main.
    
    Returns:
        Retorno da funcao, quando aplicavel.
    """
    CHAVE_API = os.environ.get("GEMINI_API_KEY")
    if not CHAVE_API:
        print("Erro: A variável GEMINI_API_KEY não foi encontrada no terminal.")
        return
        
    client = genai.Client(api_key=CHAVE_API)
    workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
    output_path = str(workspace / "src" / "lara_nlp" / "data" / "dataset_robocup_bill.jsonl")
    data_dir = str(workspace / "src" / "lara_nlp" / "CommandGenerator" / "data")

    # 2. Lógica de Retomada (Resume) baseada no seu arquivo de 12KB
    existentes = 0
    if os.path.exists(output_path):
        with open(output_path, "r", encoding="utf-8") as f:
            existentes = sum(1 for _ in f)
    
    num_total = 50
    print(f"Progresso detectado: {existentes}/{num_total} exemplos salvos.")
    print(f"DEBUG: O arquivo está sendo atualizado em: {output_path}")

    # 3. Inicialização do Gerador da RoboCup
    try:
        generator = CommandGenerator(
            parse_names(read_data(f"{data_dir}/names/names.md")),
            *parse_locations(read_data(f"{data_dir}/maps/location_names.md")),
            parse_rooms(read_data(f"{data_dir}/maps/room_names.md")),
            *parse_objects(read_data(f"{data_dir}/objects/objects.md"))
        )
    except Exception as e:
        print(f"Erro crítico ao carregar dados do gerador: {e}")
        return

    # 4. Loop de Geração com Cadência de Segurança
    with open(output_path, "a", encoding="utf-8") as f:
        for i in range(existentes, num_total):
            comando = generator.generate_command_start()
            print(f"[{i+1}/{num_total}] Processando comando...")
            
            # Gera para YASMIN e depois para BT com pausa entre eles
            json_yasmin = gerar_json_gabarito(client, comando, "YASMIN (FSM)")
            time.sleep(12) # Garante que fiquemos abaixo de 10 requisições por minuto
            
            json_bt = gerar_json_gabarito(client, comando, "Behavior Tree")
            time.sleep(12) 

            if json_yasmin and json_bt:
                registro = {
                    "instruction": comando,
                    "output_yasmin": json_yasmin,
                    "output_bt": json_bt
                }
                f.write(json.dumps(registro, ensure_ascii=False) + "\n")
                f.flush() # Salva no disco imediatamente

    print(f"\n✅ Dataset de TCC concluído com sucesso em: {output_path}")

if __name__ == "__main__":
    main()