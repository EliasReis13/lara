# Dados do pacote `lara_nlp`

## Ficheiros

| Ficheiro | Papel |
|---|---|
| `dataset_validacao.jsonl` | **Holdout com gabarito** (30 comandos, ruído proposital, schema estrito em `output_yasmin`). É a métrica de acurácia da banca. |
| `comandos_validacao.txt` | Os mesmos 30 comandos na forma limpa, usados pelo `validation_runner`. |
| `dataset_robocup_novo.jsonl` | Bateria grande (100 comandos) **sem gabarito** — só latência. |
| `dataset_lara.jsonl` | Dataset de SFT gerado por supervisão fraca, **excluindo** o holdout. |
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
Opções: `-n 30`, `--txt`, `--jsonl`, `--so-txt`, `--so-jsonl`.

## Pós-run (CSV do avaliador)

- Resumo numérico: `python3 src/lara_nlp/resumo_avaliacao_csv.py`
- Gráficos: `python3 src/lara_nlp/analisar_resultados.py`

Fluxo completo em [README.md](../../../README.md).
