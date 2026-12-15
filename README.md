# LARA (Language-to-Action Robotic Architecture)

O LARA e um pipeline de NLP para robotica de servico (RoboCup @Home / GPSR) que transforma comandos em linguagem natural em saidas JSON para execucao por camadas de controle.

O fluxo integra:

- modelo de linguagem ajustado com Unsloth;
- orquestracao de missao via YASMIN (FSM);
- execucao reativa com Behavior Trees;
- comunicacao distribuida por ROS 2 Jazzy.

## Auditoria e métricas (2026)

Relatório completo: `[outputs/auditoria_lara_2026.md](outputs/auditoria_lara_2026.md)`

Canvas interativo (Cursor): pasta padrão [`canvas/`](canvas/) — ver [`canvas/README.md`](canvas/README.md).
Após clonar, no host: `./scripts/sync_canvas_symlinks.sh` (symlink para preview do IDE).
Dados brutos por execução: `outputs/metrics/` (`metrics_runs.jsonl`, `metrics_report.md`, `metrics_data.json`).


| Métrica      | Baseline LoRA (30 holdout) | Labels heurísticos (offline, sem gold) |
| ------------ | -------------------------- | -------------------------------------- |
| intent_match | 86,7%                      | 73,3%                                  |
| exact_match  | 30,0%                      | 0% (heurística ≠ gabarito manual)      |
| slot_f1      | 67,3%                      | 24,6%                                  |


Correções P0 aplicadas no código:

- `dataset_lara.jsonl` com extração de entidades (72/99 linhas)
- Contexto GPSR injetado em inferência e treino (`robocup_competition_context`)
- `BRING` entrega via `VISION_SEARCH` + `DELIVER` quando há `target_person`
- Comandos compostos via chave opcional `plans[]`
- Avisos semânticos (pessoa em `destination_location`) no gate SOFT

Retreino LoRA: `[outputs/retrain_instructions.md](outputs/retrain_instructions.md)`

```bash
python3 -m lara_nlp.utils.audit_pipeline
python3 -m lara_nlp.utils.offline_weak_label_eval
python3 -m lara_nlp.utils.build_dataset_lara
```



## Objetivo do projeto

Este repositorio existe para:

- interpretar comandos de voz/texto em linguagem natural;
- gerar uma representacao estruturada de acao (JSON/plano);
- avaliar desempenho com baterias de validacao e metricas de latencia/acerto;
- apoiar reproducibilidade experimental no contexto de competicao RoboCup.



## Ferramentas e tecnologias utilizadas



### ROS 2 Jazzy

- Backbone de comunicacao entre nos via servicos ROS 2
  (`/lara_nlp/interpret`, `/lara_nlp/orchestrate`) e topico
  `/plano_execucao_fisica` para o executor de BT.
- Execucao dos nos `interpretation_node` e `evaluator_node`.



### Unsloth + Phi-3.5-mini

- Ajuste fino e inferencia eficiente de LLM (Phi-3.5-mini-instruct, 3.8B).
- O modelo recebe comando + contexto de competicao e retorna JSON de acao.
- Perfil de recursos: `lara_nlp.hardware_profile` (RTX 3050 Laptop ~4 GB).



### YASMIN (FSM)

- Camada de orquestracao da missao em alto nivel.
- Transforma intencao geral em estados/transicoes controladas.



### Behavior Trees (BTs)

- Camada de execucao reativa de baixo nivel.
- Responsavel por robustez operacional frente a eventos dinamicos.
- Exemplos reais de BTs geradas pelo orquestrador (`build_bt_json`): [`docs/behavior_trees/`](docs/behavior_trees/) (incluindo plano simples `BRING`, `ESCORT` e comando composto `BRING + ESCORT`, com JSON e diagramas).



### CommandGenerator (RoboCup)

- Gera comandos GPSR de forma controlada para dataset e validacao.
- Alimenta o pipeline de avaliacao com entradas realistas.



### Docker + NVIDIA Container Toolkit

- Ambiente reproduzivel e isolado para dependencias.
- Acesso a GPU CUDA dentro do container para inferencia/treino.



## Requisitos de hardware e sistema



### Plataforma de referência (robô BILL)

