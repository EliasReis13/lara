import json
import os
import sys
import csv
import time
from pathlib import Path
from unsloth import FastLanguageModel

from lara_nlp.hardware_profile import MAX_SEQ_LENGTH, apply_hardware_limits

workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
_lara_nlp_pkg = workspace / "src" / "lara_nlp"
command_generator_src = _lara_nlp_pkg / "CommandGenerator" / "src"
data_dir = _lara_nlp_pkg / "CommandGenerator" / "data"

if str(command_generator_src) not in sys.path:
    sys.path.insert(0, str(command_generator_src))
if str(_lara_nlp_pkg) not in sys.path:
    sys.path.insert(0, str(_lara_nlp_pkg))

try:
    from gerar_dataset import build_command_generator
except ImportError as e:
    print(f"[ERRO FATAL] Não foi possível importar build_command_generator: {e}")
    sys.exit(1)

MODEL_PATH = str(workspace / "models" / "lara_lora_v2")
QTD_TESTES = 10

# Arquivos de saída mapeados para a pasta 'outputs' do repositório
ARQUIVO_MD = str(workspace / "outputs" / "tabela_validacao_orientadora.md")
ARQUIVO_CSV = str(workspace / "outputs" / "resultados_validacao_orientadora.csv")

# Gerador alinhado ao mapa BILL: só os 4 cômodos como locs/plcmts.
gerador, _gen_meta = build_command_generator(
    spatial_scope="rooms",
    data_dir=data_dir,
    generator_src=command_generator_src,
)
rooms = list(_gen_meta["rooms"])

# KB de grounding alinhada ao vocabulário espacial da geração.
KB_LOCAIS = [loc.lower() for loc in rooms]


def extrair_json_llm(resposta_bruta):
    """Etapa 1: Grounding via JSONDecoder"""
    try:
        start = resposta_bruta.find("{")
        end = resposta_bruta.rfind("}") + 1
        if start != -1 and end != -1:
            return json.loads(resposta_bruta[start:end]), "OK"
        return None, "Falha Sintática"
    except json.JSONDecodeError:
        return None, "Falha Decode"

def validar_yasmin_kb(plano_json):
    """Etapa 2: Consulta à Knowledge Base Real"""
    loc = plano_json.get("location") or plano_json.get("destination") or plano_json.get("source")
    
    if loc and loc.lower() not in KB_LOCAIS:
        return f"FALHA: Local '{loc}' não existe na KB", False
        
    intent = plano_json.get("task", plano_json.get("intent", "action"))
    return f"Intenção: {intent} | Validado", True

def gerar_behavior_tree(plano_json, kb_ok):
    """Etapa 3: Geração da Behavior Tree Executável (Atualizada)"""
    if not kb_ok:
        return "N/A (Abortado na Etapa 2)"
    
    # Extração ampla de chaves possíveis vindas do LLM
    task = str(plano_json.get("task", plano_json.get("intent", plano_json.get("command", "")))).lower()
    loc = plano_json.get("location", plano_json.get("destination", "unknown"))
    obj = plano_json.get("object", plano_json.get("item", plano_json.get("entity", "unknown")))
    tgt = plano_json.get("target", plano_json.get("target_person", "unknown"))

    # Mapeamento Físico
    if "navigate" in task: return f"Sequence [ NAVIGATE({loc}) ]"
    elif "search" in task or "find" in task: return f"Sequence [ NAVIGATE({loc}) -> FIND({tgt}) ]"
    elif "grasp" in task or "get" in task: return f"Sequence [ NAVIGATE({loc}) -> GRASP({obj}) ]"
    elif "bring" in task: return f"Sequence [ NAVIGATE({loc}) -> GRASP({obj}) -> NAVIGATE(operator) ]"
    elif "follow" in task: return f"Sequence [ NAVIGATE({loc}) -> FIND({tgt}) -> FOLLOW ]"
    
    # Mapeamento Cognitivo (Resolve o problema da "Generic Action")
    elif "count" in task: 
        return f"Sequence [ NAVIGATE({loc}) -> VISUAL_COUNT({obj}) -> SPEECH_ANSWER ]"
    elif "ask" in task or "tell" in task or "query" in plano_json: 
        return f"Sequence [ COGNITIVE_SPEECH_NODE(answer_query) ]"
    
    # Fallback rigoroso
    else: return f"Sequence [ UNMAPPED_ACTION({task}) ]"

