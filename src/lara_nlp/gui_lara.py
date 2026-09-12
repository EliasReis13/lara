"""Interface Gradio para enviar comandos à LARA e visualizar o plano JSON.

Inicia ROS 2, cria um nó leve que chama o serviço ``/lara_nlp/interpret`` e
exibe o ``plan_json`` na UI. A UI escuta em ``0.0.0.0:7860``.

Requires:
    Pacotes ROS do workspace e nó de interpretação em execução para respostas
    úteis.
"""
from __future__ import annotations

import json
import threading

import gradio as gr
import rclpy
from rclpy.node import Node

from lara_interfaces.srv import InterpretCommand

INTERPRET_SERVICE = "/lara_nlp/interpret"
#: Timeout por chamada de serviço na UI (s).
_GUI_SERVICE_TIMEOUT_S = 30.0


class LaraGUI(Node):
    """Nó ROS + cliente InterpretCommand para consumo pela UI Gradio.

    Attributes:
        client: Cliente do serviço ``/lara_nlp/interpret``.
        last_response: Texto ou JSON formatado mostrado no painel.
    """

    def __init__(self) -> None:
        super().__init__('lara_gui')
        self.client = self.create_client(InterpretCommand, INTERPRET_SERVICE)
        self.last_response = "Aguardando processamento..."
        self._lock = threading.Lock()

    def send_to_lara(self, text: str) -> str:
        """Chama o serviço de interpretação e atualiza ``last_response``.

        Args:
            text: Comando em linguagem natural (não vazio após strip).

        Returns:
            Plano JSON formatado, mensagem de erro ou aviso se vazio.
        """
        if not text.strip():
            return "Por favor, digite um comando."

        if not self.client.wait_for_service(timeout_sec=5.0):
            msg = (
                f"Serviço {INTERPRET_SERVICE} indisponível. "
                "Confirme que o interpretation_node está a correr."
            )
            with self._lock:
                self.last_response = msg
            return msg

        request = InterpretCommand.Request()
        request.command = text
        future = self.client.call_async(request)
        rclpy.spin_until_future_complete(
            self, future, timeout_sec=_GUI_SERVICE_TIMEOUT_S)

        if not future.done() or future.result() is None:
            msg = "Timeout aguardando resposta do interpretador."
            with self._lock:
                self.last_response = msg
            return msg

        resp = future.result()
        if not resp.success:
            msg = resp.error_message or "Falha na interpretação."
            with self._lock:
                self.last_response = msg
            return msg

        try:
            parsed = json.loads(resp.plan_json)
            formatted = json.dumps(parsed, indent=4, ensure_ascii=False)
        except (json.JSONDecodeError, TypeError, ValueError):
            formatted = resp.plan_json

        with self._lock:
            self.last_response = formatted
        return formatted


def launch_gradio() -> None:
    """Sobe o nó ROS e bloqueia em ``gr.Blocks.launch``."""
    lara_node = LaraGUI()

    def chat_interface(prompt: str) -> str:
        """Envia ``prompt`` à LARA via serviço e devolve o plano.

        Args:
            prompt: Texto digitado na UI.

        Returns:
            Plano JSON formatado ou mensagem de erro.
        """
        return lara_node.send_to_lara(prompt)

    with gr.Blocks(title="LARA: Language-to-Action Robotic Architecture") as demo:
        gr.Markdown("# LARA: Language-to-Action Robotic Architecture")
        gr.Markdown(
            "Digite um comando para que o robô gere o plano de ação "
            "(serviço `/lara_nlp/interpret`).")

        with gr.Row():
            with gr.Column():
                input_text = gr.Textbox(
                    label="Comando de Voz (Prompt)",
                    placeholder=(
                        "Ex: Navigate to the kitchen and find a snack"))
                btn = gr.Button("Enviar comando", variant="primary")

            with gr.Column():
                output_text = gr.Code(label="Plano JSON Gerado", language="json")

        btn.click(fn=chat_interface, inputs=input_text, outputs=output_text)

    demo.launch(server_name="0.0.0.0", server_port=7860)


if __name__ == "__main__":
    rclpy.init()
    try:
        launch_gradio()
    finally:
        if rclpy.ok():
            rclpy.shutdown()
