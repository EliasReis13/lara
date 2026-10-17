"""Serviço ``speak`` para a simulação: regista o texto em vez de sintetizar áudio.

Publica cada fala em ``/sim/speech`` e espera ``seconds_per_word`` por
palavra, para o tempo de fala entrar nas métricas como no robô real
(Piper fala ~0.3 s/palavra). Use ``seconds_per_word:=0.0`` para lotes rápidos.
"""
import time

import rclpy
from bill_interfaces.srv import SpeakSrv
from rclpy.node import Node
from std_msgs.msg import String


class SimSpeechNode(Node):
    def __init__(self):
        super().__init__("speech")
        self.declare_parameter("seconds_per_word", 0.3)
        self._spw = float(self.get_parameter("seconds_per_word").value)
        self._pub = self.create_publisher(String, "/sim/speech", 10)
        self.create_service(SpeakSrv, "speak", self.callback_speak_service)
        self.get_logger().info(f"Sim speech pronto (seconds_per_word={self._spw}).")

    def callback_speak_service(self, request, response):
        text = request.text_to_speak or ""
        self.get_logger().info(f'[ROBOT] "{text}"')
        msg = String()
        msg.data = text
        self._pub.publish(msg)
        time.sleep(self._spw * len(text.split()))
        response.was_successful = True
        return response


def main(args=None):
    rclpy.init(args=args)
    node = SimSpeechNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
