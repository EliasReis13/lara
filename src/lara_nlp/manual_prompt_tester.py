"""Script ROS 2 interativo para testar o serviço ``/lara_nlp/interpret``.

Útil para validar o nó de interpretação manualmente. Cada linha digitada
vira uma chamada síncrona ao serviço; a resposta ``plan_json`` é impressa
formatada.

Uso::

    python3 src/lara_nlp/manual_prompt_tester.py
"""
from __future__ import annotations

import json

import rclpy
from rclpy.node import Node

from lara_interfaces.srv import InterpretCommand

INTERPRET_SERVICE = "/lara_nlp/interpret"
_SERVICE_TIMEOUT_S = 30.0


class PromptTester(Node):
    """Nó mínimo: cliente do serviço InterpretCommand."""

    def __init__(self) -> None:
        super().__init__('prompt_tester')
        self.client = self.create_client(InterpretCommand, INTERPRET_SERVICE)
        print(
            f"Aguardando serviço {INTERPRET_SERVICE}...\n"
            "Digite o comando para testar (ou 'sair' para encerrar):"
        )
        if not self.client.wait_for_service(timeout_sec=60.0):
            print(f"ERRO: serviço {INTERPRET_SERVICE} indisponível.")
            raise SystemExit(1)
        print("Serviço pronto.\n")

    def send_prompt(self, text: str) -> None:
        """Chama o interpretador e imprime o plano JSON.

        Args:
            text: Instrução em linguagem natural.
        """
        request = InterpretCommand.Request()
        request.command = text
        print(f"Enviado: {text}")
        future = self.client.call_async(request)
        rclpy.spin_until_future_complete(
            self, future, timeout_sec=_SERVICE_TIMEOUT_S)

        if not future.done() or future.result() is None:
            print("\nTimeout aguardando resposta.\n")
            return

        resp = future.result()
        print("\nResposta:")
        if not resp.success:
            print(resp.error_message or "Falha na interpretação.")
        else:
            try:
                parsed = json.loads(resp.plan_json)
                print(json.dumps(parsed, indent=4, ensure_ascii=False))
            except (json.JSONDecodeError, TypeError, ValueError):
                print(resp.plan_json)
        print("\nPróximo comando:")


def main() -> None:
    """Loop interativo stdin → serviço InterpretCommand."""
    rclpy.init()
    node = PromptTester()
    try:
        while rclpy.ok():
            try:
                user_input = input()
            except EOFError:
                break
            if user_input.lower() == 'sair':
                break
            if not user_input.strip():
                continue
            node.send_prompt(user_input)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
