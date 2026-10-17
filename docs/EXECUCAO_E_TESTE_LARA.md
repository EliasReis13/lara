# Referência: execução e testes do LARA

Complemento ao [GUIA_COMPLETO_LARA.md](GUIA_COMPLETO_LARA.md). Aqui ficam
matrizes de nós/serviços/tópicos, inventário completo de CLIs e
troubleshooting — sem repetir o fluxo linear “do zero”.

Hardware de referência: Dell G15 · RTX 3050 6 GB · Phi-3.5-mini 4-bit + LoRA.

Ver também: [TREINAMENTO_LARA.md](TREINAMENTO_LARA.md),
[LARA_INTEGRATION.md](LARA_INTEGRATION.md),
[README.md](README.md).

---

## 1. Infraestrutura Docker (resumo de comandos)

```bash
# (host, raiz do billeagle)
./build_image.sh
./container.sh --gpu          # ou --cpu / auto
./restart_docker.sh
docker compose --profile gpu ps
docker compose --profile gpu exec bill-gpu bash -l
docker compose --profile gpu down
```

| Serviço | Profile | GPU | Container name |
| ------- | ------- | --- | -------------- |
| `bill_b26fe` | (default) | não | `bill_b26fe` |
| `bill-gpu` | `gpu` | `gpus: all` | `bill-gpu` |

Volume de pesos:

```text
${LARA_LORA_HOST_PATH:-${HOME}/lara/models/lara_lora_v2}
  → /bill/bill_ws/src/lara/models/lara_lora_v2:ro
```

`network_mode: host`. `CMD` da imagem: `setup_lara_deps.sh` + `ollama serve`.

### Env LARA no Compose

| Variável | Default compose | Notas |
| -------- | --------------- | ----- |
| `LARA_WORKSPACE` | `/bill/bill_ws/src/lara` | — |
| `LARA_GPU_MEM_FRACTION` | `0.90` (`0` = uncapped) | Dockerfile ENV tem `0.32` (sobrescrito) |
| `LARA_CPU_THREADS` | `3` | — |
| `LARA_MAX_SEQ_LENGTH` | `1024` | Dockerfile ENV tem `1536` (sobrescrito) |
| `LARA_LORA_R` | `8` | — |

`lara.launch.py` (bill_bringup) reaplica `gpu_mem_fraction:=0.32` e
`LARA_MAX_SEQ_LENGTH=1536` nos nós — ver [LARA_INTEGRATION.md](LARA_INTEGRATION.md).

---

## 2. Workspace e build

```bash
# (container)
cd /bill && bash ./scripts/setup_lara_deps.sh

cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
colcon build --packages-select lara_interfaces lara_nlp
source install/setup.bash

# com missões / bringup:
colcon build --packages-select \
  lara_interfaces lara_nlp mission_control bill_bringup
source install/setup.bash

# workspace completo (obrigatório: source, não ./):
source /bill/bill_ws/ros2_build.sh

colcon test --packages-select lara_nlp
colcon test-result --verbose
```

Pacotes LARA:

| Pacote | Tipo | Papel |
| ------ | ---- | ----- |
| `lara_interfaces` | ament_cmake | `.srv` Interpret / Orchestrate |
| `lara_nlp` | ament_python | Nós + CLIs da pipeline |
| `testes_tcc` (archive) | legado | Não usar no fluxo atual |

`bill_ws/src/lara` **não** é submodule (código versionado no billeagle).
Único submodule: `bill_ws/src/hardware`.

O `entrypoint.sh` e o compose internos de `bill_ws/src/lara/` são do modo
standalone (`/root/lara`) e **não** são usados por `./container.sh`.

---

## 3. Pipeline NLP — launches

### 3.1 `lara_nlp/lara_pipeline.launch.py`

```bash
ros2 launch lara_nlp lara_pipeline.launch.py kb_validation:=true
```

