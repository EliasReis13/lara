# Referência: integração LARA → bill_ws (robô BILL)

Complemento ao [GUIA_COMPLETO_LARA.md](GUIA_COMPLETO_LARA.md) (§11).
Foco: launches, `LaraMixin`, missões físicas, aliases de localização e
lacunas conhecidas.

Passo a passo completo (Docker → treino → serviço): [GUIA](GUIA_COMPLETO_LARA.md).
Execução/testes: [EXECUCAO_E_TESTE_LARA.md](EXECUCAO_E_TESTE_LARA.md).

---

## 1. Onde vive o LARA no repositório

O código LARA está em [`bill_ws/src/lara`](../bill_ws/src/lara) —
**versionado diretamente** no billeagle (não é git submodule).

O único submodule do projeto é:

```bash
# (host)
git submodule update --init --recursive bill_ws/src/hardware
```

Wiring de deps no container:

```bash
# (container) — também corre no CMD da imagem
./scripts/setup_lara_deps.sh
# symlink yasmin + CommandGenerator a partir de /opt/lara_deps
# COLCON_IGNORE em src/yasmin
# garante models/lara_lora_v2
```

Pesos LoRA (não versionados), montados pelo compose da raiz:

```text
${LARA_LORA_HOST_PATH:-${HOME}/lara/models/lara_lora_v2}
  → /bill/bill_ws/src/lara/models/lara_lora_v2:ro
```

> O `entrypoint.sh` e o `docker-compose.yml` **dentro** de `bill_ws/src/lara/`
> são do modo standalone (`/root/lara`) e **não** são usados por
> `./container.sh`.

---

## 2. Build dos pacotes envolvidos

```bash
# (container)
cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
colcon build --packages-select \
  lara_interfaces lara_nlp mission_control bill_bringup
source install/setup.bash
```

Para navegação / skills na arena, compile também os pacotes de
`bill_ws/src/hardware` (via `source ros2_build.sh` ou
`--packages-select` dos stacks `navi_*`, `arm_*`, etc.).

---

## 3. Launch `bill_bringup/lara.launch.py`

Não entra no `bill.launch.py` padrão. Sobe os três nós da pipeline NLP.

```bash
ros2 launch bill_bringup lara.launch.py
ros2 launch bill_bringup lara.launch.py kb_validation:=true
```

| Argumento | Default | Efeito |
| --------- | ------- | ------ |
| `lara_workspace` | `/bill/bill_ws/src/lara` | `LARA_WORKSPACE` |
| `max_new_tokens` | `160` | `LARA_MAX_NEW_TOKENS` |
| `gpu_mem_fraction` | `0.90` | `LARA_GPU_MEM_FRACTION` |
| `max_seq_length` | `1024` | `LARA_MAX_SEQ_LENGTH` |
| `cpu_threads` | `3` | `LARA_CPU_THREADS` |
| `tick_period_s` | `0.5` | `LARA_BT_TICK_PERIOD_S` |
| `mission_timeout_s` | `60` | `LARA_BT_MISSION_TIMEOUT_S` |
| `preempt` | `true` | `LARA_BT_PREEMPT` |
| `log_level` | `info` | log ROS |
| `pipeline_trace` | `0` | `LARA_PIPELINE_TRACE` |
| `kb_validation` | `false` | `LARA_KB_VALIDATION` |

`common_env` passa `LARA_MAX_SEQ_LENGTH` via argumento `max_seq_length` (default `1024`).

> Na RTX 3050 Laptop (~4 GB CUDA), defaults antigos `0.32` + seq `1536` davam OOM.
> Os defaults do launch já alinham ao compose (`0.90` / `1024`). Com Gazebo + Nav2
> a partilhar a GPU, se ainda falhar: `gpu_mem_fraction:=0` (sem teto) ou
> `sim_lara_nav.launch.py rviz:=false` e fechar outros processos CUDA.
>
> ```bash
> ros2 launch bill_bringup lara.launch.py \
>   kb_validation:=true \
>   gpu_mem_fraction:=0.90 \
>   max_seq_length:=1024
> ```

Nós: `lara_interpretation_node`, `yasmin_orchestrator`,
`behavior_tree_executor` (todos com `respawn=True`).

Serviços: `/lara_nlp/interpret`, `/lara_nlp/orchestrate`.

---

## 4. Launch `gpsr.launch.py` (missão GPSR)

```bash
# Pré-requisito: Nav2 / keepout JÁ a correr noutro terminal
ros2 launch navi_bringup keepout_bringup.launch.py

ros2 launch bill_bringup gpsr.launch.py
```

### O que `gpsr.launch.py` inclui