- **Notebook:** Dell G15
- **CPU:** Intel i5 12ª geração (~12 threads lógicas)
- **RAM:** 16 GB DDR4
- **GPU:** NVIDIA RTX 3050 Laptop (~4 GB VRAM visíveis ao CUDA)
- **Modelo LLM:** Phi-3.5-mini-instruct (3.8B), 4-bit + LoRA via Unsloth

A GPU, a CPU e a RAM são **partilhadas** em tempo real com os consumidores
reais do `bill_ws`: Whisper (STT), YOLO/dlib (visão), Piper (TTS),
Ollama `qwen2.5:0.5b` (QA), Nav2 e manipulação. O LARA limita o próprio
orçamento via `lara_nlp.hardware_profile` (overrides por variável de ambiente).

Orçamento realista na 3050 Laptop (~3,7 GB CUDA): o Phi-3.5 4-bit + LoRA
já ocupa ~3 GB; partilhar com YOLO/Whisper na mesma GPU é apertado — feche
outros consumidores ao validar o LARA sozinho.

| Variável                | Default embarcado | Isolado (treino) | Efeito                                 |
| ----------------------- | ----------------- | ---------------- | -------------------------------------- |
| `LARA_MAX_SEQ_LENGTH`   | `1024`            | `1024`           | Encolhe KV-cache vs. 1536/2048         |
| `LARA_GPU_MEM_FRACTION` | `0.90`            | `0` (sem teto)   | Teto de VRAM do processo LARA          |
| `LARA_CPU_THREADS`      | `3`               | `6`              | Threads PyTorch/OpenMP do processo NLP |
| `LARA_LORA_R`           | `8`               | `8`              | Rank LoRA no treino (menor footprint)  |

Em treino/avaliação isolada (sem Whisper/visão/Ollama)::

```bash
export LARA_GPU_MEM_FRACTION=0
export LARA_MAX_SEQ_LENGTH=1024
export LARA_CPU_THREADS=6
```




### Sistema operacional

- Ubuntu 24.04 (recomendado para o fluxo documentado).



### GPU

- NVIDIA com suporte CUDA (perfil validado: RTX 3050 Laptop ~4 GB).
- Em produção no G15 **dentro do bill_ws**, use `LARA_MAX_SEQ_LENGTH=1024` e
  `LARA_GPU_MEM_FRACTION≈0.90` (ou `0` sem teto) quando o LARA corre sozinho;
  partilhar com Whisper/YOLO na mesma 4 GB é apertado.
- Treino isolado: `LARA_GPU_MEM_FRACTION=0`.



### RAM

- 16 GB DDR4 no G15: o processo LARA deve deixar RAM livre para os demais
nós ROS (evitar swap excessivo durante build/inferência).



### CPU e armazenamento

- i5 12ª geração: `LARA_CPU_THREADS=3` evita o NLP monopolizar os cores
usados por navegação, câmera e Whisper.
- SSD recomendado para reduzir tempo de carga de modelo e datasets.



## Estrutura de diretorios e conteudo

- `src/lara_nlp/`: codigo principal do pacote ROS 2.
  - `interpretation_node`: no de interpretacao NLP.
  - `evaluator_node`: no de avaliacao automatizada.
  - `gerar_dataset.py`: geracao de comandos e JSONL.
  - `robocup_competition_context.py`: parser e consolidacao de contexto da arena.
  - `verificar_validacao_sem_treino.py`: checagem de leakage treino-validacao.
  - `data/`: datasets e arquivos auxiliares da avaliacao.
- `models/`: pesos/modelos treinados ou adaptados.
- `outputs/`: resultados de avaliacao (CSV, resumos e graficos).
- `archive/`: codigo e experimentos legados.
- `build/`, `install/`, `log/`: artefatos gerados pelo `colcon`.
- `docs/`: documentacao tecnica de apoio.



## Arquitetura funcional por etapas essenciais



### Etapa 1 - Entrada do comando

O comando do usuario entra no sistema por texto/voz e e encaminhado ao no NLP.

### Etapa 2 - Contexto da competicao

Antes da interpretacao, o modulo `robocup_competition_context.py` pode montar o modelo de mundo da arena (nomes, comodos, locations, objetos, categorias).