apply_hardware_limits()
print("\n[INFO] Carregando o modelo LARA via Unsloth...")
model, tokenizer = FastLanguageModel.from_pretrained(
    model_name = MODEL_PATH, max_seq_length = MAX_SEQ_LENGTH, dtype = None, load_in_4bit = True,
)
FastLanguageModel.for_inference(model)
print("[INFO] Modelo pronto para inferência!\n")

print(
    f"Iniciando {QTD_TESTES} testes incrementais... "
    f"spatial_scope={_gen_meta['spatial_scope']} "
    f"n_locs={_gen_meta['n_locs']} rooms={rooms}\n"
)

# Prepara o arquivo CSV
os.makedirs(os.path.dirname(ARQUIVO_CSV), exist_ok=True)
with open(ARQUIVO_CSV, 'w', newline='', encoding='utf-8') as f:
    writer = csv.writer(f)
    writer.writerow(["ID", "Comando", "JSON Gerado", "Status E1", "Validacao KB", "Status E2", "Behavior Tree", "Status E3"])

linhas_e1, linhas_e2, linhas_e3 = [], [], []

for i in range(1, QTD_TESTES + 1):
    raw_cmd = gerador.generate_command_start()
    comando = (raw_cmd[0].upper() + raw_cmd[1:]) if raw_cmd else raw_cmd
    
    print(f"[{i:02d}/{QTD_TESTES}] Processando: '{comando}'")
    
    # Inferência LLM
    prompt = f"Abaixo está uma instrução que descreve uma tarefa robótica. Escreva uma resposta que complete adequadamente o pedido em formato JSON.\n\n### Instrução:\n{comando}\n\n### Resposta:\n"
    inputs = tokenizer([prompt], return_tensors="pt").to("cuda")
    outputs = model.generate(**inputs, max_new_tokens=150, use_cache=True, pad_token_id=tokenizer.eos_token_id)
    resposta_str = tokenizer.batch_decode(outputs, skip_special_tokens=True)[0]
    
    # Etapa 1: Grounding JSON
    plano_json, st_e1 = extrair_json_llm(resposta_str)
    json_str = json.dumps(plano_json) if plano_json else "N/A"
    
    # Etapa 2 e 3: Validações
    st_e2, kb_ok, bt_str = "N/A", False, "N/A"
    if plano_json:
        st_e2, kb_ok = validar_yasmin_kb(plano_json)
        bt_str = gerar_behavior_tree(plano_json, kb_ok)
    
    st_e3 = "OK" if kb_ok else "Bloqueado"

    # Backup imediato no CSV
    with open(ARQUIVO_CSV, 'a', newline='', encoding='utf-8') as f:
        csv.writer(f).writerow([i, comando, json_str, st_e1, st_e2, "OK" if kb_ok else "Falha", bt_str, st_e3])
    
    # Formatação Markdown
    linhas_e1.append(f"| {i:02d} | {comando} | `{json_str}` | {st_e1} |")
    linhas_e2.append(f"| {i:02d} | `{json_str}` | {st_e2} | {'OK' if kb_ok else 'BLOQUEADO'} |")
    linhas_e3.append(f"| {i:02d} | {st_e2} | `{bt_str}` | {st_e3} |")

with open(ARQUIVO_MD, 'w', encoding='utf-8') as f:
    f.write("## Teste de Validação Incremental\n\n")
    f.write("### Etapa 1: Validação de Interpretação (LARA JSON)\n")
    f.write("| ID | Comando Testado | JSON Gerado | Status |\n|:---|:---|:---|:---|\n")
    f.write("\n".join(linhas_e1) + "\n\n")
    
    f.write("### Etapa 2: Validação de Plano e Contexto (YASMIN/KB)\n")
    f.write("| ID | JSON Recebido | Consulta à Knowledge Base | Status de Orquestração |\n|:---|:---|:---|:---|\n")
    f.write("\n".join(linhas_e2) + "\n\n")
    
    f.write("### Etapa 3: Validação de Execução (Behavior Tree)\n")
    f.write("| ID | Contexto Blackboard | Estrutura da BT | Status Físico |\n|:---|:---|:---|:---|\n")
    f.write("\n".join(linhas_e3) + "\n")

print(f"\n[SUCESSO] Teste concluído! Os dados reais foram salvos em:")
print(f"{ARQUIVO_MD} (Copie para sua monografia)")
print(f"{ARQUIVO_CSV}")