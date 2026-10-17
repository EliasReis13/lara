# Referência: treinamento e dataset do LARA

Complemento ao [GUIA_COMPLETO_LARA.md](GUIA_COMPLETO_LARA.md) (§5–7, §10).
Foco: pipeline de dados, flags de `treinar_lara`, deploy dos pesos e
pós-avaliação.

Pré-requisitos: imagem `bill_b26fe`, `./container.sh --gpu`,
`setup_lara_deps.sh`. Passo a passo linear: [GUIA](GUIA_COMPLETO_LARA.md).

Ver também: [data/README.md](../bill_ws/src/lara/src/lara_nlp/data/README.md),
[EXECUCAO_E_TESTE_LARA.md](EXECUCAO_E_TESTE_LARA.md).

---

## 0. O que é treinado

| Item | Valor |
| ---- | ----- |
| Modelo base | `unsloth/Phi-3.5-mini-instruct` (3.8B), HuggingFace |
| Técnica | SFT + LoRA 4-bit (`r=8`, `alpha=2*r=16`) |
| Alvo | JSON estrito do schema YASMIN (`output_yasmin`) |
| Dataset | `dataset_lara.jsonl` (supervisão fraca, sem holdout) |
| Saída | adaptador LoRA (`adapter_config.json`, `adapter_model.safetensors`, tokenizer) |

Código-chave:

- Treino: [`experiments/treinar_lara.py`](../bill_ws/src/lara/src/lara_nlp/lara_nlp/experiments/treinar_lara.py)
- Dataset: [`utils/build_dataset_lara.py`](../bill_ws/src/lara/src/lara_nlp/lara_nlp/utils/build_dataset_lara.py)
- Limites HW: [`hardware_profile.py`](../bill_ws/src/lara/src/lara_nlp/lara_nlp/hardware_profile.py)

Sem os pesos, o `interpretation_node` falha no startup com
`Unsloth: No config file found`.

---

## 1. Cwd e imports

```bash
# (container)
cd /bill/bill_ws/src/lara/src/lara_nlp
# a partir daqui: python3 -m lara_nlp....
```

**Não** use `cd "$LARA_WORKSPACE"` (`/bill/bill_ws/src/lara`) para
`python3 -m lara_nlp.…` — o pacote fica em `src/lara_nlp/`.

Alternativa após `colcon build`:

```bash
cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
source install/setup.bash
# ainda assim, para -m, o cwd de src/lara_nlp é o mais fiável
```

O treino **não** precisa de ROS (`treinar_lara` não importa `rclpy`).

---

## 2. Ficheiros de dados

Path: `bill_ws/src/lara/src/lara_nlp/data/`

| Ficheiro | Papel |
| -------- | ----- |
| `dataset_validacao.jsonl` | Holdout com gabarito (30 comandos) — métrica de acurácia |
| `comandos_validacao.txt` | Mesmos 30 comandos (texto) para `validation_runner` |
| `dataset_robocup_novo.jsonl` | Bateria grande **sem** gabarito (latência) |
| `dataset_lara.jsonl` | Dataset SFT (holdout excluído) |
| `maps/`, `names/`, `objects/` | Vocabulário da arena |
| `dataset_robocup_bill.jsonl` | Legado Gemini — **não** usado pelo SFT atual |

Schema do gabarito (`intent` ∈
`NAVIGATE | BRING | ESCORT | FIND | GRASP | COUNT | ANSWER_QUESTION | REPORT_INFO | INTERACT`):

```json
{
  "instruction": "Tell me whaat is the thinest snak on the oficce cabnet!!!",
  "output_yasmin": "{\"intent\": \"REPORT_INFO\", \"source_location\": \"office cabinet\", \"destination_location\": null, \"target_person\": null, \"target_object\": \"snack\"}"
}
```

---

## 3. Gerar comandos GPSR (`gerar_dataset.py`)

Requer `CommandGenerator` (via `setup_lara_deps.sh`).

```bash
cd /bill/bill_ws/src/lara/src/lara_nlp
python3 gerar_dataset.py
```

| Flag | Default | Efeito |
| ---- | ------- | ------ |
| `-n` / `--num` | `30` | Quantidade |
| `--txt` | `comandos_validacao.txt` | Nome em `data/` |
| `--jsonl` | `dataset_validacao.jsonl` | Nome em `data/` |
| `--so-txt` | off | Só `.txt` |
| `--so-jsonl` | off | Só `.jsonl` |

