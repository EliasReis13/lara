"""Modulo testar_implementacao.

Este modulo faz parte da implementacao do projeto LARA.
"""
import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import json

class PromptTester(Node):
    """Classe PromptTester.
    
    Implementa componentes do fluxo LARA/ROS.
    """
    def __init__(self):
        super().__init__('prompt_tester')
        self.publisher_ = self.create_publisher(String, '/comando_voz', 10)
        self.subscription = self.create_subscription(String, '/plano_json', self.callback, 10)
        print("Digite o comando para testar (ou 'sair' para encerrar):")

    def send_prompt(self, text):
        """Executa send_prompt.
        
        Args:
            text: Parametro de entrada.
        
        Returns:
            Retorno da funcao, quando aplicavel.
        """
        msg = String()
        msg.data = text
        self.publisher_.publish(msg)
        print(f"Enviado: {text}")

    def callback(self, msg):
        """Executa callback.
        
        Args:
            msg: Parametro de entrada.
        
        Returns:
            Retorno da funcao, quando aplicavel.
        """
        print("\nResposta:")
        try:
            # Formata o JSON para ficar bonito no terminal
            parsed = json.loads(msg.data)
            print(json.dumps(parsed, indent=4, ensure_ascii=False))
        except:
            print(msg.data)
        print("\nPróximo comando:")

def main():
    """Executa main.
    
    Returns:
        Retorno da funcao, quando aplicavel.
    """
    rclpy.init()
    node = PromptTester()
    
    # Thread para capturar input do usuário sem travar o ROS
    import threading
    def input_loop():
        """Executa input_loop.
        
        Returns:
            Retorno da funcao, quando aplicavel.
        """
        while rclpy.ok():
            user_input = input()
            if user_input.lower() == 'sair':
                rclpy.shutdown()
                break
            node.send_prompt(user_input)

    threading.Thread(target=input_loop, daemon=True).start()
    rclpy.spin(node)

if __name__ == '__main__':
    main()