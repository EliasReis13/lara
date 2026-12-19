# LARA (Language-to-Action Robotic Architecture)

O **LARA** é um *pipeline* de Processamento de Linguagem Natural (PLN) para robótica de serviço (RoboCup @Home / prova GPSR) que traduz comandos em linguagem natural para uma representação declarativa em JSON, valida sua completude e instancia *Behavior Trees* (BTs) determinísticas para execução em ROS 2.

O fluxo integra:

- **Interpretação semântica:** LLM local (`Phi-3.5-mini-instruct`, 3,8B, 4-bit + QLoRA via Unsloth) com complemento simbólico de campos;
- **Validação preventiva:** *Validation Gate* determinístico em máquina de estados YASMIN (FSM) com checagem informativa opcional contra a *Knowledge Base* (KB) da arena;
- **Execução reativa:** *Behavior Trees* geradas deterministicamente (`orchestration.py`) e executadas de forma assíncrona com `py_trees` (`core/agente_bt.py`);
- **Comunicação distribuída:** nós e serviços ROS 2 Jazzy sobre DDS, integrados ao simulador Gazebo, RViz e Nav2.

---

## Resultados Principais (Avaliação Experimental)

Resumo consolidado dos três experimentos conduzidos na monografia (Capítulo 5):

| Experimento | Escopo | Principais resultados |
| :--- | :--- | :--- |
| **E1 — Interpretação isolada** | *Holdout* ($n = 30$) com gabarito manual (sem complemento simbólico) | Conformidade sintática: **100,0%** (30/30) · `intent_match`: **86,7%** (26/30) · *Exact Match* estrito: **30,0%** (9/30) · *Exact Match* tolerante: **46,7%** (14/30) · *Slot F1*: **67,3%** · Latência média: **4,68 s** (mediana **5,08 s**) |
| **E2 — Validação incremental** | Auditoria em 3 camadas ($n = 10$ comandos GPSR) | **70,0%** (7/10) JSONs válidos encaminhados à BT · **3/3** saídas malformadas contidas no *parse* antes do *Validation Gate* |
| **E3 — Estresse em simulação** | Pilha completa no Gazebo/Nav2 ($n = 1.000$ comandos) | **92,8%** (928/1.000) planos aprovados e instanciados em BT · **7,2%** (72) retidos antes da BT (**6** no *parse* + **66** no *Validation Gate*) · **0** planos malformados ou incompletos chegaram à BT |

> Os arquivos brutos de saída das execuções locais (CSVs, relatórios e gráficos) são gravados em `outputs/` (diretório mantido fora do controle de versão via `.gitignore`).

---

## Arquitetura do Pipeline

O diagrama completo de orquestração e rastreamento (`/pipeline/trace`) está em [`docs/diagrama_orquestracao_pipeline.md`](docs/diagrama_orquestracao_pipeline.md). Em resumo, cada comando percorre seis etapas:

1. **Entrada do comando:** recebido em linguagem natural pelo tópico `/lara/text_command` ou diretamente via serviço `/lara_nlp/interpret`.
2. **Contexto da competição:** o módulo [`robocup_competition_context.py`](src/lara_nlp/lara_nlp/robocup_competition_context.py) carrega o vocabulário oficial da arena GPSR (pessoas, cômodos, locais e objetos) para o *prompt* de sistema.
3. **Interpretação NLP + complemento simbólico:** `lara_interpretation_node.py` executa a inferência do modelo adaptado, realiza o *parse*/normalização para o esquema estrito de 5 chaves e 9 intenções e aplica refinamento lexical e preenchimento determinístico de campos omitidos (`intent_refinement.py` e `entity_extraction.py`).
4. **Validação e orquestração (YASMIN):** `yasmin_orchestrator_node.py` aplica o *Validation Gate* (bloqueando planos incompletos em `/plano_rejeitado`), executa a checagem informativa opcional contra a KB e gera o JSON da *Behavior Tree* (`orchestration.py`).
5. **Execução reativa (Behavior Tree):** `core/agente_bt.py` consome `/plano_execucao_fisica`, monta a árvore recursivamente em `py_trees`, envolve a raiz em um decorador de segurança (`MissionTimeout`) e dispara ações assíncronas (como navegação via Nav2).
6. **Avaliação automatizada:** `evaluator_lara.py` e `validation_runner.py` comparam saídas previstas com o gabarito, medem latência e salvam artefatos em `outputs/`.