| Componente | Detalhe |
| ---------- | ------- |
| `lara.launch.py` | `kb_validation:=true` |
| `speech` | TTS |
| `hearing` | Whisper `Zoont/faster-whisper-large-v3-turbo-int8-ct2` |
| `navigation/go_to_location` | Nav2 wrapper |
| `vision/object_recognition` | YOLO |
| `vision/object_position` | Pose de objeto |
| `vision/face_recognition` | Faces |
| `mission_control` | `mission:=GeneralPurpose`, `num_threads:=4` |
| `arm_moveit_config/moveit_real_attach.launch.py` | Braço (`use_rviz:=false`) |
| `asus_xtion/asus_xtion.launch.py` | Câmara RGB-D |

### O que **não** inclui

- `keepout_bringup` / Nav2 / lidar / `real_bill` — **obrigatório** subir à parte.
- Sem Nav2, `GoToLocation(instruction_point)` falha.

### Fluxo da missão `GeneralPurpose`

1. `Speak` intro  
2. `GoToLocation(instruction_point)`  
3. `Hear` (uma instrução)  
4. `/lara_nlp/interpret` → `/lara_nlp/orchestrate`  
5. Despacho das skills da BT  
6. Volta ao `instruction_point`  
7. Repete até `INSTRUCTION_LIMIT` (3)  
8. `Speak "Mission complete."` + geração de PDF  

```mermaid
flowchart LR
  keepout[keepout_bringup] --> gpsr[gpsr.launch]
  gpsr --> lara[lara.launch]
  gpsr --> mc[GeneralPurpose]
  mc -->|interpret_orchestrate| lara
  mc -->|skills| sk[speech_hearing_nav_vision]
```

---

## 5. Missão `OperatorCommand` (sem launch dedicado)

Não existe `operator_command.launch.py`. Com Nav2 (se precisar de
navegação) e pipeline LARA:

```bash
# Terminal 1
ros2 launch bill_bringup lara.launch.py kb_validation:=true

# Terminal 2 — skills mínimas
ros2 run speech speech
ros2 run hearing hearing --ros-args \
  -p model_size:=Zoont/faster-whisper-large-v3-turbo-int8-ct2
ros2 run navigation go_to_location
ros2 run vision face_recognition
ros2 run vision object_recognition
ros2 run vision object_position

# Terminal 3
ros2 run mission_control mission_control --ros-args \
  -p mission:=OperatorCommand \
  -p num_threads:=4
```

Fluxo: loop contínuo `Hear` → interpret → orchestrate → skills.

---

## 6. `LaraMixin` (`lara_support.py`)

Ficheiro:
[`missions/lara_support.py`](../bill_ws/src/mission_control/mission_control/missions/lara_support.py)

Clients async:

- `/lara_nlp/interpret` → `lara_interfaces/srv/InterpretCommand`
- `/lara_nlp/orchestrate` → `lara_interfaces/srv/OrchestrateCommand`

Helpers: `flatten_actions`, `resolve_location` (+ `LOCATION_ALIASES` +
fuzzy `thefuzz`), `_prepare_action`, `_reset_lara_cycle`.

Missões que herdam o mixin:

- [`GeneralPurpose`](../bill_ws/src/mission_control/mission_control/missions/general_purpose.py)
- [`OperatorCommand`](../bill_ws/src/mission_control/mission_control/missions/operator_command.py)

### Mapeamento ação LARA → skill

| Ação LARA | Condição | Skill | Args |
| --------- | -------- | ----- | ---- |
| `NAVIGATE` | location resolve | `GoToLocation` | `location_name` |
| `NAVIGATE` | sem match | `Speak` | `"I don't know that location."` |
| `VISION_SEARCH` | `params.target` set | `RecognizeFaces` | `{}` |
| `VISION_SEARCH` | sem target | `RecognizeObject` | `model_name: 'preCBR.pt'` |
| `FOLLOW` | parcial | `RecognizeFaces` | `{}` (`FollowPerson` ainda não ligado) |
| `SPEAK_RESULT` / `SPEAK_INFO` / `INTERACT` | — | `Speak` | texto |
| `ANSWER_QUESTION` | QnA (Ollama) | `Speak` | resposta |
| `BRING` / `GRASP` / `COUNT_ENTITIES` / `DELIVER` | unsupported | `Speak` | fallback + log |
| desconhecida | — | `Speak` | fallback |

---

## 7. Localizações (`locations.py`)

Ficheiros:

- [`locations.py`](../bill_ws/src/mission_control/mission_control/locations.py)
  — defaults SIM (frame `map`) + merge de overlay
- [`locations_calibrated.yaml`](../bill_ws/src/mission_control/config/locations_calibrated.yaml)
  — poses medidas no RViz (sobrescrevem defaults)
