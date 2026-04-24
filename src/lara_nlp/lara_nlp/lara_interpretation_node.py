#!/usr/bin/env python3
"""Modulo lara_interpretation_node.

Este modulo faz parte da implementacao do projeto LARA.
"""
import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import json
import logging
import warnings
import os
from pathlib import Path
from unsloth import FastLanguageModel

# Silencia os avisos de "FutureWarning" do Transformers/Torch
warnings.filterwarnings("ignore", category=FutureWarning)
# Silencia o logger interno do transformers que está engasgando
logging.getLogger("transformers.modeling_attn_mask_utils").setLevel(logging.ERROR)

class LaraInterpretationNode(Node):
    """Classe LaraInterpretationNode.
    
    Implementa componentes do fluxo LARA/ROS.
    """
    def __init__(self):
        super().__init__('lara_interpretation_node')
        
        # 1. Configuracao do modelo (sem path hardcoded de workspace antigo)
        workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
        self.model_name = str(workspace / "models" / "lara_lora_v2")
        self.get_logger().info(f"LARA: Carregando cérebro de: {self.model_name}")

        # 2. Inicialização do Modelo (Conforme sua metodologia de Fine-tuning)
        self.model, self.tokenizer = FastLanguageModel.from_pretrained(
            model_name = self.model_name,
            max_seq_length = 2048,
            load_in_4bit = True,
        )
        FastLanguageModel.for_inference(self.model)
        self.get_logger().info("✅ LARA: Cérebro carregado e pronto para inferência!")

        # 3. Comunicação ROS 2 (Conforme Figura 7 da monografia)
        # Subscreve ao tópico de entrada (voz/texto)
        self.subscription = self.create_subscription(
            String, '/comando_voz', self.listener_callback, 10)
        
        # Publica o JSON estruturado para o Orquestrador
        self.publisher_ = self.create_publisher(String, '/plano_json', 10)

    def listener_callback(self, msg):
        """Executa listener_callback.
        
        Args:
            msg: Parametro de entrada.
        
        Returns:
            Retorno da funcao, quando aplicavel.
        """
        self.get_logger().info(f"Recebido comando: '{msg.data}'")
        
        system_prompt = (
            "Abaixo está uma instrução que descreve uma tarefa robótica. "
            "Escreva uma resposta que complete adequadamente o pedido em formato JSON."
        )
        full_prompt = f"{system_prompt}\n\n### Instrução:\n{msg.data}\n\n### Resposta:\n"
        
        inputs = self.tokenizer([full_prompt], return_tensors = "pt").to("cuda")
        outputs = self.model.generate(**inputs, max_new_tokens = 512, use_cache = True)
        raw_response = self.tokenizer.batch_decode(outputs)[0]

        try:
            # Busca o início do JSON
            start_index = raw_response.find("### Resposta:\n") + len("### Resposta:\n")
            json_snippet = raw_response[start_index:].strip()
            
            # 1. Pega apenas o primeiro objeto JSON válido (ignora repetições/tokens)
            decoder = json.JSONDecoder()
            json_data, end_pos = decoder.raw_decode(json_snippet[json_snippet.find("{"):])
            
            # 2. Publicação (Fluxo da Figura 7 da monografia)
            out_msg = String()
            out_msg.data = json.dumps(json_data)
            self.publisher_.publish(out_msg)
            
            self.get_logger().info("Plano JSON validado e publicado!")
            
        except Exception as e:
            self.get_logger().error(f"❌ Falha no Grounding: {e}")
            
def main(args=None):
    """Executa main.
    
    Args:
        args: Parametro de entrada.
    
    Returns:
        Retorno da funcao, quando aplicavel.
    """
    rclpy.init(args=args)
    node = LaraInterpretationNode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()