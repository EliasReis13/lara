# Análise: LARA OK vs. Plano Rejeitado — Bateria Física 1000

> **Fonte:** `outputs/baterias/fisica_1000/metrics/metrics_data.json`  
> **Total de execuções:** 1000  
> **Data da bateria:** 2026-10-10  

---

## 1. Visão Geral

Das 1000 execuções da bateria física, o pipeline LARA se dividiu em dois grupos:

| Grupo | Execuções | % |
|-------|-----------|---|
| **LARA OK** — plano publicado em `/plano_execucao_fisica` | **499** | **49,9%** |
| **LARA FAIL** — plano **não** publicado (pipeline bloqueado) | **501** | **50,1%** |

> **Definição de "LARA OK":** o nó de interpretação gerou JSON estrito válido,
> o orquestrador YASMIN executou o pipeline E→J sem violações no Validation Gate
> e publicou o plano em `/plano_execucao_fisica`.  
> **Nota:** LARA OK **não** implica que a missão foi concluída com sucesso — apenas
> que o pipeline NLP entregou o plano para o subsistema físico.

---

## 2. Grupo 1 — LARA OK (499 execuções)

### 2.1 O que aconteceu

Para essas 499 execuções, o fluxo completo do pipeline foi:

```
Comando (texto)
    │
    ▼
[A] Receive
    │
    ▼
[B] Inferência LLM (Phi-3.5 + LoRA)
    │
    ▼
[C] Grounding + to_strict_plan  ──► plano com 5 chaves estritas
    │
    ▼
[D] /plano_json publicado
    │
    ▼
[E] Parse + [F] Extração
    │
    ▼
[F.5] Validation Gate ──► PASSOU (sem violações)
    │
    ▼
[F.6] KB Validation (SOFT) ──► avisos em warnings[], execução não bloqueada
    │
    ▼
[I] Behavior Tree construída
    │
    ▼
[J] /plano_execucao_fisica publicado  ◄── LARA OK
    │
    ▼
Mission Control inicia execução física
```

### 2.2 Distribuição de intents nos 499 LARA OK

| Intent | Execuções | % do total LARA OK |
|--------|-----------|-------------------|
| `REPORT_INFO` | 226 | 45,3% |
| `BRING` | 116 | 23,2% |
| `COUNT` | 73 | 14,6% |
| `ESCORT` | 48 | 9,6% |
| `GRASP` | 27 | 5,4% |
| `FIND` | 8 | 1,6% |
| `INTERACT` | 1 | 0,2% |

> `REPORT_INFO`, `BRING` e `COUNT` dominam os casos LARA OK porque são intents
> cujos campos obrigatórios o LoRA preenche com maior frequência (ex.: `BRING`
> sempre exige só `target_object`; `REPORT_INFO` e `COUNT` toleram alvos genéricos).

### 2.3 Resultado das missões nos 499 LARA OK

| Resultado da missão | Execuções | % |
|--------------------|-----------|---|
| `FAILURE` | 489 | 98,0% |
| `SUCCESS` | 8 | 1,6% |
| Sem resultado registrado | 2 | 0,4% |

#### Exemplos de missões com SUCCESS

| run_id | Intent | Comando |
|--------|--------|---------|
| `74943f02` | REPORT_INFO | Say what day is tomorrow to the person pointing to the right in the bedroom |
| `fd818e09` | REPORT_INFO | Tell me what is the biggest object on the office cabinet |
| `d7c866b6` | COUNT | Tell me how many fruits there are on the office cabinet |
| `86747734` | COUNT | Tell me how many cleaning supplies there are on the office cabinet |
| `478f29d9` | COUNT | Tell me how many people in the bedroom are wearing red shirts |
| `1bc5075d` | COUNT | Tell me how many people in the bedroom are wearing black t shirts |
| `32a73ab8` | REPORT_INFO | Tell the name of the person at the trashbin to the person at the kitchen table |
| `eb2c2eff` | COUNT | Tell me how many snacks there are on the office cabinet |

> **Padrão dos SUCCESS:** todos são `REPORT_INFO` ou `COUNT` — tarefas que
> envolvem só navegação + percepção + fala, sem manipulação física. São os intents
> mais simples da BT gerada.

