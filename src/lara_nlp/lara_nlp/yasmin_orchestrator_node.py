"""Modulo yasmin_orchestrator_node.

Este modulo faz parte da implementacao do projeto LARA.
"""
import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import json

class YasminOrchestrator(Node):
    """Classe YasminOrchestrator.
    
    Implementa componentes do fluxo LARA/ROS.
    """
    def __init__(self):
        super().__init__('yasmin_orchestrator')
        self.subscription = self.create_subscription(String, '/plano_json', self.listener_callback, 10)
        self.get_logger().info('🤖 Orquestrador YASMIN iniciado. Aguardando planos da LARA...')

    def listener_callback(self, msg):
        """Executa listener_callback.
        
        Args:
            msg: Parametro de entrada.
        
        Returns:
            Retorno da funcao, quando aplicavel.
        """
        try:
            plan = json.loads(msg.data)
            # Normaliza o nome da tarefa
            task = (plan.get('task') or plan.get('command') or plan.get('intent', '')).lower()
            params = plan.get('parameters', {})

            self.get_logger().info(f'📦 Recebido plano para tarefa: {task}')

            # Lógica de Despacho Sincronizada com o TCC
            if 'navigate' in task or 'go' in task:
                self.trigger_navigation(params)
            elif 'trash' in task or 'clean' in task:
                self.trigger_cleaning_routine(params)
            elif 'find' in task or 'search' in task:
                self.trigger_vision_routine(params) # ESTA ERA A LINHA DO ERRO
            elif 'say' in task or 'tell' in task:
                self.trigger_speech(params)
            else:
                self.get_logger().warning(f'⚠️ Tarefa "{task}" não mapeada no YASMIN.')

        except Exception as e:
            self.get_logger().error(f'❌ Erro no Orquestrador: {e}')

    # --- MÉTODOS DE INTEGRAÇÃO (AÇÕES DO BILL) ---

    def trigger_navigation(self, params):
        """Executa trigger_navigation.
        
        Args:
            params: Parametro de entrada.
        
        Returns:
            Retorno da funcao, quando aplicavel.
        """
        location = params.get('location', 'room')
        self.get_logger().info(f'🚀 [YASMIN] Acionando Nav2 para: {location}')

    def trigger_cleaning_routine(self, params):
        """Executa trigger_cleaning_routine.
        
        Args:
            params: Parametro de entrada.
        
        Returns:
            Retorno da funcao, quando aplicavel.
        """
        obj = params.get('object', 'trash')
        self.get_logger().info(f'🧹 [YASMIN] Iniciando rotina de limpeza: {obj}')

    def trigger_vision_routine(self, params):
        # FUNÇÃO QUE ESTAVA FALTANDO
        """Executa trigger_vision_routine.
        
        Args:
            params: Parametro de entrada.
        
        Returns:
            Retorno da funcao, quando aplicavel.
        """
        obj = params.get('object') or params.get('item', 'target')
        self.get_logger().info(f'👁️ [YASMIN] Iniciando busca visual por: {obj}')

    def trigger_speech(self, params):
        """Executa trigger_speech.
        
        Args:
            params: Parametro de entrada.
        
        Returns:
            Retorno da funcao, quando aplicavel.
        """
        msg = params.get('message') or params.get('text', 'Hello')
        self.get_logger().info(f'🗣️ [BILL] Falando: "{msg}"')

def main():
    """Executa main.
    
    Returns:
        Retorno da funcao, quando aplicavel.
    """
    rclpy.init()
    node = YasminOrchestrator()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    rclpy.shutdown()