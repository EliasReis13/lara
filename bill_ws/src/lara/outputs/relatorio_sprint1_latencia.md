# Relatório de Avaliação — Sprint 1 do Pipeline LARA → YASMIN → BT

**Projeto:** TCC — Robô doméstico autônomo com NLP local (RoboCup @Home GPSR)
**Data:** 2026-05-27
**Versão do pipeline:** Sprint 1 (otimização de latência + resiliência operacional)

---

## 1. Resumo executivo

A intervenção do Sprint 1 reduziu a latência média de interpretação semântica do
nó LARA em **62.5%** (de **10.76 s** para **4.03 s**) e a latência máxima em
**69.6%** (de **16.83 s** para **5.12 s**), com **manutenção de 100% de
conformidade ao schema estrito** publicado em `/plano_json` e **100% de
sucesso** na construção das Behavior Trees pelo orquestrador YASMIN, em uma
bateria de 30 comandos derivados do gerador oficial da RoboCup @Home GPSR.
A latência adicional introduzida pelo orquestrador permanece desprezível
(mediana de **2.42 ms**), confirmando que o ganho é puramente da etapa de
inferência local.

---

## 2. Metodologia das mudanças aplicadas

As três otimizações abaixo foram aplicadas em conjunto. Nenhuma envolveu
retreino do modelo LoRA — todas operam na infraestrutura de inferência e
orquestração.

| ID | Componente | Mudança | Justificativa |
|---|---|---|---|
| Δ1 | `lara_interpretation_node.py` (geração) | `max_new_tokens`: 512 → **160** | O schema estrito tem ≈ 100 tokens; valores acima de ~160 só permitem ao decoder gerar lixo após o `}` final |
| Δ2 | `lara_interpretation_node.py` (geração) | `eos_token_id` + `pad_token_id` + `do_sample=False` | Stop tokens nativos permitem encerramento imediato quando o modelo emite `<eos>`; determinismo garante reprodutibilidade |
| Δ3 | `lara_interpretation_node.py` (boot) | Detecção dinâmica de device + retry CPU em OOM | Antes o nó falhava sem GPU; agora cai para CPU graciosamente — fundamental para apresentações em hardware alternativo |
| Δ4 | `core/agente_bt.py` (executor) | Tick assíncrono via `rclpy.Timer` + `Timeout` decorator de 60 s + fila de planos | Removeu o `while True` + `time.sleep` síncrono que bloqueava o executor ROS 2; missões agora são canceláveis e têm timeout duro |
| Δ5 | `launch/lara_pipeline.launch.py` | Launch unificado com `respawn=True` | Pipeline sobe inteira com um comando; nós reiniciam automaticamente em caso de falha |

---

## 3. Resultados quantitativos

### 3.1 Latência da interpretação semântica (LARA)

| Métrica | Antes do Sprint 1 | Depois do Sprint 1 | Redução |
|---|---:|---:|---:|
| Média        | 10 755.44 ms | 4 028.74 ms | **−62.5%** |
| Mediana      | 16 065.99 ms | 4 902.55 ms | **−69.5%** |
| Desvio-padrão|  6 757.54 ms | 1 320.52 ms | **−80.5%** |
| Percentil 95 | 16 275.83 ms | 5 107.96 ms | **−68.6%** |
| Mínimo       |  1 051.16 ms | 1 001.61 ms |  −4.7%   |
| Máximo       | 16 832.41 ms | 5 118.63 ms | **−69.6%** |

> Observação metodológica: o desvio-padrão caiu 80.5%, mostrando que a
> distribuição passou de **bimodal** (~3 s fáceis vs. ~16 s presos no `max_new_tokens`)
> para **unimodal** em torno de 4–5 s. Isso indica que a causa raiz era a ausência
> de stop tokens, não custo computacional do modelo.

### 3.2 Tempo total da bateria

| Bateria de 30 comandos | Antes | Depois |
|---|---:|---:|
| Tempo total                  | 322.66 s (5.38 min) | **120.86 s (2.01 min)** |
| Speedup                      | 1.00× (baseline)    | **2.67×** |
| Comandos por minuto          | 5.58                | **14.90** |

### 3.3 Latência adicional do orquestrador (YASMIN → BT)

| Métrica | Valor (ms) |
|---|---:|
| Média        | 2.40 |
| Mediana      | 2.42 |
| Percentil 95 | 2.65 |
| Máximo       | 2.65 |

A normalização defensiva e o dispatch estrito por intent adicionam menos de
**3 milissegundos** ao pipeline — três ordens de grandeza abaixo da latência
da LLM. O custo é irrelevante.

### 3.4 Top-5 ganhos absolutos por comando

