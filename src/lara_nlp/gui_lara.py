"""Interface Gradio para enviar comandos à LARA e visualizar o plano JSON.

Inicia ROS 2, cria um nó leve que publica em ``/comando_voz`` e exibe a última
mensagem recebida em ``/plano_json``. A UI escuta em ``0.0.0.0:7860``.

Requires:
    Pacotes ROS do workspace e nó de interpretação em execução para respostas
    úteis.
"""
import json
import threading
import time

import gradio as gr
import rclpy
from rclpy.node import Node
from std_msgs.msg import String


class LaraGUI(Node):
    """Nó ROS + estado da última resposta para consumo pela UI Gradio.

    Attributes:
        publisher_: Publicador em ``/comando_voz``.
        subscription: Inscrição em ``/plano_json``.
        last_response: Texto ou JSON formatado mostrado no painel.
    """

    def __init__(self) -> None:
        super().__init__('lara_gui')
        self.publisher_ = self.create_publisher(String, '/comando_voz', 10)
        self.subscription = self.create_subscription(
            String, '/plano_json', self.callback, 10)

        self.last_response = "Aguardando processamento..."

    def callback(self, msg: String) -> None:
        """Atualiza ``last_response`` com JSON indentado ou texto bruto.

        Args:
            msg: Plano retornado pelo interpretador.
        """
        try:
            parsed = json.loads(msg.data)
            self.last_response = json.dumps(
                parsed, indent=4, ensure_ascii=False)
        except (json.JSONDecodeError, TypeError, ValueError):
            self.last_response = msg.data

    def send_to_lara(self, text: str) -> str:
        """Publica o comando e retorna mensagem de confirmação para a UI.

        Args:
            text: Comando em linguagem natural (não vazio após strip).

        Returns:
            Texto de status para o componente Gradio ou aviso se vazio.
        """
        if not text.strip():
            return "Por favor, digite um comando."

        msg = String()
        msg.data = text
        self.publisher_.publish(msg)
        return f"Enviado: {text}\n\nProcessando..."


def launch_gradio() -> None:
    """Sobe o nó ROS em thread daemon e bloqueia em ``gr.Blocks.launch``."""
    lara_node = LaraGUI()

    thread = threading.Thread(
        target=rclpy.spin, args=(lara_node,), daemon=True)
    thread.start()

    def chat_interface(prompt: str) -> str:
        """Envia ``prompt`` à LARA e faz polling até resposta ou ~10 s.

        Args:
            prompt: Texto digitado na UI.

        Returns:
            Plano JSON formatado ou mensagem de espera / último estado.
        """
        lara_node.last_response = "Aguardando processamento..."

        lara_node.send_to_lara(prompt)

        for _ in range(100):
            if lara_node.last_response != "Aguardando processamento...":
                break
            time.sleep(0.1)

        return lara_node.last_response

    with gr.Blocks(title="LARA: Language-to-Action Robotic Architecture") as demo:
        gr.Markdown("# LARA: Language-to-Action Robotic Architecture")
        gr.Markdown("Digite um comando para que o robô gere o plano de ação.")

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
    launch_gradio()
