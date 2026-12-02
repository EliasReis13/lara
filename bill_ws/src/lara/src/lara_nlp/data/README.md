# Dados do pacote `lara_nlp`

## Ficheiros

| Ficheiro | Papel |
|---|---|
| `dataset_validacao.jsonl` | **Holdout com gabarito** (30 comandos, ruído proposital, schema estrito em `output_yasmin`). É a métrica de acurácia da banca. |
| `comandos_validacao.txt` | Os mesmos 30 comandos na forma limpa, usados pelo `validation_runner`. |
| `comandos_e3_rejeitados.txt` | 501 comandos da bateria E3 com `lara_pipeline_ok=false` (recorte do Validation Gate). |
| `dataset_robocup_novo.jsonl` | Bateria grande (100 comandos) **sem gabarito** — só latência. |
| `dataset_lara.jsonl` | Dataset de SFT gerado por supervisão fraca, **excluindo** o holdout. |
| `extras_anotados_v3.jsonl` | Exemplos manuais (≥20 por intent crítico: NAVIGATE/ESCORT/FIND/GRASP) com slots preenchidos. |
| `dataset_lara_v3.jsonl` | SFT v3: `dataset_lara.jsonl` + extras, com garantia de slots mínimos via `weak_label`. |
| `maps/location_names.md`, `maps/room_names.md` | Vocabulário da arena (cópia local; a KB do orquestrador prefere `CommandGenerator/data/`). |
| `names/names.md`, `objects/objects.md` | Pessoas e objetos da arena (necessários para KB e extração heurística). |

`dataset_robocup_bill.jsonl` é legado (gabarito YASMIN+BT via Gemini) e não é
usado pelo SFT atual.

## Schema do gabarito

Cada linha de `dataset_validacao.jsonl`:

```json
{
  "instruction": "Tell me whaat is the thinest snak on the oficce cabnet!!!",
  "output_yasmin": "{\"intent\": \"REPORT_INFO\", \"source_location\": \"office cabinet\", \"destination_location\": null, \"target_person\": null, \"target_object\": \"snack\"}"
}
```

`intent` ∈ `NAVIGATE | BRING | ESCORT | FIND | GRASP | COUNT | ANSWER_QUESTION | REPORT_INFO | INTERACT`.

## Leakage treino vs validação

```bash
python3 src/lara_nlp/verificar_validacao_sem_treino.py \
  --validacao src/lara_nlp/data/dataset_validacao.jsonl \
  --treino src/lara_nlp/data/dataset_lara.jsonl
```

Código de saída `0` = nenhuma instrução do holdout aparece no treino.

## Gerar o dataset de treino

```bash
python3 -m lara_nlp.utils.build_dataset_lara
```

Lê `dataset_robocup_novo.jsonl`, descarta as instruções do holdout, rotula o
intent por palavras-chave + refinamento simbólico e grava `dataset_lara.jsonl`.

## Gerar comandos GPSR

```bash
python3 src/lara_nlp/gerar_dataset.py
```

Por defeito grava `data/comandos_robocup.txt` e `data/dataset_robocup_novo.jsonl`.
Opções: `-n 30`, `--txt`, `--jsonl`, `--so-txt`, `--so-jsonl`,
`--spatial-scope rooms|full` (padrão: `rooms`).

## Recorte E3 — 501 rejeitados no gate (LoRA v3)

Fonte: `outputs/baterias/fisica_1000/metrics/metrics_data.json`
(`lara_pipeline_ok=false`). Regenerar o `.txt`:

```bash
python3 -m lara_nlp.utils.export_e3_rejeitados
```

Reinterpretar offline (GPU; ~5 s/cmd → ~40–45 min nos 501):

```bash
cd /root/lara
source /opt/ros/jazzy/setup.bash
source install/setup.bash

python3 -m lara_nlp.utils.eval_gate_pass_rate \
  --model models/lara_lora_v3 \
  --commands src/lara_nlp/data/comandos_e3_rejeitados.txt \
  --report outputs/eval_gate_e3_rejeitados_v3.md
```

Isto mede recuperação do **subconjunto rejeitado**, não a taxa global da
bateria de 1000. Fallback só no plano antigo (CPU, sem LoRA):

```bash
python3 -m lara_nlp.utils.measure_fallback_recovery \
  --metrics outputs/baterias/fisica_1000/metrics/metrics_data.json \
  --report outputs/fallback_recovery_e3.md
```

## Pós-run (CSV do avaliador)

- Resumo numérico: `python3 src/lara_nlp/resumo_avaliacao_csv.py`
- Gráficos: `python3 src/lara_nlp/analisar_resultados.py`

Fluxo completo em [README.md](../../../README.md).
