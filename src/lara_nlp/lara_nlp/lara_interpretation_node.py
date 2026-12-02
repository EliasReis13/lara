#!/usr/bin/env python3
"""Nó ROS 2 que interpreta comandos em linguagem natural via serviço.

Carrega o modelo LARA (Unsloth / Phi-3.5-mini fine-tunado) a partir do workspace
e expõe o serviço ``/lara_nlp/interpret`` (:class:`lara_interfaces.srv.InterpretCommand`).
O cliente envia ``command`` e recebe ``plan_json`` (schema estrito) ou
``error_message`` em caso de falha.

O plano JSON obedece ao schema consumido pelo ``yasmin_orchestrator_node``:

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
(nunca omitida).

O intent emitido pelo LLM passa ainda por :mod:`lara_nlp.intent_refinement`,
que o especializa a partir de evidência lexical do comando original. O valor
bruto do LLM é preservado em ``intent_llm_raw`` para permitir ablação.

Environment:
    LARA_WORKSPACE: Raiz do workspace (default: ``/root/lara``). Usado para
        vocabulário GPSR e dados; pesos default em
        ``{LARA_WORKSPACE}/models/lara_lora_v2``.
    LARA_MODEL_PATH: Override do diretório de pesos LoRA (ex.:
        ``.lara_models/lara_lora_v2`` na raiz do repo).
    LARA_MAX_NEW_TOKENS: Teto de tokens gerados por inferência (default 160).
    LARA_MAX_SEQ_LENGTH / LARA_GPU_MEM_FRACTION / LARA_CPU_THREADS:
        Perfil de hardware do G15 (ver :mod:`lara_nlp.hardware_profile`).

Requires:
    GPU CUDA recomendada — RTX 3050 Laptop (~4 GB visíveis ao CUDA) partilhada
    com navegação/visão/manipulação/TTS/STT. Se CUDA indisponível, carrega em
    CPU. Em OOM durante ``generate``, retenta com menos tokens e devolve erro
    no serviço (não move o modelo 4-bit para CPU — incompatível com Unsloth).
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

from lara_interfaces.srv import InterpretCommand

from lara_nlp.entity_extraction import (
    build_compound_plans,
    complete_perception_slots,
    fix_person_location_fields,
    load_vocabulary,
    split_compound_command,
)
from lara_nlp.hardware_profile import MAX_SEQ_LENGTH, apply_hardware_limits
from lara_nlp.intent_refinement import refine_intent
from lara_nlp.pipeline_trace import emit_trace, new_trace_id, trace_enabled
from lara_nlp.prompt import (
    build_prompt,
    extract_json_block,
    set_world_context,
    split_response,
    truncate_inputs_keep_suffix,
)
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

#: Nome do serviço ROS 2 de interpretação.
INTERPRET_SERVICE = "/lara_nlp/interpret"


class LaraInterpretationNode(Node):
    """Nó de inferência: LLM local + servidor de serviço InterpretCommand.

    Attributes:
        model_name: Caminho do diretório de pesos do modelo.
        model: Modelo carregado pelo Unsloth.
        tokenizer: Tokenizer associado ao modelo.
        _srv: Servidor do serviço ``/lara_nlp/interpret``.
    """

    def __init__(self) -> None:
        super().__init__('lara_interpretation_node')

        # Orçamento de VRAM/CPU do G15 (partilhado com visão/nav/TTS/STT).
        apply_hardware_limits()

        workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
        model_override = os.environ.get("LARA_MODEL_PATH", "").strip()
        default_v3 = workspace / "models" / "lara_lora_v3"
        default_model = (
            default_v3
            if (default_v3 / "adapter_config.json").is_file()
            else workspace / "models" / "lara_lora_v2"
        )
        self.model_name = model_override or str(default_model)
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
                max_seq_length=MAX_SEQ_LENGTH,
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
            f"max_seq_length={MAX_SEQ_LENGTH}, "
            f"max_new_tokens={LARA_MAX_NEW_TOKENS}. Pronto para inferência!"
        )

        self._srv = self.create_service(
            InterpretCommand, INTERPRET_SERVICE, self.handle_interpret)
        self.get_logger().info(
            f"LARA: serviço {INTERPRET_SERVICE} ativo (cliente/servidor)."
        )

    def handle_interpret(
        self,
        request: InterpretCommand.Request,
        response: InterpretCommand.Response,
    ) -> InterpretCommand.Response:
        """Interpreta ``request.command`` e preenche a resposta do serviço.

        Args:
            request: Pedido com o comando em linguagem natural.
            response: Resposta a preencher (``plan_json`` / ``success`` /
                ``error_message``).

        Returns:
            A mesma ``response`` preenchida.
        """
        command = request.command
        self.get_logger().info(f"Recebido comando (serviço): '{command}'")
        trace_id = new_trace_id() if trace_enabled() else None
        emit_trace(
            self,
            "A_receive",
            entrada=command,
            saida="received",
            ok=True,
            trace_id=trace_id,
        )

        full_prompt = build_prompt(command)
        # Reserva espaço para a geração dentro de max_seq_length; corta o
        # *início* do prompt se necessário para não perder a instrução.
        max_input_tokens = max(256, MAX_SEQ_LENGTH - LARA_MAX_NEW_TOKENS)

        def _generate(max_new_tokens: int):
            raw = self.tokenizer([full_prompt], return_tensors="pt")
            n_tok = int(raw["input_ids"].shape[-1])
            if n_tok > max_input_tokens:
                self.get_logger().warning(
                    f"LARA: prompt com {n_tok} tokens > orçamento "
                    f"{max_input_tokens}; truncando prefixo "
                    "(mantém ### Instrução / ### Resposta)."
                )
            clipped = truncate_inputs_keep_suffix(raw, max_input_tokens)
            inputs = {
                key: value.to(self.device) if hasattr(value, "to") else value
                for key, value in clipped.items()
            }
            return self.model.generate(
                **inputs,
                max_new_tokens=max_new_tokens,
                do_sample=False,
                use_cache=True,
                eos_token_id=self.tokenizer.eos_token_id,
                pad_token_id=self.tokenizer.pad_token_id,
            )

        try:
            outputs = _generate(LARA_MAX_NEW_TOKENS)
        except torch.cuda.OutOfMemoryError:
            # Modelo 4-bit Unsloth não migra bem para CPU; retenta na GPU com
            # menos tokens após limpar o cache. Se falhar, responde erro sem
            # derrubar o nó (respawn do launch não resolve VRAM).
            retry_tokens = max(32, min(64, LARA_MAX_NEW_TOKENS // 2))
            self.get_logger().error(
                "LARA: OOM na GPU durante inferência. Limpando cache e "
                f"retentando com max_new_tokens={retry_tokens} "
                f"(max_seq_length={MAX_SEQ_LENGTH})."
            )
            torch.cuda.empty_cache()
            try:
                outputs = _generate(retry_tokens)
            except Exception as exc:  # noqa: BLE001 — devolver erro ao cliente
                self.get_logger().error(
                    f"LARA: inferência falhou após OOM: {exc}"
                )
                response.success = False
                response.plan_json = ""
                response.error_message = (
                    "OOM na GPU ao gerar. Reduza LARA_MAX_SEQ_LENGTH "
                    f"(atual={MAX_SEQ_LENGTH}) ou feche outros consumidores "
                    f"de VRAM. Detalhe: {exc}"
                )
                return response
        raw_response = self.tokenizer.batch_decode(outputs)[0]

        emit_trace(
            self,
            "B_LLM",
            entrada=command,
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
                    command, classify_intent, self._vocab)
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
            refined, rule = refine_intent(command, intent_llm, strict_plan)
            strict_plan["intent"] = refined
            strict_plan["intent_llm_raw"] = intent_llm

            if rule is not None:
                self.get_logger().info(
                    f"Refinamento simbólico: {intent_llm} -> {refined} "
                    f"(regra '{rule}')."
                )

            # Fallback simbólico no plano (simples ou primário de composto).
            # O LoRA costuma classificar o intent e deixar slots null.
            llm_raw = strict_plan.get("intent_llm_raw")
            if is_compound_plan(strict_plan):
                parts = split_compound_command(command)
                subs = [
                    sub for sub in (strict_plan.get("plans") or [])
                    if isinstance(sub, dict)
                ]
                filled_subs = []
                all_sub_rules: list = []
                for idx, sub in enumerate(subs):
                    part_text = parts[idx] if idx < len(parts) else command
                    filled, sub_rules = complete_perception_slots(
                        part_text, sub, self._vocab)
                    filled_subs.append(filled)
                    all_sub_rules.extend(sub_rules)
                if filled_subs:
                    strict_plan = {
                        **filled_subs[0],
                        "plans": filled_subs,
                    }
                    if llm_raw is not None:
                        strict_plan["intent_llm_raw"] = llm_raw
                if all_sub_rules:
                    self.get_logger().info(
                        f"Slots completados (sub-planos): {all_sub_rules}."
                    )
            else:
                strict_plan, slot_rules = complete_perception_slots(
                    command, strict_plan, self._vocab)
                if slot_rules:
                    self.get_logger().info(
                        f"Slots completados: {slot_rules}."
                    )

            emit_trace(
                self,
                "C_grounding",
                entrada={"raw": raw_data, "block": json_block},
                saida=strict_plan,
                ok=True,
                trace_id=trace_id,
            )

            plan_str = json.dumps(strict_plan, ensure_ascii=False)
            response.plan_json = plan_str
            response.success = True
            response.error_message = ""

            emit_trace(
                self,
                "D_plano_json",
                entrada=plan_str,
                saida=f"responded {INTERPRET_SERVICE}",
                ok=True,
                trace_id=trace_id,
            )

            self.get_logger().info(
                f"Plano estrito respondido (intent={strict_plan['intent']})."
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
            response.plan_json = ""
            response.success = False
            response.error_message = str(e)

        return response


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
