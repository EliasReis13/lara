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

Onde ``intent`` é uma das categorias canônicas
(``NAVIGATE``, ``BRING``, ``ESCORT``, ``FIND``, ``GRASP``, ``INTERACT``) e cada
chave de entidade é uma string ou ``null`` (nunca omitida). Esta normalização
elimina *Entity Pollution* e *Priority Inversion* na geração da Behavior Tree.

Environment:
    LARA_WORKSPACE: Raiz do workspace (default: ``/root/lara``). Pesos em
        ``{LARA_WORKSPACE}/models/lara_lora_v2``.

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
from typing import Any, Dict, Optional

import rclpy
import torch
from rclpy.node import Node

from std_msgs.msg import String

from lara_nlp.pipeline_trace import emit_trace, new_trace_id, trace_enabled

from unsloth import FastLanguageModel

warnings.filterwarnings("ignore", category=FutureWarning)
logging.getLogger("transformers.modeling_attn_mask_utils").setLevel(logging.ERROR)


# ---------------------------------------------------------------------------
# Strict schema definition (single source of truth shared com o orquestrador).
# ---------------------------------------------------------------------------

#: Conjunto fechado de intents canônicos aceitos no campo ``intent``.
ALLOWED_INTENTS = (
    "NAVIGATE",
    "BRING",
    "ESCORT",
    "FIND",
    "GRASP",
    "INTERACT",
)

#: Chaves obrigatórias do JSON publicado (nessa ordem, para legibilidade).
STRICT_KEYS = (
    "intent",
    "source_location",
    "destination_location",
    "target_person",
    "target_object",
)

#: Pronomes (e variantes) que se referem ao operador humano.
OPERATOR_PRONOUNS = {
    "me", "my", "myself", "i", "self",
    "us", "we", "our",
    "you", "your",
    "them", "they", "their",
    "him", "his", "her", "hers",
    "operator", "user",
}

#: Strings que devem ser tratadas como ``null``.
_NULL_LIKE = {"", "null", "none", "nan", "n/a", "na", "undefined"}

#: Mapeia *variantes* legadas do intent para o enum canônico.
_INTENT_ALIASES: Dict[str, str] = {
    # NAVIGATE -----------------------------------------------------------------
    "navigate": "NAVIGATE", "navigate_to": "NAVIGATE", "go": "NAVIGATE",
    "go_to": "NAVIGATE", "move": "NAVIGATE", "move_to": "NAVIGATE",
    "drive": "NAVIGATE", "drive_to": "NAVIGATE",
    # BRING --------------------------------------------------------------------
    "bring": "BRING", "deliver": "BRING", "give": "BRING",
    "hand_over": "BRING", "fetch_and_deliver": "BRING",
    "navigate_and_retrieve": "BRING", "retrieve_and_deliver": "BRING",
    # ESCORT -------------------------------------------------------------------
    "escort": "ESCORT", "follow": "ESCORT", "guide": "ESCORT",
    "accompany": "ESCORT", "lead": "ESCORT", "take_person": "ESCORT",
    # FIND ---------------------------------------------------------------------
    "find": "FIND", "search": "FIND", "search_for": "FIND",
    "locate": "FIND", "look_for": "FIND", "identify": "FIND",
    "see": "FIND", "detect": "FIND",
    # GRASP --------------------------------------------------------------------
    "grasp": "GRASP", "get": "GRASP", "take": "GRASP", "fetch": "GRASP",
    "pick": "GRASP", "pick_up": "GRASP", "grab": "GRASP", "hold": "GRASP",
    # INTERACT -----------------------------------------------------------------
    "interact": "INTERACT", "speak": "INTERACT", "say": "INTERACT",
    "tell": "INTERACT", "answer": "INTERACT", "ask": "INTERACT",
    "count": "INTERACT", "greet": "INTERACT", "introduce": "INTERACT",
    "salute": "INTERACT", "describe": "INTERACT",
}