### Etapa 3 - Interpretacao NLP

O `interpretation_node` executa inferencia da LLM para converter linguagem natural em estrutura JSON.

### Etapa 4 - Orquestracao de missao

YASMIN recebe a intencao/plano e organiza o fluxo da missao em estados e transicoes.

### Etapa 5 - Execucao reativa

Behavior Trees executam a acao no robo com robustez a eventos de runtime.

### Etapa 6 - Avaliacao automatizada

`evaluator_node` compara saida prevista com referencia, registra latencia e salva resultados em `outputs/`.

## Exemplos de Behavior Trees geradas

Apos a aprovacao do plano JSON no *Validation Gate* (`yasmin_orchestrator_node.py`), a funcao `build_bt_json` em [`src/lara_nlp/lara_nlp/orchestration.py`](src/lara_nlp/lara_nlp/orchestration.py) gera deterministicamente a *Behavior Tree* (BT) publicada em `/plano_execucao_fisica` e instanciada com `py_trees` pelo executor [`src/lara_nlp/lara_nlp/core/agente_bt.py`](src/lara_nlp/lara_nlp/core/agente_bt.py).

Todos os payloads completos e diagramas tambem estao organizados em [`docs/behavior_trees/`](docs/behavior_trees/).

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

## Modulo de contexto de competicao (`robocup_competition_context.py`)

Arquivo: `[src/lara_nlp/robocup_competition_context.py](src/lara_nlp/robocup_competition_context.py)`

### Para que serve

- centraliza leitura/parsing dos markdowns da arena;
- consolida entidades do dominio em um unico dicionario (`context`);
- gera texto para `system prompt`, reduzindo entidades invalidas na inferencia.



### Como funciona

1. Le os `.md` de nomes, mapas e objetos.
2. Extrai listas com parsers dedicados:
  - `parse_names`
  - `parse_rooms`
  - `parse_locations`
  - `parse_objects`
3. Consolida em `build_competition_context(...)`.
4. Serializa para prompt com `build_llm_world_context_text(...)`.



### Quando usar

- antes da geracao e avaliacao de comandos GPSR;
- no startup do no de NLP para cache em memoria;
- sempre que o mapa da competicao mudar.



### Diferenca entre `rooms`, `locations` e `placement_locations`

- `rooms`: comodos da casa (macro-espacos), ex.: `kitchen`.
- `locations`: locais internos dos comodos (micro-espacos), ex.: `table`.
- `placement_locations`: subconjunto de `locations` marcados com `(p)`.



### Exemplo de uso

```python
from lara_nlp.robocup_competition_context import (
    build_competition_context,
    build_llm_world_context_text,
)

context = build_competition_context(
    names_file="src/lara_nlp/CommandGenerator/data/names/names.md",
    rooms_file="src/lara_nlp/CommandGenerator/data/maps/room_names.md",
    locations_file="src/lara_nlp/CommandGenerator/data/maps/location_names.md",
    objects_file="src/lara_nlp/CommandGenerator/data/objects/objects.md",
)

world_text = build_llm_world_context_text(context)
system_prompt = (
    "You are a RoboCup @Home command interpreter.\n"
    "Use only entities from the competition world model.\n\n"
    f"{world_text}"
)
```



## Configurar e executar

Toda a compilacao, inferencia e avaliacao corre **dentro do Docker**. O host
so instala Docker/GPU, clona o repositorio e sobe o container.

`<raiz-do-clone>` e a pasta onde esta este `README.md` (no teu disco, por
exemplo `~/lara`). Nao uses caminhos de outro utilizador.

### Mapa host vs container


| Host (`<raiz-do-clone>/…`) | Container                         |
| -------------------------- | --------------------------------- |
| `.`                        | `/root/lara`                      |
| `src/`                     | `/root/lara/src` (bind mount)     |
| `models/`                  | `/root/lara/models` (bind mount)  |
| `outputs/`                 | `/root/lara/outputs` (bind mount) |
| `archive/`                 | `/root/lara/archive` (bind mount) |


O servico chama-se `lara_env`; o container chama-se `lara_bot`.
`network_mode: host` faz com que portas (Gradio 7860) e topicos ROS
aparecam diretamente no host.