---

## Exemplos de Behavior Trees Geradas

Após a aprovação do plano JSON no *Validation Gate* (`yasmin_orchestrator_node.py`), a função `build_bt_json` em [`src/lara_nlp/lara_nlp/orchestration.py`](src/lara_nlp/lara_nlp/orchestration.py) gera deterministicamente a *Behavior Tree* publicada em `/plano_execucao_fisica`.

Todos os *payloads* completos e diagramas estão organizados em [`docs/behavior_trees/`](docs/behavior_trees/README.md).

### Exemplo 1 — Comando simples (`BRING`)

**Comando:** *"Bring a coke from the kitchen to the living room"* ([JSON completo](docs/behavior_trees/bt_bring_simples.json))

![Behavior Tree para comando simples BRING](docs/behavior_trees/bt_bring_simples.png)

```json
{
  "type": "SEQUENCE",
  "children": [
    { "type": "ACTION", "name": "NAVIGATE", "params": { "location": "kitchen" } },
    { "type": "ACTION", "name": "GRASP", "params": { "object": "coke" } },
    { "type": "ACTION", "name": "NAVIGATE", "params": { "location": "living room" } }
  ]
}
```

### Exemplo 2 — Comando composto (`BRING` + `ESCORT`)

**Comando:** *"Go to the kitchen and bring a cup of water to Gael, then lead Samuel from the sink to the living room"* ([JSON completo](docs/behavior_trees/bt_composto_bring_escort.json))

![Behavior Tree para comando composto BRING + ESCORT](docs/behavior_trees/bt_composto_bring_escort.png)

```json
{
  "type": "SEQUENCE",
  "children": [
    {
      "type": "SEQUENCE",
      "children": [
        { "type": "ACTION", "name": "NAVIGATE", "params": { "location": "kitchen" } },
        { "type": "ACTION", "name": "GRASP", "params": { "object": "cup of water" } },
        { "type": "ACTION", "name": "VISION_SEARCH", "params": { "target": "Gael" } },
        { "type": "ACTION", "name": "DELIVER", "params": { "target": "Gael" } }
      ]
    },
    {
      "type": "SEQUENCE",
      "children": [
        { "type": "ACTION", "name": "NAVIGATE", "params": { "location": "sink" } },
        { "type": "ACTION", "name": "VISION_SEARCH", "params": { "target": "Samuel" } },
        { "type": "ACTION", "name": "FOLLOW", "params": { "target": "Samuel", "destination": "living room" } }
      ]
    }
  ]
}
```

---

## Estrutura do Repositório

