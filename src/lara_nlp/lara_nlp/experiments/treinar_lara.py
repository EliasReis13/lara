"""Treino supervisionado (SFT) do interpretador LARA com Unsloth e TRL.

Carrega ``dataset_lara.jsonl``, monta exemplos com template Phi-3.5 e executa
``SFTTrainer`` com LoRA 4-bit. Executa efeitos colaterais ao importar
(limpeza de CUDA, carga do modelo e treino); use como script pontual, não
como biblioteca importável em produção.

Environment:
    LARA_WORKSPACE: Raiz do workspace; dataset em
    ``src/lara_nlp/data/dataset_lara.jsonl``.

Requires:
    GPU NVIDIA com CUDA; VRAM compatível com ``load_in_4bit`` e batch 1.
"""
from unsloth import FastLanguageModel
import torch
from datasets import load_dataset
from trl import SFTTrainer
from transformers import TrainingArguments
import time
import os
from pathlib import Path

# Limpa o cache da GPU para começar com a memória limpa
torch.cuda.empty_cache()

# 1. Configurações do Modelo e Hardware
# Definido em 1024 para acomodar Behavior Trees longas sem estourar a VRAM
max_seq_length = 1024 
dtype = None # None para detecção automática (Float16 ou Bfloat16)
load_in_4bit = True # Essencial para GPUs de 8GB

model, tokenizer = FastLanguageModel.from_pretrained(
    model_name = "unsloth/Phi-3.5-mini-instruct",
    max_seq_length = max_seq_length,
    dtype = dtype,
    load_in_4bit = load_in_4bit,
)

# Configuração do LoRA para especialização 
model = FastLanguageModel.get_peft_model(
    model,
    r = 16, 
    target_modules = ["q_proj", "k_proj", "v_proj", "o_proj", 
                      "gate_proj", "up_proj", "down_proj"],
    lora_alpha = 16,
    lora_dropout = 0,
    bias = "none",
    use_gradient_checkpointing = "unsloth", # Otimização máxima de memória
    random_state = 3407,
)

# 2. Formatação dos Dados (Template para a RoboCup @Home)
prompt_template = """<|system|>
Você é o robô BILL da equipe BahiaRT. Converta o comando em JSON para YASMIN e Behavior Tree.
<|user|>
{}
<|assistant|>
YASMIN: {}
BT: {}<|end|>"""

def formatting_prompts_func(examples):
    """Monta o campo ``text`` para o ``SFTTrainer`` a partir de colunas bateladas.

    Args:
        examples: Batch HuggingFace com listas ``instruction``, ``output_yasmin``
            e ``output_bt`` de mesmo comprimento.

    Returns:
        Dicionário com chave ``text`` listando um prompt completo por exemplo.
    """
    instructions = examples["instruction"]
    yasmin = examples["output_yasmin"]
    bt = examples["output_bt"]
    texts = []
    for i, y, b in zip(instructions, yasmin, bt):
        text = prompt_template.format(i, y, b)
        texts.append(text)
    return { "text" : texts, }

# Carregamento do dataset de 21 instrucoes
workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
dataset = load_dataset(
    "json",
    data_files=str(workspace / "src" / "lara_nlp" / "data" / "dataset_lara.jsonl"),
    split="train",
)
dataset = dataset.map(formatting_prompts_func, batched = True)

# 3. Configuração do Treinamento Otimizada
trainer = SFTTrainer(
    model = model,
    train_dataset = dataset,
    dataset_text_field = "text",
    max_seq_length = max_seq_length,
    dataset_num_proc = 2,
    packing = False, # Pode ajudar no treino se os dados forem muito curtos
    args = TrainingArguments(
        per_device_train_batch_size = 1, # Mantido em 1 para evitar OOM
        gradient_accumulation_steps = 8, # Total batch size de 8
        warmup_steps = 5,
        max_steps = 60, # Suficiente para o teste de overfitting
        learning_rate = 2e-4,
        fp16 = not torch.cuda.is_bf16_supported(),
        bf16 = torch.cuda.is_bf16_supported(),
        logging_steps = 1,
        optim = "adamw_8bit", # Otimizador econômico em VRAM
        weight_decay = 0.01,
        lr_scheduler_type = "linear",
        seed = 3407,
        output_dir = "outputs",
    ),
)

# --- INÍCIO DO REGISTRO DE MÉTRICAS ---
print("\n" + "="*40)
print("🚀 Treinando...")
print(f"📍 Usando: {torch.cuda.get_device_name(0)}")
print("="*40)

inicio_tempo = time.time()
trainer_stats = trainer.train()
fim_tempo = time.time()

# Cálculo do tempo para o TCC
tempo_total_segundos = fim_tempo - inicio_tempo
tempo_total_minutos = tempo_total_segundos / 60
# --- FIM DO REGISTRO DE MÉTRICAS ---

# 4. Salvamento do Modelo "Overfitted"
model.save_pretrained("model_v1_overfitted")
tokenizer.save_pretrained("model_v1_overfitted")

print("\n" + "🏁"*15)
print("✅ TREINAMENTO CONCLUÍDO COM SUCESSO!")
print(f"⏱️  Tempo total na GPU: {tempo_total_segundos:.2f} segundos")
print(f"⏱️  Equivalente a: {tempo_total_minutos:.2f} minutos")
print(f"📊 Loss final registrado: {trainer_stats.training_loss:.4f}")
print("🏁"*15)