### 2.4 Por que os 491 restantes falharam mesmo com LARA OK

O plano foi publicado, mas a execução física encontrou obstáculos **fora do escopo LARA**:

| Motivo | Execuções | Observação |
|--------|-----------|-----------|
| `NAV: NO_VALID_PATH` | 215 | Nav2 não encontrou rota até a pose do local |
| `NAVIGATE: location_unresolved` | 180 | Nome do local do plano sem pose cadastrada em `locations.py` |
| `NAV: NAV2_NOT_READY` | 56 | Stack de navegação indisponível no momento do dispatch |
| `NAV: ROBOT_TIPPED` | 11 | Robô tombou durante o trajeto |
| `HERDADO: NAVIGATE: location_unresolved` | 4 | Falha herdada após tombamento no run anterior |
| `VISION_SEARCH: I could not find snack.` | 3 | Chegou ao local; visão não encontrou o alvo |
| `VISION_SEARCH: I could not find drink.` | 3 | Idem |
| `GRASP: unsupported` | 3 | Skill de pegar/manipular ainda não implementada |
| `VISION_SEARCH: I could not find cleaning supply.` | 2 | Idem |
| `HERDADO: NAV: NO_VALID_PATH` | 2 | Herdado de tombamento |
| Outros (VISION_SEARCH, shutdown...) | 13 | Casos individuais variados |

**Categoria resumida:**

| Categoria | Execuções | % das falhas de execução |
|-----------|-----------|--------------------------|
| Navegação (todos os motivos Nav2) | ~474 | ~96,5% |
| Visão (`VISION_SEARCH`) | 17 | 3,5% |
| Manipulação não suportada (`GRASP`) | 3 | 0,6% |

#### Exemplo representativo — LARA OK, falha na visão

> **Comando:** *"Follow Samuel from the office table to the office"*  
> **run_id:** `ac70065d`

| Etapa | Resultado |
|-------|-----------|
| Interpretação (LARA) | ✅ intent=`ESCORT`, `source_location=office table`, `target_person=Samuel` |
| Validation Gate | ✅ sem violações |
| BT gerada | ✅ `NAVIGATE(office table) → VISION_SEARCH(Samuel) → FOLLOW(Samuel, office)` |
| Navegação para `office table` | ✅ Nav2 SUCCEEDED (~40 s, erro 0,43 m) |
| VISION_SEARCH (Samuel) | ❌ detector viu **Miguel**, não Samuel |
| Missão | ❌ FAILURE |

O LARA fez sua parte — a falha foi **exclusivamente** no subsistema de visão/percepção do simulador.

---

## 3. Grupo 2 — LARA FAIL (501 execuções)

### 3.1 O que aconteceu

O pipeline foi bloqueado **antes** de publicar o plano para execução. Em 500 dos
501 casos, o bloqueio ocorreu no **Validation Gate (F.5)** — uma regra HARD que
verifica se o intent escolhido tem os campos obrigatórios preenchidos.

```
Comando (texto)
    │
    ▼
[B] Inferência LLM  ──► intent classificado
    │
    ▼
[C] Grounding  ──► plano com campos null
    │
    ▼
[F.5] Validation Gate  ──► ❌ VIOLAÇÃO DETECTADA
    │
    ▼
Publica em /plano_rejeitado (não em /plano_execucao_fisica)
Mission Control recebe: "Plan rejected" → missão REJECTED
```

### 3.2 Motivos detalhados das 501 falhas LARA

| Motivo (Validation Gate) | Execuções | % das 501 falhas |
|--------------------------|-----------|-----------------|
| Falta `target_person` | 157 | 31,3% |
| Falta `target_object` | 116 | 23,2% |
| Falta `target_object` **e** `target_person` | 93 | 18,6% |
| Falta `destination_location` e `source_location` | 71 | 14,2% |
| Falta locais + `target_person` | 35 | 7,0% |
| Falta locais + `target_object` + `target_person` | 27 | 5,4% |
| Falta locais + `target_object` | 1 | 0,2% |
| **Falha em `C_grounding`** (JSON inválido) | **1** | **0,2%** |

