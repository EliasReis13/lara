# Guia completo: BILLEAGLE + LARA (do zero até GPSR)

Fonte canônica de comandos para subir o ambiente Docker do robô BILL
(ROS 2 Jazzy), treinar o interpretador LARA, chamar os serviços ROS e
correr a missão GPSR na arena.

Alvo de hardware deste guia: **Dell G15** (i5 12ª gen, 16 GB RAM,
RTX 3050 6 GB VRAM).

Documentos de referência (detalhes sem duplicar o fluxo linear):

| Documento | Quando abrir |
| --------- | ------------ |
| [README.md](README.md) | Índice e quickstart |
| [EXECUCAO_E_TESTE_LARA.md](EXECUCAO_E_TESTE_LARA.md) | Matriz de nós/serviços/tópicos, todos os CLIs, troubleshooting |
| [TREINAMENTO_LARA.md](TREINAMENTO_LARA.md) | Pipeline de dataset, flags de treino, deploy dos pesos |
| [LARA_INTEGRATION.md](LARA_INTEGRATION.md) | LaraMixin, missões, launches, aliases de localização |

```mermaid
flowchart LR
  voice[Hear_STT] --> interpret["/lara_nlp/interpret"]
  interpret --> orchestrate["/lara_nlp/orchestrate"]
  orchestrate --> bt["/plano_execucao_fisica"]
  bt --> skills[Skills_GoTo_Speak_Vision]
```

```mermaid
flowchart TD
  keepout[keepout_bringup_Nav2] --> gpsr[gpsr.launch.py]
  gpsr --> lara[lara.launch.py]
  gpsr --> mc[mission_control_GeneralPurpose]
  gpsr --> skills[speech_hearing_vision_nav_arm]
  sim[sim_lara_nav] --> slam[SLAM_Nav2]
  slam --> laraSim[lara.launch.py]
  laraSim --> mcSim[mission_control_OperatorCommand]
```

---

## 0. Convenções

- Comandos marcados **(host)** correm no Ubuntu do notebook.
- Comandos marcados **(container)** correm dentro do shell aberto por
  `./container.sh` (ou `docker compose … exec`).
- `LARA_WORKSPACE` no compose vale `/bill/bill_ws/src/lara`.
- Para `python3 -m lara_nlp.…` o cwd correto é
  `/bill/bill_ws/src/lara/src/lara_nlp` (não a raiz do workspace LARA).
- `bill_ws/src/lara` está **versionado no repositório** (não é submodule).
  O único submodule é `bill_ws/src/hardware`.
- O `entrypoint.sh` e o `docker-compose.yml` **dentro** de `bill_ws/src/lara/`
  são do modo standalone (`/root/lara`) e **não** são usados por
  `./container.sh` / `docker-compose.yml` da raiz do billeagle.

---

## 1. Preparar o host

### 1.1 Clone e submodule de hardware

```bash
# (host)
git clone <url-do-repositorio> billeagle
cd billeagle
git submodule update --init --recursive bill_ws/src/hardware
```

Confirme:

```bash
# (host)
git submodule status
# deve listar apenas bill_ws/src/hardware
ls bill_ws/src/lara/src/lara_nlp/setup.py
ls bill_ws/src/hardware/navi_hardware/navi_bringup/launch/keepout_bringup.launch.py
```

### 1.2 Docker Engine + Compose

```bash
# (host)
sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io \
  docker-buildx-plugin docker-compose-plugin
sudo usermod -aG docker "$USER"
# faça logout/login ou:
newgrp docker
docker --version
docker compose version
```

### 1.3 NVIDIA Container Toolkit (obrigatório para LARA em tempo útil)

```bash
# (host)
sudo ./setup_gpu.sh
nvidia-smi
docker run --rm --gpus all nvidia/cuda:12.0.0-base-ubuntu22.04 nvidia-smi
```

Sinal de sucesso: tabela da GPU impressa **dentro** do container de teste.

### 1.4 Display (GUI / Gradio / RViz)

```bash
# (host)
xhost +local:root
```

`./container.sh` já chama `xhost +local:root` no início.

### 1.5 Diretório dos pesos LoRA (não versionados)

```bash
# (host)
mkdir -p ~/lara/models
# depois do treino (passo 7) isto terá adapter_config.json etc.:
# ~/lara/models/lara_lora_v2/
```

Override opcional do caminho montado pelo compose:

```bash
# (host)
export LARA_LORA_HOST_PATH=/caminho/absoluto/para/lara_lora_v2
```

Default do volume no [docker-compose.yml](../docker-compose.yml):

```text
${LARA_LORA_HOST_PATH:-${HOME}/lara/models/lara_lora_v2}
  → /bill/bill_ws/src/lara/models/lara_lora_v2:ro
```

---

## 2. Construir a imagem Docker

```bash
# (host, raiz do billeagle)
./build_image.sh
```

Equivalente (com cache, mais rápido em rebuilds):

```bash
# (host)
DOCKER_BUILDKIT=1 docker build -t bill_b26fe .
```

Confirme:

```bash
# (host)
docker images | grep bill_b26fe
```

A imagem inclui:

- ROS 2 Jazzy (desktop-full)
- Dependências Poetry / pip (torch 2.10, trl, peft, bitsandbytes, …)
- Unsloth (`unsloth[colab-new]==2026.3.4`)
- Ollama com modelos `qwen2.5:0.5b` e `phi3.5`
- Faster-Whisper (`small.en` + `Zoont/faster-whisper-large-v3-turbo-int8-ct2`)
- Clones em `/opt/lara_deps` (`yasmin`, `CommandGenerator`)
- `CMD`: `setup_lara_deps.sh` + `ollama serve` + `sleep infinity`