### `docker compose exec` nao faz `source` do ROS

`docker compose up` e `docker compose run` executam `entrypoint.sh` (source
do Jazzy e, se existir, de `install/setup.bash`).

`docker compose exec` **nao** corre o entrypoint: abre um bash extra no
container ja iniciado. **Toda** sessao `exec` deve comecar com:

```bash
source /opt/ros/jazzy/setup.bash
source /root/lara/install/setup.bash   # so depois do primeiro colcon build
```

Sem isto, `ros2: command not found`.

---



### 1) Pre-requisitos no host

- **Onde:** host (maquina Ubuntu)
- **Diretorio:** qualquer
- **Pre-requisito:** Ubuntu 24.04

#### Instalar Docker Engine + Compose (uma vez)

Se o host ainda nao tiver Docker:

```bash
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
# fecha e reabre a sessao (ou `newgrp docker`) para o grupo ter efeito
docker run --rm hello-world
```

#### GPU / NVIDIA Container Toolkit (para inferencia LoRA)

```bash
sudo apt-get install -y nvidia-container-toolkit
sudo nvidia-ctk runtime configure --runtime=docker
sudo systemctl restart docker
docker run --rm --gpus all nvidia/cuda:12.0.0-base-ubuntu22.04 nvidia-smi
```

#### Clone e ficheiros locais

- Codigo: este repositorio em `<raiz-do-clone>`.
- Pesos LoRA: pasta `models/lara_lora_v2/` no host (gitignored). Sem ela o
`interpretation_node` nao carrega o modelo.
- `.env` na raiz do clone (lido pelo Compose). `GEMINI_API_KEY` so e preciso
para gerar dataset com Gemini; **nao** coloques a chave no README.

---



### 2) Build e arranque da imagem (inicializar o Docker do LARA)

- **Onde:** host
- **Diretorio:** `<raiz-do-clone>`
- **Pre-requisito:** passo 1

Atalho completo (GPU):

```bash
cd <raiz-do-clone>
docker compose --progress plain build
docker compose up -d
docker compose ps
docker compose exec lara_env bash
```

Dentro do container (apos o `exec`):

```bash
source /opt/ros/jazzy/setup.bash
# depois do primeiro colcon build:
# source /root/lara/install/setup.bash
```

Se o host ficar sobrecarregado no build:

```bash
cd <raiz-do-clone>
COMPOSE_PARALLEL_LIMIT=1 docker compose --progress plain build
docker compose up -d
```

Sem GPU (so ROS, `colcon`, pytest; **LoRA nao corre**):

```bash
cd <raiz-do-clone>
docker compose -f docker-compose.cpu.yml up -d
docker compose -f docker-compose.cpu.yml exec lara_env bash
```

Parar / reiniciar o container:

```bash
cd <raiz-do-clone>
docker compose stop
docker compose start
# ou rebuild + restart limpo:
docker compose down
docker compose up -d --remove-orphans
```

O aviso `groups: cannot find name for group ID 110` e inofensivo (GID
`render` do host). O `entrypoint.sh` montado no container trata disto sem
rebuild.

---



### 3) Abrir um shell no container

- **Onde:** host
- **Diretorio:** `<raiz-do-clone>` (o `exec` nao muda o teu `cd` no host)
- **Pre-requisito:** container `lara_bot` a correr (`docker compose up -d`)

```bash
cd <raiz-do-clone>
docker compose exec lara_env bash
```

O prompt passa a ser o do container. Confirma:

```bash
pwd
# esperado: /root/lara
```

Se `pwd` nao for `/root/lara`:

```bash
cd /root/lara
```

A seguir, **sempre** o `source` da seccao acima (`exec` nao corre o entrypoint).

Para um **segundo** terminal (avaliador, `ros2 service call`, etc.): no host, outro
`docker compose exec lara_env bash`, outro `cd /root/lara`, outro `source`.

---



### 4) Compilar o pacote ROS 2

