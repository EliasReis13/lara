#!/usr/bin/env python3
"""Nó ROS 2 que interpreta comandos em linguagem natural e publica um plano JSON.

Carrega o modelo LARA (Unsloth / Llama fine-tunado) a partir do workspace,
escuta ``/comando_voz`` e publica em ``/plano_json`` um objeto JSON que obedece
ao **schema estrito** consumido pelo ``yasmin_orchestrator_node``:

.. code-block:: json

    {
      "intent": "ESCORT",
      "source_location": "kitchen",
      "destination_location": "bedroom",
      "target_person": "John",
      "target_object": null
    }

Onde ``intent`` pertence ao conjunto fechado definido em
:mod:`lara_nlp.schema` e cada chave de entidade é uma string ou ``null``
(nunca omitida). Esta normalização elimina *Entity Pollution* e
*Priority Inversion* na geração da Behavior Tree.

O intent emitido pelo LLM passa ainda por :mod:`lara_nlp.intent_refinement`,
que o especializa a partir de evidência lexical do comando original. O valor
bruto do LLM é preservado em ``intent_llm_raw`` para permitir ablação.

Environment:
    LARA_WORKSPACE: Raiz do workspace (default: ``/root/lara``). Pesos em
        ``{LARA_WORKSPACE}/models/lara_lora_v2``.
    LARA_MAX_NEW_TOKENS: Teto de tokens gerados por inferência (default 160).

Requires:
    GPU CUDA recomendada (auto-fallback para CPU se ``torch.cuda.is_available()``
    for falso ou se a transferência para CUDA falhar em runtime).
"""
from __future__ import annotations

import json
import logging
import os
import warnings
from pathlib import Path
from typing import Optional

import rclpy
import torch
from rclpy.node import Node

from std_msgs.msg import String

from lara_nlp.entity_extraction import (
    build_compound_plans,
    fix_person_location_fields,
    load_vocabulary,
)
from lara_nlp.intent_refinement import refine_intent
from lara_nlp.pipeline_trace import emit_trace, new_trace_id, trace_enabled
from lara_nlp.prompt import build_prompt, extract_json_block, set_world_context, split_response
from lara_nlp.robocup_competition_context import (
    build_competition_context,
    build_llm_world_context_text,
)
from lara_nlp.schema import is_compound_plan, to_strict_plan
from lara_nlp.utils.build_dataset_lara import classify_intent

from unsloth import FastLanguageModel

warnings.filterwarnings("ignore", category=FutureWarning)
logging.getLogger("transformers.modeling_attn_mask_utils").setLevel(logging.ERROR)


# ---------------------------------------------------------------------------
# Parâmetros de geração do LLM (tunáveis via ambiente).
# ---------------------------------------------------------------------------