O primeiro build demora (downloads de pacotes e modelos).

---

## 3. Subir o container

### 3.1 Entrada interativa

```bash
# (host, raiz do billeagle)
./container.sh          # auto: GPU se Docker+NVIDIA OK, senão CPU
./container.sh --gpu    # força serviço bill-gpu (profile gpu)
./container.sh --cpu    # força serviço bill_b26fe (sem gpus: all)
```

Você cai num shell **dentro** do container em `/bill/bill_ws` (`bash -l`).

Ao **sair** do shell, `container.sh` tenta
`chown -R $UID:$GID /bill` para corrigir permissões no host.

### 3.2 Reiniciar do zero

```bash
# (host)
./restart_docker.sh
# remove bill_b26fe e bill-gpu, limpa locks HF e chama ./container.sh
```

Ou manualmente:

```bash
# (host)
docker compose --profile gpu down
./container.sh --gpu
```

### 3.3 Terminais extras (sem novo `container.sh`)

Com o serviço já a correr:

```bash
# (host)
docker compose --profile gpu ps
docker compose --profile gpu exec bill-gpu bash -l
# depois, dentro do container:
cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
source install/setup.bash   # se já compilou
```

Modo CPU:

```bash
# (host)
docker compose exec bill_b26fe bash -l
```

### 3.4 Variáveis LARA já definidas pelo Compose

| Variável | Default no compose | Efeito |
| -------- | ------------------ | ------ |
| `LARA_WORKSPACE` | `/bill/bill_ws/src/lara` | Raiz; pesos em `models/lara_lora_v2` |
| `LARA_GPU_MEM_FRACTION` | `0.90` (`0` = sem teto) | Teto de VRAM do processo |
| `LARA_CPU_THREADS` | `3` | Threads PyTorch/OpenMP |
| `LARA_MAX_SEQ_LENGTH` | `1024` | Comprimento máx. (KV-cache) |
| `LARA_LORA_R` | `8` | Rank LoRA (treino) |

> Camadas de defaults (a que “vence” é a do processo em execução):
> Compose `0.90` / `1024` → sobrescreve ENV do Dockerfile (`0.32` / `1536`).
> `ros2 launch bill_bringup lara.launch.py` aplica `gpu_mem_fraction:=0.32` e
> `LARA_MAX_SEQ_LENGTH=1536` fixo nos nós — sobrescreve o compose.

Verifique no container:

```bash
# (container)
echo "$LARA_WORKSPACE"
echo "$LARA_GPU_MEM_FRACTION"
nvidia-smi   # só no perfil GPU
```

---

## 4. Preparar o workspace ROS

### 4.1 Dependências LARA (CommandGenerator / yasmin)

O `CMD` da imagem já corre `setup_lara_deps.sh` uma vez. Confirme / reexecute:

```bash
# (container)
cd /bill
bash ./scripts/setup_lara_deps.sh
```

Sinal de sucesso:

```text
[setup_lara_deps] LARA_WORKSPACE=/bill/bill_ws/src/lara
[setup_lara_deps] pronto.
```

Symlinks esperados:

```bash
# (container)
ls -la /bill/bill_ws/src/lara/src/yasmin
ls -la /bill/bill_ws/src/lara/src/lara_nlp/CommandGenerator
ls /bill/bill_ws/src/lara/src/yasmin/COLCON_IGNORE
```

### 4.2 Compilar pacotes LARA

```bash
# (container)
cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
colcon build --packages-select lara_interfaces lara_nlp
source install/setup.bash
```

Para integração com bringup e missões:

```bash
# (container)
cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
colcon build --packages-select \
  lara_interfaces lara_nlp mission_control bill_bringup
source install/setup.bash
```

Build completo do workspace (demorado; deve ser **sourced**):

```bash
# (container)
cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
source /bill/bill_ws/ros2_build.sh
```

### 4.3 Testes unitários do pacote (opcional)

```bash
# (container)
cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
source install/setup.bash
colcon test --packages-select lara_nlp
colcon test-result --verbose
```

### 4.4 Checklist rápido pós-build

```bash
# (container)
ros2 pkg list | grep lara
# lara_interfaces
# lara_nlp

python3 -c "import torch; print(torch.cuda.is_available())"
python3 -c "import unsloth; print('ok')"
ls /bill/bill_ws/src/lara/models/lara_lora_v2
```

---

## 5. Dataset de treino e holdout

Sempre a partir do cwd do pacote Python:

```bash
# (container)
cd /bill/bill_ws/src/lara/src/lara_nlp
```

### 5.1 Ficheiros em `data/`

| Ficheiro | Papel |
| -------- | ----- |
| `dataset_validacao.jsonl` | Holdout com gabarito (30 comandos) |
| `comandos_validacao.txt` | Mesmos 30 comandos (texto) para `validation_runner` |
| `dataset_robocup_novo.jsonl` | Bateria grande sem gabarito (latência) |
| `dataset_lara.jsonl` | Dataset SFT (sem vazar o holdout) |
| `maps/`, `names/`, `objects/` | Vocabulário da arena |

### 5.2 Gerar comandos GPSR (CommandGenerator)

```bash
# (container)
cd /bill/bill_ws/src/lara/src/lara_nlp
python3 gerar_dataset.py
```

Flags:

| Flag | Default | Efeito |
| ---- | ------- | ------ |
| `-n` / `--num` | `30` | Quantidade de comandos |
| `--txt` | `comandos_validacao.txt` | Nome do `.txt` em `data/` |
| `--jsonl` | `dataset_validacao.jsonl` | Nome do `.jsonl` em `data/` |
| `--so-txt` | off | Só gera o `.txt` |
| `--so-jsonl` | off | Só gera o `.jsonl` |

Exemplos:

```bash
# regenerar holdout de 30
python3 gerar_dataset.py -n 30 \
  --txt comandos_validacao.txt \
  --jsonl dataset_validacao.jsonl

# bateria grande sem gabarito
python3 gerar_dataset.py -n 100 \
  --txt comandos_robocup.txt \
  --jsonl dataset_robocup_novo.jsonl \
  --so-jsonl
```

### 5.3 Construir `dataset_lara.jsonl` (SFT)

```bash
# (container)
cd /bill/bill_ws/src/lara/src/lara_nlp
python3 -m lara_nlp.utils.build_dataset_lara
```

Flags opcionais:

| Flag | Default | Efeito |
| ---- | ------- | ------ |
| `--workspace` | `LARA_WORKSPACE` / inferido | Raiz LARA |
| `--holdout` | `data/dataset_validacao.jsonl` | Holdout a excluir |
| `--source` | `data/dataset_robocup_novo.jsonl` | Fonte(s); repetível |
| `--output` | `data/dataset_lara.jsonl` | Saída |
| `--dry-run` | off | Não grava ficheiro |

Sinal de sucesso (exemplo):

```text
NN exemplos (MM/NN com ≥1 entidade; holdout excluído: 30). Saída: .../dataset_lara.jsonl
```

### 5.4 Verificar leakage treino ↔ holdout

O default de `--treino` no script é `dataset_robocup_novo.jsonl` — **passe
explicitamente** `dataset_lara.jsonl`:

```bash
# (container)
cd /bill/bill_ws/src/lara/src/lara_nlp
python3 verificar_validacao_sem_treino.py \
  --validacao data/dataset_validacao.jsonl \
  --treino    data/dataset_lara.jsonl
# exit 0 = OK (nenhuma instrução do holdout no treino)
echo $?
```

### 5.5 Utilitários de dataset (opcional)

```bash
# (container)
cd /bill/bill_ws/src/lara/src/lara_nlp
python3 -m lara_nlp.utils.auditar_dataset
python3 -m lara_nlp.utils.visualizar_dataset
python3 -m lara_nlp.utils.validar_amostra
# limpa dataset_robocup_bill.jsonl in-place (legado Gemini):
python3 -m lara_nlp.utils.limpar_dataset
# gera/append via Gemini (requer GEMINI_API_KEY):
# export GEMINI_API_KEY=...
# python3 -m lara_nlp.utils.gerar_dataset_treino
```

---

## 6. Treinar o adaptador LoRA

O mount `models/lara_lora_v2` é **somente leitura** (`:ro`). Treine noutro
caminho (ex. `/tmp/…`) e publique no host no passo 7.

### 6.1 Orçamento de VRAM

O script de treino **não** herda o teto de inferência do compose. Por defeito
usa `--gpu-fraction 0.0` (sem teto) e `--cpu-threads 6` — adequado a treino
**isolado** (sem Whisper/YOLO/pipeline a correr na mesma GPU).

| Variável / flag | Default | Papel |
| --------------- | ------- | ----- |
| `LARA_MAX_SEQ_LENGTH` / `--max-seq-length` | `1024` (perfil) | Comprimento máx. |
| `LARA_LORA_R` / `--lora-r` | `8` | Rank LoRA (`alpha = 2·r`) |
| `LARA_BASE_MODEL` / `--base-model` | `unsloth/Phi-3.5-mini-instruct` | Checkpoint base |
| `--gpu-fraction` | `0.0` | Teto VRAM; `0` = uncapped |
| `--cpu-threads` | `6` | Threads no treino |
| `--max-steps` | `60` | Passos (60 = teste rápido) |
| `--dataset` | `…/data/dataset_lara.jsonl` | JSONL de SFT |
| `--output` | `model_v1_overfitted` (cwd) | Diretório do adaptador |

### 6.2 Comando de treino (G15)

```bash
# (container)
cd /bill/bill_ws/src/lara/src/lara_nlp

python3 -m lara_nlp.experiments.treinar_lara \
  --dataset data/dataset_lara.jsonl \
  --output  /tmp/lara_lora_novo \
  --max-steps 100 \
  --max-seq-length 1024 \
  --gpu-fraction 0.0 \
  --cpu-threads 6
```

Na primeira execução o modelo base é descarregado do HuggingFace
(`~/.cache/huggingface` no container).

Sinal de sucesso:

```text
TREINAMENTO CONCLUÍDO COM SUCESSO!
Tempo total na GPU: ... s (... min)
Loss final: 0.xxxx
Adaptador gravado em: /tmp/lara_lora_novo
```

### 6.3 OOM na GPU

Exit code `3`. Mitigações:

```bash
python3 -m lara_nlp.experiments.treinar_lara \
  --dataset data/dataset_lara.jsonl \
  --output  /tmp/lara_lora_novo \
  --max-steps 100 \
  --max-seq-length 768 \
  --lora-r 4 \
  --gpu-fraction 0.0
```

Se partilhar GPU com outros nós: `--gpu-fraction 0.55` e feche visão/STT.

---

## 7. Publicar os pesos no host

### 7.1 Copiar do container para `~/lara/models/lara_lora_v2`

Noutro terminal **no host** (deixe o container de pé):