| Caminho | Descrição |
| :--- | :--- |
| [`src/lara_interfaces/`](src/lara_interfaces/) | Definições dos serviços ROS 2 (`/lara_nlp/interpret` e `/lara_nlp/orchestrate`). |
| [`src/lara_nlp/lara_nlp/lara_interpretation_node.py`](src/lara_nlp/lara_nlp/lara_interpretation_node.py) | Nó ROS 2 de inferência com Unsloth/LoRA, *parse* e complemento simbólico. |
| [`src/lara_nlp/lara_nlp/entity_extraction.py`](src/lara_nlp/lara_nlp/entity_extraction.py) | Regras determinísticas de extração e preenchimento de campos omitidos. |
| [`src/lara_nlp/lara_nlp/intent_refinement.py`](src/lara_nlp/lara_nlp/intent_refinement.py) | Refinamento lexical de intenções de resposta e interação. |
| [`src/lara_nlp/lara_nlp/orchestration.py`](src/lara_nlp/lara_nlp/orchestration.py) | *Validation Gate*, checagem informativa da KB e construção das *Behavior Trees*. |
| [`src/lara_nlp/lara_nlp/yasmin_orchestrator_node.py`](src/lara_nlp/lara_nlp/yasmin_orchestrator_node.py) | Nó ROS 2 da máquina de estados YASMIN e publicação nos tópicos de controle. |
| [`src/lara_nlp/lara_nlp/core/agente_bt.py`](src/lara_nlp/lara_nlp/core/agente_bt.py) | Executor assíncrono de *Behavior Trees* em `py_trees` integrado ao ROS 2/Nav2. |
| [`src/lara_nlp/lara_nlp/prompt.py`](src/lara_nlp/lara_nlp/prompt.py) | *Prompt* de sistema e recorte do bloco JSON na saída do modelo. |
| [`src/lara_nlp/lara_nlp/robocup_competition_context.py`](src/lara_nlp/lara_nlp/robocup_competition_context.py) | Parser das listas Markdown da arena GPSR e montagem do contexto de mundo. |
| [`src/lara_nlp/lara_nlp/evaluator_lara.py`](src/lara_nlp/lara_nlp/evaluator_lara.py) | Nó de avaliação automatizada no *holdout* com registro de métricas e latência. |
| [`src/lara_nlp/lara_nlp/validation_runner.py`](src/lara_nlp/lara_nlp/validation_runner.py) | Executor da bateria de validação integrada em simulação. |
| [`src/lara_nlp/data/`](src/lara_nlp/data/README.md) | *Datasets* de treino, conjunto *holdout* (`dataset_validacao.jsonl`) e vocabulário GPSR. |
| [`docs/behavior_trees/`](docs/behavior_trees/README.md) | Exemplos reais de *Behavior Trees* geradas (JSON e diagramas). |
| [`docs/diagrama_orquestracao_pipeline.md`](docs/diagrama_orquestracao_pipeline.md) | Diagrama Mermaid do fluxo de orquestração e mapeamento `/pipeline/trace`. |
| [`canvas/`](canvas/README.md) | Visualização interativa dos resultados de teste. |
| `models/` *(gitignored)* | Pesos/adaptadores LoRA treinados localmente (montados no container via bind mount). |
| `outputs/` *(gitignored)* | Relatórios, CSVs e gráficos gerados localmente pelas avaliações. |

---

## Tecnologias e Requisitos de Hardware

### Tecnologias principais
- **ROS 2 Jazzy:** comunicação entre nós (`/lara_nlp/interpret`, `/lara_nlp/orchestrate`, `/plano_execucao_fisica`, `/plano_rejeitado`, `/bt_status`).
- **Unsloth + Phi-3.5-mini-instruct (3,8B):** ajuste fino QLoRA (4 bits) e inferência local sem dependência de nuvem.
- **YASMIN (FSM):** orquestração de alto nível e *Validation Gate*.
- **py_trees (Behavior Trees):** execução reativa assíncrona com *timeout* de missão.
- **CommandGenerator (RoboCup @Home):** geração padronizada de comandos GPSR.
- **Docker + NVIDIA Container Toolkit:** ambiente isolado e reprodutível com suporte CUDA.

### Plataforma de referência (robô BILL) e orçamento de recursos
- **Sistema operacional:** Ubuntu 24.04
- **Notebook embarcado:** Dell G15 · Intel i5 12ª geração (~12 *threads*) · 16 GB RAM DDR4 · NVIDIA RTX 3050 Laptop (~4 GB VRAM CUDA) · SSD recomendado
- **Consumo típico:** o modelo Phi-3.5-mini 4-bit + LoRA ocupa ~3,4 GB de VRAM (pico ~3,6 GB). Como a GPU, CPU e RAM são compartilhadas no robô com Whisper (STT), YOLO/dlib (visão), Piper (TTS) e Nav2, o LARA limita seu orçamento via `lara_nlp.hardware_profile`:

| Variável | Padrão embarcado | Isolado (treino/eval) | Efeito |
| :--- | :--- | :--- | :--- |
| `LARA_MAX_SEQ_LENGTH` | `1024` | `1024` | Reduz o *KV-cache* em comparação a 1536/2048 |
| `LARA_GPU_MEM_FRACTION` | `0.90` | `0` (sem teto) | Teto de VRAM do processo LARA |
| `LARA_CPU_THREADS` | `3` | `6` | *Threads* PyTorch/OpenMP do processo NLP |
| `LARA_LORA_R` | `8` | `8` | Posto LoRA no treinamento |

Para treino ou avaliação isolada (sem outros consumidores de GPU):

```bash
export LARA_GPU_MEM_FRACTION=0
export LARA_MAX_SEQ_LENGTH=1024
export LARA_CPU_THREADS=6
```

---

## Módulo de Contexto da Competição (`robocup_competition_context.py`)

Arquivo: [`src/lara_nlp/lara_nlp/robocup_competition_context.py`](src/lara_nlp/lara_nlp/robocup_competition_context.py)

Centraliza a leitura das tabelas Markdown da arena GPSR (`names.md`, `room_names.md`, `location_names.md` e `objects.md`), consolida o dicionário de entidades (`rooms`, `locations`, `placement_locations`, `people`, `objects`) e serializa o bloco de contexto de mundo para o *prompt* de sistema, reduzindo alucinações de entidades fora da arena.

```python
from lara_nlp.robocup_competition_context import (
    build_competition_context,
    build_llm_world_context_text,
)

context = build_competition_context(
    names_file="src/lara_nlp/data/names/names.md",
    rooms_file="src/lara_nlp/data/maps/room_names.md",
    locations_file="src/lara_nlp/data/maps/location_names.md",
    objects_file="src/lara_nlp/data/objects/objects.md",
)

world_text = build_llm_world_context_text(context)
```

---

## Configurar e Executar (Docker + ROS 2 Jazzy)

Toda a compilação, inferência e avaliação rodam **dentro do Docker**. No host, basta ter Docker + NVIDIA Container Toolkit, clonar o repositório e subir o container.

> `<raiz-do-clone>` indica o diretório local onde este `README.md` está (ex.: `~/lara`).

### Mapeamento Host vs. Container (`docker-compose.yml`)

| Host (`<raiz-do-clone>/...`) | Container (`lara_bot` / serviço `lara_env`) | Modo |
| :--- | :--- | :--- |
| `./src` | `/root/lara/src` | Bind mount (`rw`) |
| `./models` | `/root/lara/models` | Bind mount (`rw`) |
| `./outputs` | `/root/lara/outputs` | Bind mount (`rw`) |
| `./archive` | `/root/lara/archive` | Bind mount (`rw`) |
| `./entrypoint.sh` | `/entrypoint.sh` | Bind mount (`ro`) |

> **Notas operacionais importantes:**
> - **Arquivo `.env` obrigatório:** `docker-compose.yml` declara `env_file: [.env]`. Antes do primeiro `docker compose up -d`, garanta que o arquivo exista na raiz (`touch .env`), mesmo que vazio.
> - **`docker compose exec` não executa o `entrypoint.sh`:** em toda sessão aberta com `exec`, carregue o ambiente ROS 2 manualmente:
>   ```bash
>   source /opt/ros/jazzy/setup.bash
>   source /root/lara/install/setup.bash   # após o primeiro colcon build
>   ```
> - **Isolamento de rede (`network_mode: host`):** o container compartilha a pilha de rede do host (expondo tópicos DDS e a porta `7860` do Gradio diretamente no host). Em redes compartilhadas, defina `ROS_DOMAIN_ID` no `.env` para isolar a comunicação ROS 2.
> - **Bind mount de `./src`:** o `Dockerfile` pré-compila `yasmin` em `/root/lara/install/` e o `entrypoint.sh` garante o clone de `CommandGenerator` em runtime. Ao recompilar alterações locais, use sempre `--packages-select lara_interfaces lara_nlp` para preservar o overlay já instalado.