| Argumento | Default | Env / efeito |
| --------- | ------- | ------------ |
| `max_new_tokens` | `160` | `LARA_MAX_NEW_TOKENS` |
| `tick_period_s` | `0.5` | `LARA_BT_TICK_PERIOD_S` |
| `mission_timeout_s` | `60` | `LARA_BT_MISSION_TIMEOUT_S` |
| `preempt` | `true` | `LARA_BT_PREEMPT` |
| `log_level` | `info` | `--ros-args --log-level` |
| `pipeline_trace` | `0` | `LARA_PIPELINE_TRACE` |
| `kb_validation` | `false` | `LARA_KB_VALIDATION` |

### 3.2 `bill_bringup/lara.launch.py`

Mesmos três nós + args extras `lara_workspace`, `gpu_mem_fraction` (default
`0.32`), `cpu_threads` (default `3`). Fixa `LARA_MAX_SEQ_LENGTH=1536`.

```bash
ros2 launch bill_bringup lara.launch.py \
  kb_validation:=true \
  gpu_mem_fraction:=0.90
```

---

## 4. Matriz de nós ROS

| Node name | Executable (`ros2 run lara_nlp …`) | Oferece | Consome | Publica | Subscreve |
| --------- | ---------------------------------- | ------- | ------- | ------- | --------- |
| `lara_interpretation_node` | `interpretation_node` | `/lara_nlp/interpret` (`InterpretCommand`) | — | `/pipeline/trace` (se trace on) | — |
| `yasmin_orchestrator` | `orchestrator_node` (alias `yasmin_orchestrator_node`) | `/lara_nlp/orchestrate` (`OrchestrateCommand`) | — | `/plano_execucao_fisica`, `/plano_rejeitado`, `/pipeline/trace` | — |
| `behavior_tree_executor` | `behavior_tree_executor` | — | — | `/bt_status` | `/plano_execucao_fisica` |
| `lara_evaluator` | `evaluator_node` | — | `/lara_nlp/interpret` | — | — |
| `validation_runner` | `validation_runner` | — | `/lara_nlp/interpret`, `/lara_nlp/orchestrate` | — | — |
| `pipeline_trace_echo` | `pipeline_trace_echo` | — | — | — | `/pipeline/trace` |

Todos os tópicos acima usam `std_msgs/msg/String`.

**Não há `declare_parameter` nos nós LARA** — configuração via variáveis de
ambiente (e `additional_env` dos launches).

### Entry points (`setup.py`)

```text
interpretation_node
evaluator_node
orchestrator_node
yasmin_orchestrator_node
pipeline_trace_echo
behavior_tree_executor
validation_runner
```

---

## 5. Serviços e mensagens

### 5.1 `InterpretCommand.srv`

```text
string command
---
string plan_json
bool success
string error_message
```

```bash
ros2 service call /lara_nlp/interpret lara_interfaces/srv/InterpretCommand \
  "{command: 'Follow Samuel from the sink to the kitchen'}"

ros2 interface show lara_interfaces/srv/InterpretCommand
```

### 5.2 `OrchestrateCommand.srv`

```text
string plan_json
---
string execution_plan
bool success
string rejection_reason
```

```bash
ros2 service call /lara_nlp/orchestrate lara_interfaces/srv/OrchestrateCommand \
  "{plan_json: '{\"intent\": \"NAVIGATE\", \"destination_location\": \"kitchen\", \"source_location\": null, \"target_person\": null, \"target_object\": null}'}"
```

### 5.3 Observação de tópicos

```bash
ros2 topic echo /plano_execucao_fisica
ros2 topic echo /plano_rejeitado
ros2 topic echo /bt_status
ros2 topic echo /pipeline/trace
ros2 run lara_nlp pipeline_trace_echo
ros2 service list | grep lara_nlp
```

---

## 6. Env vars de runtime (inventário)

### Hardware / modelo (`hardware_profile.py`)

