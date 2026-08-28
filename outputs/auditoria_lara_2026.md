# Auditoria LARA — 2026

## Resumo executivo

| Fonte | Métrica | Valor atual |
|-------|---------|-------------|
| Holdout (30) | intent_match | 86.7% |
| Holdout (30) | exact_match | 30.0% |
| Holdout (30) | slot_f1 | 67.3% |
| Treino | linhas | 99 |
| Treino | % com ≥1 entidade | 75.8% |
| Holdout gabarito | % slots preenchidos | 100.0% |
| RoboCup novo | linhas | 100 |

## Monografia vs código atual

- Tabela 3 (monografia): Exact Match 94%/90% em 100 comandos com schema legado.
- Referência atual: holdout 30 com schema estrito de 9 intents.
- Tabela 5 (monografia): JSON com `task`/`command` — substituído por `intent` + 4 slots.

## Distribuição de intents (holdout)

- ANSWER_QUESTION: 2
- BRING: 6
- COUNT: 5
- ESCORT: 9
- REPORT_INFO: 8

## Leakage treino ↔ validação

0 overlap

## Gaps priorizados (P0/P1)

| ID | Gap | Impacto |
|----|-----|---------|
| P0 | Treino sem entidades (weak_label) | slot_f1 baixo |
| P0 | Contexto arena não injetado na inferência | alucinação de entidades |
| P0 | BRING ignora target_person | NAVIGATE a nome de pessoa |
| P1 | Comandos compostos (um JSON) | segunda missão perdida |
| P1 | Gate só valida completude | intent errado passa |

## Métricas detalhadas (resultados_validacao.csv)

{
  "rows": 30,
  "gabarito_rows": 30,
  "intent_match": 0.8666666666666667,
  "exact_match": 0.3,
  "exact_match_tolerante": 0.4666666666666667,
  "slot_f1": 0.67286,
  "intent_errors": 4
}

## Correções implementadas (2026-08)

| Item | Status |
|------|--------|
| `entity_extraction.py` + dataset com slots | 72/99 linhas treino |
| Contexto GPSR no prompt (inferência/treino) | Implementado |
| BRING → DELIVER para `target_person` | Implementado |
| `plans[]` para comandos compostos | Implementado |
| Avisos semânticos KB (`person_in_destination`) | Implementado |
| `names.md` / `objects.md` populados | Copiados do archive |
| Retreino LoRA | Ver `outputs/retrain_instructions.md` (requer Docker+GPU) |

## Offline weak_label (`outputs/offline_weak_label_metrics.json`)

Heurísticas puras (sem reutilizar gabarito): intent 73%, slot F1 25% — melhora o
supervisionamento do SFT vs labels só-intent; retreino LoRA necessário para
subir métricas end-to-end.

## Colcon test

exit_code=1
Starting >>> lara_nlp

Summary: 0 packages finished [0.40s]
  1 package failed: lara_nlp
  1 package had stderr output: lara_nlp

   from unsloth import FastLanguageModel
ModuleNotFoundError: No module named 'unsloth'


======================================================================
ERROR: testar_implementacao (unittest.loader._FailedTest.testar_implementacao)
----------------------------------------------------------------------
ImportError: Failed to import test module: testar_implementacao
Traceback (most recent call last):
  File "/usr/lib/python3.12/unittest/loader.py", line 394, in _find_test_path
    module = self._get_module_from_name(name)
             ^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^
  File "/usr/lib/python3.12/unittest/loader.py", line 337, in _get_module_from_name
    __import__(name)
  File "/home/elias/lara/src/lara_nlp/testar_implementacao.py", line 11, in <module>
    import rclpy
ModuleNotFoundError: No module named 'rclpy'


----------------------------------------------------------------------
Ran 3 tests in 0.000s

FAILED (errors=3)
---
Failed   <<< lara_nlp [0.22s, exited with code 1]
