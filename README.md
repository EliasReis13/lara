
# LARA (Language-to-Action Robotic Architecture)

Este repositório contém a arquitetura de NLP e orquestração robótica do projeto LARA. O sistema usa Llama-3 8B otimizado com Unsloth e integração com ROS 2 Jazzy para transformar comandos de voz em planos JSON.

## Arquitetura

1. **LARA (NLP):** interpreta linguagem natural e gera JSON.
2. **YASMIN (FSM):** orquestra a missão em alto nível.
3. **Behavior Trees (BTs):** executam lógica reativa das ações.
4. **ROS 2 Jazzy:** comunicação via `/comando_voz` e `/plano_json`.

## Pre-requisitos

- Docker + NVIDIA Container Toolkit
- GPU NVIDIA com suporte CUDA
- VRAM minima recomendada: 4 GB

## Estrutura do projeto

- `models/`: pesos dos modelos (`lara_lora_v2`, etc.)
- `outputs/`: CSVs, graficos e relatorios gerados
- `src/lara_nlp/`: pacote ROS 2 principal e scripts de suporte
- `archive/`: material legado/descontinuado
- `build/`, `install/`, `log/`: artefatos do `colcon`

## Execucao (Ubuntu 24.04 + ROS 2 Jazzy)

### 1) Subir o ambiente Docker

No host (fora do container), execute:

```bash
cd /home/elias/lara
docker compose build --progress=plain
docker compose up -d
```

Se a maquina ficar sem resposta durante o build, rode com menos paralelismo:

```bash
COMPOSE_PARALLEL_LIMIT=1 docker compose build --progress=plain
```

### 2) Acessar o container

Ainda no host, acesse o shell do servico:

```bash
docker compose exec lara_env bash
```

### 3) Build do workspace (dentro do container)

```bash
cd /root/lara
rm -rf build install log
source /opt/ros/jazzy/setup.bash
colcon build --packages-select lara_nlp
source install/setup.bash
```

### 4) Terminal 1: no de interpretacao

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 run lara_nlp interpretation_node
```

### 5) Terminal 2: avaliacao automatizada

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 run lara_nlp evaluator_node
```

### 6) Terminal 3: monitoramento de topicos

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 topic echo /plano_json
```

### 7) Interface Gradio (opcional)

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source install/setup.bash
python3 src/lara_nlp/gui_lara.py
```

## Analise de resultados

Apos a execucao do avaliador, os resultados sao gerados em `outputs/`.

```bash
cd /root/lara
python3 src/lara_nlp/analisar_resultados.py
```

Saidas esperadas:
- `outputs/resultados_tcc_lara.csv`
- `outputs/pizza_sucesso_real.png`
- `outputs/grafico_latencia_v2.png`