| Variável | Default | Usado por |
| -------- | ------- | --------- |
| `LARA_WORKSPACE` | `/root/lara` (código); compose: `/bill/bill_ws/src/lara` | Quase tudo |
| `LARA_MAX_SEQ_LENGTH` | `1024` | Inferência / treino |
| `LARA_GPU_MEM_FRACTION` | `0.90` (`<=0` = uncapped) | `apply_hardware_limits` |
| `LARA_CPU_THREADS` | `3` | OMP/MKL/torch |
| `LARA_LORA_R` | `8` | Treino |
| `LARA_BASE_MODEL` | `unsloth/Phi-3.5-mini-instruct` | Treino / load |

### Pipeline

| Variável | Default | Nó |
| -------- | ------- | --- |
| `LARA_MAX_NEW_TOKENS` | `160` | interpretation |
| `LARA_PIPELINE_TRACE` | vazio (off) | interpretation + orchestrator |
| `LARA_KB_VALIDATION` | `false` | orchestrator |
| `LARA_BT_TICK_PERIOD_S` | `0.5` | BT executor |
| `LARA_BT_MISSION_TIMEOUT_S` | `60` | BT executor |
| `LARA_BT_PREEMPT` | `true` | BT executor |

### Avaliação

| Variável | Default | Script / nó |
| -------- | ------- | ----------- |
| `LARA_EVAL_DATASET` | `dataset_validacao.jsonl` | `evaluator_node` |
| `LARA_EVAL_OUTPUT_CSV` | `resultados_validacao.csv` (ou derivado) | `evaluator_node` |
| `LARA_EVAL_TIMEOUT_S` | `20` | `evaluator_node` |
| `LARA_VALIDATION_COMMANDS` | `comandos_validacao.txt` | `validation_runner` |
| `LARA_VALIDATION_OUTPUT_CSV` | `resultados_validacao_comandos.csv` | `validation_runner` |
| `LARA_VALIDATION_TIMEOUT` | `30` | `validation_runner` |
| `LARA_ANALISE_CSV` | auto | `resumo_avaliacao_csv.py`, `analisar_resultados.py` |

### Outros

| Variável | Uso |
| -------- | --- |
| `GEMINI_API_KEY` | `gerar_dataset_treino`, `agente_yasmin`, `listar.py` |
| `LARA_LORA_HOST_PATH` | Path no host montado pelo compose |
| `LARA_DEPS_ROOT` | Default `/opt/lara_deps` em `setup_lara_deps.sh` |

---

## 7. Inventário de CLIs (fora de `ros2 run`)

Cwd recomendado para `python3 -m lara_nlp.…`:

```bash
cd /bill/bill_ws/src/lara/src/lara_nlp
```

### 7.1 Top-level `src/lara_nlp/*.py`

| Script | Invocação | Flags principais | Saída |
| ------ | --------- | ---------------- | ----- |
| `gui_lara.py` | `python3 …/gui_lara.py` | — | Gradio `:7860` |
| `manual_prompt_tester.py` | `python3 …/manual_prompt_tester.py` | — | stdout |
| `gerar_dataset.py` | `python3 gerar_dataset.py` | `-n` (30), `--txt` (`comandos_validacao.txt`), `--jsonl` (`dataset_validacao.jsonl`), `--so-txt`, `--so-jsonl` | `data/` |
| `resumo_avaliacao_csv.py` | `python3 resumo_avaliacao_csv.py` | `--csv`, `--out-txt` | stdout + `outputs/resumo_*.txt` |
| `analisar_resultados.py` | `python3 analisar_resultados.py` | — (`LARA_ANALISE_CSV`) | PNGs em `outputs/` |
| `verificar_validacao_sem_treino.py` | `python3 verificar_validacao_sem_treino.py` | `--validacao`, `--treino` (**passe `dataset_lara.jsonl`**; default de `--treino` é `dataset_robocup_novo.jsonl`) | exit 0/1/2 |

### 7.2 `lara_nlp.experiments`

