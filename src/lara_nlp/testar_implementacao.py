"""Script ROS 2 interativo para publicar comandos em ``/comando_voz`` via terminal.

Útil para validar o nó de interpretação manualmente. Respostas em
``/plano_json`` são impressas formatadas em JSON.

Uso:
    ros2 run lara_nlp ... (conforme entrypoint configurado no pacote) ou
    ``python3 testar_implementacao.py`` a partir do ambiente com overlay ROS.
"""
import threading
import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import json


class PromptTester(Node):
    """Nó mínimo: publica texto digitado e exibe o JSON recebido.

    Attributes:
        publisher_: Publicador em ``/comando_voz``.
        subscription: Inscrição em ``/plano_json``.
    """

    def __init__(self) -> None:
        super().__init__('prompt_tester')
        self.publisher_ = self.create_publisher(String, '/comando_voz', 10)
        self.subscription = self.create_subscription(
            String, '/plano_json', self.callback, 10)
        print("Digite o comando para testar (ou 'sair' para encerrar):")

    def send_prompt(self, text: str) -> None:
        """Publica ``text`` como comando de voz.

        Args:
            text: Instrução em linguagem natural.
        """
        msg = String()
        msg.data = text
        self.publisher_.publish(msg)
        print(f"Enviado: {text}")

    def callback(self, msg: String) -> None:
        """Imprime o plano recebido (JSON indentado ou texto bruto).

        Args:
            msg: Resposta do interpretador.
        """
        print("\nResposta:")
        try:
            parsed = json.loads(msg.data)
            print(json.dumps(parsed, indent=4, ensure_ascii=False))
        except (json.JSONDecodeError, TypeError, ValueError):
            print(msg.data)
        print("\nPróximo comando:")


def _input_loop(node: PromptTester) -> None:
    """Lê linhas do stdin e envia como prompts até ``sair`` ou shutdown ROS.

    Args:
        node: Instância de ``PromptTester`` para publicar mensagens.
    """
    while rclpy.ok():
        user_input = input()
        if user_input.lower() == 'sair':
            rclpy.shutdown()
            break
        node.send_prompt(user_input)


def main() -> None:
    """Inicializa ROS, thread de stdin e ``spin`` principal."""
    rclpy.init()
    node = PromptTester()
    threading.Thread(target=_input_loop, args=(node,), daemon=True).start()
    rclpy.spin(node)


if __name__ == '__main__':
    main()
