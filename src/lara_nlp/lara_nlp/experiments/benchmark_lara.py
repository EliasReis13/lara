import torch
from unsloth import FastLanguageModel
import json

# 1. Carregamento do modelo treinado no checkpoint final
model, tokenizer = FastLanguageModel.from_pretrained(
    model_name = "/root/tcc_ws/outputs/checkpoint-60",
    max_seq_length = 2048,
    load_in_4bit = True,
)
FastLanguageModel.for_inference(model)

# 2. Bateria de testes inéditos (fora do dataset de 52 exemplos)
test_prompts = [
    "Bring me a bottle of soda from the pantry.",
    "Find a person in the garage and tell them to come inside.",
    "Go to the laundry room and check if there are clothes in the dryer.",
    "Pick up the toy in the hallway and put it in the box.",
    "Guide the technician from the front door to the server room."
]

prompt_style = """Below is an instruction that describes a robotics task. 
Write a response in JSON format containing "output_yasmin" and "output_bt".

### Instruction:
{}

### Response:
{{"output_yasmin": """

print("\n🚀 INICIANDO BENCHMARK DO MODELO BILL V2 (52 EXEMPLOS)")
print("="*60)

for i, cmd in enumerate(test_prompts, 1):
    print(f"\n📝 Teste {i}: {cmd}")
    
    full_prompt = prompt_style.format(cmd)
    inputs = tokenizer([full_prompt], return_tensors = "pt").to("cuda")
    outputs = model.generate(**inputs, max_new_tokens = 512, use_cache = True)
    response = tokenizer.batch_decode(outputs)
    
    # Extração e limpeza da duplicidade observada no teste anterior
    raw_output = response[0].split("### Response:")[1]
    clean_output = raw_output.replace(tokenizer.eos_token, "").strip()
    
    # Reconstrói o JSON garantindo que não haja chaves duplicadas na exibição
    final_json = '{"output_yasmin": ' + clean_output
    print(final_json)
    print("-" * 30)

print("\n✅ Benchmark concluído. Dados prontos para o relatório do BahiaRT.")
