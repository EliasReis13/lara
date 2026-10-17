#!/usr/bin/env python3
from functools import partial

import rclpy
from bill_interfaces.srv import SpeakSrv
from rclpy.node import Node


class SpeechTest(Node):
    def __init__(self):
        super().__init__("speech_test")
        self.client = self.create_client(SpeakSrv, "speak")

        while not self.client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info("Waiting speaking service to be available...")

        self.call_speak("Bill is a service robot capable of communicating with humans through natural " "language processing recognizing people and objects")
        # self.call_speak('Olá eu sou o BILL, o robô de serviço doméstico do ACSO BahiaRT, o Centro de Pesquisa em '
        #                 'Arquitetura de Computadores Sistemas Inteligentes e Robótica. Meu objetivo é me comunicar '
        #                 'com humanos por meio de processamento de linguagem natural, para realizar tarefas '
        #                 'domésticas, reconhecendo pessoas, manipulando objetos e navegando por ambientes')

    def call_speak(self, text_to_speak: str):
        request = SpeakSrv.Request()
        request.text_to_speak = text_to_speak
        self.get_logger().info(f'Calling speak: "{text_to_speak}"')
        future = self.client.call_async(request)
        future.add_done_callback(partial(self.speak_service_done_callback, request=request))

    def speak_service_done_callback(self, future, request):
        try:
            response = future.result()
            was_successful = response.was_successful
            self.get_logger().info("Speaking was sucessful" if was_successful else "Speaking failed")
        except Exception as e:
            self.get_logger().error("Call to speak service failed:" + str(e))


def main(args=None):
    rclpy.init(args=args)
    node = SpeechTest()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()