| Módulo | Flags | Saída |
| ------ | ----- | ----- |
| `treinar_lara` | `--dataset`, `--output`, `--base-model`, `--max-steps` (60), `--max-seq-length`, `--lora-r`, `--gpu-fraction` (0.0), `--cpu-threads` (6) | dir LoRA + `trainer_state/` |
| `smoke_lara_inference` | `--prompt` (obrigatório) | stdout |
| `benchmark_lara` | — | stdout |
| `incremental_validation` | — (const `QTD_TESTES=10`) | `outputs/tabela_validacao_orientadora.md`, CSV |

```bash
python3 -m lara_nlp.experiments.treinar_lara --help
python3 -m lara_nlp.experiments.smoke_lara_inference --prompt "go to the kitchen"
```

### 7.3 `lara_nlp.utils`

| Módulo | Flags | Saída |
| ------ | ----- | ----- |
| `build_dataset_lara` | `--workspace`, `--holdout`, `--source` (repeat), `--output`, `--dry-run` | `data/dataset_lara.jsonl` |
| `audit_pipeline` | — | `outputs/auditoria_lara_2026.md` |
| `offline_weak_label_eval` | — | `outputs/offline_weak_label_metrics.json` |
| `gerar_dataset_treino` | — (`GEMINI_API_KEY`) | append `dataset_robocup_bill.jsonl` |
| `auditar_dataset` | — | stdout |
| `limpar_dataset` | — | in-place legado |
| `visualizar_dataset` | — | stdout |
| `validar_amostra` | — | stdout |

### 7.4 Avaliação via ROS

```bash
# holdout com gabarito
LARA_EVAL_TIMEOUT_S=30 ros2 run lara_nlp evaluator_node

# bateria limpa
LARA_VALIDATION_TIMEOUT=30 ros2 run lara_nlp validation_runner
```

CSVs tipicamente em `/bill/bill_ws/src/lara/outputs/`.

### 7.5 Métricas por execução + Canvas

O `metrics_collector` (ativado com `metrics:=1`) grava uma linha JSONL por
comando e regenera `metrics_report.md` a cada run. O relatório separa três
camadas:

| Camada | O que mede |
| ------ | ---------- |
| **Pipeline LARA OK** | Plano publicado sem REJECTED (`lara_pipeline_ok`) |
| **Execução iniciada** | `mission_control` publicou STARTED (`exec_started`) |
| **Missão completa** | `/bt_status SUCCESS` |

Cada linha do relatório mostra também `lara_failure_reason` (culpa da LARA),
`exec_failure_reason` (culpa do robô/sim) e `after_tip` (falha herdada de um
tombamento no run anterior). Ver §7.6 para rodar baterias sequenciais.

```bash
# regenerar só o relatório a partir do JSONL existente:
ros2 run lara_nlp metrics_report
```

| Artefato | Caminho |
| -------- | ------- |
| JSONL / MD / JSON | `bill_ws/src/lara/outputs/metrics/` |
| Canvas (fonte git) | `bill_ws/src/lara/canvas/*.canvas.tsx` |
| Preview Cursor | symlink via `bill_ws/src/lara/scripts/sync_canvas_symlinks.sh` |

Detalhe: [`bill_ws/src/lara/canvas/README.md`](../bill_ws/src/lara/canvas/README.md).

---

### 7.6 Baterias de comandos sequenciais (TCC / overnight)

#### O que está no repositório

| Arquivo | Papel |
| ------- | ----- |
| [`bill_ws/scripts/smoke_driver.py`](../bill_ws/scripts/smoke_driver.py) | Driver: lê um arquivo de comandos e aguarda `/bt_status` entre eles |
| [`bill_ws/scripts/run_blocks.py`](../bill_ws/scripts/run_blocks.py) | Bateria longa em blocos: sobe a simulação, roda o driver, derruba e repete (retomável) |
| [`bill_ws/scripts/cmds_oracle_15.txt`](../bill_ws/scripts/cmds_oracle_15.txt) | 15 comandos padrão (NAVIGATE / FIND / COUNT) para bateria oracle |
| [`bill_ws/scripts/cmds_physics_5.txt`](../bill_ws/scripts/cmds_physics_5.txt) | 5 comandos para bateria com física (Nav2 + Gazebo) |

