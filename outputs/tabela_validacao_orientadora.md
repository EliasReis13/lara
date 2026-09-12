## Teste de Validação Incremental

### Etapa 1: Validação de Interpretação (LARA JSON)
| ID | Comando Testado | JSON Gerado | Status |
|:---|:---|:---|:---|
| 01 | Tell me how many snacks there are on the desk | `{"intent": "count_snacks", "parameters": {"location": "desk"}}` | OK |
| 02 | Find a fruit in the kitchen then fetch it and place it on the office table | `N/A` | Falha Decode |
| 03 | Salute the person wearing a black t shirt in the kitchen and say your teams name | `N/A` | Falha Decode |
| 04 | Tell me what is the thinnest object on the tv stand | `N/A` | Falha Decode |
| 05 | Take an Orange from the shelf and place it on the desk | `N/A` | Falha Decode |
| 06 | Take the person pointing to the right from the oficce cabinet to the trashbin | `N/A` | Falha Decode |
| 07 | Bring me a Guarana from the desk | `{"task": "retrieve_item", "parameters": {"item_name": "Guarana", "source_location": "desk"}}` | OK |
| 08 | Take a cleaning supply from the sink and deliver it to the waving person in the bedroom | `N/A` | Falha Decode |
| 09 | Tell me how many drinks there are on the kitchen table | `{"action": "count", "target": "drinks", "location": "kitchen table"}` | OK |
| 10 | Tell me how many snacks there are on the bed | `{"intent": "count_snacks", "parameters": {"location": "bed"}}` | OK |

### Etapa 2: Validação de Plano e Contexto (YASMIN/KB)
| ID | JSON Recebido | Consulta à Knowledge Base | Status de Orquestração |
|:---|:---|:---|:---|
| 01 | `{"intent": "count_snacks", "parameters": {"location": "desk"}}` | Intenção: count_snacks | Validado | OK |
| 02 | `N/A` | N/A | BLOQUEADO |
| 03 | `N/A` | N/A | BLOQUEADO |
| 04 | `N/A` | N/A | BLOQUEADO |
| 05 | `N/A` | N/A | BLOQUEADO |
| 06 | `N/A` | N/A | BLOQUEADO |
| 07 | `{"task": "retrieve_item", "parameters": {"item_name": "Guarana", "source_location": "desk"}}` | Intenção: retrieve_item | Validado | OK |
| 08 | `N/A` | N/A | BLOQUEADO |
| 09 | `{"action": "count", "target": "drinks", "location": "kitchen table"}` | Intenção: action | Validado | OK |
| 10 | `{"intent": "count_snacks", "parameters": {"location": "bed"}}` | Intenção: count_snacks | Validado | OK |

### Etapa 3: Validação de Execução (Behavior Tree)
| ID | Contexto Blackboard | Estrutura da BT | Status Físico |
|:---|:---|:---|:---|
| 01 | Intenção: count_snacks | Validado | `Sequence [ NAVIGATE(unknown) -> VISUAL_COUNT(unknown) -> SPEECH_ANSWER ]` | OK |
| 02 | N/A | `N/A` | Bloqueado |
| 03 | N/A | `N/A` | Bloqueado |
| 04 | N/A | `N/A` | Bloqueado |
| 05 | N/A | `N/A` | Bloqueado |
| 06 | N/A | `N/A` | Bloqueado |
| 07 | Intenção: retrieve_item | Validado | `Sequence [ UNMAPPED_ACTION(retrieve_item) ]` | OK |
| 08 | N/A | `N/A` | Bloqueado |
| 09 | Intenção: action | Validado | `Sequence [ UNMAPPED_ACTION() ]` | OK |
| 10 | Intenção: count_snacks | Validado | `Sequence [ NAVIGATE(unknown) -> VISUAL_COUNT(unknown) -> SPEECH_ANSWER ]` | OK |
