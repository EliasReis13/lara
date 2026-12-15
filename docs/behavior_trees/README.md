# Exemplos de Behavior Trees Geradas pelo LARA

Este diretório reúne exemplos reais de *Behavior Trees* (BTs) geradas pelo orquestrador do LARA (`src/lara_nlp/lara_nlp/orchestration.py`, função `build_bt_json`) após a aprovação do plano no *Validation Gate* (`yasmin_orchestrator_node.py`).

Cada arquivo JSON segue a estrutura publicada no tópico ROS 2 `/plano_execucao_fisica` (`source_plan`, `behavior_tree`, `blackboard_snapshot` e `warnings`), acrescida do campo `command` para rastreabilidade do comando original em linguagem natural. Em tempo de execução, o nó `src/lara_nlp/lara_nlp/core/agente_bt.py` lê `behavior_tree` por meio de `montar_arvore_recursiva`, instancia os nós em `py_trees` e envolve a raiz com um decorador de segurança (`MissionTimeout`).

## Arquivos disponíveis

| Arquivo JSON | Diagrama | Tipo | Intenção(ões) | Comando original |
| :--- | :--- | :--- | :--- | :--- |
| [`bt_bring_simples.json`](bt_bring_simples.json) | [`bt_bring_simples.png`](bt_bring_simples.png) | Simples | `BRING` | *Bring a coke from the kitchen to the living room* |
| [`bt_escort_simples.json`](bt_escort_simples.json) | — | Simples | `ESCORT` | *Lead Samuel from the sink to the kitchen* |
| [`bt_composto_bring_escort.json`](bt_composto_bring_escort.json) | [`bt_composto_bring_escort.png`](bt_composto_bring_escort.png) | Composto (`plans[]`) | `BRING` + `ESCORT` | *Go to the kitchen and bring a cup of water to Gael, then lead Samuel from the sink to the living room* |

## Visualização das árvores geradas

### Comando simples (`BRING`)

![Behavior Tree para comando simples BRING](bt_bring_simples.png)

### Comando composto (`BRING` + `ESCORT`)

![Behavior Tree para comando composto BRING + ESCORT](bt_composto_bring_escort.png)

## Como reproduzir localmente

A partir da raiz do repositório:

```bash
PYTHONPATH=src/lara_nlp python3 -c "
import json
from lara_nlp.orchestration import _stage_f_extract, build_bt_json

plan = {
    'intent': 'BRING',
    'source_location': 'kitchen',
    'destination_location': 'living room',
    'target_person': None,
    'target_object': 'coke',
}
f_out = _stage_f_extract(plan)
bt = build_bt_json(f_out['intent'], f_out['parameters'], f_out)
print(json.dumps(bt, indent=2, ensure_ascii=False))
"
```
