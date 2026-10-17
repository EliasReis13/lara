# Métricas LARA por execução

Gerado em: 2026-10-10 03:19:45 UTC
Total de execuções: **4**

## Ambiente / config (última execução)

| Chave | Valor |
| --- | --- |
| LARA_PIPELINE_TRACE | 1 |
| LARA_KB_VALIDATION |  |
| LARA_WORKSPACE | /bill/bill_ws/src/lara |
| LARA_MAX_NEW_TOKENS |  |
| LARA_GPU_MEM_FRACTION | 0.90 |
| LARA_METRICS_TAG | teste_blocos_b02 |
| hostname | EliasPC |

## Tempos por fase

| run_id | comando | inferência (ms) | pós (ms) | orquestração (ms) | BT (s) | total (s) |
| --- | --- | --- | --- | --- | --- | --- |
| e4d19064 | go to the kitchen | 7514 | 1 | 3 | 1.01 | 8.54 |
| 0dc3664e | navigate to the bedroom | 5422 | 1 | 2 | 1.01 | 6.44 |
| 4f65870f | go to the living room | 6041 | 2 | 4 | 1.02 | 7.08 |
| e5242c13 | Tell me how many fruits there are on the tv stand | 5370 | 1 | 4 | 0.02 | 5.40 |

## Pipeline por execução

_LARA OK = plano publicado sem rejeição; exec. iniciada = mission_control publicou STARTED; missão = resultado final em /bt_status._

| run_id | comando | intent | LARA OK | plano pub. | exec. iniciada | missão | motivo LARA | motivo execução | after_tip |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| e4d19064 | go to the kitchen | NAVIGATE | sim | sim | sim | SUCCESS | — | — | não |
| 0dc3664e | navigate to the bedroom | NAVIGATE | sim | sim | sim | SUCCESS | — | — | não |
| 4f65870f | go to the living room | NAVIGATE | sim | sim | sim | SUCCESS | — | — | não |
| e5242c13 | Tell me how many fruits there are on the tv stand | COUNT | sim | sim | sim | FAILURE | — | NAVIGATE: location_unresolved | não |

## Warnings / validação KB

| run_id | tipo | campo/regra | valor | detalhe |
| --- | --- | --- | --- | --- |
| e4d19064 | — | — | — | nenhum |
| 0dc3664e | — | — | — | nenhum |
| 4f65870f | — | — | — | nenhum |
| e5242c13 | — | — | — | nenhum |

## Divergência BT (stubs) vs mission_control

| run_id | bt_status | ação | mc_outcome | detalhe |
| --- | --- | --- | --- | --- |
| e4d19064 | SUCCESS | — | — | alinhado |
| 0dc3664e | SUCCESS | — | — | alinhado |
| 4f65870f | SUCCESS | — | — | alinhado |
| e5242c13 | FAILURE | — | — | alinhado |

## Navegação (go_to_location)

| run_id | location | modo | sucesso | duração (s) | erro final (m) | path (m) | result | motivo |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| e4d19064 | kitchen | oracle (sem física) | ok | 1.01 | 0.0 | 0.0 | SUCCEEDED | — |
| 0dc3664e | bedroom | oracle (sem física) | ok | 1.00 | 0.0 | 0.0 | SUCCEEDED | — |
| 4f65870f | living_room | oracle (sem física) | ok | 1.01 | 0.0 | 0.0 | SUCCEEDED | — |
| e5242c13 | — | — | None | — | — | — | — | — |

## Ações executadas (mission_control)

| run_id | ação | skill | sucesso | duração (s) | alvo | detectado | contagem | detalhe |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| e4d19064 | NAVIGATE | GoToLocation | ok | 1.02 | — | — | — | — |
| 0dc3664e | NAVIGATE | GoToLocation | ok | 1.01 | — | — | — | — |
| 4f65870f | NAVIGATE | GoToLocation | ok | 1.02 | — | — | — | — |
| e5242c13 | NAVIGATE | Speak | fail | 0.02 | — | — | — | location_unresolved |

## GPU / VRAM

| run_id | util pico % | util média % | VRAM pico MiB | VRAM média MiB | VRAM total MiB | W pico | W média | amostras |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| e4d19064 | 51.0 | 26.4 | 3654.0 | 3493.4 | 8151.0 | 78.03 | 54.9 | 20 |
| 0dc3664e | 51.0 | 35.2 | 3639.0 | 3632.9 | 8151.0 | 76.28 | 63.9 | 15 |
| 4f65870f | 50.0 | 30.6 | 3645.0 | 3578.4 | 8151.0 | 75.63 | 58.7 | 17 |
| e5242c13 | 63.0 | 40.7 | 3632.0 | 3617.3 | 8151.0 | 76.18 | 65.4 | 14 |

_Nota: `nvidia-smi` mede a GPU inteira (todos os processos), não só o LARA._

## Resumo

- Pipeline LARA OK (plano publicado, sem REJECTED): 4/4
- Execução iniciada (mission_control STARTED): 4/4
- Missão completa (bt_status SUCCESS): 3/4

- Intents: {'NAVIGATE': 3, 'COUNT': 1}
- Execuções com warning KB: 0/4
- Execuções com divergência BT↔MC: 0/4
- Navegação real: sucesso 0/0 (erro final médio —, duração média —)
- Navegação real sem after_tip: sucesso 0/0; execuções com tombamento: 0
- Navegação oracle (sem física): sucesso 3/3
- Visão: sucesso 0/0

### Falhas da LARA (pipeline não OK)

| motivo LARA | execuções |
| --- | --- |

### Falhas de execução (LARA OK, missão ≠ SUCCESS)

| motivo execução | execuções | after_tip |
| --- | --- | --- |
| NAVIGATE: location_unresolved | 1 | 0 |

### Por bloco (LARA_METRICS_TAG)

| bloco | execuções | LARA OK | exec. iniciada | missão SUCCESS | nav real OK | tombamentos |
| --- | --- | --- | --- | --- | --- | --- |
| teste_blocos_b01 | 2 | 2 | 2 | 2 | 0/0 | 0 |
| teste_blocos_b02 | 2 | 2 | 2 | 1 | 0/0 | 0 |