- [`calibrate_locations`](../bill_ws/src/mission_control/mission_control/calibrate_locations.py)
  — nó que grava o overlay a partir de **2D Goal Pose**

Chaves: `kitchen`, `shelf cozinha`, `living_room`, `reception`,
`meeting_room`, `instruction_point`, `table`, `home`, `entrance_door`,
`operator`, waypoints de inspeção, …

**Importante:** `kitchen` e `living_room` **não** partilham a mesma pose.
`Goal succeeded` = chegou ao ponto em `locations`, não ao cômodo semântico
do Gazebo.

Calibração rápida (sim)::

    ros2 run mission_control calibrate_locations --ros-args \
      -p location_name:=kitchen -p use_sim_time:=true
    # RViz: Fixed Frame=map → 2D Goal Pose em frente ao retângulo amarelo

### `LOCATION_ALIASES` (GPSR NL → chave)

Definidos em `lara_support.py` (ex.: `kitchen` → `shelf cozinha`,
`living room` → `living_room`, `instruction point` → `instruction_point`, …).

As chaves do alias table devem existir em `locations` (defaults ou overlay).
Sem a chave, `resolve_location` falha e a missão faz
`Speak "I don't know that location."` em vez de navegar.

---

## 8. Seleção de missão no `mission_control`

```bash
ros2 run mission_control mission_control --ros-args \
  -p mission:=GeneralPurpose \
  -p num_threads:=4
```

Parâmetro `mission` = **nome da classe** CamelCase; o módulo é o snake_case
correspondente (`general_purpose.py`, `operator_command.py`, …).

Default do nó: `PeopleRecognition` (missão clássica, sem LARA).

---

## 9. keepout_bringup (navegação)

```bash
ros2 launch navi_bringup keepout_bringup.launch.py
# args: rviz:=true|false, rviz_config:=..., use_sim_time:=False
```

Inclui (resumo): `real_bill.launch.py` (base + controllers), lidar Leishen,
`rf2o_laser_odometry`, `robot_localization`, AMCL keepout, Nav2
`navigation_launch.py` com máscara keepout, câmara OpenNI.

Path: `bill_ws/src/hardware/navi_hardware/navi_bringup/launch/`.

### 9.1 Simulação (LARA + Nav2)

Para testar navegação LARA no Gazebo (SLAM ao vivo, sem mapa pré-feito):

```bash
# Terminal 1 — sim + SLAM + Nav2 + go_to_location
ros2 launch bill_bringup sim_lara_nav.launch.py

# Terminal 2 — pipeline LARA
ros2 launch bill_bringup lara.launch.py kb_validation:=true

# Terminal 3 — missão (ex.: OperatorCommand)
ros2 run mission_control mission_control --ros-args \
  -p mission:=OperatorCommand -p num_threads:=4
```

Validação estática: `./scripts/validate_sim_lara_nav.sh`
(com sim a correr: `./scripts/validate_sim_lara_nav.sh --runtime`).

**Robô “lento” no Gazebo:** olhe o **RTF** (canto da janela). `arena_env`
com malhas STL gera RTF ~20% — movimento parece câmara lenta. Use
`world:=empty.world camera_on:=false rviz:=false` para testes de drive/Nav2,
ou pub `/cmd_vel` com `linear.x` até ~0.35. Nav2 no sim usa caps DWB mais altos
via `sim_lara_nav.launch.py`.

Waypoints em `mission_control/locations.py` estão relativos à origem SLAM
(spawn). Recalibrar com `ros2 run tf2_ros tf2_echo map base_footprint`.

---

## 10. Treino offline (ponte)

Cwd correto e fluxo completo: [TREINAMENTO_LARA.md](TREINAMENTO_LARA.md).

```bash
cd /bill/bill_ws/src/lara/src/lara_nlp
python3 -m lara_nlp.utils.build_dataset_lara
python3 -m lara_nlp.experiments.treinar_lara \
  --dataset data/dataset_lara.jsonl \
  --output /tmp/lara_lora_novo \
  --max-steps 100 \
  --max-seq-length 1024 \
  --gpu-fraction 0.0 \
  --cpu-threads 6
# depois: docker cp → ~/lara/models/lara_lora_v2 e reiniciar container
```

---

## 11. Lacunas / próximos passos

- Grasp real (`BRING`/`GRASP`) quando `Pick`/`Place` + pose de objeto estiverem maduros.
- `COUNT_ENTITIES` quando existir skill de contagem no bill_ws.
- Ligar `FOLLOW` a `FollowPerson` com `PoseStamped` estável da visão.
- Completar `locations.py` para cobrir todos os alvos de `LOCATION_ALIASES`.
- Launch dedicado para `OperatorCommand` (hoje montagem manual).