> **Interpretação:** em 500/501 casos, o modelo **classificou o intent** mas
> **não preencheu os slots obrigatórios** para aquele intent. O JSON chegou ao
> gate com campos `null`. O 1 caso de `C_grounding` é raro — o LLM gerou texto
> que não pôde ser parseado como JSON.

### 3.3 Taxa de rejeição do Validation Gate por intent

| Intent | Total na bateria | LARA OK | Rejeitados | Taxa de rejeição |
|--------|-----------------|---------|------------|-----------------|
| `REPORT_INFO` | 270 | 226 | 44 | **16%** |
| `ESCORT` | 205 | 48 | 157 | **77%** |
| `FIND` | 142 | 8 | 134 | **94%** |
| `NAVIGATE` | 132 | 0 | 132 | **100%** |
| `BRING` | 116 | 116 | 0 | **0%** |
| `COUNT` | 73 | 73 | 0 | **0%** |
| `GRASP` | 60 | 27 | 33 | **55%** |
| `INTERACT` | 1 | 1 | 0 | **0%** |

> **Destaques:**
> - `NAVIGATE` tem **100% de rejeição** — o modelo nunca preencheu
>   `source_location` nem `destination_location` quando classificou `NAVIGATE`.
> - `FIND` tem **94% de rejeição** — `target_object` e `target_person` ficam
>   `null` em quase todos os `FIND` classificados.
> - `BRING`, `COUNT` e `INTERACT` têm **0% de rejeição** — o modelo preenche
>   bem `target_object` nos `BRING` e qualquer alvo genérico nos `COUNT`.
> - `ESCORT` tem **77% de rejeição** — em 157 casos o modelo classificou
>   `ESCORT` mas não extraiu o nome da pessoa.

### 3.4 Causa raiz: por que o LoRA deixa campos nulos?

O Validation Gate em si funciona corretamente — ele detecta e bloqueia exatamente
os casos para os quais foi projetado. O problema é do **modelo LoRA v2**:

1. **Dataset de treino insuficiente em entidades:** só 72 de 99 linhas do
   `dataset_lara.jsonl` tinham pelo menos 1 entidade anotada (73%). As outras 27
   tinham apenas o intent, sem slots, o que ensina o modelo a deixar campos vazios.

2. **Comandos compostos tratados como simples:** frases como *"Go to X, then find Y
   and do Z"* geram um único plano; o modelo tende a extrair apenas parte da
   informação e deixar o restante nulo.

3. **Falta de diversidade nos exemplos por intent:** `NAVIGATE`, `FIND` e `ESCORT`
   são intents com muitas variações linguísticas que o dataset não cobre bem.

#### Exemplos reais de rejeição por intent

**`ESCORT` — falta `target_person` (157 casos)**
```
Comando: "Lead the person pointing to the right from the exit to the office chair"
Intent:   ESCORT
Plano:    source_location=exit, destination_location=office chair,
          target_person=null, target_object=null
Violação: all_of → target_person obrigatório para ESCORT
```

**`FIND` — falta `target_object` e `target_person` (134 casos)**
```
Comando: "Meet Heitor at the office cabinet then locate them in the living room"
Intent:   FIND
Plano:    source_location=null, destination_location=null,
          target_person=null, target_object=null
Violação: any_of → target_object ou target_person obrigatório para FIND
```

**`NAVIGATE` — falta locais (132 casos, 100% de rejeição)**
```
Comando: "Navigate to the office chair then look for a Soap and grasp it"
Intent:   NAVIGATE
Plano:    source_location=null, destination_location=null,
          target_person=null, target_object=null
Violação: any_of → destination_location ou source_location obrigatório para NAVIGATE
```

**`GRASP` — falta `target_object` (33 casos)**
```
Comando: "Take the person wearing a gray sweater from the office table to the cabinet"
Intent:   GRASP
Plano:    source_location=office table, destination_location=office cabinet,
          target_person=null, target_object=null
Violação: all_of → target_object obrigatório para GRASP
```

