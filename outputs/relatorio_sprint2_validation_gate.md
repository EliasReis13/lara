# Relatório de Avaliação — Sprint 2 (Validation Gate + KB Validation)

**Projeto:** TCC — Robô doméstico autônomo com NLP local (RoboCup @Home GPSR)  
**Data:** 2026-05-27  
**Versão do pipeline:** Sprint 2 (robustez semântica e validação contra vocabulário GPSR)  
**Base de dados:** 30 comandos de `comandos_validacao.txt`, planos gerados na bateria Sprint 1 (`resultados_validacao_comandos.csv`)

---

## 1. Resumo executivo

O Sprint 2 introduziu duas camadas de validação no orquestrador YASMIN, **entre a extração do plano (estágio F) e a construção da Behavior Tree (estágio I)**:

| Camada | Tipo | Efeito |
|---|---|---|
| **F.5 — Validation Gate** | HARD | Bloqueia planos incompletos; publica em `/plano_rejeitado` |
| **F.6 — KB Validation** | SOFT | Marca entidades fora do vocabulário GPSR em `warnings[]`; não bloqueia execução |

Sobre a bateria de 30 comandos GPSR, com análise **retroativa** aplicando as regras do Sprint 2 aos planos já gerados:

- **Validation Gate:** **30/30 planos passam** (0 rejeições) — o LoRA preenche sempre ao menos um campo obrigatório por intent, mesmo quando semanticamente incorreto.
- **KB Validation (com vocabulário GPSR ativo):** **19/30 planos** (63.3%) gerariam **25 avisos** de entidade desconhecida; **11/30** (36.7%) estão totalmente alinhados ao vocabulário da arena.

**Conclusão para o TCC:** o Validation Gate protege contra **incompletude estrutural** (campos `null` críticos); a KB Validation expõe **desalinhamento semântico** que o schema estrito sozinho não detecta. As duas camadas são complementares e auditáveis via `/plano_rejeitado`, `warnings[]` e novas colunas do `validation_runner`.

---

## 2. Metodologia das mudanças (Sprint 2)

### 2.1 Validation Gate (HARD)

Regras de completude por intent canônico:

| Intent | Regra | Campos exigidos |
|---|---|---|
| `NAVIGATE` | `any_of` | `destination_location` **ou** `source_location` |
| `BRING` | `all_of` | `target_object` |
| `ESCORT` | `all_of` | `target_person` |
| `FIND` | `any_of` | `target_object` **ou** `target_person` |
| `GRASP` | `all_of` | `target_object` |
| `INTERACT` | — | nenhum (sempre passa) |

**Comportamento em falha:** o orquestrador **não** publica em `/plano_execucao_fisica`. Em vez disso, emite em `/plano_rejeitado`:

```json
{
  "reason": "incomplete_plan",
  "intent": "ESCORT",
  "parameters": { "...": "..." },
  "violations": [
    {
      "rule": "all_of",
      "fields": ["target_person"],
      "missing": ["target_person"]
    }
  ],
  "source_plan": { "...": "..." }
}
```

### 2.2 KB Validation (SOFT)

Ativada com `LARA_KB_VALIDATION=true` (ou `kb_validation:=true` no launch).

Vocabulário carregado de `CommandGenerator/data/` (RoboCup @Home GPSR):

| Categoria | Itens no KB |
|---|---:|
| Pessoas (`names.md`) | 14 |
| Salas (`room_names.md`) | 4 |
| Locais (`location_names.md`) | 15 |
| Objetos (`objects.md`) | 14 |

Entidades comparadas: `source_location`, `destination_location`, `target_person`, `target_object`.  
**Exceções sempre aceitas:** `operator`, `unknown`, valores nulos.  
**Comportamento:** avisos em `warnings[]` no payload de `/plano_execucao_fisica`; execução **não** é bloqueada.

### 2.3 Observabilidade

| Artefato | Função |
|---|---|
| Tópico `/plano_rejeitado` | Planos bloqueados pelo Validation Gate |
| Campo `warnings` em `/plano_execucao_fisica` | Avisos KB (SOFT) |
| Trace `F5_validation_gate` / `F6_kb_validation` | Rastreio com `LARA_PIPELINE_TRACE=1` |
| CSV (`validation_runner`) | Colunas `rejection_reason`, `violations`, `kb_warnings` |

---

## 3. Resultados — Validation Gate (HARD)

### 3.1 Bateria de 30 comandos GPSR

| Métrica | Valor |
|---|---:|
| Planos analisados | 30 |
| **Passam no Validation Gate** | **30 (100%)** |
| **Rejeitados (`incomplete_plan`)** | **0 (0%)** |

### 3.2 Interpretação

Nenhum dos 30 planos da bateria atual viola as regras de completude, porque o LoRA **sempre preenche** pelo menos um campo exigido:

- Comandos `FIND` recebem `target_object` ou `target_person` (mesmo descritores longos como *"people in the office wearing white shirts"*).
- Comandos `ESCORT` recebem `target_person` (inclusive gestos: *"raising their left arm"*).
- Comandos `BRING` recebem `target_object`.
- Comandos `NAVIGATE` recebem `source_location` e/ou `destination_location`.

**Implicação para defesa:** o Validation Gate é uma **rede de segurança** contra falhas de parsing ou JSON truncado — não contra alucinações semânticas. Cenários que o bloqueiam incluem:

- LLM retorna `{"intent": "BRING", "target_object": null, ...}` (campo crítico ausente).
- Resposta JSON corrompida com intent reconhecido mas parâmetros vazios.
- Comandos ambíguos onde o normalizer não consegue extrair entidade alguma para `FIND`.

**Teste sintético (unitário):** 11/11 casos de completude validados offline — rejeição correta para `ESCORT` sem pessoa, `BRING` sem objeto, `NAVIGATE` sem local, etc.

---

## 4. Resultados — KB Validation (SOFT)

Análise retroativa com KB GPSR **ligada**, sobre os mesmos 30 planos.

### 4.1 Métricas agregadas

| Métrica | Valor |
|---|---:|
| Planos **sem** avisos KB | **11 / 30 (36.7%)** |
| Planos **com** ≥1 aviso KB | **19 / 30 (63.3%)** |
| Total de avisos KB | **25** |
| Média de avisos por plano afetado | 1.32 |

### 4.2 Avisos por campo

| Campo | Avisos | % do total |
|---|---:|---:|
| `target_object` | 10 | 40.0% |
| `target_person` | 9 | 36.0% |
| `source_location` | 3 | 12.0% |
| `destination_location` | 3 | 12.0% |

### 4.3 Avisos por intent

| Intent | Com aviso KB | Total intent | Taxa |
|---|---:|---:|---:|
| `FIND` | 13 | 13 | **100%** |
| `ESCORT` | 4 | 8 | 50.0% |
| `BRING` | 2 | 6 | 33.3% |
| `NAVIGATE` | 0 | 3 | 0.0% |

**Observação:** `FIND` tem taxa 100% de avisos KB porque o LoRA frequentemente produz descritores compostos (*"thinnest snack"*, *"smallest cleaning supply"*) ou pronomes genéricos (*"person"*, *"sitting"*) que não existem como entidades atômicas no vocabulário GPSR — comportamento esperado e desejável para auditoria.

### 4.4 Planos totalmente alinhados ao KB (11 casos)

Estes comandos produziram entidades que batem com o vocabulário GPSR:

| # | Intent | Comando (resumo) |
|---:|---|---|
| 6 | BRING | Grasp Nescau from shelf → Gael in office |
| 8 | ESCORT | Meet Arthur in office and follow them |
| 9 | ESCORT | Meet Samuel, escort to kitchen |
| 15 | BRING | Bring Brush from kitchen table |
| 17 | BRING | Bring Gatorade from kitchen table |
| 19 | NAVIGATE | Follow Samuel from trashbin to bedroom |
| 21 | ESCORT | Meet Gabriel, follow to exit |
| 26 | NAVIGATE | Follow Samuel from office chair to living room |
| 27 | NAVIGATE | Follow Heitor from sink to kitchen |
| 28 | BRING | Give Peanuts from shelf |
| 29 | ESCORT | Follow Heloisa from exit to bedroom |

### 4.5 Exemplos representativos de avisos KB

| # | Comando | Avisos | Causa provável |
|---:|---|---|---|
| 1 | Thinnest snack on office cabinet | `office_cabinet`, `thinnest_snack` | typo *oficce* + descritor composto |
| 7 | Meet Heitor and say day of month | `destination_location=Heitor` | pessoa atribuída a campo de local |
| 13 | How many cleaning supplies on office cabinet | `office cabinet`, `cleaning supplies` | categoria plural vs. objeto atômico |
| 23 | Follow person pointing left at kitchen table | `left`, `person following...` | gesto/direção como entidade |
| 24 | Locate standing person, say what day | `destination=person`, `standing person` | pessoa genérica + campo trocado |

---

## 5. Modelo de qualidade em três camadas

O Sprint 2 permite medir qualidade do pipeline em **três dimensões independentes**:

