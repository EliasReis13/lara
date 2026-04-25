Diretorio para datasets de entrada do pacote `lara_nlp`.

Arquivos esperados:
- `dataset_robocup_novo.jsonl` (avaliacao)
- `dataset_robocup_bill.jsonl` (geracao/treino, quando aplicavel)
- `dataset_lara.jsonl` (treinamento)

Geracao de comandos + JSONL (GPSR, sem API): a partir da raiz do workspace,

```bash
python3 src/lara_nlp/gerar_dataset.py
```

grava por padrao `data/comandos_robocup.txt` e `data/dataset_robocup_novo.jsonl`.

Opcoes uteis:

- `-n 30` — quantidade de comandos
- `--txt comandos_validacao.txt` — nome do .txt (relativo a este diretorio `data/`)
- `--jsonl dataset_validacao.jsonl` — nome do .jsonl (relativo a `data/`)
- `--so-txt` — apenas gera o .txt
- `--so-jsonl` — apenas converte um .txt ja existente para JSONL