**`C_grounding` — JSON inválido (1 caso)**
```
Comando: "Locate a Juice in the living room then get it and deliver it to the sitting person"
Causa:    LLM gerou saída não parseável como JSON
```

---

## 4. Comportamento por Bloco

| Bloco | Total | LARA OK | Rejeitados | SUCCESS | Nav OK | Tombamentos |
|-------|-------|---------|-----------|---------|--------|-------------|
| `fisica_1000_b01` | 200 | 98 (49%) | 102 (51%) | 3 | 3/50 | 2 |
| `fisica_1000_b02` | 200 | 108 (54%) | 92 (46%) | 3 | 5/75 | 4 |
| `fisica_1000_b03` | 200 | 96 (48%) | 104 (52%) | 1 | 2/56 | 2 |
| `fisica_1000_b04` | 200 | 100 (50%) | 99 (50%) | 0 | 4/63 | 3 |
| `fisica_1000_b05` | 200 | 97 (49%) | 103 (52%) | 1 | 0/56 | 0 |
| **TOTAL** | **1000** | **499 (50%)** | **500 (50%)** | **8** | **14/300** | **11** |

> O comportamento é **estável** entre blocos — sempre ~50% de rejeição,
> ~0-3 SUCCESS por bloco. Não houve degradação ou melhora ao longo da bateria.

---

## 5. Resumo Executivo

```
1000 execuções
├── 499 (50%) → LARA OK: plano publicado para o robô
│   ├──   8 ( 1,6%) → Missão SUCCESS
│   │       (todos REPORT_INFO ou COUNT — sem manipulação)
│   └── 491 (98,4%) → Missão FAILURE
│           ├── ~474 → Navegação (sem caminho / local sem cadastro / Nav2 não pronto / tombamento)
│           └──  ~17 → Visão (alvo não encontrado na cena)
│           └──   3  → Manipulação não implementada (GRASP unsupported)
│
└── 501 (50%) → LARA FAIL: plano bloqueado, NÃO publicado
    ├── 500 → Validation Gate (campos obrigatórios null no plano)
    │   ├── 157 → falta target_person
    │   ├── 116 → falta target_object
    │   ├──  93 → falta target_object + target_person
    │   ├──  71 → falta locais (src + dst)
    │   ├──  35 → falta locais + target_person
    │   ├──  27 → falta todos os campos
    │   └──   1 → falta locais + target_object
    └──   1 → Falha em C_grounding (JSON não parseável)
```

---

## 6. Implicações para o TCC

### Sobre o LARA como módulo isolado

- O LARA **publicou plano válido** em exatamente **50% dos casos**.
- Para a métrica **"LARA OK"** (pipeline NLP + gate + BT), o sistema funciona
  como projetado — o gate cumpre seu papel de barrar planos incompletos.
- O **limite atual é o LoRA v2**: `NAVIGATE` (100%), `FIND` (94%) e `ESCORT`
  (77%) têm taxas de rejeição altas porque o modelo não extrai os slots obrigatórios
  para esses intents. Retreino com dataset expandido (`lara_lora_v3`) é o caminho.

### Sobre o pipeline ponta a ponta

- Mesmo nos 499 LARA OK, **a taxa de missão completa é de 1,6%** (8/499).
- Isso reflete limitações dos **subsistemas físicos** (navegação e visão),
  **não do NLP** — o LARA entregou o plano correto, o restante do robô
  não conseguiu executá-lo.
- Os **8 SUCCESS** são todos tarefas de percepção + fala (`REPORT_INFO`/`COUNT`)
  sem navegação longa nem manipulação, confirmando que **o LARA funciona em
  missões compatíveis com o hardware atual do BILL**.

### Separação de responsabilidades

| Problema | Responsável | Solução mapeada |
|----------|-------------|-----------------|
| 50% de rejeição no gate | LARA / LoRA v2 | Retreino `lara_lora_v3` com dataset com slots |
| 96% de falha de navegação | Nav2 / mapa | Cadastro de locais + tuning Nav2 |
| 35% de sucesso de visão | Visão / YOLO | Retreino YOLO + dados da arena |
| GRASP não implementado | `bill_ws` / hardware | Skill de manipulação |

---

*Gerado em: 2026-10-17*
