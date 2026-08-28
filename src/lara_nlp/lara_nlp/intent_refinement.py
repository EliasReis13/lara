#!/usr/bin/env python3
"""Camada de refinamento simbólico do intent produzido pelo LLM.

O LoRA foi treinado sobre um conjunto de intents puramente físicos e, por
isso, colapsa todo pedido de informação ("Tell me how many...", "Answer the
quiz of...") em ``FIND``. O efeito prático é que o robô navega e procura, mas
nunca reporta a resposta ao operador.

Este módulo aplica um passo determinístico *depois* da inferência: usando
evidência lexical do comando original, ele **especializa** um intent genérico
num dos intents de resposta (:data:`lara_nlp.schema.ANSWER_INTENTS`). A
abordagem é híbrida (neuro-simbólica) e evita retreinar o modelo a cada
extensão da taxonomia.

Duas garantias sustentam a segurança do refinamento:

* apenas intents de :data:`REFINABLE_INTENTS` são candidatos — um ``ESCORT``
  ou ``BRING`` reconhecido pelo LLM jamais é sobrescrito;
* o destino é sempre um intent de resposta, nunca um intent físico, de modo
  que a camada não pode inventar manipulação que o LLM não previu.

Como a entrada real vem de ASR ou digitação, o casamento é aproximado: os
tokens do comando são comparados às palavras-chave por similaridade de
sequência, o que absorve erros do tipo ``answr`` / ``qiz`` / ``clening`` sem
depender de uma lista de erros conhecidos.

O intent bruto do LLM é preservado pelo nó de interpretação em
``intent_llm_raw``, o que permite medir por ablação quanto esta camada
contribui para a acurácia final.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any, Dict, FrozenSet, List, Optional, Tuple

from lara_nlp.schema import ANSWER_INTENTS

#: Intents genéricos que o refinamento tem permissão para especializar.
#:
#: ``FIND`` é o colapso observado na prática; ``INTERACT`` é o fallback do
#: normalizador quando o LLM emite um rótulo desconhecido.
REFINABLE_INTENTS = frozenset({"FIND", "INTERACT"})

#: Similaridade mínima para considerar que um token é uma palavra-chave.
#: Calibrado para aceitar uma troca/omissão de caractere sem confundir
#: palavras curtas distintas (``say``/``day`` ficam em 0.67, abaixo do corte).
FUZZY_THRESHOLD = 0.85

#: Tokens menores que isto exigem correspondência exata.
_MIN_FUZZY_LEN = 3

#: Substituições de *leetspeak* comuns em transcrições ruidosas.
_LEET = str.maketrans({"0": "o", "1": "i", "3": "e", "4": "a", "5": "s",
                       "@": "a"})

_NON_WORD = re.compile(r"[^a-z0-9]+")


def _tokenize(text: str) -> List[str]:
    """Reduz o comando a tokens minúsculos, sem pontuação nem *leetspeak*."""
    lowered = text.lower().translate(_LEET)
    return [t for t in _NON_WORD.split(lowered) if t]


def _matches(token: str, keyword: str) -> bool:
    """Indica se ``token`` corresponde a ``keyword``, tolerando ruído."""
    if token == keyword:
        return True
    if len(token) < _MIN_FUZZY_LEN or len(keyword) < _MIN_FUZZY_LEN:
        return False
    return SequenceMatcher(None, token, keyword).ratio() >= FUZZY_THRESHOLD


def _has_any(tokens: List[str], keywords: FrozenSet[str]) -> bool:
    """Indica se algum token corresponde a alguma palavra-chave."""
    return any(_matches(t, k) for t in tokens for k in keywords)


#: Vocabulários semânticos (não listas de erros de digitação).
_ASK_VERBS = frozenset({"answer", "respond", "reply"})
_QUESTION_NOUNS = frozenset({"quiz", "question", "questions"})
_TELL_VERBS = frozenset({"tell", "inform"})
_ADDRESSEES = frozenset({"me", "us", "him", "her", "them"})
_SAY_VERBS = frozenset({"say", "state", "report"})
_INTERROGATIVES = frozenset({"what", "which", "how", "where", "when"})

#: Regras ordenadas ``(nome, predicado, intent)``. A primeira que casar
#: vence, então as mais específicas vêm primeiro.
_RULES: Tuple[Tuple[str, Any, str], ...] = (
    (
        "answer_question",
        lambda tk: _has_any(tk, _ASK_VERBS) and _has_any(tk, _QUESTION_NOUNS),
        "ANSWER_QUESTION",
    ),
    (
        "how_many",
        lambda tk: _has_any(tk, frozenset({"how"}))
        and _has_any(tk, frozenset({"many"})),
        "COUNT",
    ),
    (
        "count_verb",
        lambda tk: _has_any(tk, frozenset({"count"})),
        "COUNT",
    ),
    (
        "tell_addressee",
        lambda tk: _has_any(tk, _TELL_VERBS) and _has_any(tk, _ADDRESSEES),
        "REPORT_INFO",
    ),
    (
        "say_interrogative",
        lambda tk: _has_any(tk, _SAY_VERBS)
        and _has_any(tk, _INTERROGATIVES | frozenset({"the"})),
        "REPORT_INFO",
    ),
    (
        "what_is_the",
        lambda tk: _has_any(tk, frozenset({"what"}))
        and _has_any(tk, frozenset({"is", "are"}))
        and _has_any(tk, frozenset({"the"})),
        "REPORT_INFO",
    ),
)


def refine_intent(
    raw_command: str,
    llm_intent: str,
    params: Optional[Dict[str, Any]] = None,
) -> Tuple[str, Optional[str]]:
    """Especializa o intent do LLM usando evidência lexical do comando.

    Args:
        raw_command: Texto original recebido em ``/comando_voz``.
        llm_intent: Intent canônico já produzido pelo LLM e normalizado.
        params: Entidades estritas do plano. Quando a regra aponta
            ``ANSWER_QUESTION`` mas nenhuma pessoa alvo foi extraída, o
            resultado é rebaixado a ``REPORT_INFO``: responder a um quiz
            pressupõe alguém que o formulou, e o rebaixamento mantém o plano
            executável em vez de deixá-lo ser barrado no Validation Gate.

    Returns:
        Tupla ``(intent_final, regra_aplicada)``. ``regra_aplicada`` é
        ``None`` quando o intent do LLM foi mantido sem alteração.
    """
    if llm_intent not in REFINABLE_INTENTS or not raw_command:
        return llm_intent, None

    tokens = _tokenize(raw_command)
    if not tokens:
        return llm_intent, None

    for name, predicate, target in _RULES:
        if not predicate(tokens):
            continue
        if target == "ANSWER_QUESTION" and not (params or {}).get(
                "target_person"):
            target = "REPORT_INFO"
        if target == llm_intent:
            return llm_intent, None
        return target, name

    return llm_intent, None


def explain_rules() -> List[Dict[str, str]]:
    """Descreve as regras ativas, na ordem de avaliação.

    Returns:
        Lista de ``{"regra": ..., "intent": ...}`` para documentação e
        relatórios de ablação.
    """
    return [
        {"regra": name, "intent": target} for name, _, target in _RULES
    ]


def is_answer_intent(intent: str) -> bool:
    """Indica se ``intent`` exige que o robô reporte algo ao operador."""
    return intent in ANSWER_INTENTS
