# Documentação LARA / BILLEAGLE

Índice da documentação do interpretador **LARA** integrado ao workspace
ROS 2 do robô **BILL** (Dell G15 / RTX 3050).

## Documentos

| Documento | Conteúdo |
| --------- | -------- |
| [GUIA_COMPLETO_LARA.md](GUIA_COMPLETO_LARA.md) | **Fonte canônica** — passo a passo do zero até GPSR, com todos os comandos |
| [EXECUCAO_E_TESTE_LARA.md](EXECUCAO_E_TESTE_LARA.md) | Referência: nós, serviços, tópicos, CLIs, troubleshooting |
| [TREINAMENTO_LARA.md](TREINAMENTO_LARA.md) | Referência: dataset, flags de treino LoRA, deploy dos pesos |
| [LARA_INTEGRATION.md](LARA_INTEGRATION.md) | Referência: LaraMixin, missões, launches, aliases de localização |

## Quickstart (já tem imagem + pesos)

```bash
# (host)
./container.sh --gpu

# (container)
cd /bill && bash ./scripts/setup_lara_deps.sh
cd /bill/bill_ws
source /opt/ros/jazzy/setup.bash
colcon build --packages-select lara_interfaces lara_nlp
source install/setup.bash
ros2 launch lara_nlp lara_pipeline.launch.py kb_validation:=true

# (outro terminal no container)
ros2 service call /lara_nlp/interpret lara_interfaces/srv/InterpretCommand \
  "{command: 'go to the kitchen and find a person'}"
```

Primeira vez (imagem, treino, GPSR)? Siga
[GUIA_COMPLETO_LARA.md](GUIA_COMPLETO_LARA.md) do passo 1 ao 11.

## Quero fazer X → leia Y

| Objetivo | Documento / secção |
| -------- | ------------------ |
| Subir Docker + GPU do zero | [GUIA §1–3](GUIA_COMPLETO_LARA.md#1-preparar-o-host) |
| Compilar `lara_nlp` | [GUIA §4](GUIA_COMPLETO_LARA.md#4-preparar-o-workspace-ros) |
| Gerar dataset e treinar LoRA | [GUIA §5–7](GUIA_COMPLETO_LARA.md#5-dataset-de-treino-e-holdout) · [TREINAMENTO](TREINAMENTO_LARA.md) |
| Chamar `/lara_nlp/interpret` | [GUIA §8–9](GUIA_COMPLETO_LARA.md#8-subir-a-pipeline-nlp-lara-isolada) |
| Avaliar holdout / CSV | [GUIA §10](GUIA_COMPLETO_LARA.md#10-avaliação-e-métricas) · [EXECUCAO](EXECUCAO_E_TESTE_LARA.md) |
| Correr GPSR na arena | [GUIA §11](GUIA_COMPLETO_LARA.md#11-robô-completo-gpsr-e-operatorcommand) · [INTEGRATION](LARA_INTEGRATION.md) |
| **Rodar N comandos em sequência e coletar métricas** | [EXECUCAO §7.6](EXECUCAO_E_TESTE_LARA.md#76-baterias-de-comandos-sequenciais-tcc--overnight) |
| Ver flags de um CLI / env var | [EXECUCAO](EXECUCAO_E_TESTE_LARA.md) |
| OOM / pesos ausentes / GPU | [GUIA §12](GUIA_COMPLETO_LARA.md#12-checklist-de-sanidade-e-troubleshooting) |

## Arquitetura em uma frase

Comando em linguagem natural → serviço `/lara_nlp/interpret` (Phi-3.5-mini
4-bit + LoRA) → `/lara_nlp/orchestrate` (YASMIN / KB) → tópico
`/plano_execucao_fisica` → Behavior Tree → skills do `mission_control`
(`GoToLocation`, `Speak`, `RecognizeFaces`, …).
