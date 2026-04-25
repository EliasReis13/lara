"""Inferência única do checkpoint LoRA ``lara_lora_v2`` para depuração de prompts.

Carrega o modelo no import; use ``--prompt`` na linha de comando. Caminho dos
pesos segue ``LARA_WORKSPACE/models/lara_lora_v2``.

Environment:
    LARA_WORKSPACE: Raiz do workspace (default ``/root/lara``).

Requires:
    GPU com ``cuda`` para ``tokenizer``/``generate``.
"""
import torch
import argparse
from unsloth import FastLanguageModel
import os
from pathlib import Path

# 1. Configuração do Modelo (Apontando para o seu checkpoint)
model, tokenizer = FastLanguageModel.from_pretrained(
    model_name = str(Path(os.environ.get("LARA_WORKSPACE", "/root/lara")) / "models" / "lara_lora_v2"),
    max_seq_length = 2048,
    load_in_4bit = True,
)
FastLanguageModel.for_inference(model)

# 2. Template do Prompt (Chaves JSON escapadas com {{ }})
prompt_style = """Below is an instruction that describes a robotics task. 
Write a response in JSON format containing "output_yasmin" and "output_bt".

### Instruction:
{}

### Response:
{{"output_yasmin": """

def generate_response(instruction: str) -> str:
    """Gera continuação do modelo a partir da instrução RoboCup (trecho JSON).

    Args:
        instruction: Texto após o cabeçalho ``### Instruction:``.

    Returns:
        Sufixo gerado após ``### Response:`` (prefixo ``{"output_yasmin": `` já
        está no template de prompt; o modelo completa o JSON).
    """
    full_prompt = prompt_style.format(instruction)
    inputs = tokenizer([full_prompt], return_tensors = "pt").to("cuda")
    
    # Gera a resposta
    outputs = model.generate(**inputs, max_new_tokens = 512, use_cache = True)
    response = tokenizer.batch_decode(outputs)
    
    # Extrai apenas a parte gerada após o cabeçalho
    final_output = response[0].split("### Response:")[1]
    final_output = final_output.replace(tokenizer.eos_token, "").strip()
    
    # Adiciona a chave inicial que usamos para forçar o JSON no prompt
    return final_output.strip()

if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--prompt", type=str, required=True)
    args = parser.parse_args()

    print("\n🛰️  LARA interpretando comando...")
    result = generate_response(args.prompt)
    print("\n--- RESULTADO DO MODELO ---")
    print(result)
    print("---------------------------\n")