#: Tamanho máximo do JSON gerado. O schema estrito tem ~100 tokens; 160 dá
#: folga e corta a latência dos casos patológicos pela metade (vs 512).
LARA_MAX_NEW_TOKENS = int(os.environ.get("LARA_MAX_NEW_TOKENS", "160"))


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

        workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
        self.model_name = str(workspace / "models" / "lara_lora_v2")
        self.get_logger().info(f"LARA: Carregando cérebro de: {self.model_name}")

        self._vocab = load_vocabulary(workspace)
        data_dir = workspace / "src" / "lara_nlp" / "data"
        try:
            ctx = build_competition_context(
                names_file=str(data_dir / "names" / "names.md"),
                rooms_file=str(data_dir / "maps" / "room_names.md"),
                locations_file=str(data_dir / "maps" / "location_names.md"),
                objects_file=str(data_dir / "objects" / "objects.md"),
            )
            set_world_context(build_llm_world_context_text(ctx))
            self.get_logger().info(
                "LARA: contexto GPSR injetado no system prompt."
            )
        except Exception as exc:
            self.get_logger().warning(
                f"LARA: contexto GPSR não carregado: {exc}"
            )

        cuda_available = torch.cuda.is_available()
        self.device = "cuda" if cuda_available else "cpu"
        if cuda_available:
            self.get_logger().info(
                f"LARA: CUDA disponível -> usando GPU "
                f"({torch.cuda.get_device_name(0)})."
            )
        else:
            self.get_logger().warning(
                "LARA: CUDA indisponível -> caindo para CPU. "
                "A latência será MUITO maior; isto é apenas fallback de segurança."
            )

        try:
            self.model, self.tokenizer = FastLanguageModel.from_pretrained(
                model_name=self.model_name,
                max_seq_length=2048,
                load_in_4bit=cuda_available,
            )
            FastLanguageModel.for_inference(self.model)
        except Exception as exc:
            self.get_logger().fatal(
                f"LARA: falha ao carregar o modelo em '{self.model_name}': {exc}"
            )
            raise

        if self.tokenizer.pad_token_id is None and self.tokenizer.eos_token_id is not None:
            self.tokenizer.pad_token_id = self.tokenizer.eos_token_id

        self.get_logger().info(
            f"LARA: Cérebro carregado em '{self.device}'. "
            f"max_new_tokens={LARA_MAX_NEW_TOKENS}. Pronto para inferência!"
        )

        self.subscription = self.create_subscription(
            String, '/comando_voz', self.listener_callback, 10)

        self.publisher_ = self.create_publisher(String, '/plano_json', 10)

    def listener_callback(self, msg: String) -> None:
        """Gera JSON normalizado a partir do texto recebido e publica.

        Args:
            msg: Mensagem ROS com o comando em ``msg.data``.

        Note:
            Mesmo quando o LLM emite chaves legadas, a saída publicada em
            ``/plano_json`` segue rigorosamente o schema estrito.
        """
        self.get_logger().info(f"Recebido comando: '{msg.data}'")
        trace_id = new_trace_id() if trace_enabled() else None

        full_prompt = build_prompt(msg.data)

        try:
            inputs = self.tokenizer(
                [full_prompt], return_tensors="pt"
            ).to(self.device)
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=LARA_MAX_NEW_TOKENS,
                do_sample=False,
                use_cache=True,
                eos_token_id=self.tokenizer.eos_token_id,
                pad_token_id=self.tokenizer.pad_token_id,
            )
        except torch.cuda.OutOfMemoryError:
            self.get_logger().error(
                "LARA: OOM na GPU durante inferência. Limpando cache e "
                "tentando novamente na CPU."
            )
            torch.cuda.empty_cache()
            self.device = "cpu"
            inputs = self.tokenizer(
                [full_prompt], return_tensors="pt"
            ).to(self.device)
            outputs = self.model.generate(
                **inputs,
                max_new_tokens=LARA_MAX_NEW_TOKENS,
                do_sample=False,
                use_cache=True,
                eos_token_id=self.tokenizer.eos_token_id,
                pad_token_id=self.tokenizer.pad_token_id,
            )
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
        json_block: Optional[str] = None
        try:
            json_snippet = split_response(raw_response)
            json_block = extract_json_block(json_snippet)
            if json_block is None:
                raise ValueError("Nenhum bloco JSON balanceado na saída do LLM.")

            raw_data = json.loads(json_block)
            strict_plan = to_strict_plan(raw_data)

            if not is_compound_plan(strict_plan):
                compound = build_compound_plans(
                    msg.data, classify_intent, self._vocab)
                if compound is not None:
                    strict_plan = {
                        **compound[0],
                        "plans": compound,
                    }

            people = self._vocab.get("people", set())
            if people and not is_compound_plan(strict_plan):
                fixed = fix_person_location_fields(
                    {k: strict_plan[k] for k in (
                        "source_location", "destination_location",
                        "target_person", "target_object",
                    )},
                    people,
                )
                for k, v in fixed.items():
                    strict_plan[k] = v

            intent_llm = strict_plan["intent"]
            refined, rule = refine_intent(msg.data, intent_llm, strict_plan)
            strict_plan["intent"] = refined
            strict_plan["intent_llm_raw"] = intent_llm

            if rule is not None:
                self.get_logger().info(
                    f"Refinamento simbólico: {intent_llm} -> {refined} "
                    f"(regra '{rule}')."
                )

            emit_trace(
                self,
                "C_grounding",
                entrada={"raw": raw_data, "block": json_block},
                saida=strict_plan,
                ok=True,
                trace_id=trace_id,
            )

            out_msg = String()
            out_msg.data = json.dumps(strict_plan, ensure_ascii=False)
            self.publisher_.publish(out_msg)

            emit_trace(
                self,
                "D_plano_json",
                entrada=out_msg.data,
                saida="published /plano_json",
                ok=True,
                trace_id=trace_id,
            )

            self.get_logger().info(
                f"Plano estrito publicado (intent={strict_plan['intent']})."
            )

        except Exception as e:
            entrada_c = json_block or json_snippet or raw_response
            emit_trace(
                self,
                "C_grounding",
                entrada=entrada_c,
                saida=str(e),
                ok=False,
                trace_id=trace_id,
            )
            self.get_logger().error(f"Falha no Grounding: {e}")


def main(args: Optional[list] = None) -> None:
    """Inicializa rclpy, cria o nó e entra em ``spin`` até encerramento.

    Args:
        args: Argumentos CLI opcionais repassados a ``rclpy.init``.
    """
    rclpy.init(args=args)
    node = LaraInterpretationNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
