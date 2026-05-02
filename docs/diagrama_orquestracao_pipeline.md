# Diagrama de Orquestracao e Verificacao de I/O

Este diagrama representa o fluxo de execucao para o comando `Go to the kitchen`,
alinhado aos estagios de rastreio publicados em `/pipeline/trace`.

```mermaid
flowchart TD
    inputCommand(("Input: 'Go to the kitchen'"))

    subgraph laraLayer["Camada LARA (NLP)"]
      direction LR
      llmInference["LLM Inference (Llama-3 8B)"]
      llmArtifact["Artifact: LLM_Response_Raw"]
      grounding["Grounding (JSONDecoder)"]
      validatedJson["Artifact: Validated_JSON"]
      groundingError["Erro de grounding"]
      planoTopic["ROS2 Topic: /plano_json"]

      llmInference --> llmArtifact
      llmArtifact -->|"IN: string com JSON e metadados"| grounding
      grounding -->|"OUT: {task:'navigate', location:'kitchen', parameters:{}}"| validatedJson
      grounding -->|"falha de parse"| groundingError
      validatedJson --> planoTopic
    end

    subgraph yasminLayer["Camada YASMIN (Orquestracao)"]
      direction LR
      parsePlan["Parse Plano (JSON Loader)"]
      missionDict["Artifact: Mission_Dict"]
      extraction["Extracao (Intent/Param Logic)"]
      taskEntities["Artifact: Task_Entities"]
      kbLookup["Consulta KB (stub)"]
      kbInfo["Artifact: KB_Validated_Info"]
      kbError["Erro de validacao de KB"]
      blackboard["Gerenciador de Blackboard"]
      blackboardSnapshot["Artifact: Shared_Memory_Snapshot"]

      planoTopic --> parsePlan
      parsePlan -->|"OUT: dict Python da missao"| missionDict
      missionDict --> extraction
      extraction -->|"OUT: {intent:'navigate', parameters:{}}"| taskEntities
      taskEntities --> kbLookup
      kbLookup -->|"OUT: {kb_hit:true, intent:'navigate'}"| kbInfo
      kbLookup -->|"invalido"| kbError
      kbInfo --> blackboard
      blackboard --> blackboardSnapshot
    end

    subgraph executionLayer["Camada de Execucao Fisica"]
      direction LR
      btGenerator["Geracao de BTs (Behavior Tree Engine)"]
      btArtifact["Artifact: Executable_BT"]
      physicalTopic["ROS2 Topic: /plano_execucao_fisica"]

      blackboardSnapshot --> btGenerator
      btGenerator -->|"OUT: {type:'ACTION', name:'NAVIGATE', params:{}}"| btArtifact
      btArtifact --> physicalTopic
    end

    subgraph legendBlock["Legenda de Engenharia"]
      direction TB
      legendAction["Acao de processamento e logica"]
      legendData["Artifact de dados de I/O"]
      legendTopic["Ponto de integracao ROS2 (topic)"]
      legendError["Caminho de erro / fallback"]
    end

    inputCommand --> llmInference
```

## Notas de engenharia

- O fluxo principal segue `LLM Inference -> Grounding -> /plano_json -> Parse Plano -> Extracao -> Consulta KB -> Blackboard -> Geracao de BTs -> /plano_execucao_fisica`.
- Os caminhos de erro em grounding e validacao de KB estao modelados para observabilidade.
- Os dados transitados (IN/OUT) foram reduzidos para manter legibilidade.

## Mapeamento para stages de trace

| Nome visual no diagrama | Stage no `/pipeline/trace` |
|---|---|
| LLM Inference | `B_LLM` |
| Grounding (JSONDecoder) | `C_grounding` |
| ROS2 Topic: `/plano_json` | `D_plano_json` |
| Parse Plano (JSON Loader) | `E_parse_plano` |
| Extracao (Intent/Param Logic) | `F_extracao` |
| Consulta KB (stub) | `G_kb_stub` |
| Gerenciador de Blackboard | `H_blackboard` |
| Geracao de BTs (Behavior Tree Engine) | `I_behavior_tree` |
| ROS2 Topic: `/plano_execucao_fisica` | `J_plano_execucao_fisica` |
