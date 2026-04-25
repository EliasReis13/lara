# Dados do pacote `lara_nlp`

## Ficheiros esperados

- `dataset_robocup_novo.jsonl` — bateria grande (historico de avaliacao / treino conforme o teu pipeline).
- `dataset_validacao.jsonl` — **holdout**: comandos que **nao** devem aparecer no ficheiro de treino usado pelo modelo; usar com o `evaluator_node` para medir desempenho fora do treino.
- `dataset_robocup_bill.jsonl` — geracao / treino com gabarito YASMIN+BT (quando aplicavel).
- `dataset_lara.jsonl` — treinamento Unsloth (formato do script de treino).

## Validacao antes de correr o avaliador

Garantir que nenhuma `instruction` de `dataset_validacao.jsonl` esta em `dataset_robocup_novo.jsonl`:

```bash
python3 src/lara_nlp/verificar_validacao_sem_treino.py \
  --validacao src/lara_nlp/data/dataset_validacao.jsonl \
  --treino src/lara_nlp/data/dataset_robocup_novo.jsonl
```

## Gerar comandos GPSR + JSONL

Na raiz do workspace:

```bash
python3 src/lara_nlp/gerar_dataset.py
```

Por defeito grava `data/comandos_robocup.txt` e `data/dataset_robocup_novo.jsonl`.

Opcoes uteis:

- `-n 30` — quantidade de comandos
- `--txt comandos_validacao.txt` — nome do `.txt` (relativo a `data/`)
- `--jsonl dataset_validacao.jsonl` — nome do `.jsonl` (relativo a `data/`)
- `--so-txt` — apenas gera o `.txt`
- `--so-jsonl` — apenas converte um `.txt` ja existente para JSONL

## Pos-run (CSV do avaliador)

- Resumo numerico: `python3 src/lara_nlp/resumo_avaliacao_csv.py`
- Graficos: `python3 src/lara_nlp/analisar_resultados.py`

Ver fluxo completo em [README.md](../../../README.md) (secao **Validacao holdout**).
