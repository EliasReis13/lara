#!/usr/bin/env python3
"""Métricas de acurácia do plano estruturado contra um gabarito.

O avaliador antigo comparava apenas um token de intent, o que ignorava as
quatro entidades e não distinguia "acertou a ação mas errou o cômodo" de um
acerto completo. Este módulo pontua o plano campo a campo:

* **intent** — igualdade exata do rótulo canônico;
* **slots** — precisão, revocação e F1 sobre as quatro chaves de entidade;
* **exact match** — todas as cinco chaves simultaneamente corretas.

Como a entrada real contém ruído de ASR/digitação, cada comparação de
entidade tem duas variantes: *estrita* (igualdade após normalização) e
*tolerante* (similaridade de sequência acima de :data:`FUZZY_THRESHOLD`).
Reportar as duas evita tanto superestimar o modelo quanto penalizá-lo por
uma letra trocada.
"""
from __future__ import annotations

import re
from difflib import SequenceMatcher
from typing import Any, Dict, Iterable, List, Optional

from lara_nlp.schema import ENTITY_KEYS

#: Similaridade mínima para considerar duas entidades equivalentes no modo
#: tolerante. Absorve plural ("snack"/"snacks") e troca de um caractere.
FUZZY_THRESHOLD = 0.85

_NON_ALNUM = re.compile(r"[^a-z0-9 ]+")
_SPACES = re.compile(r"\s+")


def normalize_entity(value: Any) -> str:
    """Reduz uma entidade à forma comparável (minúscula, sem pontuação)."""
    if value is None:
        return ""
    text = _NON_ALNUM.sub(" ", str(value).strip().lower())
    return _SPACES.sub(" ", text).strip()


def slot_match(expected: Any, generated: Any, tolerant: bool = False) -> bool:
    """Indica se duas entidades são equivalentes.

    Args:
        expected: Valor do gabarito.
        generated: Valor produzido pelo pipeline.
        tolerant: Se ``True``, aceita similaridade acima de
            :data:`FUZZY_THRESHOLD` em vez de igualdade exata.

    Returns:
        ``True`` quando ambos são vazios ou quando os textos normalizados
        correspondem sob o critério escolhido.
    """
    exp, gen = normalize_entity(expected), normalize_entity(generated)
    if not exp and not gen:
        return True
    if not exp or not gen:
        return False
    if exp == gen:
        return True
    if not tolerant:
        return False
    return SequenceMatcher(None, exp, gen).ratio() >= FUZZY_THRESHOLD


def _f1(tp: int, fp: int, fn: int) -> Dict[str, float]:
    """Calcula precisão, revocação e F1 a partir da matriz de confusão."""
    if tp == 0 and fp == 0 and fn == 0:
        # Nada esperado e nada previsto: acerto trivial, não indefinição.
        return {"precision": 1.0, "recall": 1.0, "f1": 1.0}
    precision = tp / (tp + fp) if (tp + fp) else 0.0
    recall = tp / (tp + fn) if (tp + fn) else 0.0
    denom = 2 * tp + fp + fn
    return {
        "precision": round(precision, 4),
        "recall": round(recall, 4),
        "f1": round((2 * tp / denom) if denom else 0.0, 4),
    }


def score_plan(
    expected: Optional[Dict[str, Any]],
    generated: Optional[Dict[str, Any]],
    tolerant: bool = False,
) -> Dict[str, Any]:
    """Pontua um plano gerado contra o gabarito.

    Args:
        expected: Plano de referência com as cinco chaves estritas. Vazio ou
            ``None`` indica ausência de gabarito.
        generated: Plano produzido pelo pipeline, ou ``None`` se a inferência
            falhou.
        tolerant: Repassado a :func:`slot_match`.

    Returns:
        Dicionário com ``has_gabarito``, ``intent_match``, ``intent_esperado``,
        ``intent_obtido``, contagens ``slot_tp``/``slot_fp``/``slot_fn``,
        ``slot_precision``/``slot_recall``/``slot_f1``, ``exact_match`` e
        ``slots_errados`` (lista de chaves divergentes).
    """
    if not expected or not isinstance(expected, dict):
        return {
            "has_gabarito": 0,
            "intent_match": 0,
            "intent_esperado": "",
            "intent_obtido": (generated or {}).get("intent", ""),
            "slot_tp": 0, "slot_fp": 0, "slot_fn": 0,
            "slot_precision": 0.0, "slot_recall": 0.0, "slot_f1": 0.0,
            "exact_match": 0,
            "slots_errados": "",
        }

    gen = generated if isinstance(generated, dict) else {}
    intent_esperado = str(expected.get("intent", "")).strip()
    intent_obtido = str(gen.get("intent", "")).strip()
    intent_match = int(
        bool(intent_esperado) and intent_esperado == intent_obtido)

    tp = fp = fn = 0
    errados: List[str] = []
    for key in ENTITY_KEYS:
        exp_v, gen_v = expected.get(key), gen.get(key)
        has_exp = bool(normalize_entity(exp_v))
        has_gen = bool(normalize_entity(gen_v))
        if slot_match(exp_v, gen_v, tolerant):
            tp += int(has_exp)
            continue
        errados.append(key)
        fp += int(has_gen)
        fn += int(has_exp)

    scores = _f1(tp, fp, fn)
    return {
        "has_gabarito": 1,
        "intent_match": intent_match,
        "intent_esperado": intent_esperado,
        "intent_obtido": intent_obtido,
        "slot_tp": tp, "slot_fp": fp, "slot_fn": fn,
        "slot_precision": scores["precision"],
        "slot_recall": scores["recall"],
        "slot_f1": scores["f1"],
        "exact_match": int(intent_match == 1 and not errados),
        "slots_errados": ",".join(errados),
    }


def aggregate(rows: Iterable[Dict[str, Any]]) -> Dict[str, Any]:
    """Consolida as linhas pontuadas por :func:`score_plan`.

    A F1 agregada é micro-média (soma das contagens antes da divisão), que é
    a leitura correta quando os planos têm números diferentes de entidades.

    Args:
        rows: Linhas contendo ao menos as chaves produzidas por
            :func:`score_plan`.

    Returns:
        Dicionário com totais, acurácia de intent, F1 micro e taxa de
        *exact match*. Apenas linhas com gabarito entram no cálculo.
    """
    scored = [r for r in rows if r.get("has_gabarito")]
    total = len(scored)
    if not total:
        return {
            "total": 0, "intent_accuracy": 0.0, "exact_match_rate": 0.0,
            "slot_precision": 0.0, "slot_recall": 0.0, "slot_f1": 0.0,
        }

    tp = sum(int(r.get("slot_tp", 0)) for r in scored)
    fp = sum(int(r.get("slot_fp", 0)) for r in scored)
    fn = sum(int(r.get("slot_fn", 0)) for r in scored)
    micro = _f1(tp, fp, fn)

    return {
        "total": total,
        "intent_accuracy": round(
            sum(int(r.get("intent_match", 0)) for r in scored) / total, 4),
        "exact_match_rate": round(
            sum(int(r.get("exact_match", 0)) for r in scored) / total, 4),
        "slot_precision": micro["precision"],
        "slot_recall": micro["recall"],
        "slot_f1": micro["f1"],
        "slot_tp": tp, "slot_fp": fp, "slot_fn": fn,
    }
