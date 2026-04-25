
# LARA (Language-to-Action Robotic Architecture)

O LARA e um pipeline de NLP para robotica de servico (RoboCup @Home / GPSR) que transforma comandos em linguagem natural em saidas JSON para execucao por camadas de controle.

O fluxo integra:
- modelo de linguagem ajustado com Unsloth;
- orquestracao de missao via YASMIN (FSM);
- execucao reativa com Behavior Trees;
- comunicacao distribuida por ROS 2 Jazzy.

## Objetivo do projeto

Este repositorio existe para:
- interpretar comandos de voz/texto em linguagem natural;
- gerar uma representacao estruturada de acao (JSON/plano);
- avaliar desempenho com baterias de validacao e metricas de latencia/acerto;
- apoiar reproducibilidade experimental no contexto de competicao RoboCup.

## Ferramentas e tecnologias utilizadas

### ROS 2 Jazzy
- Backbone de comunicacao entre nos (`/comando_voz`, `/plano_json`).
- Execucao dos nos `interpretation_node` e `evaluator_node`.

### Unsloth + Llama
- Ajuste fino e inferencia eficiente de LLM.
- O modelo recebe comando + contexto de competicao e retorna JSON de acao.

### YASMIN (FSM)
- Camada de orquestracao da missao em alto nivel.
- Transforma intencao geral em estados/transicoes controladas.

### Behavior Trees (BTs)
- Camada de execucao reativa de baixo nivel.
- Responsavel por robustez operacional frente a eventos dinamicos.

### CommandGenerator (RoboCup)
- Gera comandos GPSR de forma controlada para dataset e validacao.
- Alimenta o pipeline de avaliacao com entradas realistas.

### Docker + NVIDIA Container Toolkit
- Ambiente reproduzivel e isolado para dependencias.
- Acesso a GPU CUDA dentro do container para inferencia/treino.

## Requisitos de hardware e sistema

### Sistema operacional
- Ubuntu 24.04 (recomendado para o fluxo documentado).

### GPU
- NVIDIA com suporte CUDA.
- VRAM minima recomendada: 4 GB.
- Para maior estabilidade com modelos maiores, prefira GPUs com 8 GB+ de VRAM.

### RAM
- Minimo funcional: 8 GB.
- Recomendado: 16 GB ou mais para evitar swap excessivo durante build/inferencia.

### CPU e armazenamento
- CPU multicore melhora build (`colcon`) e pre-processamento.
- SSD recomendado para reduzir tempo de carga de modelo e arquivos de dataset.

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

## Modulo de contexto de competicao (`robocup_competition_context.py`)

Arquivo: [`src/lara_nlp/robocup_competition_context.py`](src/lara_nlp/robocup_competition_context.py)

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

## Execucao passo a passo (end-to-end)

## 1) Subir ambiente Docker (host)
```bash
cd /home/elias/lara
docker compose build --progress=plain
docker compose up -d
```

Se o host ficar sobrecarregado no build:
```bash
COMPOSE_PARALLEL_LIMIT=1 docker compose build --progress=plain
```

## 2) Entrar no container
```bash
docker compose exec lara_env bash
```

## 3) Compilar workspace ROS 2 (dentro do container)
```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
colcon build --packages-select lara_nlp
source install/setup.bash
```

## 4) (Opcional) Gerar dataset de comandos GPSR
```bash
python3 src/lara_nlp/gerar_dataset.py
```

Parametros uteis:
```bash
python3 src/lara_nlp/gerar_dataset.py -n 30 \
  --txt comandos_validacao.txt \
  --jsonl dataset_validacao.jsonl
```

## 5) Validar leakage treino vs validacao
```bash
python3 src/lara_nlp/verificar_validacao_sem_treino.py
```

Resultado esperado: codigo `0` sem sobreposicao de instrucoes.

## 6) Rodar inferencia e avaliacao (2 terminais)

Terminal A:
```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 run lara_nlp interpretation_node
```

Terminal B:
```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 run lara_nlp evaluator_node
```

Por padrao:
- dataset: `src/lara_nlp/data/dataset_validacao.jsonl`
- saida: `outputs/resultados_validacao.csv`

Para forcar dataset/csv:
```bash
export LARA_EVAL_DATASET=dataset_robocup_novo.jsonl
export LARA_EVAL_OUTPUT_CSV=resultados_tcc_lara.csv
ros2 run lara_nlp evaluator_node
```

## 7) Analisar resultados

Resumo numerico:
```bash
python3 src/lara_nlp/resumo_avaliacao_csv.py
```

Graficos:
```bash
python3 src/lara_nlp/analisar_resultados.py
```

Selecionar CSV especifico:
```bash
export LARA_ANALISE_CSV=resultados_tcc_lara.csv
python3 src/lara_nlp/resumo_avaliacao_csv.py
python3 src/lara_nlp/analisar_resultados.py
```

## 8) Monitoramento de topico ROS (opcional)
```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source install/setup.bash
ros2 topic echo /plano_json
```

## 9) Interface Gradio (opcional)
```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source install/setup.bash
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

- recompilar com `colcon build --packages-select lara_nlp` apos alterar codigo Python do pacote;
- manter datasets de treino e validacao separados para evitar leakage;
- versionar configuracao de arena (`names/maps/objects`) por experimento;
- monitorar uso de VRAM e RAM durante inferencia para evitar degradacao.

## Referencias internas

- Dados e fluxo de validacao: [`src/lara_nlp/data/README.md`](src/lara_nlp/data/README.md)
- Relatorio tecnico do modulo de contexto: [`docs/relatorio_robocup_competition_context.md`](docs/relatorio_robocup_competition_context.md)