#: Alias de chaves usadas por modelos antigos -> chave estrita.
_KEY_ALIASES: Dict[str, str] = {
    # target_object
    "object": "target_object", "item": "target_object",
    "entity": "target_object", "object_type": "target_object",
    "item_type": "target_object", "what": "target_object",
    "target_object": "target_object",
    # target_person
    "person": "target_person", "target": "target_person",
    "name": "target_person", "recipient": "target_person",
    "who": "target_person", "target_person": "target_person",
    # source_location
    "source": "source_location", "from": "source_location",
    "origin": "source_location", "location": "source_location",
    "room": "source_location", "where": "source_location",
    "source_location": "source_location",
    # destination_location
    "destination": "destination_location", "to": "destination_location",
    "dest": "destination_location",
    "destination_room": "destination_location",
    "recipient_location": "destination_location",
    "destination_location": "destination_location",
}


# ---------------------------------------------------------------------------
# Prompt: instrui o LLM a obedecer o schema estrito.
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = (
    "Você é o módulo de interpretação semântica do robô LARA. "
    "Converta o comando em linguagem natural num único objeto JSON que obedece "
    "ESTRITAMENTE ao schema abaixo. NÃO escreva nada antes ou depois do JSON.\n"
    "\n"
    "Schema (todas as chaves são obrigatórias):\n"
    "  - \"intent\": uma das categorias EXATAMENTE neste conjunto fechado:\n"
    "      * \"NAVIGATE\"  -> ir até um local sem manipular objetos ou pessoas\n"
    "      * \"BRING\"     -> pegar um objeto e entregá-lo num destino\n"
    "      * \"ESCORT\"    -> acompanhar/guiar uma pessoa de um local a outro\n"
    "      * \"FIND\"      -> localizar visualmente uma pessoa/objeto, sem pegar\n"
    "      * \"GRASP\"     -> agarrar/segurar um objeto, sem necessariamente entregar\n"
    "      * \"INTERACT\"  -> falar, perguntar, contar, descrever, cumprimentar\n"
    "  - \"source_location\":      onde a ação começa (string) ou null\n"
    "  - \"destination_location\": onde a ação termina (string) ou null\n"
    "  - \"target_person\":        pessoa alvo (string) ou null\n"
    "  - \"target_object\":        objeto alvo (string) ou null\n"
    "\n"
    "Regras:\n"
    "  1. Use SEMPRE essas 5 chaves; entidades ausentes recebem null.\n"
    "  2. Pronomes que se referem ao operador (\"me\", \"my\", \"us\", \"them\")\n"
    "     em campos de localização devem ser escritos literalmente como \"operator\".\n"
    "  3. NÃO invente entidades que não estão no comando.\n"
    "  4. NÃO inclua listas de passos, comentários, action_sequence, etc.\n"
    "  5. Saída = exatamente um objeto JSON, sem texto adicional.\n"
)


# ---------------------------------------------------------------------------
# Parâmetros de geração do LLM (tunáveis via ambiente).
# ---------------------------------------------------------------------------

#: Tamanho máximo do JSON gerado. O schema estrito tem ~100 tokens; 160 dá
#: folga e corta a latência dos casos patológicos pela metade (vs 512).
LARA_MAX_NEW_TOKENS = int(os.environ.get("LARA_MAX_NEW_TOKENS", "160"))


# ---------------------------------------------------------------------------
# Normalização defensiva: coage qualquer dicionário ao schema estrito.
# ---------------------------------------------------------------------------

def _normalize_scalar(value: Any) -> Optional[str]:
    """Converte ``value`` em string normalizada ou ``None``.

    Args:
        value: Valor cru vindo do LLM (string, lista, None, número, etc.).

    Returns:
        ``None`` se o valor for ausente / *null-like*; caso contrário, uma
        string aparada. Listas são unidas com ``", "``.
    """
    if value is None:
        return None
    if isinstance(value, list):
        items = [s for s in (_normalize_scalar(v) for v in value) if s]
        return ", ".join(items) if items else None
    if isinstance(value, dict):
        # Aceita {"name": "kitchen"} ou similar; cai para string serializada.
        for k in ("name", "value", "label", "id"):
            if k in value:
                return _normalize_scalar(value[k])
        return None
    text = str(value).strip()
    if text.lower() in _NULL_LIKE:
        return None
    return text


def _normalize_location(value: Any) -> Optional[str]:
    """Igual a :func:`_normalize_scalar`, mas mapeia pronomes para ``operator``."""
    scalar = _normalize_scalar(value)
    if scalar is None:
        return None
    if scalar.lower() in OPERATOR_PRONOUNS:
        return "operator"
    return scalar