- **Onde:** container (`lara_bot`)
- **Diretorio:** `/root/lara`
- **Pre-requisito:** `source /opt/ros/jazzy/setup.bash`

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
colcon build --packages-select lara_interfaces lara_nlp
source install/setup.bash
```

Depois de alterar Python em `src/lara_nlp/`, volta a correr o `colcon build`
e o `source install/setup.bash` **nesta** sessao (e em qualquer outro `exec`).

Testes:

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source /root/lara/install/setup.bash
colcon test --packages-select lara_nlp
colcon test-result --verbose
```

---



### 5) Pipeline completa (3 nos)

- **Onde:** container, **terminal A**
- **Diretorio:** `/root/lara`
- **Pre-requisito:** `source` do Jazzy **e** de `install/setup.bash`; GPU se
fores usar o LLM

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source /root/lara/install/setup.bash
ros2 launch lara_nlp lara_pipeline.launch.py kb_validation:=true
```

Deixa este terminal aberto (os tres nos ficam com `respawn=True`).

Disparar um comando — **terminal B** (novo `exec` no **host**, depois source):

- **Onde:** container, **terminal B**
- **Diretorio:** `/root/lara`

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source /root/lara/install/setup.bash
ros2 service call /lara_nlp/interpret lara_interfaces/srv/InterpretCommand \
  "{command: 'Follow Samuel from the sink to the kitchen'}"
```

Espiar o efeito colateral da BT (tambem no terminal B, ou num C):

```bash
ros2 topic echo /plano_execucao_fisica
ros2 topic echo /plano_rejeitado
ros2 topic echo /bt_status
ros2 service list | grep lara_nlp
```

---



### 6) Holdout com gabarito (metrica de acuracia)

`src/lara_nlp/data/dataset_validacao.jsonl` tem 30 comandos com ruido
proposital e `output_yasmin` no schema estrito. E **este** o conjunto da banca.

- **Onde:** container, **terminal A** — pipeline (passo 5), **sem** fechar
- **Onde:** container, **terminal B**
- **Diretorio:** `/root/lara`
- **Pre-requisito:** `interpretation_node` ja carregou o LoRA (log
"Pronto para inferencia")

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source /root/lara/install/setup.bash
ros2 run lara_nlp evaluator_node
```

CSV no container: `/root/lara/outputs/resultados_validacao.csv`  
No host: `<raiz-do-clone>/outputs/resultados_validacao.csv`

Por defeito o avaliador usa `dataset_validacao.jsonl`. Para forcar outro
dataset/csv:

```bash
export LARA_EVAL_DATASET=dataset_robocup_novo.jsonl
export LARA_EVAL_OUTPUT_CSV=resultados_tcc_lara.csv
ros2 run lara_nlp evaluator_node
```

Colunas:

- `match_gabarito` — 1 se o intent bate (graficos antigos)
- `intent_match` / `intent_match_llm` — com e sem refinamento (ablacao)
- `slot_f1`, `exact_match` — entidades e as 5 chaves

---



### 7) Bateria ponta-a-ponta (comandos limpos)

Mesmo esquema de dois terminais que o passo 6. O runner le
`src/lara_nlp/data/comandos_validacao.txt`.

- **Onde:** container, **terminal B** (terminal A = launch do passo 5)
- **Diretorio:** `/root/lara`

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source /root/lara/install/setup.bash
ros2 run lara_nlp validation_runner
```

CSV: `/root/lara/outputs/resultados_validacao_comandos.csv` (host:
`<raiz-do-clone>/outputs/resultados_validacao_comandos.csv`).

---



### 8) Analisar resultados

- **Onde:** container
- **Diretorio:** `/root/lara`
- **Pre-requisito:** CSV ja gerado em `outputs/`; overlay ROS sourced

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source /root/lara/install/setup.bash
python3 src/lara_nlp/resumo_avaliacao_csv.py
python3 src/lara_nlp/analisar_resultados.py
```

CSV especifico:

```bash
export LARA_ANALISE_CSV=resultados_tcc_lara.csv
python3 src/lara_nlp/resumo_avaliacao_csv.py
python3 src/lara_nlp/analisar_resultados.py
```

Os PNG/TXT gravados em `/root/lara/outputs` aparecem no host em
`<raiz-do-clone>/outputs`.

---



### 9) (Opcional) Gerar dataset de comandos GPSR

- **Onde:** container
- **Diretorio:** `/root/lara`
- **Pre-requisito:** overlay ROS sourced; `CommandGenerator` presente em
`src/lara_nlp/CommandGenerator` (o entrypoint clona se faltar)

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source /root/lara/install/setup.bash
python3 src/lara_nlp/gerar_dataset.py
```