#### Escolher o modo

| Modo | Launch | Tempo/cmd | Indicado para |
| ---- | ------ | --------- | ------------- |
| **Oracle** (sem física) | `lara_only.launch.py` | ~7 s | Métricas do LARA, baterias longas, overnight |
| **Física** (Nav2 + Gazebo) | `sim_lara_vision.launch.py` | 30 s–10 min | Métricas do comportamento do robô |

#### Bateria oracle (1 terminal — recomendado)

```bash
# (container) — tudo num único terminal
source /opt/ros/jazzy/setup.bash
source /bill/bill_ws/install/setup.bash

# subir em background e aguardar "LARA pronta"
ros2 launch bill_bringup lara_only.launch.py \
  speech_seconds_per_word:=0.0 > /tmp/lara_only.log 2>&1 &
until grep -q "LARA pronta" /tmp/lara_only.log; do sleep 2; done
echo "Stack pronta"

# disparar comandos (15 padrão; edite o arquivo para N comandos)
python3 /bill/bill_ws/scripts/smoke_driver.py \
  /bill/bill_ws/scripts/cmds_oracle_15.txt 120

# parar o launch
kill %1
```

**Dica para overnight:** substitua `cmds_oracle_15.txt` por um arquivo com
centenas ou milhares de linhas. Com `speech_seconds_per_word:=0.0` cada
comando leva ~13–18 s (inferência + execução + pausas do driver); 1 000
comandos ≈ 3,5–5 h. O relatório é regenerado após cada comando.

#### Bateria com física (2 terminais)

```bash
# Terminal 1 (container) — launch no foreground
source /opt/ros/jazzy/setup.bash && source /bill/bill_ws/install/setup.bash
ros2 launch bill_bringup sim_lara_vision.launch.py \
  rviz:=false headless:=true speech_seconds_per_word:=0.0
# aguardar "LARA pronta" nos logs (~70 s)
```

```bash
# Terminal 2 (container) — driver
source /opt/ros/jazzy/setup.bash && source /bill/bill_ws/install/setup.bash
ros2 topic info /lara/text_command   # deve mostrar Subscription count: 1
python3 /bill/bill_ws/scripts/smoke_driver.py \
  /bill/bill_ws/scripts/cmds_physics_5.txt 600 900
```

> **Nunca** coloque launch + driver no mesmo terminal: `ros2 launch` bloqueia,
> e o driver só roda depois que o launch terminar (sem LARA).

#### Bateria longa em blocos (`run_blocks.py`)

Para centenas/milhares de comandos com física. Divide o arquivo em blocos;
para cada bloco sobe o launch, espera "LARA pronta", roda o driver, derruba
tudo (incluindo processos que sobram, como `gz sim`) e passa ao próximo. Cada
bloco começa com o robô no spawn e o mapa SLAM limpo. Se o driver abortar
(STUCK) ou o launch cair, a simulação é reiniciada e o bloco continua do
comando seguinte. **Não** suba nenhum launch antes: o script cuida disso.

```bash
# (container) — 1000 comandos com física, blocos de 200, sobrevive ao fechar o terminal
source /opt/ros/jazzy/setup.bash && source /bill/bill_ws/install/setup.bash
cd /bill/bill_ws/scripts
setsid nohup python3 -u run_blocks.py cmds_fisica_1000.txt \
  --block-size 200 --timeout 600 --hard-cap 900 --name fisica_1000 \
  > /tmp/fisica_1000.log 2>&1 &

tail -f /tmp/fisica_1000.log    # Ctrl+C sai do tail sem parar a bateria
```

Oracle em blocos: acrescente `--launch lara_only.launch.py --timeout 120`.