```bash
# (host)
docker compose --profile gpu ps    # confirme nome: bill-gpu
mkdir -p ~/lara/models
docker cp bill-gpu:/tmp/lara_lora_novo ~/lara/models/lara_lora_v2
ls -la ~/lara/models/lara_lora_v2
# deve existir adapter_config.json e adapter_model.safetensors
```

Alternativa com path custom:

```bash
# (host)
export LARA_LORA_HOST_PATH=/caminho/para/os/pesos
```

### 7.2 Recriar o container (remonta o volume `:ro`)

```bash
# (host, raiz do billeagle)
docker compose --profile gpu down
./container.sh --gpu
```

Dentro do container:

```bash
# (container)
ls -la /bill/bill_ws/src/lara/models/lara_lora_v2
# adapter_config.json deve estar visível
```

Sem esses ficheiros o `interpretation_node` morre no startup com
`Unsloth: No config file found`.

---

## 8. Subir a pipeline NLP (LARA isolada)

### 8.1 Launch do pacote `lara_nlp`

**Terminal A** (container):

```bash
# (container)
cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 launch lara_nlp lara_pipeline.launch.py kb_validation:=true
```

Argumentos do launch (todos opcionais):

| Argumento | Default | Env no nó |
| --------- | ------- | --------- |
| `max_new_tokens` | `160` | `LARA_MAX_NEW_TOKENS` |
| `tick_period_s` | `0.5` | `LARA_BT_TICK_PERIOD_S` |
| `mission_timeout_s` | `60` | `LARA_BT_MISSION_TIMEOUT_S` |
| `preempt` | `true` | `LARA_BT_PREEMPT` |
| `log_level` | `info` | `--ros-args --log-level` |
| `pipeline_trace` | `0` | `LARA_PIPELINE_TRACE` |
| `kb_validation` | `false` | `LARA_KB_VALIDATION` |

Exemplo completo:

```bash
ros2 launch lara_nlp lara_pipeline.launch.py \
  max_new_tokens:=160 \
  tick_period_s:=0.5 \
  mission_timeout_s:=60 \
  preempt:=true \
  log_level:=info \
  pipeline_trace:=1 \
  kb_validation:=true
```

Nós iniciados (respawn=True):

- `lara_interpretation_node` (`interpretation_node`)
- `yasmin_orchestrator` (`orchestrator_node`)
- `behavior_tree_executor` (`behavior_tree_executor`)

Sinal de sucesso nos logs:

```text
LARA: Carregando cérebro de: /bill/bill_ws/src/lara/models/lara_lora_v2
LARA: CUDA disponível -> usando GPU ...
LARA: Cérebro carregado em 'cuda'. ... Pronto para inferência!
LARA: serviço /lara_nlp/interpret ativo ...
```

### 8.2 Launch via `bill_bringup` (mesmo pipeline)

```bash
# (container)
ros2 launch bill_bringup lara.launch.py kb_validation:=true
```

Atenção: este launch aplica `gpu_mem_fraction:=0.32` e
`LARA_MAX_SEQ_LENGTH=1536` por defeito. Numa 3050 Laptop (~3,7–4 GB visíveis)
pode ser necessário:

```bash
ros2 launch bill_bringup lara.launch.py \
  kb_validation:=true \
  gpu_mem_fraction:=0.90 \
  max_new_tokens:=160
```

(Os args de `lara.launch.py` incluem ainda `lara_workspace`, `cpu_threads`,
`tick_period_s`, `mission_timeout_s`, `preempt`, `log_level`, `pipeline_trace`.)

---

## 9. Chamar o serviço e observar a pipeline

Prepare **Terminal B**:

```bash
# (host)
docker compose --profile gpu exec bill-gpu bash -l
# (container)
cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
source install/setup.bash
```

### 9.1 Interfaces dos serviços

```bash
# (container)
ros2 interface show lara_interfaces/srv/InterpretCommand
ros2 interface show lara_interfaces/srv/OrchestrateCommand
ros2 service list | grep lara_nlp
```

**InterpretCommand**

| Direção | Campo | Tipo |
| ------- | ----- | ---- |
| Request | `command` | `string` |
| Response | `plan_json` | `string` |
| Response | `success` | `bool` |
| Response | `error_message` | `string` |

**OrchestrateCommand**

| Direção | Campo | Tipo |
| ------- | ----- | ---- |
| Request | `plan_json` | `string` |
| Response | `execution_plan` | `string` |
| Response | `success` | `bool` |
| Response | `rejection_reason` | `string` |

### 9.2 Interpretar um comando em linguagem natural

```bash
# (container)
ros2 service call /lara_nlp/interpret lara_interfaces/srv/InterpretCommand \
  "{command: 'Follow Samuel from the sink to the kitchen'}"
```

Outros exemplos:

```bash
ros2 service call /lara_nlp/interpret lara_interfaces/srv/InterpretCommand \
  "{command: 'go to the kitchen and find a person'}"

ros2 service call /lara_nlp/interpret lara_interfaces/srv/InterpretCommand \
  "{command: 'Tell me what is the thinnest snack on the office cabinet'}"
```

Resposta esperada: `success: true` e `plan_json` com `intent` e slots
(`source_location`, `destination_location`, `target_person`, `target_object`, …).

### 9.3 Orquestrar a partir do `plan_json`

Copie o `plan_json` da resposta anterior (escape as aspas) ou use um JSON
mínimo:

