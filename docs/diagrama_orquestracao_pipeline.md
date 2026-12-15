# Diagrama de Orquestração e Verificação de I/O

Fluxo alinhado ao schema estrito de 9 intents e estágios `/pipeline/trace`.

```mermaid
flowchart TD
    inputCommand(("Input: Go to the kitchen"))

    subgraph laraLayer["Camada LARA (NLP)"]
      direction LR
      worldCtx["Contexto GPSR no prompt"]
      llmInference["LLM Inference"]
      grounding["Grounding + to_strict_plan"]
      refinement["intent_refinement"]
      planoTopic["ROS2 Topic: /plano_json"]

      worldCtx --> llmInference
      llmInference --> grounding
      grounding --> refinement
      refinement --> planoTopic
    end

    subgraph yasminLayer["Camada YASMIN (Orquestração)"]
      direction LR
      parsePlan["Parse Plano"]
      extraction["Extracao F + fix person/location"]
      gate["F5 Validation Gate HARD"]
      kbCheck["F6 KB + semantic SOFT"]
      btGen["I Behavior Tree"]

      planoTopic --> parsePlan
      parsePlan --> extraction
      extraction --> gate
      gate -->|"incomplete"| rejected["/plano_rejeitado"]
      gate --> kbCheck
      kbCheck --> btGen
    end

    subgraph executionLayer["Execução Física"]
      physicalTopic["/plano_execucao_fisica"]
      btGen --> physicalTopic
    end

    inputCommand --> llmInference
```

## Schema estrito (plano simples)

```json
{
  "intent": "ESCORT",
  "source_location": "sink",
  "destination_location": "kitchen",
  "target_person": "Samuel",
  "target_object": null
}
```

## Comando composto (`plans[]`)

```json
{
  "plans": [
    {
      "intent": "BRING",
      "source_location": "kitchen",
      "destination_location": null,
      "target_person": "Gael",
      "target_object": "cup of water"
    },
    {
      "intent": "COUNT",
      "source_location": "bedroom",
      "destination_location": null,
      "target_person": null,
      "target_object": "pillow"
    }
  ]
}
```

## Exemplos de Behavior Trees geradas

Os arquivos JSON completos e os diagramas das *Behavior Trees* geradas pelo orquestrador (`build_bt_json`) estão disponíveis em [`docs/behavior_trees/`](behavior_trees/README.md) (`bt_bring_simples.json`, `bt_escort_simples.json` e `bt_composto_bring_escort.json`).

## Mapeamento trace

| Estágio visual | `/pipeline/trace` |
|----------------|---------------------|
| LLM Inference | `B_LLM` |
| Grounding | `C_grounding` |
| `/plano_json` | `D_plano_json` |
| Parse | `E_parse_plano` |
| Extração | `F_extracao` |
| Validation Gate | `F5_validation_gate` |
| KB + semantic | `F6_kb_validation` |
| Behavior Tree | `I_behavior_tree` |
| `/plano_execucao_fisica` | `J_plano_execucao_fisica` |

## Métricas de referência (holdout 30)

Ver `outputs/auditoria_lara_2026.md` e `outputs/offline_weak_label_metrics.json`.

- Baseline LoRA (`resultados_validacao.csv`): intent ~87%, exact ~30%, slot F1 ~67%
- Labels heurísticos (offline): intent/exact/slot F1 100% no holdout