Exemplos:

```bash
# holdout 30
python3 gerar_dataset.py -n 30 \
  --txt comandos_validacao.txt \
  --jsonl dataset_validacao.jsonl

# bateria 100 (fonte do SFT)
python3 gerar_dataset.py -n 100 \
  --txt comandos_robocup.txt \
  --jsonl dataset_robocup_novo.jsonl
```

> Nota: o `data/README.md` menciona default `comandos_robocup.txt`; o
> **código** usa `comandos_validacao.txt` / `dataset_validacao.jsonl`.
> Passe `--txt` / `--jsonl` explicitamente quando gerar a bateria grande.

---

## 4. Construir `dataset_lara.jsonl`

```bash
cd /bill/bill_ws/src/lara/src/lara_nlp
python3 -m lara_nlp.utils.build_dataset_lara
```

| Flag | Default | Efeito |
| ---- | ------- | ------ |
| `--workspace` | `LARA_WORKSPACE` / inferido | Raiz LARA |
| `--holdout` | `data/dataset_validacao.jsonl` | Instruções a excluir |
| `--source` | `data/dataset_robocup_novo.jsonl` | Fontes (repetível) |
| `--output` | `data/dataset_lara.jsonl` | Saída |
| `--dry-run` | off | Não grava |

Sinal de sucesso (exemplo):

```text
NN exemplos (MM/NN com ≥1 entidade; holdout excluído: 30). Saída: .../dataset_lara.jsonl
```

### Leakage check (obrigatório antes do treino)

O default de `--treino` no script é `dataset_robocup_novo.jsonl` — **passe
`dataset_lara.jsonl`**:

```bash
python3 verificar_validacao_sem_treino.py \
  --validacao data/dataset_validacao.jsonl \
  --treino    data/dataset_lara.jsonl
# exit 0 = OK
```

### Utilitários

```bash
python3 -m lara_nlp.utils.auditar_dataset
python3 -m lara_nlp.utils.visualizar_dataset
python3 -m lara_nlp.utils.validar_amostra
python3 -m lara_nlp.utils.limpar_dataset          # legado bill.jsonl
# export GEMINI_API_KEY=...
# python3 -m lara_nlp.utils.gerar_dataset_treino  # append legado
```

---

## 5. Orçamento de VRAM / CPU no treino

O treino **não** herda o teto de inferência do compose
(`LARA_GPU_MEM_FRACTION=0.90`). Defaults do script:

| Flag / env | Default treino | Notas |
| ---------- | -------------- | ----- |
| `--gpu-fraction` | `0.0` (uncapped) | Use `0.55` se partilhar GPU |
| `--cpu-threads` | `6` | Inferência compose usa `3` |
| `--max-seq-length` / `LARA_MAX_SEQ_LENGTH` | `1024` | Reduza p/ 768 se OOM |
| `--lora-r` / `LARA_LORA_R` | `8` | Reduza p/ 4 se OOM |
| `--base-model` / `LARA_BASE_MODEL` | `unsloth/Phi-3.5-mini-instruct` | — |
| `--max-steps` | `60` | Teste rápido; treino real: ≥100 |

Camadas de defaults de hardware (contexto):

| Camada | `LARA_GPU_MEM_FRACTION` | `LARA_MAX_SEQ_LENGTH` |
| ------ | ----------------------- | --------------------- |
| Compose (runtime) | `0.90` | `1024` |
| Dockerfile ENV | `0.32` | `1536` |
| `hardware_profile.py` | `0.90` | `1024` |
| `lara.launch.py` | arg `0.32` | fixo `1536` |

---

## 6. Treinar

O volume `models/lara_lora_v2` é montado **`:ro`**. Grave noutro path
(ex. `/tmp/…`) e publique no host (§7).

```bash
cd /bill/bill_ws/src/lara/src/lara_nlp

python3 -m lara_nlp.experiments.treinar_lara \
  --dataset data/dataset_lara.jsonl \
  --output  /tmp/lara_lora_novo \
  --max-steps 100 \
  --max-seq-length 1024 \
  --gpu-fraction 0.0 \
  --cpu-threads 6 \
  --lora-r 8
```

Lista completa de flags:

| Flag | Default | Papel |
| ---- | ------- | ----- |
| `--dataset` | `{workspace}/src/lara_nlp/data/dataset_lara.jsonl` | JSONL SFT |
| `--output` | `model_v1_overfitted` (relativo ao cwd) | Dir do adaptador |
| `--base-model` | `LARA_BASE_MODEL` | Checkpoint HF |
| `--max-steps` | `60` | Passos |
| `--max-seq-length` | `MAX_SEQ_LENGTH` | Prompt+geração |
| `--lora-r` | `LORA_R` | Rank (`alpha=2*r`) |
| `--gpu-fraction` | `0.0` | Teto VRAM |
| `--cpu-threads` | `6` | Threads |

Primeira execução baixa o modelo base (cache HuggingFace no container).

Sinal de sucesso:

```text
TREINAMENTO CONCLUÍDO COM SUCESSO!
Tempo total na GPU: ... s (... min)
Loss final: 0.xxxx
Adaptador gravado em: /tmp/lara_lora_novo
```

### OOM (exit code 3)

```bash
python3 -m lara_nlp.experiments.treinar_lara \
  --dataset data/dataset_lara.jsonl \
  --output  /tmp/lara_lora_novo \
  --max-steps 100 \
  --max-seq-length 768 \
  --lora-r 4 \
  --gpu-fraction 0.0
```

No G15, VRAM visível ao Docker pode ser ~4 GB (não 6 GB) — prefira
`--max-seq-length 1024` ou menos.

---

## 7. Deploy dos pesos no host

```bash
# (host)
docker compose --profile gpu ps
mkdir -p ~/lara/models
docker cp bill-gpu:/tmp/lara_lora_novo ~/lara/models/lara_lora_v2
ls -la ~/lara/models/lara_lora_v2
# adapter_config.json, adapter_model.safetensors, tokenizer*, …
```

Override:

```bash
export LARA_LORA_HOST_PATH=/caminho/absoluto/para/pesos
```

Recriar o container (remonta `:ro`):

```bash
# (host)
docker compose --profile gpu down
./container.sh --gpu
```

Validar:

```bash
# (container)
ls -la /bill/bill_ws/src/lara/models/lara_lora_v2/adapter_config.json
ros2 launch lara_nlp lara_pipeline.launch.py kb_validation:=true
# logs: Cérebro carregado ... Pronto para inferência!
```

Smoke sem ROS:

```bash
cd /bill/bill_ws/src/lara/src/lara_nlp
python3 -m lara_nlp.experiments.smoke_lara_inference \
  --prompt "go to the kitchen and find a person"
```

---

## 8. Avaliação pós-treino

Com a pipeline a correr ([GUIA §8](GUIA_COMPLETO_LARA.md#8-subir-a-pipeline-nlp-lara-isolada)):

```bash
# holdout com gabarito
ros2 run lara_nlp evaluator_node
# → outputs/resultados_validacao.csv

# bateria limpa
ros2 run lara_nlp validation_runner
# → outputs/resultados_validacao_comandos.csv

cd /bill/bill_ws/src/lara/src/lara_nlp
python3 resumo_avaliacao_csv.py
python3 analisar_resultados.py

python3 -m lara_nlp.utils.audit_pipeline
python3 -m lara_nlp.utils.offline_weak_label_eval
python3 -m lara_nlp.experiments.benchmark_lara
python3 -m lara_nlp.experiments.incremental_validation
```

Env do avaliador: `LARA_EVAL_DATASET`, `LARA_EVAL_OUTPUT_CSV`,
`LARA_EVAL_TIMEOUT_S` — ver [EXECUCAO §6](EXECUCAO_E_TESTE_LARA.md#6-env-vars-de-runtime-inventário).

---

## 9. Fluxo resumido

```mermaid
flowchart TD
  A[container.sh_gpu] --> B[setup_lara_deps]
  B --> C[cd_src_lara_nlp]
  C --> D[gerar_dataset_opcional]
  D --> E[build_dataset_lara]
  E --> F[verificar_leakage]
  F --> G[treinar_lara_output_tmp]
  G --> H[docker_cp_host_lara_lora_v2]
  H --> I[compose_down_relaunch]
  I --> J[pipeline_plus_evaluator]
```

1. Container GPU → 2. deps → 3. dataset → 4. leakage →
2. treinar (sem teto VRAM) → 6. copiar pesos → 7. reiniciar → 8. validar.