### Variáveis de ambiente (runtime e observabilidade)

Além das variáveis de hardware da seção anterior, o *pipeline* aceita as seguintes variáveis (via `.env` ou `export` no shell):

| Variável | Padrão | Descrição |
| :--- | :--- | :--- |
| `LARA_KB_VALIDATION` | `false` | Ativa (`true`) a checagem informativa (SOFT) contra o vocabulário da KB GPSR |
| `LARA_PIPELINE_TRACE` | `0` | Emite eventos estruturados de cada estágio em `/pipeline/trace` quando `1` |
| `LARA_NAV_STUB` | `0` | Em `1`, simula `NAVIGATE` sem chamar Nav2/Gazebo (útil para *smoke tests* isolados) |
| `LARA_BT_TICK_PERIOD_S` | `0.5` | Período (s) do timer assíncrono de *tick* da *Behavior Tree* |
| `LARA_BT_MISSION_TIMEOUT_S` | `300` | *Timeout* máximo (s) por missão no decorador `MissionTimeout` |
| `LARA_BT_PREEMPT` | `true` | Interrompe a missão ativa ao receber um novo plano em `/plano_execucao_fisica` |
| `ROS_DOMAIN_ID` | `0` | Isola o domínio DDS na rede local (`network_mode: host`) |
| `GEMINI_API_KEY` | *(vazio)* | Opcional; necessária apenas para scripts de geração de *dataset* via Gemini |

### 1) Pré-requisitos no host (Ubuntu 24.04)

Instale o Docker Engine + Compose e o NVIDIA Container Toolkit (para inferência com GPU):

```bash
# Docker Engine + Compose
sudo apt-get update
sudo apt-get install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg \
  -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

echo \
  "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] \
  https://download.docker.com/linux/ubuntu \
  $(. /etc/os-release && echo "$VERSION_CODENAME") stable" | \
  sudo tee /etc/apt/sources.list.d/docker.list > /dev/null

sudo apt-get update
sudo apt-get install -y docker-ce docker-ce-cli containerd.io \
  docker-buildx-plugin docker-compose-plugin
sudo systemctl enable --now docker
sudo usermod -aG docker "$USER"

# NVIDIA Container Toolkit
sudo apt-get install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
docker run --rm --gpus all nvidia/cuda:12.0.0-base-ubuntu22.04 nvidia-smi
```

Certifique-se de ter os pesos do adaptador LoRA em `models/` no host (pasta ignorada pelo Git; sem ela o `interpretation_node` não carrega o adaptador). Caso use geração de *dataset* via Gemini, configure `GEMINI_API_KEY` no arquivo `.env` na raiz do clone.

### 2) Build, inicialização e verificação de saúde (*smoke check*)

```bash
cd <raiz-do-clone>
touch .env                                # obrigatório pelo env_file do Compose
docker compose --progress plain build     # use COMPOSE_PARALLEL_LIMIT=1 se o host tiver pouca RAM
docker compose up -d
```

Verifique se o container está ativo e se a GPU CUDA está visível dentro dele:

```bash
docker compose ps
docker compose exec lara_env nvidia-smi
docker compose exec lara_env bash
```

Modo somente CPU (ROS 2, `colcon` e `pytest`; **sem inferência LoRA**):

```bash
docker compose -f docker-compose.cpu.yml up -d
docker compose -f docker-compose.cpu.yml exec lara_env bash
```

Ciclo de vida do container:

```bash
docker compose stop                       # pausa preservando estado
docker compose start                      # retoma
docker compose down --remove-orphans      # remove container (mantém volumes no host)
```

### 3) Compilar e testar o pacote ROS 2 (dentro do container)

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
colcon build --packages-select lara_interfaces lara_nlp
source install/setup.bash