def _canonicalize_intent(value: Any) -> str:
    """Mapeia ``value`` para um intent canônico (default: ``"INTERACT"``)."""
    raw = _normalize_scalar(value)
    if raw is None:
        return "INTERACT"
    key = raw.strip().lower().replace("-", "_").replace(" ", "_")
    if key in ALLOWED_INTENTS or key.upper() in ALLOWED_INTENTS:
        return key.upper()
    return _INTENT_ALIASES.get(key, "INTERACT")


def _collect_aliased_values(raw: Dict[str, Any]) -> Dict[str, Any]:
    """Coleta valores de chaves aliadas (ex.: ``object`` -> ``target_object``).

    Mantém a primeira ocorrência não-nula por chave canônica para evitar
    sobrescrita inconsistente quando o LLM repete a mesma entidade sob nomes
    diferentes (*Entity Pollution*).
    """
    collected: Dict[str, Any] = {}
    for key, value in raw.items():
        canonical = _KEY_ALIASES.get(str(key).strip().lower())
        if canonical is None or canonical in collected:
            continue
        if value is not None:
            collected[canonical] = value
    return collected


def _normalize_to_strict_schema(raw: Any) -> Dict[str, Any]:
    """Coage qualquer dicionário produzido pelo LLM ao schema estrito.

    O modelo (LoRA fine-tunado) ainda pode produzir variações legadas
    (``task``, ``parameters``, ``destination_room``, etc.). Esta função
    garante que o JSON publicado em ``/plano_json`` SEMPRE contenha apenas
    as 5 chaves do contrato com o orquestrador.

    Args:
        raw: Objeto decodificado da saída do LLM (idealmente um ``dict``).

    Returns:
        Dicionário com exatamente as chaves :data:`STRICT_KEYS`.
    """
    if not isinstance(raw, dict):
        return {
            "intent": "INTERACT",
            "source_location": None,
            "destination_location": None,
            "target_person": None,
            "target_object": None,
        }

    # Achata um eventual sub-dict "parameters" no topo, sem sobrescrever
    # chaves já presentes no nível superior.
    flat: Dict[str, Any] = dict(raw)
    nested = raw.get("parameters")
    if isinstance(nested, dict):
        for k, v in nested.items():
            flat.setdefault(k, v)

    aliased = _collect_aliased_values(flat)

    intent_source = (
        flat.get("intent")
        or flat.get("task")
        or flat.get("command")
        or flat.get("action")
    )

    return {
        "intent": _canonicalize_intent(intent_source),
        "source_location": _normalize_location(aliased.get("source_location")),
        "destination_location": _normalize_location(
            aliased.get("destination_location")
        ),
        "target_person": _normalize_scalar(aliased.get("target_person")),
        "target_object": _normalize_scalar(aliased.get("target_object")),
    }


def _extract_json_block(text: str) -> Optional[str]:
    """Recorta o primeiro objeto JSON balanceado de ``text``.

    Mais robusto que ``raw_decode`` no início do snippet quando o modelo
    emite caracteres indesejados antes do ``{``.

    Returns:
        A substring do objeto JSON balanceado, ou ``None`` se nada bater.
    """
    start = text.find("{")
    if start < 0:
        return None
    depth = 0
    in_string = False
    escape = False
    for i in range(start, len(text)):
        ch = text[i]
        if in_string:
            if escape:
                escape = False
            elif ch == "\\":
                escape = True
            elif ch == '"':
                in_string = False
            continue
        if ch == '"':
            in_string = True
        elif ch == "{":
            depth += 1
        elif ch == "}":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    return None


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

        full_prompt = (
            f"{SYSTEM_PROMPT}\n\n### Instrução:\n{msg.data}\n\n### Resposta:\n"
        )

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
            marker = "### Resposta:\n"
            start_index = raw_response.find(marker)
            if start_index >= 0:
                start_index += len(marker)
                json_snippet = raw_response[start_index:].strip()
            else:
                json_snippet = raw_response.strip()

            json_block = _extract_json_block(json_snippet)
            if json_block is None:
                raise ValueError("Nenhum bloco JSON balanceado na saída do LLM.")

            raw_data = json.loads(json_block)
            strict_plan = _normalize_to_strict_schema(raw_data)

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
