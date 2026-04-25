"""Nó ROS 2 orquestrador: recebe plano JSON da LARA e despacha ações de alto nível.

Inscrito em ``/plano_json``, interpreta campos comuns (``task``, ``command``,
``intent``) e registra qual rotina seria acionada (Nav2, limpeza, visão, fala).
Integração real com Nav2 / pipelines fica fora deste módulo de demonstração.

Attributes (classe ``YasminOrchestrator``):
    subscription: Inscrição em ``/plano_json`` (std_msgs/String).
"""
import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import json
from typing import Any, Dict


class YasminOrchestrator(Node):
    """Ponte entre o JSON da LARA e rotinas nomeadas (logs de despacho).

    Attributes:
        subscription: Callback em ``/plano_json``.
    """

    def __init__(self) -> None:
        super().__init__('yasmin_orchestrator')
        self.subscription = self.create_subscription(
            String, '/plano_json', self.listener_callback, 10)
        self.get_logger().info(
            '🤖 Orquestrador YASMIN iniciado. Aguardando planos da LARA...')

    def listener_callback(self, msg: String) -> None:
        """Decodifica o plano e despacha por palavras-chave na tarefa.

        Args:
            msg: Plano JSON em ``msg.data``.

        Note:
            Falhas de JSON ou estrutura inesperada são logadas; não há republish.
        """
        try:
            plan = json.loads(msg.data)
            task = (
                plan.get('task') or plan.get('command') or plan.get('intent', '')
            ).lower()
            params: Dict[str, Any] = plan.get('parameters', {})

            self.get_logger().info(f'📦 Recebido plano para tarefa: {task}')

            if 'navigate' in task or 'go' in task:
                self.trigger_navigation(params)
            elif 'trash' in task or 'clean' in task:
                self.trigger_cleaning_routine(params)
            elif 'find' in task or 'search' in task:
                self.trigger_vision_routine(params)
            elif 'say' in task or 'tell' in task:
                self.trigger_speech(params)
            else:
                self.get_logger().warning(
                    f'⚠️ Tarefa "{task}" não mapeada no YASMIN.')

        except json.JSONDecodeError as e:
            self.get_logger().error(f'❌ JSON inválido no Orquestrador: {e}')
        except Exception as e:
            self.get_logger().error(f'❌ Erro no Orquestrador: {e}')

    def trigger_navigation(self, params: Dict[str, Any]) -> None:
        """Registra despacho de navegação (ex.: destino em ``params``).

        Args:
            params: Parâmetros do plano; usa ``location`` (default ``room``).
        """
        location = params.get('location', 'room')
        self.get_logger().info(f'🚀 [YASMIN] Acionando Nav2 para: {location}')

    def trigger_cleaning_routine(self, params: Dict[str, Any]) -> None:
        """Registra rotina de limpeza / lixo.

        Args:
            params: Parâmetros do plano; usa ``object`` (default ``trash``).
        """
        obj = params.get('object', 'trash')
        self.get_logger().info(f'🧹 [YASMIN] Iniciando rotina de limpeza: {obj}')

    def trigger_vision_routine(self, params: Dict[str, Any]) -> None:
        """Registra busca visual por objeto alvo.

        Args:
            params: Parâmetros do plano; usa ``object`` ou ``item``
                (default ``target``).
        """
        obj = params.get('object') or params.get('item', 'target')
        self.get_logger().info(f'👁️ [YASMIN] Iniciando busca visual por: {obj}')

    def trigger_speech(self, params: Dict[str, Any]) -> None:
        """Registra fala sintetizada / texto a pronunciar.

        Args:
            params: Parâmetros do plano; usa ``message`` ou ``text``
                (default ``Hello``).
        """
        msg = params.get('message') or params.get('text', 'Hello')
        self.get_logger().info(f'🗣️ [BILL] Falando: "{msg}"')


def main() -> None:
    """Ponto de entrada do executável ``orchestrator_node``."""
    rclpy.init()
    node = YasminOrchestrator()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    rclpy.shutdown()
