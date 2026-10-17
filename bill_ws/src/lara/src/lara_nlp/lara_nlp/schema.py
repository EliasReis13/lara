#!/usr/bin/env python3
"""Contrato estrito compartilhado pelos nós do pipeline LARA.

Fonte única de verdade do schema JSON trocado entre o produtor
(``lara_interpretation_node``) e o consumidor (``yasmin_orchestrator_node``).

O plano publicado em ``/plano_json`` tem sempre exatamente estas cinco chaves:

.. code-block:: json

    {
      "intent": "ESCORT",
      "source_location": "kitchen",
      "destination_location": "bedroom",
      "target_person": "John",
      "target_object": null
    }

``intent`` pertence ao conjunto fechado :data:`ALLOWED_INTENTS`; cada chave de
entidade é uma string não vazia ou ``None`` (nunca omitida). Essa normalização
elimina *Entity Pollution* (a mesma entidade repetida sob nomes diferentes) e
*Priority Inversion* (origem e destino trocados) na geração da Behavior Tree.
"""
from __future__ import annotations

from typing import Any, Dict, Optional, Tuple

# ---------------------------------------------------------------------------
# Conjunto fechado de intents canônicos.
# ---------------------------------------------------------------------------

#: Intents de deslocamento e manipulação física.
_ACTION_INTENTS: Tuple[str, ...] = (
    "NAVIGATE",
    "BRING",
    "ESCORT",
    "FIND",
    "GRASP",
)

#: Intents de resposta ao operador. Comandos GPSR do tipo "Tell me how many..."
#: ou "Answer the quiz of..." exigem que o robô *reporte* algo; sem estes
#: intents eles colapsavam em ``FIND`` e a resposta nunca era emitida.
_ANSWER_INTENTS: Tuple[str, ...] = (
    "COUNT",
    "ANSWER_QUESTION",
    "REPORT_INFO",
)

#: Conjunto fechado aceito no campo ``intent``.
ALLOWED_INTENTS: Tuple[str, ...] = _ACTION_INTENTS + _ANSWER_INTENTS + (
    "INTERACT",
)

#: Intents que representam pedido de informação ao robô.
ANSWER_INTENTS: frozenset = frozenset(_ANSWER_INTENTS)

#: Intent usado quando nada mais é reconhecível.
DEFAULT_INTENT = "INTERACT"

#: Chaves do JSON publicado, nesta ordem (legibilidade dos logs).
STRICT_KEYS: Tuple[str, ...] = (
    "intent",
    "source_location",
    "destination_location",
    "target_person",
    "target_object",
)

#: Subconjunto de :data:`STRICT_KEYS` que carrega entidades da arena.
ENTITY_KEYS: Tuple[str, ...] = STRICT_KEYS[1:]

#: Pronomes (e variantes) que se referem ao operador humano.
OPERATOR_PRONOUNS = {
    "me", "my", "myself", "i", "self",
    "us", "we", "our",
    "you", "your",
    "them", "they", "their",
    "him", "his", "her", "hers",
    "operator", "user",
}

#: Valor canônico para o qual todo pronome de operador é reduzido.
OPERATOR_TOKEN = "operator"

#: Strings tratadas como ausência de valor.
#:
#: ``"unknown"`` está incluído deliberadamente: o prompt manda o LLM emitir
#: ``null`` para entidades ausentes, e ``"unknown"`` é apenas a variante
#: textual disso. Manter os dois nós divergindo nesse ponto fazia o
#: Validation Gate rejeitar planos que o interpretador julgara completos.
NULL_LIKE = {
    "", "null", "none", "nan", "n/a", "na", "undefined", "unknown",
}