| Opção | Padrão | Descrição |
| ----- | ------ | --------- |
| `--block-size` | 200 | Comandos por bloco (reinício da simulação entre blocos) |
| `--name` | nome do arquivo | Pasta da bateria em `outputs/baterias/<nome>/` |
| `--launch` | `sim_lara_vision.launch.py` | Launch a usar (`lara_only.launch.py` = oracle) |
| `--launch-args` | `headless:=true rviz:=false speech_seconds_per_word:=0.0` | Args do launch |
| `--timeout` / `--hard-cap` | 300 / 900 | Repassados ao `smoke_driver.py` |
| `--ready-timeout` | 900 | Tempo máximo para aparecer "LARA pronta" |
| `--max-attempts` | 5 | Reinícios por bloco antes de pular o resto dele |
| `--max-launch-failures` | 3 | Falhas seguidas ao subir o launch antes de parar tudo |
| `--cooldown` | 15 | Espera após derrubar (liberar VRAM/portas) |

Saída em `bill_ws/src/lara/outputs/baterias/<nome>/`:

| Arquivo | Conteúdo |
| ------- | -------- |
| `state.json` | Progresso por bloco; rodar o mesmo comando de novo **retoma** de onde parou |
| `results.tsv` | Uma linha por comando: bloco, índice, resultado, tempo, comando |
| `resumo.txt` | Contagem de resultados por bloco |
| `bloco_NN_launch_K.log`, `bloco_NN_driver.log` | Logs de cada tentativa |
| `metrics/` | `metrics_runs.jsonl` + `metrics_report.md` **só desta bateria** |

Cada execução nas métricas leva `ambiente.LARA_METRICS_TAG = <nome>_bNN`, e o
relatório ganha a tabela **"Por bloco"** (LARA OK, SUCCESS, nav real,
tombamentos por bloco). Para interromper: `pkill -INT -f run_blocks.py`
(derruba a simulação e salva o progresso).

Estimativa com física: ~1,5–3 min por comando → 200 comandos ≈ 5–10 h por
bloco; 1 000 comandos ≈ 25–50 h. Use comandos com locais da simulação
(kitchen, bedroom, living_room, dining_room); locais do CommandGenerator que
não existem no mapa falham na hora com `UNKNOWN_LOCATION`.

#### Sintaxe do arquivo de comandos

```text
# linhas com # são ignoradas; linhas em branco também
go to the kitchen
go to the shelf and identify the items on it
```

#### Parâmetros do driver

```text
python3 smoke_driver.py <arquivo> [timeout_s] [hard_cap_s]
```

| Parâmetro | Padrão | Descrição |
| --------- | ------ | --------- |
| `timeout_s` | 300 | Marca `TIMEOUT` mas continua esperando a missão |
| `hard_cap_s` | max(3×timeout, 900) | Aborta a missão e para a bateria se atingido |

Use `timeout_s=120` para oracle e `timeout_s=600` para física.

#### Saída do driver

```text
[    SUCCESS mission_id=1]   47.8s  'go to the kitchen'  speech=[]
[    SUCCESS mission_id=2]   69.1s  'go to the shelf and identify...'  speech=['I found Sponge...']
[    FAILURE mission_id=3]   56.8s  'go to the bedroom and find Alice'  speech=[]
TOTAL: 2/3 SUCCESS
```

#### Relatório após a bateria

```bash
# (container ou host — se LARA_WORKSPACE estiver configurado)
python3 -m lara_nlp.metrics_report
# → bill_ws/src/lara/outputs/metrics/metrics_report.md
```

O relatório mostra as três camadas (LARA / exec. iniciada / missão) e as
tabelas de falha separadas (`motivo LARA` vs `motivo execução`).

---

## 8. Integração robô (ponte para o guia)

```bash
# Nav2 primeiro (gpsr.launch NÃO inclui keepout)
ros2 launch navi_bringup keepout_bringup.launch.py

# GPSR: LARA + skills + GeneralPurpose
ros2 launch bill_bringup gpsr.launch.py

# OperatorCommand (sem launch dedicado) — ver GUIA §11.3
ros2 run mission_control mission_control --ros-args \
  -p mission:=OperatorCommand -p num_threads:=4
```