```bash
# (container)
ros2 service call /lara_nlp/orchestrate lara_interfaces/srv/OrchestrateCommand \
  "{plan_json: '{\"intent\": \"NAVIGATE\", \"source_location\": null, \"destination_location\": \"kitchen\", \"target_person\": null, \"target_object\": null}'}"
```

### 9.4 Tópicos side-effect

```bash
# (container) — cada um noutro terminal se quiser ver em tempo real
ros2 topic echo /plano_execucao_fisica
ros2 topic echo /plano_rejeitado
ros2 topic echo /bt_status
ros2 topic echo /pipeline/trace    # só com pipeline_trace:=1
```

Echo dedicado do trace:

```bash
# (container)
ros2 run lara_nlp pipeline_trace_echo
```

### 9.5 Smoke de inferência (sem ROS service)

```bash
# (container)
cd /bill/bill_ws/src/lara/src/lara_nlp
python3 -m lara_nlp.experiments.smoke_lara_inference \
  --prompt "go to the kitchen and find a person"
```

### 9.6 GUI Gradio (opcional)

Com a pipeline a correr:

```bash
# (container)
python3 /bill/bill_ws/src/lara/src/lara_nlp/gui_lara.py
```

No host (`network_mode: host`): [http://127.0.0.1:7860](http://127.0.0.1:7860)

Tester interativo no terminal:

```bash
# (container)
python3 /bill/bill_ws/src/lara/src/lara_nlp/manual_prompt_tester.py
```

---

## 10. Avaliação e métricas

Com a pipeline do passo 8 a correr.

### 10.1 Avaliador com gabarito (holdout 30)

```bash
# (container)
cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 run lara_nlp evaluator_node
```

Env vars:

| Variável | Default | Efeito |
| -------- | ------- | ------ |
| `LARA_EVAL_DATASET` | `dataset_validacao.jsonl` | JSONL em `data/` ou path |
| `LARA_EVAL_OUTPUT_CSV` | `resultados_validacao.csv` | CSV em `outputs/` |
| `LARA_EVAL_TIMEOUT_S` | `20` | Timeout por chamada |

Exemplo:

```bash
LARA_EVAL_DATASET=dataset_validacao.jsonl \
LARA_EVAL_OUTPUT_CSV=resultados_validacao.csv \
LARA_EVAL_TIMEOUT_S=30 \
  ros2 run lara_nlp evaluator_node
```

Saída típica: `/bill/bill_ws/src/lara/outputs/resultados_validacao.csv`

### 10.2 Bateria de comandos limpos (sem gabarito)

```bash
# (container)
ros2 run lara_nlp validation_runner
```

Env vars:

| Variável | Default | Efeito |
| -------- | ------- | ------ |
| `LARA_VALIDATION_COMMANDS` | `comandos_validacao.txt` | Lista em `data/` |
| `LARA_VALIDATION_OUTPUT_CSV` | `resultados_validacao_comandos.csv` | CSV em `outputs/` |
| `LARA_VALIDATION_TIMEOUT` | `30` | Timeout por comando |

### 10.3 Resumo e gráficos pós-CSV

```bash
# (container)
cd /bill/bill_ws/src/lara/src/lara_nlp
python3 resumo_avaliacao_csv.py
# ou:
python3 resumo_avaliacao_csv.py \
  --csv /bill/bill_ws/src/lara/outputs/resultados_validacao.csv \
  --out-txt /bill/bill_ws/src/lara/outputs/resumo_validacao.txt

python3 analisar_resultados.py
# grava pizza_sucesso_*.png e grafico_latencia_*.png em outputs/
```

Override do CSV: `export LARA_ANALISE_CSV=/caminho/para.csv`

### 10.4 Outros scripts de métricas

```bash
# (container)
cd /bill/bill_ws/src/lara/src/lara_nlp
python3 -m lara_nlp.experiments.benchmark_lara
python3 -m lara_nlp.experiments.incremental_validation
python3 -m lara_nlp.utils.audit_pipeline
# → outputs/auditoria_lara_2026.md
python3 -m lara_nlp.utils.offline_weak_label_eval
# → outputs/offline_weak_label_metrics.json
```

---

## 11. Robô completo: GPSR e OperatorCommand

### 11.1 Pré-requisito de navegação (keepout / Nav2)

`gpsr.launch.py` **não** inclui Nav2. Suba a navegação **primeiro**:

```bash
# (container) — Terminal Navi
cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 launch navi_bringup keepout_bringup.launch.py
```

Argumentos úteis do keepout:

| Argumento | Default | Efeito |
| --------- | ------- | ------ |
| `rviz` | `true` | Abre RViz |
| `rviz_config` | `navigation_keepout.rviz` | Config RViz |
| `use_sim_time` | `False` | Sim time |

Isto sobe (entre outros): `real_bill.launch.py` (base), lidar Leishen,
`rf2o_laser_odometry`, localização AMCL, Nav2 keepout, câmara OpenNI.

Calibre `instruction_point` (e outras poses) em
[locations.py](../bill_ws/src/mission_control/mission_control/locations.py)
para a arena. Por defeito `instruction_point` usa as coords da `reception`
(placeholder).

### 11.2 Missão GPSR (`GeneralPurpose`) — launch único de skills + LARA

Com o keepout já a correr:

```bash
# (container) — Terminal GPSR
cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 launch bill_bringup gpsr.launch.py
```

O que sobe:

- `lara.launch.py` com `kb_validation:=true`
- `speech`, `hearing` (Whisper `large-v3-turbo-int8-ct2`)
- `navigation/go_to_location`
- `vision/object_recognition`, `object_position`, `face_recognition`
- `mission_control` com `mission:=GeneralPurpose`, `num_threads:=4`
- braço (`moveit_real_attach.launch.py`) e ASUS Xtion

Fluxo por viagem:

1. `Speak` intro
2. `GoToLocation(instruction_point)`
3. `Hear` (uma instrução)
4. `/lara_nlp/interpret` → `/lara_nlp/orchestrate`
5. Despacho das skills da BT
6. Volta ao `instruction_point`
7. Repete até `INSTRUCTION_LIMIT` (3)
8. `Speak "Mission complete."` + PDF

### 11.3 Missão `OperatorCommand` (sem launch dedicado)

Não existe `operator_command.launch.py`. Monte manualmente:

```bash
# (container) — Terminal 1: pipeline LARA
ros2 launch bill_bringup lara.launch.py kb_validation:=true

# (container) — Terminal 2: skills mínimas
ros2 run speech speech
ros2 run hearing hearing --ros-args \
  -p model_size:=Zoont/faster-whisper-large-v3-turbo-int8-ct2
ros2 run navigation go_to_location
ros2 run vision face_recognition
ros2 run vision object_recognition
ros2 run vision object_position

# (container) — Terminal 3: missão
ros2 run mission_control mission_control --ros-args \
  -p mission:=OperatorCommand \
  -p num_threads:=4
```

Fluxo: `Hear` → interpret → orchestrate → skills em loop contínuo.

Mapeamento de ações LARA → skills: ver
[LARA_INTEGRATION.md](LARA_INTEGRATION.md) (`LaraMixin`).

### 11.4 Visualização com RViz (navegação)

Pré-requisito de display: passo [1.4](#14-display-gui--gradio--rviz)
(`xhost +local:root`). O `./container.sh` já o chama no início.

#### Launch integrado (default)

O `keepout_bringup.launch.py` do passo 11.1 já abre o RViz:

- `rviz:=true` (default)
- `rviz_config:=navigation_keepout.rviz` (default)

```bash
# (container) — Terminal Navi
ros2 launch navi_bringup keepout_bringup.launch.py
# RViz abre automaticamente com navigation_keepout.rviz
```

#### Configs disponíveis

Ficheiros em `navi_navigation/rviz/` (pacote `navi_navigation`):

| Config | Uso |
| ------ | --- |
| `navigation_keepout.rviz` | Default; mapa + Nav2 + camadas de keepout |
| `navigation.rviz` | Navegação sem keepout |
| `mapping.rviz` | Mapeamento SLAM |

Trocar a config no launch:

```bash
# (container)
ros2 launch navi_bringup keepout_bringup.launch.py \
  rviz_config:=navigation.rviz
```

#### Modo headless (sem RViz)

Útil em arena sem monitor ou quando só precisa do Nav2:

```bash
# (container)
ros2 launch navi_bringup keepout_bringup.launch.py rviz:=false
```

#### RViz avulso (sem reiniciar o bringup)

Com o keepout já a correr noutro terminal:

```bash
# (container)
ros2 run rviz2 rviz2 \
  -d $(ros2 pkg prefix navi_navigation)/share/navi_navigation/rviz/navigation_keepout.rviz
```

#### DISPLAY em terminal extra (`docker exec`)

Se o RViz não abrir num shell aberto via
`docker compose … exec` (em vez do `./container.sh`):

```bash
# (container)
export DISPLAY=:0   # mesmo valor do host
```

---

## 12. Simulação Gazebo: arena 3D + LARA

Caminho paralelo ao passo 11 (robô real). Aqui sobe o **Gazebo** com o modelo
do BILL e a arena em 3D, mais SLAM + Nav2, para validar a pipeline LARA sem
hardware.

Pré-requisito de display: passo [1.4](#14-display-gui--gradio--rviz)
(`xhost +local:root`). Detalhes adicionais:
[LARA_INTEGRATION.md §9.1](LARA_INTEGRATION.md).

### 12.1 Subir a simulação (Gazebo + BILL + arena)

Um único launch sobe Gazebo, spawn do robô, SLAM, Nav2, `go_to_location` e
RViz (por default):

```bash
# (container) — Terminal Sim
cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 launch bill_bringup sim_lara_nav.launch.py
```

O que deve aparecer:

- Janela do **Gazebo** com a arena (`arena_env.world`) e o modelo 3D do BILL
- Após ~24 s, **RViz** com `navigation.rviz` (mapa SLAM + Nav2)

Argumentos úteis:

| Argumento | Default | Efeito |
| --------- | ------- | ------ |
| `world` | `arena_env.world` | Mundo Gazebo (`empty.world` = mais leve) |
| `rviz` | `true` | Abre RViz com config Nav2 |
| `camera_on` | `false` | Câmara RGB-D simulada (off poupa GPU/CPU) |
| `use_sim_time` | `true` | Usa `/clock` do Gazebo |

Timing interno do launch (após o start):

| Tempo | O que sobe |
| ----- | ---------- |
| t+0 s | Gazebo + spawn do BILL |
| t+18 s | SLAM Toolbox (mapa ao vivo) |
| t+22 s | Nav2 + `go_to_location` |
| t+24 s | RViz (se `rviz:=true`) |

**RTF lento:** com `arena_env` e malhas STL o Real-Time Factor no canto da
janela Gazebo fica ~20% — o movimento parece câmara lenta. Para testes de
drive/Nav2 mais rápidos, use a [variante leve](#124-variante-leve-mundo-vazio-gpu-economizada).

Waypoints em
[locations.py](../bill_ws/src/mission_control/mission_control/locations.py)
estão no frame **`map`** (origem ≈ spawn SLAM). O Gazebo 3D **não** define
cômodos automaticamente — `kitchen` é um ponto `(x, y)` calibrado.

#### Calibrar `kitchen` (e outros locais) — SOP

O Nav2 marca `Goal succeeded` quando o robô chega perto do ponto em
`locations.py`, **não** quando chega ao retângulo amarelo visual. Se o
waypoint estiver na sala de estar, a missão “conclui” no sítio errado.

```bash
# (container) — com sim_lara_nav + RViz (Fixed Frame = map)
cd /bill/bill_ws && source install/setup.bash

# 1) Ferramenta de calibração
ros2 run mission_control calibrate_locations --ros-args \
  -p location_name:=kitchen \
  -p use_sim_time:=true

# 2) No RViz: 2D Goal Pose no chão LIVRE em frente à cozinha (amarelo)
#    → o script grava config/locations_calibrated.yaml

# 3) Reiniciar go_to_location / sim_lara_nav para carregar o overlay

# 4) Validar (critério: robô no Gazebo junto ao amarelo)
ros2 service call /go_to_location bill_interfaces/srv/GoToLocationSrv \
  "{location_name: 'kitchen'}"

# Pose atual do robô (opcional)
ros2 run tf2_ros tf2_echo map base_footprint
```

Aliases LARA (`kitchen` → `shelf cozinha`) partilham a mesma pose no overlay.

### 12.2 Testar LARA no simulador

Espere o Gazebo estabilizar (~25 s) e o RViz mostrar o mapa a construir.
Depois, noutros terminais:

```bash
# (container) — Terminal LARA
cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 launch bill_bringup lara.launch.py kb_validation:=true
```

```bash
# (container) — Terminal Missão
cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 run mission_control mission_control --ros-args \
  -p mission:=OperatorCommand \
  -p num_threads:=4
```

Fluxo no simulador:

```mermaid
flowchart LR
  gazebo[sim_lara_nav] --> slam[SLAM_map]
  slam --> nav2[Nav2]
  nav2 --> goto[go_to_location]
  lara[lara.launch.py] --> interpret["lara_nlp/interpret"]
  interpret --> orchestrate["lara_nlp/orchestrate"]
  orchestrate --> plano["/plano_execucao_fisica"]
  plano --> bt[behavior_tree_executor]
  bt -->|"NAVIGATE"| goto
  orchestrate --> mc[OperatorCommand]
  mc -->|"GoToLocation skill"| goto
```

Há **dois caminhos** até o Nav2:

1. **Smoke / BT** (12.3): `behavior_tree_executor` chama `go_to_location` direto
2. **OperatorCommand** (este passo): `mission_control` interpreta a BT e
   despacha a skill `GoToLocation`

Com `OperatorCommand`, diga (ou publique) uma instrução em inglês; o
`mission_control` chama interpret → orchestrate e despacha `GoToLocation`
no Gazebo.

**VRAM:** LARA (~3 GB) + Gazebo partilham a mesma GPU. Se OOM, feche RViz
(`rviz:=false`), use `empty.world`, ou baixe `LARA_MAX_SEQ_LENGTH` (passo 3.4 /
troubleshooting 13.2).

### 12.3 Smoke test rápido (sem mission_control)

Com `sim_lara_nav` e `lara.launch.py` a correr, sem subir a missão
`OperatorCommand`. O `behavior_tree_executor` (dentro de `lara.launch.py`)
recebe `/plano_execucao_fisica` e, para ações **NAVIGATE**, chama o serviço
`go_to_location` → Nav2 → o BILL move-se no Gazebo.

Fluxo:

```mermaid
flowchart LR
  interpret["lara_nlp/interpret"] --> orchestrate["lara_nlp/orchestrate"]
  orchestrate --> plano["/plano_execucao_fisica"]
  plano --> bt["behavior_tree_executor"]
  bt -->|"NAVIGATE"| goto["go_to_location"]
  goto --> nav2[Nav2]
  nav2 --> gazebo[Gazebo]
```

```bash
# (container) — Terminal Teste
cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
source install/setup.bash

# 1) Interpretar
ros2 service call /lara_nlp/interpret lara_interfaces/srv/InterpretCommand \
  "{command: 'go to the kitchen and find a person'}"

# 2) Orquestrar (copie o plan_json da resposta; exemplo mínimo NAVIGATE:)
ros2 service call /lara_nlp/orchestrate lara_interfaces/srv/OrchestrateCommand \
  "{plan_json: '{\"intent\": \"NAVIGATE\", \"source_location\": null, \"destination_location\": \"kitchen\", \"target_person\": null, \"target_object\": null}'}"
```

Confirmação (noutros terminais, em paralelo):

```bash
# (container)
ros2 topic echo /plano_execucao_fisica
ros2 topic echo /bt_status
ros2 service list | grep -E 'lara_nlp|go_to_location'
```

O que deve aparecer nos logs do `behavior_tree_executor`:

1. `Missão #N iniciada`
2. `[NAVIGATE] Enviando goal: kitchen`
3. O robô **move-se no Gazebo** em direção ao waypoint `kitchen`
4. `[NAVIGATE] resultado success=True` → `MISSÃO CONCLUÍDA COM SUCESSO!`

Critério de sucesso: `success: true` no interpret, plano em
`/plano_execucao_fisica`, e movimento visível no Gazebo (não apenas
`[EXECUTING] NAVIGATE` + sucesso instantâneo).

**Pré-requisitos:**

- `sim_lara_nav.launch.py` já a correr (serviço `go_to_location` ativo)
- waypoint `kitchen` definido em
  [locations.py](../bill_ws/src/mission_control/mission_control/locations.py)
- se a navegação for lenta (RTF baixo), aumente o timeout da missão:
  `export LARA_BT_MISSION_TIMEOUT_S=180` antes de `lara.launch.py`

**Rebuild após alterar o executor:**

```bash
# (container)
cd /bill/bill_ws
colcon build --packages-select lara_nlp --symlink-install
source install/setup.bash
```
### 12.4 Variante leve (mundo vazio, GPU economizada)

Quando a VRAM apertar (LARA + arena com malhas) ou só precisar de testar
drive/Nav2 + LARA:

```bash
# (container)
ros2 launch bill_bringup sim_lara_nav.launch.py \
  world:=empty.world camera_on:=false rviz:=false
```

Sem janela 3D da arena completa, mas com física, odometria e Nav2. Depois
suba LARA e o smoke test (12.3) ou `OperatorCommand` (12.2) como acima.

Validação automatizada (opcional):

```bash
# (container) — estático (pacotes/launch)
./scripts/validate_sim_lara_nav.sh
# com a sim já a correr:
./scripts/validate_sim_lara_nav.sh --runtime
```

---

## 13. Checklist de sanidade e troubleshooting

### 13.1 Checklist

| Verificação | Comando / critério |
| ----------- | ------------------ |
| GPU no container | `nvidia-smi` |
| Pesos LoRA | `ls /bill/bill_ws/src/lara/models/lara_lora_v2/adapter_config.json` |
| Pacotes ROS | `ros2 pkg list \| grep lara` |
| Serviços | `ros2 service list \| grep lara_nlp` |
| CUDA Python | `python3 -c "import torch; print(torch.cuda.is_available())"` |
| Unsloth | `python3 -c "import unsloth; print('ok')"` |
| CommandGenerator | `ls /bill/bill_ws/src/lara/src/lara_nlp/CommandGenerator` |
| Submodule hardware | `ls bill_ws/src/hardware/navi_hardware` no host |

### 13.2 Problemas comuns

**Docker sem GPU**

```bash
# (host)
sudo ./setup_gpu.sh
sudo systemctl restart docker
docker run --rm --gpus all nvidia/cuda:12.0.0-base-ubuntu22.04 nvidia-smi
./container.sh --gpu
```

**OOM na inferência**

- A 3050 Laptop costuma expor ~3,7–4 GB ao CUDA; o modelo 4-bit já ocupa ~3 GB.
- Preferir `LARA_MAX_SEQ_LENGTH=1024` (compose) e evitar `1536` do
  `lara.launch.py` se a VRAM apertar.
- `LARA_GPU_MEM_FRACTION=0.32` é baixo demais para carregar o modelo nesta GPU
  — use `0.90` ou `0` (sem teto) se LARA for o único processo pesado.
- Feche Ollama/YOLO/Whisper se precisar de margem.
- Após OOM no `generate`, o nó retenta com menos tokens; se falhar, responde
  erro no serviço (não migra 4-bit para CPU).

**`ros2: command not found`**

```bash
source /opt/ros/jazzy/setup.bash
source /bill/bill_ws/install/setup.bash
```

**Pesos não encontrados**

```bash
# (host)
echo "${LARA_LORA_HOST_PATH:-$HOME/lara/models/lara_lora_v2}"
ls -la "${LARA_LORA_HOST_PATH:-$HOME/lara/models/lara_lora_v2}"
# (container)
ls -la /bill/bill_ws/src/lara/models/lara_lora_v2
```

**Permissões após sair do container**

`container.sh` corre `chown`; se falhar:

```bash
# (host, na raiz do clone billeagle)
sudo chown -R "$USER:$USER" .
```

**Submodule hardware vazio**

```bash
# (host)
git submodule update --init --recursive bill_ws/src/hardware
```

**`python3 -m lara_nlp.…` ModuleNotFoundError**

```bash
cd /bill/bill_ws/src/lara/src/lara_nlp
# não use cd "$LARA_WORKSPACE" para módulos -m
```

---

## Fluxo resumido (primeira vez no G15)

```mermaid
flowchart TD
  hostPrep[Host_Docker_NVIDIA_mkdir_pesos]
  buildImg[build_image.sh]
  container[container.sh_gpu]
  deps[setup_lara_deps.sh]
  colcon[colcon_build_lara]
  dataset[build_dataset_lara_plus_leakage]
  train[treinar_lara_tmp]
  deploy[docker_cp_para_host]
  relaunch[compose_down_plus_container]
  pipe[lara_pipeline_launch]
  test[service_call_interpret]
  navi[keepout_bringup]
  gpsr[gpsr.launch.py]
  sim[sim_lara_nav]
  laraSim[lara_plus_OperatorCommand]
  hostPrep --> buildImg --> container --> deps --> colcon
  colcon --> dataset --> train --> deploy --> relaunch
  relaunch --> pipe --> test
  relaunch --> navi --> gpsr
  relaunch --> sim --> laraSim
```

1. Host preparado → 2. Build imagem → 3. `./container.sh --gpu` →
4. `setup_lara_deps.sh` → 5. `colcon build` → 6. Dataset + treino →
7. `docker cp` pesos → 8. Reiniciar container → 9. Pipeline + service call →
10. (arena real) keepout + `gpsr.launch.py` **ou**
    (sim) `sim_lara_nav` + LARA + `OperatorCommand`.
