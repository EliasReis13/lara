# LARA — Ambiente de Simulação Integrada (`simulation`)

Esta branch reúne o ambiente completo utilizado para **executar, simular e avaliar o LARA** (*Language-to-Action Robotic Architecture*) integrado ao workspace ROS 2 Jazzy do robô **BILL** (`bill_ws`), incluindo simulação física no **Gazebo + Nav2**, simulação leve em modo **Oracle** e os scripts de execução em lote de comandos e coleta de métricas.

> **Organização das branches deste repositório:**
> - **`main`**: versão *standalone* e limpa do LARA (`lara_interfaces` + `lara_nlp`), pronta para uso isolado.
> - **`simulation`** *(esta branch)*: workspace completo de integração e simulação (`bill_ws`) com os launches, driver sequencial e orquestrador de baterias usados nos experimentos.

---

## Arquitetura da Pipeline Simulada

```text
Comando (texto / arquivo .txt)
  └─► /lara_nlp/interpret (Phi-3.5-mini 4-bit + LoRA + fallback de entidades)
        └─► /lara_nlp/orchestrate (Validation Gate + YASMIN)
              ├─► /plano_rejeitado (se inválido)
              └─► /plano_execucao_fisica
                    └─► Behavior Tree Executor ─► mission_control
                          ├─► Modo Física: Gazebo + Nav2 + Oracle Vision + Sim Speech
                          └─► Modo Oracle: Oracle Nav + Oracle Vision + Sim Speech
                                └─► /bt_status ─► metrics_collector (JSONL + relatório)
```

---

## Estrutura do Repositório

```text
.
├── Dockerfile                         # Imagem ROS 2 Jazzy + stack de IA/simulação
├── docker-compose.yml                 # Serviços bill_b26fe (CPU) e bill-gpu (GPU)
├── build_image.sh                     # Build da imagem Docker
├── container.sh                       # Inicialização e acesso ao container (--gpu / --cpu)
├── restart_docker.sh                  # Reinício rápido do container
├── setup_gpu.sh                       # Configuração de suporte NVIDIA no host
├── scripts/
│   ├── setup_lara_deps.sh             # Clona/vincula dependências externas (yasmin, CommandGenerator)
│   └── validate_sim_lara_nav.sh       # Validação automatizada de navegação simulada
├── docs/                              # Guias detalhados de integração, execução e treino
└── bill_ws/
    ├── scripts/
    │   ├── smoke_driver.py            # Envia comandos sequenciais e aguarda /bt_status
    │   ├── run_blocks.py              # Executa baterias em blocos com reinício e retomada (state.json)
    │   ├── supervise_fisica_1000_complete.sh  # Supervisor overnight para completar baterias longas
    │   ├── cmds_oracle_15.txt         # Bateria curta (15 comandos) para modo Oracle
    │   ├── cmds_physics_5.txt         # Bateria curta (5 comandos) para modo Física
    │   ├── cmds_fisica_1000.txt       # Bateria de 1000 comandos GPSR
    │   ├── cmds_gpsr_1500.txt         # Conjunto expandido de 1500 comandos GPSR
    │   └── cmds_e3_rejeitados.txt     # Subconjunto de comandos rejeitados para reavaliação
    └── src/
        ├── lara/                      # Pacotes lara_interfaces e lara_nlp
        ├── bill_bringup/              # Launches de integração e simulação
        ├── mission_control/           # Skills e missões de alto nível
        ├── navigation/                # Navegação Nav2 e Oracle Nav
        ├── vision/                    # Visão real e Oracle Vision (oracle_world.yaml)
        ├── speech/                    # Síntese de fala / modo simulado
        └── hardware/                  # Descrição URDF, mundos e bringup do Gazebo
```

---

## Pré-requisitos

- Linux com Docker e Docker Compose v2.
- GPU NVIDIA com `nvidia-container-toolkit` configurado para inferência local do modelo LoRA (referência de hardware: RTX 3050 6 GB).
- **Pesos LoRA** (não versionados no Git): coloque os diretórios de pesos localmente em `bill_ws/src/lara/models/` (ex.: `lara_lora_v3` ou `lara_lora_v2`) ou aponte a variável de ambiente `LARA_MODEL_PATH` / `LARA_LORA_HOST_PATH`.

---

## Setup Rápido (Docker + Workspace ROS 2)

### 1. Subir o container no host

```bash
./build_image.sh
./container.sh --gpu
```

Para abrir um terminal adicional no container em execução:

```bash
docker compose --profile gpu exec bill-gpu bash -l
```

### 2. Preparar dependências e compilar o workspace (dentro do container)

```bash
cd /bill && bash ./scripts/setup_lara_deps.sh

cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
colcon build --packages-select lara_interfaces lara_nlp mission_control bill_bringup
source install/setup.bash
```

Para compilar todos os pacotes do workspace:

```bash
source /bill/bill_ws/ros2_build.sh
```

---

## Modos de Simulação

Os launches ficam em `bill_ws/src/bill_bringup/bill_bringup/launch/`:

