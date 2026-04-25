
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

## Contexto da competicao (RoboCup GPSR)
O modulo [`src/lara_nlp/robocup_competition_context.py`](src/lara_nlp/robocup_competition_context.py) converte os arquivos Markdown da arena da RoboCup em um modelo de mundo estruturado para a LLM.

### Para que serve
- centraliza a leitura/parsing de nomes, comodos, locations e objetos da prova;
- cria uma estrutura unica (`dict`) com listas e contagens (`counts`);
- gera texto pronto para `system prompt`, reduzindo entidades invalidas na inferencia.

### Como funciona
1. Le os arquivos `.md` de `names`, `maps` e `objects`.
2. Extrai entidades com parsers dedicados (`parse_names`, `parse_rooms`, `parse_locations`, `parse_objects`).
3. Consolida tudo em `build_competition_context(...)`.
4. Serializa para texto com `build_llm_world_context_text(...)`.

### Quando usar
- **Antes de gerar/avaliar comandos GPSR**: para alinhar o dominio da tarefa ao mapa da competicao.
- **No startup do no de NLP**: para carregar o contexto uma vez e reutilizar durante inferencia.
- **Na montagem do prompt de sistema**: para restringir a LLM a comodos/locais/objetos validos.

### Diferenca entre `rooms` e `locations`
- `rooms`: comodos da casa (macro-espacos), como `kitchen`, `living room`.
- `locations`: locais internos onde a acao ocorre (micro-espacos), como `table`, `sofa`, `sink`.
- `placement_locations`: subconjunto de `locations` marcado com `(p)` nos markdowns.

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

## Guia rapido (passo a passo)

### 1) Executar a implementacao (NLP + avaliador)

No container, em dois terminais:

```bash
# Terminal A
cd /root/lara
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 run lara_nlp interpretation_node
```

```bash
# Terminal B
cd /root/lara
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 run lara_nlp evaluator_node
```

Por defeito o avaliador usa `src/lara_nlp/data/dataset_validacao.jsonl` e gera `outputs/resultados_validacao.csv`.

### 2) Gerar dataset (comandos + JSONL)

Na raiz do projeto:

```bash
python3 src/lara_nlp/gerar_dataset.py
```

Com parametros uteis:

```bash
python3 src/lara_nlp/gerar_dataset.py -n 30 \
  --txt comandos_validacao.txt \
  --jsonl dataset_validacao.jsonl
```

### 3) Validar se o dataset de validacao nao vazou para o treino

```bash
python3 src/lara_nlp/verificar_validacao_sem_treino.py
```

Resultado esperado: codigo `0` e mensagem de que nao ha sobreposicao.

### 4) Validar com dados novos (holdout)

1. Gere um novo JSONL de validacao (`dataset_validacao.jsonl`).
2. Rode a checagem de leakage (passo 3).
3. Rode `interpretation_node` + `evaluator_node`.

Se quiser forcar dataset e CSV de saida:

```bash
export LARA_EVAL_DATASET=dataset_validacao.jsonl
export LARA_EVAL_OUTPUT_CSV=resultados_validacao.csv
ros2 run lara_nlp evaluator_node
```

### 5) Analisar resultados (precisao proxy + latencia)

Resumo numerico:

```bash
python3 src/lara_nlp/resumo_avaliacao_csv.py
```

Graficos:

```bash
python3 src/lara_nlp/analisar_resultados.py
```

Para analisar explicitamente a bateria completa:

```bash
export LARA_ANALISE_CSV=resultados_tcc_lara.csv
python3 src/lara_nlp/resumo_avaliacao_csv.py
python3 src/lara_nlp/analisar_resultados.py
```

### 6) Comandos uteis de operacao

```bash
# recompilar apos alterar codigo Python do pacote
cd /root/lara
source /opt/ros/jazzy/setup.bash
colcon build --packages-select lara_nlp
source install/setup.bash
```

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

Por defeito o avaliador usa ``src/lara_nlp/data/dataset_validacao.jsonl`` e grava
``outputs/resultados_validacao.csv``. Para a bateria completa com
``dataset_robocup_novo.jsonl`` e ``resultados_tcc_lara.csv``:

```bash
export LARA_EVAL_DATASET=dataset_robocup_novo.jsonl
export LARA_EVAL_OUTPUT_CSV=resultados_tcc_lara.csv
```

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 run lara_nlp evaluator_node
```

Apos alterar ``evaluator_lara.py``, volte a compilar: ``colcon build --packages-select lara_nlp``.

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

## Validacao holdout (`dataset_validacao.jsonl`)

O ficheiro [`src/lara_nlp/data/dataset_validacao.jsonl`](src/lara_nlp/data/dataset_validacao.jsonl) deve conter apenas comandos **fora** do treino em `dataset_robocup_novo.jsonl`. Fluxo recomendado:

1. **Checar ausencia de leakage** (na raiz do repo, host ou container):

   ```bash
   python3 src/lara_nlp/verificar_validacao_sem_treino.py
   ```

   Codigo de saida `0` = nenhuma instrucao de validacao aparece no treino.

2. **Recompilar** apos mudar Python do pacote:

   ```bash
   cd /root/lara
   source /opt/ros/jazzy/setup.bash
   colcon build --packages-select lara_nlp
   source install/setup.bash
   ```

3. **ROS 2**: terminais da interpretacao + avaliacao (passos 4 e 5 acima). Por defeito o avaliador usa `dataset_validacao.jsonl` e grava `outputs/resultados_validacao.csv`. Variaveis opcionais: `LARA_EVAL_DATASET`, `LARA_EVAL_OUTPUT_CSV`.

4. **Resumo numerico** (sem matplotlib):

   ```bash
   python3 src/lara_nlp/resumo_avaliacao_csv.py
   ```

   Gera tambem `outputs/resumo_validacao.txt` (ou `resumo_<tag>.txt` conforme o CSV).

5. **Graficos e heuristica `sucesso_real`**:

   ```bash
   python3 src/lara_nlp/analisar_resultados.py
   ```

   Figuras por defeito com sufixo do CSV, por exemplo `pizza_sucesso_real_validacao.png` e `grafico_latencia_validacao.png`.

O CSV inclui `match_gabarito`: `-1` sem gabarito util em `output_yasmin`, `1`/`0` match do token `task`/`command`/`intent` quando o gabarito nao e vazio, `-2` timeout. Com `output_yasmin: "{}"` em todas as linhas, o valor fica `-1` ate anotar JSON de referencia no dataset.

## Analise de resultados

Apos a execucao do avaliador, os resultados sao gerados em `outputs/`.

```bash
cd /root/lara
python3 src/lara_nlp/analisar_resultados.py
```

Se existirem os dois CSVs e quiser analisar o da bateria TCC:

```bash
export LARA_ANALISE_CSV=resultados_tcc_lara.csv
python3 src/lara_nlp/analisar_resultados.py
```

Saidas tipicas (validacao):

- `outputs/resultados_validacao.csv`
- `outputs/resumo_validacao.txt` (apos `resumo_avaliacao_csv.py`)
- `outputs/pizza_sucesso_real_validacao.png`
- `outputs/grafico_latencia_validacao.png`

Bateria completa (`LARA_EVAL_DATASET=dataset_robocup_novo.jsonl`):

- `outputs/resultados_tcc_lara.csv`
- `outputs/pizza_sucesso_real_tcc.png`
- `outputs/grafico_latencia_tcc.png`
