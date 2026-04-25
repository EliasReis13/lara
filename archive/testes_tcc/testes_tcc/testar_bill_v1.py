"""Inferência interativa com checkpoint local ``model_v1_overfitted`` (Unsloth).

Template alinhado ao treino Phi-3.5; pressupõe GPU CUDA.
"""
from unsloth import FastLanguageModel
import torch

# 1. Carrega o modelo que você acabou de treinar
model, tokenizer = FastLanguageModel.from_pretrained(
    model_name = "model_v1_overfitted", # Pasta onde salvamos
    max_seq_length = 1024,
    load_in_4bit = True,
)
FastLanguageModel.for_inference(model) # Ativa modo de resposta rápida

# 2. Template de conversa (deve ser IGUAL ao do treino)
prompt_template = """<|system|>
Você é o robô BILL da equipe BahiaRT. Converta o comando em JSON para YASMIN e Behavior Tree.
<|user|>
{}
<|assistant|>
"""

# 3. Função para perguntar ao BILL
def perguntar_ao_bill(comando):
    """Gera tokens a partir do comando e retorna texto decodificado (greedy).

    Args:
        comando: Instrução em português no formato do treino.

    Returns:
        Resposta decodificada do modelo (inclui prefixos do template).
    """
    inputs = tokenizer([prompt_template.format(comando)], return_tensors = "pt").to("cuda")
    outputs = model.generate(**inputs, max_new_tokens = 512)
    resposta = tokenizer.batch_decode(outputs)[0]
    # Limpa a resposta para mostrar apenas o que o robô disse
    return resposta.split("<|assistant|>")[-1].replace("<|end|>", "").strip()

# --- TESTE 1: Uma frase que estava no dataset (Deve acertar 100%) ---
print("\n🤖 Teste 1 (Memória):")
print(perguntar_ao_bill("tell me the gesture of the person in the kitchen"))

# --- TESTE 2: Uma frase INÉDITA (Onde o overfitting aparece) ---
print("\n🤖 Teste 2 (Generalização - O desafio do TCC):")
print(perguntar_ao_bill("go to the garden and find a soda then bring it to me"))