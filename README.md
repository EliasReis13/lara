
# LARA: Language-to-Action Robotic Architecture

Este repositório contém a arquitetura de Processamento de Linguagem Natural (NLP) e orquestração de tarefas do robô **BILL**. O sistema utiliza o modelo **LARA** (Llama-3 8B otimizado) integrado ao **ROS 2 Humble** para converter comandos de voz em planos de execução estruturados para robótica de serviço.

## Arquitetura do Sistema

O projeto é dividido em camadas modulares que garantem autonomia e baixa latência:

1. **LARA (NLP)**: Baseada em **Llama-3 8B** com **Unsloth**, traduz voz para JSON.  
2. **YASMIN (FSM)**: Orquestra os estados de alto nível da missão (Navegação, Busca, Entrega).  
3. **Behavior Trees (BTs)**: Executam a lógica reativa e detalhada das ações físicas.  
4. **ROS 2 Humble**: Middleware de comunicação via tópicos (`/comando_voz` e `/plano_json`).  

---

## Pré-requisitos

- **Docker** e **NVIDIA Container Toolkit** instalados  
- **Hardware Recomendado**: GPU NVIDIA com suporte a CUDA (Otimizado para **RTX 5060 Ti**)  
- **VRAM Mínima**: 4GB (Modelo utiliza ~3GB com quantização de 4 bits)  

---

## Passo a Passo: Instalação e Uso

### 1. Preparação do Workspace

Dentro do container Docker, compile o pacote para garantir que todas as dependências e mensagens customizadas estejam prontas:

```bash
cd ~/tcc_ws
rm -rf build/ install/ log/  # Limpeza preventiva
colcon build --packages-select lara_nlp --symlink-install
source install/setup.bash
```

### 2. Execução do "Cérebro" (Interpretation Node)

Em um terminal, inicie o nó de inteligência que carrega o modelo Llama-3 8B:

```bash
ros2 run lara_nlp interpretation_node
```

> **Nota:** Aguarde até que o log exiba: `LARA: Cérebro carregado e pronto para inferência!`.

### 3. Execução da Avaliação (Evaluator Node)
Em um segundo terminal, inicie a bateria de testes automatizados (100 comandos RoboCup):

```bash
source install/setup.bash
ros2 run lara_nlp evaluator_node
```
O sistema enviará 100 comandos aleatórios do *CommandGenerator*. Acompanhe o progresso pelo contador `[TESTE X/100]`.

### 4. Geração de Resultados e Gráficos
Após a conclusão dos testes, o arquivo `resultados_tcc_lara.csv` será gerado. Utilize o script de análise para visualizar a performance:

```bash
cd ~/tcc_ws/src/lara_nlp
python3 analisar_resultados.py
```
**Saída:** `pizza_sucesso_real.png` e `grafico_latencia_v2.png`.

---

## 📂 Estrutura de Arquivos

A organização do projeto segue os padrões de desenvolvimento do ROS 2 e as melhores práticas de Ciência de Dados:

### 📁 Raiz do Workspace (`tcc_ws`)
* **models/**: Armazena os pesos dos modelos de linguagem (ex: `lara_lora_v2`).
* **outputs/**: Armazenamento de resultados finais e relatórios gerados.
* **build/, install/, log/**: Pastas geradas automaticamente pelo `colcon`.
* **Dockerfile & docker-compose.yml**: Configurações para virtualização do ambiente completo via Docker.

### 📁 Pacote Principal (`src/lara_nlp`)
* **lara_nlp/core/**: Lógica fundamental dos agentes (`agente_bt.py` e `agente_yasmin.py`).
* **lara_nlp/experiments/**: Scripts de treinamento (`treinar_lara.py`) e benchmarks.
* **lara_nlp/utils/**: Utilitários e nós ativos do ROS 2 (`lara_interpretation_node.py` e `evaluator_lara.py`).

### 📁 Recursos e Dados (`src/lara_nlp/resource`)
* **dataset_robocup_novo.jsonl**: Base de 100 comandos inéditos usados na validação.
* **analisar_resultados.py**: Gera os gráficos de latência e pizza de sucesso.
* **converter_robocup.py**: Formata os comandos vindos do *CommandGenerator*.

### 📁 Resultados e Interface (`src/lara_nlp/`)
* **gui_lara.py**: Interface gráfica em **Gradio** para interação em tempo real.
* **resultados_tcc_lara.csv**: Log detalhado com métricas de cada teste.
* **yasmin/**: Bibliotecas de suporte ao orquestrador de estados.

---

## 📊 Performance Validada (Benchmarking)

Os testes realizados em ambiente local (Salvador, 2026) apresentaram os seguintes resultados:

| Métrica | Resultado |
| :--- | :--- |
| **Taxa de Sucesso Real** | 94,0% em comandos complexos da RoboCup |
| **Conformidade Sintática** | 100% de geração de JSON válido |
| **Latência Média (Simples)** | 1.1s |
| **Latência Média (Complexos)** | 4.6s |
| **Hardware de Teste** | RTX 5060 Ti (Temp. estável ~46°C) |

---

## Passo a Passo

Abra três divisões de terminal no seu ambiente e execute os seguintes comandos em ordem:

### Terminal 1: Nó de Interpretação (Processamento) 

Este nó inicializa o Llama-3 8B e aguarda comandos de voz.

```bash
source install/setup.bash
ros2 run lara_nlp interpretation_node
```

### Terminal 2: Interface Gráfica (Gradio)

Inicia a interface web acessível em ```http://localhost:7860```

```bash
python3 ~/tcc_ws/src/lara_nlp/gui_lara.py
```

### Terminal 3: Monitor de Tópicos (Echo)

Permite visualizar o dado exato que está sendo enviado para o orquestrador YASMIN.

```bash
ros2 topic echo /plano_json
```
---