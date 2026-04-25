"""Gera dataset supervisionado (instruction + YASMIN + BT) com Gemini e gerador GPSR.

Combina comandos do ``CommandGenerator`` (dados em ``CommandGenerator/data``)
com gabaritos JSON produzidos pela API Google Genai. Inserção de
``sys.path`` aponta para ``CommandGenerator/src`` para importar o gerador.

Environment:
    LARA_WORKSPACE: Raiz do workspace (default ``/root/lara``).
    GEMINI_API_KEY: Obrigatória para ``genai.Client``.

Note:
    O código dentro do diretório ``CommandGenerator`` não é mantido neste
    módulo; apenas importa-se o pacote ``robocupathome_generator``.
"""
import json
import os
import sys
import time
from pathlib import Path
from typing import Any, Optional

from dotenv import load_dotenv
from google import genai

workspace_for_import = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
command_generator_src = (
    workspace_for_import / "src" / "lara_nlp" / "CommandGenerator" / "src")
if str(command_generator_src) not in sys.path:
    sys.path.insert(0, str(command_generator_src))

from robocupathome_generator.gpsr_commands import CommandGenerator
from robocupathome_generator.generator import (
    parse_names,
    parse_locations,
    parse_rooms,
    parse_objects,
    read_data,
)


def gerar_json_gabarito(
        client: Any, comando: str, arquitetura: str) -> Optional[str]:
    """Pede ao modelo um JSON puro para YASMIN ou Behavior Tree.

    Args:
        client: Cliente ``google.genai.Client`` já autenticado.
        comando: Comando natural gerado pelo ``CommandGenerator``.
        arquitetura: Rótulo enviado ao prompt (ex.: ``YASMIN (FSM)``).

    Returns:
        Texto JSON (string) ou ``None`` se a API falhar após retentativas.

    Note:
        Em erro HTTP 429 aguarda 25 s e tenta de novo (até 3 vezes).
    """
    prompt = (
        f"Você é um especialista em robótica para o robô BILL na ACSO. "
        f"Converta este comando em um JSON puro para {arquitetura}: '{comando}'. "
        f"Retorne apenas o objeto JSON, sem textos explicativos ou markdown."
    )

    for _ in range(3):
        try:
            response = client.models.generate_content(
                model='gemini-2.5-flash-lite',
                contents=prompt,
            )
            return response.text.replace('```json', '').replace('```', '').strip()
        except Exception as e:
            if "429" in str(e):
                print(
                    "  [!] Limite de cota atingido. Aguardando 25s para resfriar a API...")
                time.sleep(25)
            else:
                print(f"  [!] Erro na API ao processar {arquitetura}: {e}")
                return None
    return None


def main() -> None:
    """Configura cliente, gerador RoboCup e acrescenta linhas ao JSONL de saída."""
    load_dotenv()
    chave_api = os.environ.get("GEMINI_API_KEY")
    if not chave_api:
        print("Erro: A variável GEMINI_API_KEY não foi encontrada no terminal.")
        return

    client = genai.Client(api_key=chave_api)
    workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
    output_path = str(
        workspace / "src" / "lara_nlp" / "data" / "dataset_robocup_bill.jsonl")
    data_dir = str(
        workspace / "src" / "lara_nlp" / "CommandGenerator" / "data")

    existentes = 0
    if os.path.exists(output_path):
        with open(output_path, "r", encoding="utf-8") as f:
            existentes = sum(1 for _ in f)

    num_total = 50
    print(f"Progresso detectado: {existentes}/{num_total} exemplos salvos.")
    print(f"DEBUG: O arquivo está sendo atualizado em: {output_path}")

    try:
        generator = CommandGenerator(
            parse_names(read_data(f"{data_dir}/names/names.md")),
            *parse_locations(read_data(f"{data_dir}/maps/location_names.md")),
            parse_rooms(read_data(f"{data_dir}/maps/room_names.md")),
            *parse_objects(read_data(f"{data_dir}/objects/objects.md")),
        )
    except OSError as e:
        print(f"Erro crítico ao carregar dados do gerador: {e}")
        return

    with open(output_path, "a", encoding="utf-8") as f:
        for i in range(existentes, num_total):
            comando = generator.generate_command_start()
            print(f"[{i + 1}/{num_total}] Processando comando...")

            json_yasmin = gerar_json_gabarito(client, comando, "YASMIN (FSM)")
            time.sleep(12)

            json_bt = gerar_json_gabarito(client, comando, "Behavior Tree")
            time.sleep(12)

            if json_yasmin and json_bt:
                registro = {
                    "instruction": comando,
                    "output_yasmin": json_yasmin,
                    "output_bt": json_bt,
                }
                f.write(json.dumps(registro, ensure_ascii=False) + "\n")
                f.flush()

    print(f"\n✅ Dataset de TCC concluído com sucesso em: {output_path}")


if __name__ == "__main__":
    main()