#: Variantes de intent (do LLM ou de produtores legados) -> enum canônico.
INTENT_ALIASES: Dict[str, str] = {
    # NAVIGATE -----------------------------------------------------------
    "navigate": "NAVIGATE", "navigate_to": "NAVIGATE", "go": "NAVIGATE",
    "go_to": "NAVIGATE", "move": "NAVIGATE", "move_to": "NAVIGATE",
    "drive": "NAVIGATE", "drive_to": "NAVIGATE", "reach": "NAVIGATE",
    # BRING --------------------------------------------------------------
    "bring": "BRING", "deliver": "BRING", "give": "BRING",
    "hand_over": "BRING", "fetch_and_deliver": "BRING",
    "navigate_and_retrieve": "BRING", "retrieve_and_deliver": "BRING",
    "put": "BRING", "place": "BRING", "transport": "BRING",
    # ESCORT -------------------------------------------------------------
    "escort": "ESCORT", "follow": "ESCORT", "guide": "ESCORT",
    "accompany": "ESCORT", "lead": "ESCORT", "take_person": "ESCORT",
    # FIND ---------------------------------------------------------------
    "find": "FIND", "search": "FIND", "search_for": "FIND",
    "locate": "FIND", "look_for": "FIND", "identify": "FIND",
    "see": "FIND", "detect": "FIND", "meet": "FIND",
    # GRASP --------------------------------------------------------------
    "grasp": "GRASP", "get": "GRASP", "take": "GRASP", "fetch": "GRASP",
    "pick": "GRASP", "pick_up": "GRASP", "grab": "GRASP", "hold": "GRASP",
    # COUNT --------------------------------------------------------------
    "count": "COUNT", "how_many": "COUNT", "count_objects": "COUNT",
    "count_people": "COUNT", "count_persons": "COUNT", "tally": "COUNT",
    "enumerate": "COUNT",
    # ANSWER_QUESTION ----------------------------------------------------
    "answer_question": "ANSWER_QUESTION", "answer": "ANSWER_QUESTION",
    "answer_quiz": "ANSWER_QUESTION", "quiz": "ANSWER_QUESTION",
    "respond": "ANSWER_QUESTION", "reply": "ANSWER_QUESTION",
    # REPORT_INFO --------------------------------------------------------
    "report_info": "REPORT_INFO", "report": "REPORT_INFO",
    "tell": "REPORT_INFO", "say": "REPORT_INFO", "describe": "REPORT_INFO",
    "inform": "REPORT_INFO", "state": "REPORT_INFO", "tell_me": "REPORT_INFO",
    # INTERACT -----------------------------------------------------------
    "interact": "INTERACT", "speak": "INTERACT", "ask": "INTERACT",
    "greet": "INTERACT", "introduce": "INTERACT", "salute": "INTERACT",
}