# Executar testes unitários
colcon test --packages-select lara_nlp
colcon test-result --verbose
```

### 4) Subir o pipeline completo (3 nós)

**Terminal A (container):**
```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source /root/lara/install/setup.bash
ros2 launch lara_nlp lara_pipeline.launch.py kb_validation:=true
```

**Terminal B (container) — enviar um comando de teste:**
```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source /root/lara/install/setup.bash
ros2 service call /lara_nlp/interpret lara_interfaces/srv/InterpretCommand \
  "{command: 'Follow Samuel from the sink to the kitchen'}"
```

Para inspecionar os tópicos de saída:
```bash
ros2 topic echo /plano_execucao_fisica
ros2 topic echo /plano_rejeitado
ros2 topic echo /bt_status
```

### 5) Avaliação no *holdout* (E1) e bateria ponta a ponta

Com o *pipeline* ativo no Terminal A (após o log `"Pronto para inferencia"`), execute no Terminal B:

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source /root/lara/install/setup.bash

# Holdout com gabarito (src/lara_nlp/data/dataset_validacao.jsonl, 30 comandos)
ros2 run lara_nlp evaluator_node

# Bateria ponta a ponta (src/lara_nlp/data/comandos_validacao.txt)
ros2 run lara_nlp validation_runner
```

Para resumir e plotar os CSVs gerados em `outputs/`:

```bash
python3 src/lara_nlp/resumo_avaliacao_csv.py
python3 src/lara_nlp/analisar_resultados.py
```

### 6) Dataset de treino (sem *leakage*) e ajuste fino (opcional)

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source /root/lara/install/setup.bash

python3 -m lara_nlp.utils.build_dataset_lara
python3 src/lara_nlp/verificar_validacao_sem_treino.py \
  --validacao src/lara_nlp/data/dataset_validacao.jsonl \
  --treino src/lara_nlp/data/dataset_lara.jsonl
python3 -m lara_nlp.experiments.treinar_lara
```

O verificador deve retornar código de saída `0` (nenhum comando do *holdout* presente no treino).

### 7) Interface web Gradio (opcional)

Com o *pipeline* ativo em outro terminal, abra a UI em `http://127.0.0.1:7860`:

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source /root/lara/install/setup.bash
python3 src/lara_nlp/gui_lara.py
```

---

## Troubleshooting (Erros Comuns)

| Sintoma | Causa provável | Solução |
| :--- | :--- | :--- |
| `env file .env not found` no `docker compose up` | `docker-compose.yml` exige `.env` na raiz | Execute `touch .env` em `<raiz-do-clone>` antes de subir o container |
| `ros2: command not found` após `docker compose exec` | Sessões `exec` não rodam `entrypoint.sh` | Rode `source /opt/ros/jazzy/setup.bash && source /root/lara/install/setup.bash` |
| `CUDA out of memory` na GPU de 4 GB | Outro processo usando VRAM (YOLO/Whisper/browser) | Feche consumidores externos e use `LARA_MAX_SEQ_LENGTH=1024` e `LARA_GPU_MEM_FRACTION=0.90` |
| `NAVIGATE` falha por `go_to_location indisponível` | Simulador Gazebo/Nav2 não está rodando | Suba a pilha de navegação ou exporte `LARA_NAV_STUB=1` para testar a BT sem simulador |
| Nó de interpretação não encontra o adaptador | Pasta `models/` vazia no host (é *gitignored*) | Coloque os pesos LoRA no diretório `models/` antes de iniciar o `interpretation_node` |

---

## Referências Internas

- Exemplos de *Behavior Trees* geradas (JSON e diagramas): [`docs/behavior_trees/README.md`](docs/behavior_trees/README.md)
- Diagrama de orquestração e mapeamento `/pipeline/trace`: [`docs/diagrama_orquestracao_pipeline.md`](docs/diagrama_orquestracao_pipeline.md)
- Dados, *datasets* e vocabulário GPSR: [`src/lara_nlp/data/README.md`](src/lara_nlp/data/README.md)
- Canvas interativo de visualização de resultados: [`canvas/README.md`](canvas/README.md)

---

## Licença

Este projeto é distribuído sob a licença **Apache License 2.0**. Consulte o arquivo [`LICENSE`](LICENSE) para mais detalhes.