| Launch | Simulador / Navegação | Visão / Fala | Quando usar |
| ------ | --------------------- | ------------ | ----------- |
| `lara_only.launch.py` | Oracle Nav (sem Gazebo) | Oracle Vision + Sim Speech | Testes rápidos de NLP, Validation Gate e orquestração em larga escala |
| `sim_lara_nav.launch.py` | Gazebo + Nav2 | Sim Speech | Validação de navegação física integrada ao LARA |
| `sim_lara_vision.launch.py` | Gazebo + Nav2 | Oracle Vision + Sim Speech | Baterias completas com física real e percepção determinística |
| `sim_lara_full.launch.py` | Gazebo + Nav2 | Stack completa | Teste de ponta a ponta com todos os subsistemas |

Exemplo de execução direta (modo Oracle):

```bash
ros2 launch bill_bringup lara_only.launch.py \
  metrics:=1 \
  speech_seconds_per_word:=0.0 \
  lara_model_path:=/bill/bill_ws/src/lara/models/lara_lora_v3
```

Exemplo com física no Gazebo (headless):

```bash
ros2 launch bill_bringup sim_lara_vision.launch.py \
  headless:=true \
  rviz:=false \
  metrics:=1 \
  speech_seconds_per_word:=0.0 \
  lara_model_path:=/bill/bill_ws/src/lara/models/lara_lora_v3
```

---

## Execução de Comandos e Baterias Experimentais

Todos os comandos abaixo são executados **dentro do container**, com ROS 2 e `bill_ws/install/setup.bash` carregados em `/bill/bill_ws/scripts`.

### 1. Teste pontual via serviço ROS 2

```bash
ros2 service call /lara_nlp/interpret lara_interfaces/srv/InterpretCommand \
  "{command: 'go to the kitchen and find a person'}"
```

### 2. Execução sequencial simples (`smoke_driver.py`)

Com um launch de simulação já ativo em outro terminal:

```bash
cd /bill/bill_ws/scripts
python3 smoke_driver.py cmds_oracle_15.txt
```

### 3. Baterias em blocos com retomada automática (`run_blocks.py`)

O `run_blocks.py` sobe a simulação, aguarda o marcador `LARA pronta`, executa um bloco de comandos via `smoke_driver.py`, derruba processos residuais e reinicia o ambiente para o bloco seguinte. O progresso é salvo em `state.json`, permitindo retomar execuções interrompidas.

**Modo Oracle (ex.: 1000 comandos em blocos de 100):**

```bash
cd /bill/bill_ws/scripts
python3 -u run_blocks.py cmds_fisica_1000.txt \
  --launch lara_only.launch.py \
  --launch-args "speech_seconds_per_word:=0.0 lara_model_path:=/bill/bill_ws/src/lara/models/lara_lora_v3" \
  --block-size 100 \
  --name e3_1000_v3_oracle
```

**Modo Física no Gazebo (ex.: 1000 comandos em blocos de 200):**

```bash
cd /bill/bill_ws/scripts
python3 -u run_blocks.py cmds_fisica_1000.txt \
  --launch sim_lara_vision.launch.py \
  --launch-args "headless:=true rviz:=false speech_seconds_per_word:=0.0 lara_model_path:=/bill/bill_ws/src/lara/models/lara_lora_v3" \
  --block-size 200 \
  --timeout 600 \
  --hard-cap 900 \
  --name fisica_1000_v3_gazebo
```

### 4. Supervisão contínua (*overnight*)

Para rodadas longas sujeitas a travamentos do simulador, o script supervisor monitora `state.json` e retoma automaticamente blocos pendentes até atingir 100% de conclusão:

```bash
cd /bill/bill_ws/scripts
./supervise_fisica_1000_complete.sh
```

---

## Métricas e Outputs Locais

Os resultados das baterias são gravados localmente em:

```text
bill_ws/src/lara/outputs/baterias/<nome_da_bateria>/
├── state.json                  # Estado de progresso para retomada
├── results.tsv                 # Resultado e tempo por comando
├── resumo.txt                  # Contagem consolidada por bloco
├── bloco_NN_launch_K.log       # Logs do launch/simulador
├── bloco_NN_driver.log         # Logs do driver de comandos
└── metrics/
    ├── metrics_runs.jsonl      # Registro estruturado por execução
    ├── metrics_data.json       # Dados agregados
    └── metrics_report.md       # Relatório Markdown consolidado
```

> **Importante:** a pasta `outputs/` (e seus logs, CSVs, JSONs e gráficos) está configurada no `.gitignore` e **não é versionada** no repositório público. Salve ou faça backup dos resultados gerados em uma pasta local conforme necessário.

---

## Documentação Complementar

- [docs/README.md](docs/README.md) — Índice geral da documentação LARA / BILL
- [docs/GUIA_COMPLETO_LARA.md](docs/GUIA_COMPLETO_LARA.md) — Passo a passo completo do zero até GPSR
- [docs/EXECUCAO_E_TESTE_LARA.md](docs/EXECUCAO_E_TESTE_LARA.md) — Matriz de nós, serviços, tópicos, variáveis de ambiente e troubleshooting
- [docs/LARA_INTEGRATION.md](docs/LARA_INTEGRATION.md) — Integração com `mission_control`, launches e aliases de localização
- [docs/TREINAMENTO_LARA.md](docs/TREINAMENTO_LARA.md) — Preparação de dataset, treino LoRA e deploy dos pesos