Detalhe de mapeamento de ações e aliases:
[LARA_INTEGRATION.md](LARA_INTEGRATION.md).

---

## 9. Checklist de sanidade

| Verificação | Comando |
| ----------- | ------- |
| GPU | `nvidia-smi` |
| Pesos | `ls $LARA_WORKSPACE/models/lara_lora_v2/adapter_config.json` |
| Pacotes | `ros2 pkg list \| grep lara` |
| Serviços | `ros2 service list \| grep lara_nlp` |
| CUDA | `python3 -c "import torch; print(torch.cuda.is_available())"` |
| Unsloth | `python3 -c "import unsloth; print('ok')"` |
| Deps | `ls $LARA_WORKSPACE/src/lara_nlp/CommandGenerator` |

---

## 10. Troubleshooting

### GPU / Docker

```bash
sudo ./setup_gpu.sh
docker run --rm --gpus all nvidia/cuda:12.0.0-base-ubuntu22.04 nvidia-smi
./container.sh --gpu
# debug sem GPU (lento):
./container.sh --cpu
```

### OOM na inferência

- 3050 Laptop ~3,7–4 GB visíveis; modelo 4-bit ≈ 3 GB.
- Preferir `LARA_MAX_SEQ_LENGTH=1024`; evitar `1536` se apertar.
- `LARA_GPU_MEM_FRACTION=0.32` é insuficiente para carregar o modelo — use
  `0.90` ou `0` se LARA for o único processo pesado.
- Feche Whisper / YOLO / Ollama se precisar de margem.
- Após OOM no `generate`, o nó retenta com menos tokens; falha → erro no
  serviço (não faz fallback 4-bit→CPU).

### `ros2: command not found`

```bash
source /opt/ros/jazzy/setup.bash
source /bill/bill_ws/install/setup.bash
```

### Pesos ausentes / `Unsloth: No config file found`

```bash
echo "${LARA_LORA_HOST_PATH:-$HOME/lara/models/lara_lora_v2}"
ls -la "${LARA_LORA_HOST_PATH:-$HOME/lara/models/lara_lora_v2}"
# no container:
ls -la /bill/bill_ws/src/lara/models/lara_lora_v2
```

Treino e deploy: [TREINAMENTO_LARA.md](TREINAMENTO_LARA.md) e [GUIA §6–7](GUIA_COMPLETO_LARA.md#6-treinar-o-adaptador-lora).

### `ModuleNotFoundError: lara_nlp`

```bash
cd /bill/bill_ws/src/lara/src/lara_nlp
# NÃO use cd "$LARA_WORKSPACE" para python3 -m lara_nlp...
```

### Submodule hardware

```bash
git submodule update --init --recursive bill_ws/src/hardware
```

### Permissões após o container

`container.sh` corre `chown` no exit; se falhar:

```bash
sudo chown -R "$USER:$USER" /caminho/para/billeagle
```

---

## 11. Ficheiros importantes

| Caminho | Função |
| ------- | ------ |
| [docker-compose.yml](../docker-compose.yml) | Serviços, env LARA, volume LoRA |
| [container.sh](../container.sh) | Entrada interativa CPU/GPU |
| [Dockerfile](../Dockerfile) | Imagem ROS + Unsloth + Ollama |
| [scripts/setup_lara_deps.sh](../scripts/setup_lara_deps.sh) | CommandGenerator / yasmin / dir pesos |
| `bill_ws/src/lara/src/lara_nlp/launch/lara_pipeline.launch.py` | Launch pipeline |
| `bill_ws/src/bill_bringup/.../lara.launch.py` | Launch LARA no BILL |
| `bill_ws/src/bill_bringup/.../gpsr.launch.py` | GPSR completo |
| `bill_ws/src/lara/src/lara_interfaces/srv/*.srv` | Contratos ROS |
