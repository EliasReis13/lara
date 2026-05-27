"""Agente de Behavior Tree orientado por LLM (Gemini).

Demonstra conversão de linguagem natural para JSON de BT e montagem de uma
árvore executável com ``py_trees``. Requer API Gemini.

Environment:
    GEMINI_API_KEY: Chave usada na inicialização do cliente Google Generative AI.
"""

import json
import time
from typing import Any, Dict

import py_trees
import rclpy
from rclpy.node import Node
from std_msgs.msg import String
class AcaoFisica(py_trees.behaviour.Behaviour):
    """Classe base para as ações físicas mapeadas do robô.
    No futuro, esta classe fará as chamadas aos Action Servers do Nav2, Visão, etc.
    """
    def __init__(self, name: str, params: Dict[str, Any]) -> None:
        super().__init__(name=name)
        self.params = params

    def update(self) -> py_trees.common.Status:
        """Simula a execução da ação física e retorna SUCCESS."""
        # Log visual claro para a equipa do ACSO acompanhar o que o robô está a fazer
        print(f"[EXECUTING] {self.name} | Parâmetros: {self.params}")
        
        # Simulação de latência de hardware (ex: tempo para chegar à cozinha)
        time.sleep(1.5) 
        
        return py_trees.common.Status.SUCCESS

def montar_arvore_recursiva(dados: dict) -> py_trees.behaviour.Behaviour:
    """Monta recursivamente a BT executável a partir do JSON do orquestrador."""
    tipo = dados.get("type", "")

    # Se for um nó de Ação (Folha / Músculo)
    if tipo == "ACTION":
        nome_acao = dados.get("name", "UnknownAction")
        params = dados.get("params", {})
        return AcaoFisica(name=nome_acao, params=params)

    # Se for um nó Compositor (Sequência lógica de passos)
    if tipo == "SEQUENCE":
        seq = py_trees.composites.Sequence(name="Sequence", memory=True)
        for filho in dados.get("children", []):
            seq.add_child(montar_arvore_recursiva(filho))
        return seq

    # Fallback de segurança se o tipo não for reconhecido
    return py_trees.behaviours.Success(name="Empty/Unknown")

class BehaviorTreeExecutorNode(Node):
    """Nó que escuta o barramento ROS e converte os planos em movimento."""

    def __init__(self) -> None:
        super().__init__('behavior_tree_executor')
        self.subscription = self.create_subscription(
            String, 
            '/plano_execucao_fisica', 
            self.plano_callback, 
            10
        )
        self.get_logger().info('Motor de Behavior Trees pronto! Aguardando missões físicas...')
        self.is_executing = False

    def plano_callback(self, msg: String) -> None:
        if self.is_executing:
            self.get_logger().warning('O robô já está executando uma missão. Plano ignorado.')
            return

        try:
            # O payload vem do YASMIN Orchestrator
            payload = json.loads(msg.data)
            bt_json = payload.get('behavior_tree')
            
            if not bt_json:
                self.get_logger().error('Nenhuma Behavior Tree encontrada no payload JSON.')
                return

            self.get_logger().info(f"\nNova Missão Recebida! Construindo Árvore de Comportamento...")
            
            # Monta a árvore dinâmica com base no JSON
            raiz = montar_arvore_recursiva(bt_json)
            arvore = py_trees.trees.BehaviourTree(raiz)
            
            # Dispara os motores/ciclos
            self.executar_arvore(arvore)

        except json.JSONDecodeError:
            self.get_logger().error('JSON inválido recebido em /plano_execucao_fisica')
        except Exception as e:
            self.get_logger().error(f'Erro fatal ao montar/executar a árvore: {e}')

    def executar_arvore(self, arvore: py_trees.trees.BehaviourTree) -> None:
        self.is_executing = True
        print("-" * 50)
        print("[ROBOT ACTUATORS] INICIANDO EXECUÇÃO FÍSICA")
        print("-" * 50)
        
        # Faz 'tick' até concluir a missão toda (SUCCESS) ou falhar (FAILURE)
        while True:
            arvore.tick()
            status_atual = arvore.root.status
            
            if status_atual == py_trees.common.Status.SUCCESS:
                print("MISSÃO CONCLUÍDA COM SUCESSO!")
                break
            elif status_atual == py_trees.common.Status.FAILURE:
                print("FALHA NA EXECUÇÃO DA MISSÃO (Bloqueio Físico)!")
                break
            
            # Frequência de atualização da árvore (simulação de ciclo ROS real)
            time.sleep(0.5) 

        print("-" * 50 + "\n")
        self.is_executing = False

def main(args=None) -> None:
    """Ponto de entrada do executável."""
    rclpy.init(args=args)
    node = BehaviorTreeExecutorNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()