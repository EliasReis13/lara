#!/usr/bin/env python3
"""Nó ROS 2 que interpreta comandos em linguagem natural e publica um plano JSON.

Carrega o modelo LARA (Unsloth / Llama fine-tunado) a partir do workspace,
escuta ``/comando_voz`` e publica o primeiro objeto JSON válido em ``/plano_json``.

Environment:
    LARA_WORKSPACE: Raiz do workspace (default: ``/root/lara``). Pesos em
        ``{LARA_WORKSPACE}/models/lara_lora_v2``.

Requires:
    GPU CUDA para inferência (tokenizer em ``cuda``).
"""
import json
import logging
import os
import warnings
from pathlib import Path
from typing import Optional

import rclpy
from rclpy.node import Node

from std_msgs.msg import String

from lara_nlp.pipeline_trace import emit_trace, new_trace_id, trace_enabled

from unsloth import FastLanguageModel

# Silencia os avisos de "FutureWarning" do Transformers/Torch
warnings.filterwarnings("ignore", category=FutureWarning)
# Silencia o logger interno do transformers que está engasgando
logging.getLogger("transformers.modeling_attn_mask_utils").setLevel(logging.ERROR)


class LaraInterpretationNode(Node):
    """Nó de inferência: LLM local + publicação do plano estruturado.

    Attributes:
        model_name: Caminho do diretório de pesos do modelo.
        model: Modelo carregado pelo Unsloth.
        tokenizer: Tokenizer associado ao modelo.
        subscription: Inscrição em ``/comando_voz`` (std_msgs/String).
        publisher_: Publicador em ``/plano_json`` (std_msgs/String, payload JSON).
    """

    def __init__(self) -> None:
        super().__init__('lara_interpretation_node')

        # 1. Configuracao do modelo (sem path hardcoded de workspace antigo)
        workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
        self.model_name = str(workspace / "models" / "lara_lora_v2")
        self.get_logger().info(f"LARA: Carregando cérebro de: {self.model_name}")

        # 2. Inicialização do Modelo (Conforme sua metodologia de Fine-tuning)
        self.model, self.tokenizer = FastLanguageModel.from_pretrained(
            model_name=self.model_name,
            max_seq_length=2048,
            load_in_4bit=True,
        )
        FastLanguageModel.for_inference(self.model)
        self.get_logger().info("✅ LARA: Cérebro carregado e pronto para inferência!")

        # 3. Comunicação ROS 2 (Conforme Figura 7 da monografia)
        self.subscription = self.create_subscription(
            String, '/comando_voz', self.listener_callback, 10)

        self.publisher_ = self.create_publisher(String, '/plano_json', 10)

    def listener_callback(self, msg: String) -> None:
        """Gera JSON a partir do texto recebido e publica em ``/plano_json``.

        Args:
            msg: Mensagem ROS com o comando em ``msg.data``.

        Note:
            Exceções durante o parsing são apenas logadas.
        """
        self.get_logger().info(f"Recebido comando: '{msg.data}'")
        trace_id = new_trace_id() if trace_enabled() else None

        system_prompt = (
            "Abaixo está uma instrução que descreve uma tarefa robótica. "
            "Escreva uma resposta que complete adequadamente o pedido em formato JSON."
        )
        full_prompt = (
            f"{system_prompt}\n\n### Instrução:\n{msg.data}\n\n### Resposta:\n"
        )

        inputs = self.tokenizer([full_prompt], return_tensors="pt").to("cuda")
        outputs = self.model.generate(
            **inputs, max_new_tokens=512, use_cache=True)
        raw_response = self.tokenizer.batch_decode(outputs)[0]

        emit_trace(
            self,
            "B_LLM",
            entrada=msg.data,
            saida=raw_response,
            ok=True,
            trace_id=trace_id,
        )

        json_snippet = ""
        to_decode = ""
        try:
            start_index = raw_response.find("### Resposta:\n") + len("### Resposta:\n")
            json_snippet = raw_response[start_index:].strip()

            decoder = json.JSONDecoder()
            brace = json_snippet.find("{")
            if brace < 0:
                raise ValueError("Nenhum '{' encontrado na resposta do modelo.")
            to_decode = json_snippet[brace:]
            json_data, _ = decoder.raw_decode(to_decode)

            emit_trace(
                self,
                "C_grounding",
                entrada=to_decode,
                saida=json_data,
                ok=True,
                trace_id=trace_id,
            )

            out_msg = String()
            out_msg.data = json.dumps(json_data)
            self.publisher_.publish(out_msg)

            emit_trace(
                self,
                "D_plano_json",
                entrada=json.dumps(json_data),
                saida="published /plano_json",
                ok=True,
                trace_id=trace_id,
            )

            self.get_logger().info("Plano JSON validado e publicado!")

        except Exception as e:
            entrada_c = to_decode or json_snippet or raw_response
            emit_trace(
                self,
                "C_grounding",
                entrada=entrada_c,
                saida=str(e),
                ok=False,
                trace_id=trace_id,
            )
            self.get_logger().error(f"❌ Falha no Grounding: {e}")


def main(args: Optional[list] = None) -> None:
    """Inicializa rclpy, cria o nó e entra em ``spin`` até encerramento.

    Args:
        args: Argumentos CLI opcionais repassados a ``rclpy.init``.
    """
    rclpy.init(args=args)
    node = LaraInterpretationNode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