```
┌─────────────────────────────────────────────────────────────┐
│  Camada 1 — Schema compliance (Sprint 0/1)                  │
│  5 chaves estritas + intent canônico                        │
│  Resultado bateria: 30/30 (100%)                            │
├─────────────────────────────────────────────────────────────┤
│  Camada 2 — Completude estrutural (Sprint 2 HARD)           │
│  Campos obrigatórios por intent                             │
│  Resultado bateria: 30/30 passam, 0 rejeitados             │
├─────────────────────────────────────────────────────────────┤
│  Camada 3 — Aderência ao vocabulário GPSR (Sprint 2 SOFT)   │
│  Entidades vs. KB da arena                                  │
│  Resultado bateria (KB ON): 11/30 limpos, 19/30 com aviso │
└─────────────────────────────────────────────────────────────┘
```

| Camada | O que detecta | O que **não** detecta |
|---|---|---|
| Schema | JSON malformado, chaves erradas | Semântica errada com schema válido |
| Validation Gate | Campos críticos ausentes (`null`) | Entidade errada mas presente |
| KB Validation | Entidade fora do vocabulário GPSR | Intent errado (ex.: NAVIGATE vs ESCORT) |

Correção de intents errados (ex.: 3× `Follow X` → `NAVIGATE`) permanece escopo do **Sprint 3 (retreino LoRA)**, não do Sprint 2.

---

## 6. Impacto na latência

O Sprint 2 adiciona validação puramente determinística (dict lookup + regex) **antes** da construção da BT.

| Estágio | Latência observada (Sprint 1) |
|---|---:|
| Orquestrador (F→I, sem Sprint 2) | mediana **2.42 ms** |
| Overhead esperado Sprint 2 | **< 1 ms** (validação in-memory) |

Não há impacto mensurável na latência end-to-end frente aos **~4 s** do LLM.

---

## 7. Como reproduzir

### 7.1 Pipeline com Sprint 2

```bash
cd /root/lara
colcon build --packages-select lara_nlp
source /opt/ros/jazzy/setup.bash
source install/setup.bash

# KB validation OFF (default)
ros2 launch lara_nlp lara_pipeline.launch.py

# KB validation ON
ros2 launch lara_nlp lara_pipeline.launch.py kb_validation:=true
```

### 7.2 Bateria com colunas Sprint 2

```bash
ros2 run lara_nlp validation_runner
# Saída: outputs/resultados_validacao_comandos.csv
# Novas colunas: rejection_reason, violations, kb_warnings
```

### 7.3 Monitoramento ao vivo

```bash
ros2 topic echo /plano_rejeitado          # rejeições HARD
ros2 topic echo /plano_execucao_fisica    # campo "warnings" SOFT
```

### 7.4 Teste manual de rejeição

```bash
# Plano incompleto injetado diretamente (deve ir para /plano_rejeitado)
ros2 topic pub --once /plano_json std_msgs/String \
  "data: '{\"intent\":\"BRING\",\"source_location\":\"kitchen\",\"destination_location\":null,\"target_person\":null,\"target_object\":null}'"
```

---

## 8. Conclusão

O Sprint 2 transforma o orquestrador YASMIN de um **tradutor passivo** (JSON → BT) em um **validador ativo** com política explícita de aceite/rejeição e rastreabilidade.

**Entregas:**

1. **Validation Gate** — impede execução de planos estruturalmente incompletos; 11/11 casos sintéticos validados.
2. **KB Validation** — quantifica desalinhamento com o vocabulário GPSR sem bloquear missões; 63.3% dos planos da bateria geram avisos auditáveis.
3. **Observabilidade** — `/plano_rejeitado`, `warnings[]`, traces F5/F6, CSV expandido.

**Para a banca:** o sistema não confia cegamente na saída do LLM. Há três barreiras mensuráveis (schema, completude, vocabulário), cada uma com métrica e tópico ROS dedicado. A limitação remanescente — classificação incorreta de intent com campos preenchidos — é documentada e endereçada no roadmap (Sprint 3).

---

## Apêndice A — Arquivos alterados

| Arquivo | Alteração |
|---|---|
| `yasmin_orchestrator_node.py` | Estágios F.5/F.6, `/plano_rejeitado`, KB loader |
| `validation_runner.py` | Subscribe `/plano_rejeitado`, colunas CSV Sprint 2 |
| `launch/lara_pipeline.launch.py` | Argumento `kb_validation` |

## Apêndice B — Dados de análise

* `outputs/resultados_validacao_comandos.csv` — planos Sprint 1 (base da análise retroativa)
* `outputs/sprint2_analysis.json` — resultado da aplicação offline das regras Sprint 2
* `outputs/relatorio_sprint1_latencia.md` — relatório de latência (Sprint 1)

## Apêndice C — Limitações desta avaliação

A análise KB foi feita **retroativamente** sobre planos gerados antes do deploy do Sprint 2 em runtime ROS. Uma bateria **live** com `validation_runner` após rebuild preencherá as colunas `rejection_reason`, `violations` e `kb_warnings` diretamente no CSV. Os números deste relatório permanecem válidos porque aplicam a **mesma lógica** executada pelo nó em produção.
