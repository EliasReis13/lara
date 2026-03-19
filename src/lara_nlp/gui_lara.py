import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import gradio as gr
import json
import threading

class LaraGUI(Node):
    def __init__(self):
        super().__init__('lara_gui')
        self.publisher_ = self.create_publisher(String, '/comando_voz', 10)
        self.subscription = self.create_subscription(String, '/plano_json', self.callback, 10)
        
        self.last_response = "Aguardando processamento..."

    def callback(self, msg):
        try:
            # Formata o JSON para exibição 
            parsed = json.loads(msg.data)
            self.last_response = json.dumps(parsed, indent=4, ensure_ascii=False)
        except:
            self.last_response = msg.data

    def send_to_lara(self, text):
        if not text.strip():
            return "Por favor, digite um comando."
        
        msg = String()
        msg.data = text
        self.publisher_.publish(msg)
        return f"Enviado: {text}\n\nProcessando..."

def launch_gradio():
    lara_node = LaraGUI()
    
    # Thread para manter o ROS 2 rodando em segundo plano 
    thread = threading.Thread(target=rclpy.spin, args=(lara_node,), daemon=True)
    thread.start()

    def chat_interface(prompt):
        # 1. Limpa a resposta anterior para não mostrar lixo
        lara_node.last_response = "Aguardando processamento..."
        
        # 2. Envia o comando para a LARA
        lara_node.send_to_lara(prompt)
        
        # 3. Loop de espera (Polling)
        # Espera até 10 segundos, mas sai assim que receber o JSON
        import time
        for _ in range(100): # 100 * 0.1s = 10s timeout
            if lara_node.last_response != "Aguardando processamento...":
                break
            time.sleep(0.1)
            
        return lara_node.last_response
    
    # Layout da Interface
    with gr.Blocks(title="LARA: Language-to-Action Robotic Architecture") as demo:
        gr.Markdown("# LARA: Language-to-Action Robotic Architecture")
        gr.Markdown("Digite um comando para que o robô gere o plano de ação.")
        
        with gr.Row():
            with gr.Column():
                input_text = gr.Textbox(label="Comando de Voz (Prompt)", placeholder="Ex: Navigate to the kitchen and find a snack")
                btn = gr.Button("Enviar comando", variant="primary")
            
            with gr.Column():
                output_text = gr.Code(label="Plano JSON Gerado", language="json")

        btn.click(fn=chat_interface, inputs=input_text, outputs=output_text)
        
    demo.launch(server_name="0.0.0.0", server_port=7860)

if __name__ == "__main__":
    rclpy.init()
    launch_gradio()