Parametros uteis:

```bash
python3 src/lara_nlp/gerar_dataset.py -n 30 \
  --txt comandos_validacao.txt \
  --jsonl dataset_validacao.jsonl
```

Por omissao (`--spatial-scope rooms`) o gerador usa **so os 4 comodos**
de `room_names.md` tambem como `{loc}`/`{plcmtLoc}` (alinhado ao mapa BILL).
Para o vocabulario GPSR completo (sofa, pantry, …): `--spatial-scope full`.

### 9b) Reinterpretar os 501 rejeitados da E3 (gate offline, GPU)

Recorte dos comandos com `lara_pipeline_ok=false` na bateria fisica 1000.
O ficheiro ja existe em `src/lara_nlp/data/comandos_e3_rejeitados.txt`
(regenerar com `python3 -m lara_nlp.utils.export_e3_rejeitados`).

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source install/setup.bash

python3 -m lara_nlp.utils.eval_gate_pass_rate \
  --model models/lara_lora_v3 \
  --commands src/lara_nlp/data/comandos_e3_rejeitados.txt \
  --report outputs/eval_gate_e3_rejeitados_v3.md
```

Relatorio: taxa de passagem no Validation Gate **neste recorte** (nao e a
taxa global dos 1000). Ordem de grandeza: ~40–45 min na RTX 3050.

---

### 10) Dataset de treino (sem leakage)

- **Onde:** container
- **Diretorio:** `/root/lara`
- **Pre-requisito:** overlay ROS sourced. Treino LoRA exige GPU
(`docker-compose.yml`, nao o ficheiro CPU).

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

Resultado esperado do verificador: codigo de saida `0` (nenhuma instrucao
do holdout no treino).

`dataset_robocup_novo.jsonl` (100 linhas) e bateria de latencia **sem**
gabarito; nao serve para acuracia.

---



### 11) GUI Gradio (opcional)

- **Onde:** container
- **Diretorio:** `/root/lara`
- **Pre-requisito:** pipeline a correr noutro terminal; overlay ROS sourced.
A UI escuta em `0.0.0.0:7860`. Com `network_mode: host`, abre no browser
do host: `http://127.0.0.1:7860`

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source /root/lara/install/setup.bash
python3 src/lara_nlp/gui_lara.py
```



## Resultados encontrados e artefatos gerados

Apos a avaliacao, o projeto gera artefatos em `outputs/`.

Saidas tipicas de validacao:

- `outputs/resultados_validacao.csv`
- `outputs/resumo_validacao.txt`
- `outputs/pizza_sucesso_real_validacao.png`
- `outputs/grafico_latencia_validacao.png`

Saidas tipicas de bateria completa:

- `outputs/resultados_tcc_lara.csv`
- `outputs/pizza_sucesso_real_tcc.png`
- `outputs/grafico_latencia_tcc.png`

Interpretacao resumida:

- `match_gabarito = 1`: predicao aderente ao campo principal esperado;
- `match_gabarito = 0`: divergencia semantica;
- `match_gabarito = -1`: sem gabarito util no `output_yasmin`;
- `match_gabarito = -2`: timeout/falha de execucao.



## Boas praticas operacionais

- recompilar **no container** (`cd /root/lara`) com
`colcon build --packages-select lara_nlp` apos alterar codigo Python;
depois `source install/setup.bash` em **todas** as sessoes `exec`;
- manter datasets de treino e validacao separados para evitar leakage;
- versionar configuracao de arena (`names/maps/objects`) por experimento;
- monitorar uso de VRAM e RAM durante inferencia para evitar degradacao.



## Referencias internas

- Dados e fluxo de validacao: `[src/lara_nlp/data/README.md](src/lara_nlp/data/README.md)`
- Relatorio tecnico do modulo de contexto: `[docs/relatorio_robocup_competition_context.md](docs/relatorio_robocup_competition_context.md)`

