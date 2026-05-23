## Teste de Validação Incremental

### Etapa 1: Validação de Interpretação (LARA JSON)
| ID | Comando Testado | JSON Gerado | Status |
|:---|:---|:---|:---|
| 01 | Navigate to the office table then locate a cleaning supply and fetch it and give it to the standing person in the kitchen | `{"task": "navigate_and_fetch", "parameters": {"destination": "office_table", "object_to_fetch": "cleaning_supply", "destination_for_delivery": "kitchen", "recipient_status": "standing"}}` | ✅ OK |
| 02 | Meet Davi in the living room and tell what day is today | `N/A` | ❌ Falha Decode |
| 03 | Tell me what is the smallest fruit on the bed | `{"command": "ask", "parameters": {"query": "What is the smallest fruit on the bed?"}}` | ✅ OK |
| 04 | Tell me how many people in the bedroom are wearing white jackets | `{"query": "how many people in the bedroom are wearing white jackets", "response": "There are two people in the bedroom wearing white jackets."}` | ✅ OK |
| 05 | Tell me what is the lightest drink on the shelf | `{"intent": "ask_for_lightest_drink", "parameters": {"location": "shelf"}}` | ✅ OK |
| 06 | Introduce yourself to Davi in the bedroom and follow them | `{"task": "action_recognition_and_following", "parameters": {"target_person": "Davi", "location": "bedroom"}}` | ✅ OK |
| 07 | Tell me how many people in the living room are wearing black shirts | `{"command": "count", "parameters": {"entity": "people", "location": "living room", "attribute": "clothing", "item": "black shirt"}}` | ✅ OK |
| 08 | Tell me how many people in the living room are wearing black sweaters | `{"command": "count", "parameters": {"entity": "people", "location": "living room", "attribute": "clothing", "item": "black sweater"}}` | ✅ OK |
| 09 | Escort the person wearing a yellow jacket from the desk to the living room | `N/A` | ❌ Falha Decode |
| 10 | Go to the kitchen then locate a fruit and get it and place it on the kitchen table | `N/A` | ❌ Falha Decode |

### Etapa 2: Validação de Plano e Contexto (YASMIN/KB)
| ID | JSON Recebido | Consulta à Knowledge Base | Status de Orquestração |
|:---|:---|:---|:---|
| 01 | `{"task": "navigate_and_fetch", "parameters": {"destination": "office_table", "object_to_fetch": "cleaning_supply", "destination_for_delivery": "kitchen", "recipient_status": "standing"}}` | Intenção: navigate_and_fetch | Validado | ✅ OK |
| 02 | `N/A` | N/A | ⚠️ BLOQUEADO |
| 03 | `{"command": "ask", "parameters": {"query": "What is the smallest fruit on the bed?"}}` | Intenção: action | Validado | ✅ OK |
| 04 | `{"query": "how many people in the bedroom are wearing white jackets", "response": "There are two people in the bedroom wearing white jackets."}` | Intenção: action | Validado | ✅ OK |
| 05 | `{"intent": "ask_for_lightest_drink", "parameters": {"location": "shelf"}}` | Intenção: ask_for_lightest_drink | Validado | ✅ OK |
| 06 | `{"task": "action_recognition_and_following", "parameters": {"target_person": "Davi", "location": "bedroom"}}` | Intenção: action_recognition_and_following | Validado | ✅ OK |
| 07 | `{"command": "count", "parameters": {"entity": "people", "location": "living room", "attribute": "clothing", "item": "black shirt"}}` | Intenção: action | Validado | ✅ OK |
| 08 | `{"command": "count", "parameters": {"entity": "people", "location": "living room", "attribute": "clothing", "item": "black sweater"}}` | Intenção: action | Validado | ✅ OK |
| 09 | `N/A` | N/A | ⚠️ BLOQUEADO |
| 10 | `N/A` | N/A | ⚠️ BLOQUEADO |

### Etapa 3: Validação de Execução (Behavior Tree)
| ID | Contexto Blackboard | Estrutura da BT | Status Físico |
|:---|:---|:---|:---|
| 01 | Intenção: navigate_and_fetch | Validado | `Sequence [ NAVIGATE(unknown) ]` | ✅ OK |
| 02 | N/A | `N/A` | ⚠️ Bloqueado |
| 03 | Intenção: action | Validado | `Sequence [ GENERIC_ACTION() ]` | ✅ OK |
| 04 | Intenção: action | Validado | `Sequence [ GENERIC_ACTION() ]` | ✅ OK |
| 05 | Intenção: ask_for_lightest_drink | Validado | `Sequence [ GENERIC_ACTION(ask_for_lightest_drink) ]` | ✅ OK |
| 06 | Intenção: action_recognition_and_following | Validado | `Sequence [ NAVIGATE(unknown) -> FIND(unknown) -> FOLLOW ]` | ✅ OK |
| 07 | Intenção: action | Validado | `Sequence [ GENERIC_ACTION() ]` | ✅ OK |
| 08 | Intenção: action | Validado | `Sequence [ GENERIC_ACTION() ]` | ✅ OK |
| 09 | N/A | `N/A` | ⚠️ Bloqueado |
| 10 | N/A | `N/A` | ⚠️ Bloqueado |