#: Chaves usadas por modelos antigos -> chave estrita.
KEY_ALIASES: Dict[str, str] = {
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

#: Chaves onde o LLM costuma depositar o intent.
_INTENT_SOURCE_KEYS: Tuple[str, ...] = ("intent", "task", "command", "action")


# ---------------------------------------------------------------------------
# Normalização defensiva. Todas as funções são idempotentes sobre entradas
# já normalizadas, de modo que produtor e consumidor podem aplicá-las em
# sequência sem efeito colateral.
# ---------------------------------------------------------------------------

def normalize_scalar(value: Any) -> Optional[str]:
    """Converte ``value`` numa string aparada ou ``None``.

    Args:
        value: Valor cru vindo do LLM (string, lista, dict, número, ``None``).

    Returns:
        ``None`` se o valor for ausente ou *null-like*; caso contrário, a
        string aparada. Listas são unidas com ``", "`` e dicionários são
        reduzidos pelo primeiro campo identificador disponível.
    """
    if value is None:
        return None
    if isinstance(value, list):
        items = [s for s in (normalize_scalar(v) for v in value) if s]
        return ", ".join(items) if items else None
    if isinstance(value, dict):
        for key in ("name", "value", "label", "id"):
            if key in value:
                return normalize_scalar(value[key])
        return None
    text = str(value).strip()
    if text.lower() in NULL_LIKE:
        return None
    return text


def normalize_location(value: Any) -> Optional[str]:
    """Igual a :func:`normalize_scalar`, mas reduz pronomes a ``operator``.

    Args:
        value: Valor cru de ``source_location`` ou ``destination_location``.

    Returns:
        ``"operator"`` quando o valor é um pronome de :data:`OPERATOR_PRONOUNS`,
        senão o resultado de :func:`normalize_scalar`.
    """
    scalar = normalize_scalar(value)
    if scalar is None:
        return None
    if scalar.lower() in OPERATOR_PRONOUNS:
        return OPERATOR_TOKEN
    return scalar


def canonicalize_intent(value: Any) -> str:
    """Mapeia ``value`` para um intent de :data:`ALLOWED_INTENTS`.

    Args:
        value: Rótulo cru do intent, em qualquer capitalização ou separador.

    Returns:
        Um intent canônico; :data:`DEFAULT_INTENT` quando nada é reconhecido.
    """
    raw = normalize_scalar(value)
    if raw is None:
        return DEFAULT_INTENT
    key = raw.strip().lower().replace("-", "_").replace(" ", "_")
    if key.upper() in ALLOWED_INTENTS:
        return key.upper()
    return INTENT_ALIASES.get(key, DEFAULT_INTENT)


def flatten_parameters(plan: Dict[str, Any]) -> Dict[str, Any]:
    """Sobe as chaves de um sub-dicionário ``parameters`` para o topo.

    Chaves já presentes no nível superior têm precedência.

    Args:
        plan: Plano possivelmente aninhado.

    Returns:
        Cópia achatada do plano.
    """
    flat: Dict[str, Any] = dict(plan)
    nested = plan.get("parameters")
    if isinstance(nested, dict):
        for key, value in nested.items():
            flat.setdefault(key, value)
    return flat


def extract_intent_source(plan: Dict[str, Any]) -> Any:
    """Retorna o primeiro valor de intent presente em ``plan``.

    Args:
        plan: Plano achatado.

    Returns:
        O valor cru do intent, ou ``None`` se nenhuma chave conhecida existir.
    """
    for key in _INTENT_SOURCE_KEYS:
        value = plan.get(key)
        if value is not None:
            return value
    return None


def coerce_strict_params(plan: Dict[str, Any]) -> Dict[str, Optional[str]]:
    """Extrai as quatro entidades do plano, tolerando aliases legados.

    Chaves estritas explícitas têm precedência sobre aliases; entre aliases
    concorrentes que apontam para a mesma chave canônica, o primeiro valor
    não-nulo vence. É assim que *Entity Pollution* é contida quando o LLM
    repete a mesma entidade sob nomes diferentes.

    Args:
        plan: Plano cru ou já estrito (a função é idempotente).

    Returns:
        Dicionário com exatamente as chaves :data:`ENTITY_KEYS`, cada uma
        string não vazia ou ``None``.
    """
    flat = flatten_parameters(plan)
    canonical: Dict[str, Any] = {key: flat.get(key) for key in ENTITY_KEYS}

    for key, value in flat.items():
        alias = KEY_ALIASES.get(str(key).strip().lower())
        if alias and normalize_scalar(canonical.get(alias)) is None:
            canonical[alias] = value

    return {
        "source_location": normalize_location(canonical["source_location"]),
        "destination_location": normalize_location(
            canonical["destination_location"]
        ),
        "target_person": normalize_scalar(canonical["target_person"]),
        "target_object": normalize_scalar(canonical["target_object"]),
    }


def empty_plan() -> Dict[str, Any]:
    """Retorna um plano estrito totalmente vazio com o intent default."""
    return {
        "intent": DEFAULT_INTENT,
        "source_location": None,
        "destination_location": None,
        "target_person": None,
        "target_object": None,
    }


def to_strict_plan(raw: Any) -> Dict[str, Any]:
    """Coage qualquer objeto produzido pelo LLM ao schema estrito.

    O LoRA ainda emite variações legadas (``task``, ``parameters``,
    ``destination_room``). Esta função garante que o JSON publicado contenha
    apenas as cinco chaves do contrato, ou um envelope ``plans`` com lista
    de planos estritos.

    Args:
        raw: Objeto decodificado da saída do LLM (idealmente um ``dict``).

    Returns:
        Dicionário com as chaves :data:`STRICT_KEYS`, ou com ``plans`` mais
        o plano primário (primeiro sub-plano) nas chaves estritas.
    """
    if not isinstance(raw, dict):
        return empty_plan()

    plans_raw = raw.get("plans")
    if isinstance(plans_raw, list) and len(plans_raw) > 1:
        plans = [to_strict_plan(p) for p in plans_raw if isinstance(p, dict)]
        if len(plans) > 1:
            primary = plans[0]
            out = {key: primary[key] for key in STRICT_KEYS}
            out["plans"] = plans
            return out

    flat = flatten_parameters(raw)
    plan = coerce_strict_params(flat)
    plan["intent"] = canonicalize_intent(extract_intent_source(flat))
    return {key: plan[key] for key in STRICT_KEYS}


def is_compound_plan(plan: Dict[str, Any]) -> bool:
    """Indica se ``plan`` carrega múltiplos sub-planos em ``plans``."""
    plans = plan.get("plans")
    return isinstance(plans, list) and len(plans) > 1