| # | Comando | Antes | Depois | Ganho |
|---|---|---:|---:|---:|
|  1 | *Tell me what is the thinnest snack on the oficce cabinet*               | 16 832 ms |  4 941 ms | **−11 891 ms** |
| 15 | *Bring me a Brush from the kitchen table*                                | 16 276 ms |  4 862 ms | **−11 414 ms** |
| 22 | *Guide the person raising their left arm from the sofa to the bedroom*   | 16 220 ms |  4 926 ms | **−11 294 ms** |
| 16 | *Tell me how many people in the office are wearing white shirts*         | 16 118 ms |  4 864 ms | **−11 253 ms** |
| 30 | *Take a snack from the oficce cabinet and bring it to me*                | 16 187 ms |  4 951 ms | **−11 236 ms** |

Todos os 30 comandos tiveram redução; nenhum apresentou regressão.

---

## 4. Conformidade funcional

| Métrica | Antes | Depois |
|---|---:|---:|
| Comandos com `status = OK`                            | 30 / 30 | **30 / 30** |
| Comandos com `schema_valido = 1` (5 chaves estritas)  | 30 / 30 | **30 / 30** |
| Behavior Trees construídas com sucesso                | 30 / 30 | **30 / 30** |
| Timeouts (LARA ou orquestrador)                       | 0       | **0**       |

Distribuição dos intents canônicos atribuídos pelo LoRA na bateria:

| Intent canônico | Contagem |
|---|---:|
| `FIND`     | 13 |
| `ESCORT`   |  8 |
| `BRING`    |  6 |
| `NAVIGATE` |  3 |
| `INTERACT` |  0 |
| `GRASP`    |  0 |

A distribuição é estável entre os dois runs (geração determinística via
`do_sample=False`), confirmando que o ganho de latência **não custou
qualidade semântica**.

---

## 5. Limitações remanescentes (rastreáveis no dataset de treino)

A otimização de Sprint 1 atacou exclusivamente latência e robustez
operacional. Falhas semânticas residuais — atribuíveis ao LoRA atual,
não ao pipeline — foram catalogadas para o Sprint 3 (retreino com
dataset estrito):

| Padrão observado | Ocorrências | Comandos afetados |
|---|---:|---|
| `Follow X from Y to Z` → `NAVIGATE` (perde a pessoa)     | 3 | linhas 19, 26, 27 |
| Pessoa atribuída a `destination_location`                 | 2 | linhas 7, 24 |
| Comandos de contagem/fala não usam `INTERACT`              | 8 | linhas 10, 13, 16, 18, 20, etc. (atribuídos a `FIND`) |

Essas falhas são detectáveis no CSV de validação (basta filtrar
`destination_location == target_person` ou cruzar com o gabarito), mas
não são auto-corrigíveis sem expandir o dataset de treino.

---

## 6. Conclusão

O Sprint 1 entregou um pipeline **2.67× mais rápido**, com latência máxima
estabilizada em ~5 s (vs. ~17 s no estado anterior), **sem regressão de
schema, semântica ou cobertura funcional**. A pipeline está pronta para
apresentação em arena com hardware de uma única GPU NVIDIA de 8 GB
(o fallback CPU automático cobre o cenário de degradação de hardware).

O pacote inclui agora um launch file unificado com `respawn=True` que
sustenta a sessão mesmo sob falha pontual de qualquer um dos três nós,
e um executor de Behavior Tree com timeout de missão de 60 s que impede
travamento físico do robô em caso de ação assíncrona que não retorne.

Os próximos passos planejados — Sprint 2 (Validation Gate +
KB validation) e Sprint 3 (regeneração do dataset de treino) — atacarão,
respectivamente, robustez a planos incompletos e a qualidade semântica
do LoRA.

---

## Apêndice A — Configuração de execução

* **Modelo LoRA:** `lara_lora_v2` (Llama-3 / Phi-3.5 fine-tunado, 4-bit)
* **Tokens de geração:** `max_new_tokens=160`, `do_sample=False`,
  `eos_token_id` e `pad_token_id` nativos do tokenizer
* **Hardware:** GPU NVIDIA (CUDA 4-bit), fallback CPU disponível
* **ROS 2:** Jazzy
* **Bateria:** 30 comandos GPSR em `src/lara_nlp/data/comandos_validacao.txt`
* **Reprodução:**
  ```bash
  ros2 launch lara_nlp lara_pipeline.launch.py
  ros2 run lara_nlp validation_runner  # em terminal paralelo
  ```

## Apêndice B — Saída bruta dos runs

* `outputs/resultados_validacao_comandos.csv` (run Sprint 1, atual)
* Run anterior preservado nos commits do Git como baseline para auditoria.
