#!/usr/bin/env python3
"""Extração heurística de entidades GPSR e suporte a comandos compostos.

Usado pelo gerador de dataset (supervisão fraca), normalização no
orquestrador e fallback simbólico quando o LLM omite slots.
"""
from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple

from lara_nlp.schema import OPERATOR_TOKEN, to_strict_plan

#: Conectores que separam sub-comandos em instruções GPSR (EN-US).
_COMPOUND_SPLIT_RE = re.compile(
    r"\s+(?:and\s+then|then|,?\s*then)\s+",
    re.IGNORECASE,
)

_FROM_TO_RE = re.compile(
    r"\bfrom\s+(?:the\s+)?(.+?)\s+to\s+(?:the\s+)?(.+?)(?:\s*[,.]|$)",
    re.IGNORECASE,
)

_IN_AT_RE = re.compile(
    r"\b(?:in|at)\s+(?:the\s+)?([a-z][a-z0-9\s-]+?)"
    r"(?=\s+(?:and|then|who|wearing|are|is|with|&|$))",
    re.IGNORECASE,
)

_GIVE_TO_RE = re.compile(
    r"\b(?:give|bring|deliver|hand)\s+(?:it\s+)?to\s+(\w+)",
    re.IGNORECASE,
)

_TO_PERSON_IN_RE = re.compile(
    r"\bto\s+(\w+)\s+in\s+(?:the\s+)?(.+?)(?:\s*[,.]|$)",
    re.IGNORECASE,
)

_FOLLOW_PERSON_RE = re.compile(
    r"\bfollow\s+(\w+)\s+from\b",
    re.IGNORECASE,
)

_MEET_IN_RE = re.compile(
    r"\bmeet\s+(\w+)\s+(?:in|at)\s+(?:the\s+)?(.+?)(?:\s*[,.]|$)",
    re.IGNORECASE,
)

_BRING_ME_RE = re.compile(
    r"\b(?:bring|give)\s+me\s+(?:a|an)?\s*([\w]+)",
    re.IGNORECASE,
)

_FROM_SOURCE_RE = re.compile(
    r"\bfrom\s+(?:the\s+)?(.+?)(?:\s+and|\s+then|\s+to\s+|$)",
    re.IGNORECASE,
)


def _workspace() -> Path:
    import os
    env = os.environ.get("LARA_WORKSPACE", "").strip()
    if env:
        return Path(env).resolve()
    return Path(__file__).resolve().parents[3]


def _normalize_match(text: str) -> str:
    return re.sub(r"[^a-z0-9 ]+", " ", text.lower()).strip()


def load_vocabulary(workspace: Optional[Path] = None) -> Dict[str, Set[str]]:
    """Carrega vocabulário da arena a partir dos Markdown locais."""
    from lara_nlp.robocup_competition_context import build_competition_context

    root = workspace or _workspace()
    data = root / "src" / "lara_nlp" / "data"
    ctx = build_competition_context(
        names_file=str(data / "names" / "names.md"),
        rooms_file=str(data / "maps" / "room_names.md"),
        locations_file=str(data / "maps" / "location_names.md"),
        objects_file=str(data / "objects" / "objects.md"),
    )
    people = {_normalize_match(n) for n in ctx.get("names", [])}
    rooms = {_normalize_match(r) for r in ctx.get("rooms", [])}
    locations = {_normalize_match(l) for l in ctx.get("locations", [])}
    objects = {_normalize_match(o) for o in ctx.get("objects", [])}
    cats_pl = {_normalize_match(c) for c in ctx.get("categories_plural", [])}
    cats_sg = {_normalize_match(c) for c in ctx.get("categories_singular", [])}
    categories = cats_pl | cats_sg
    cats_canonical = {
        _normalize_match(c): c for c in ctx.get("categories_plural", [])
    }
    for c in ctx.get("categories_singular", []):
        cats_canonical[_normalize_match(c)] = c
    return {
        "people": {x for x in people if x},
        "rooms": {x for x in rooms if x},
        "locations": {x for x in locations if x},
        "objects": {x for x in objects if x},
        "categories": {x for x in categories if x},
        "people_canonical": {
            _normalize_match(n): n for n in ctx.get("names", [])
        },
        "rooms_canonical": {
            _normalize_match(r): r for r in ctx.get("rooms", [])
        },
        "locations_canonical": {
            _normalize_match(l): l for l in ctx.get("locations", [])
        },
        "objects_canonical": {
            _normalize_match(o): o for o in ctx.get("objects", [])
        },
        "categories_canonical": cats_canonical,
    }


def split_compound_command(command: str) -> List[str]:
    """Divide um comando composto GPSR em sub-instruções."""
    parts = _COMPOUND_SPLIT_RE.split(command.strip())
    return [p.strip() for p in parts if p.strip()]


def _find_phrase(text: str, candidates: Dict[str, str]) -> Optional[str]:
    """Encontra a frase candidata mais longa presente em ``text``."""
    norm_text = _normalize_match(text)
    best: Optional[str] = None
    best_len = 0
    for norm, canonical in candidates.items():
        if norm and norm in norm_text and len(norm) > best_len:
            best = canonical
            best_len = len(norm)
    return best


def _resolve_location(
    phrase: str,
    vocab: Dict[str, Set[str]],
    canonical_rooms: Dict[str, str],
    canonical_locations: Dict[str, str],
) -> Optional[str]:
    norm = _normalize_match(phrase)
    if norm in vocab["rooms"]:
        return canonical_rooms.get(norm, phrase.strip())
    if norm in vocab["locations"]:
        return canonical_locations.get(norm, phrase.strip())
    combined = {**canonical_rooms, **canonical_locations}
    return _find_phrase(phrase, combined) or phrase.strip()


def extract_entities(
    command: str,
    vocab: Optional[Dict[str, Set[str]]] = None,
) -> Dict[str, Optional[str]]:
    """Extrai slots heurísticos de um comando GPSR em inglês."""
    if vocab is None:
        vocab = load_vocabulary()

    rooms_c = vocab.get("rooms_canonical", {})
    locs_c = vocab.get("locations_canonical", {})
    objs_c = vocab.get("objects_canonical", {})
    people_c = vocab.get("people_canonical", {})

    source: Optional[str] = None
    destination: Optional[str] = None
    person: Optional[str] = None
    obj: Optional[str] = None

    m = _FROM_TO_RE.search(command)
    if m:
        source = _resolve_location(m.group(1), vocab, rooms_c, locs_c)
        destination = _resolve_location(m.group(2), vocab, rooms_c, locs_c)

    m = _FOLLOW_PERSON_RE.search(command)
    if m:
        norm = _normalize_match(m.group(1))
        person = people_c.get(norm, m.group(1))

    m = _MEET_IN_RE.search(command)
    if m:
        norm = _normalize_match(m.group(1))
        person = people_c.get(norm, m.group(1))
        if not source:
            source = _resolve_location(m.group(2), vocab, rooms_c, locs_c)

    m = _TO_PERSON_IN_RE.search(command)
    if m:
        norm = _normalize_match(m.group(1))
        person = people_c.get(norm, m.group(1))
        if not destination:
            destination = _resolve_location(m.group(2), vocab, rooms_c, locs_c)

    m = _GIVE_TO_RE.search(command)
    if m:
        norm = _normalize_match(m.group(1))
        if norm in vocab["people"]:
            person = people_c.get(norm, m.group(1))

    if not source:
        m = _FROM_SOURCE_RE.search(command)
        if m:
            source = _resolve_location(m.group(1), vocab, rooms_c, locs_c)

    if not source:
        m = _IN_AT_RE.search(command)
        if m:
            source = _resolve_location(m.group(1), vocab, rooms_c, locs_c)

    obj_candidates = {**objs_c}
    for cat_norm, cat in vocab.get("categories_canonical", {}).items():
        obj_candidates[cat_norm] = cat
    found_obj = _find_phrase(command, obj_candidates)
    if found_obj:
        obj = found_obj

    m = _BRING_ME_RE.search(command)
    if m and not obj:
        word = m.group(1)
        norm = _normalize_match(word)
        obj = objs_c.get(norm, word)

    if re.search(r"\b(?:bring|give)\s+me\b", command, re.I):
        if not destination:
            destination = OPERATOR_TOKEN

    return {
        "source_location": source,
        "destination_location": destination,
        "target_person": person,
        "target_object": obj,
    }


def fix_person_location_fields(
    params: Dict[str, Optional[str]],
    people: Set[str],
) -> Dict[str, Optional[str]]:
    """Move nome de pessoa de ``destination_location`` a ``target_person``."""
    dest = params.get("destination_location")
    if not dest or dest == OPERATOR_TOKEN:
        return params
    norm = _normalize_match(dest)
    if norm in people and not params.get("target_person"):
        params = dict(params)
        params["target_person"] = params["destination_location"]
        params["destination_location"] = None
    return params


#: Intents de percepção cujo alvo/local a camada simbólica pode completar.
PERCEPTION_INTENTS = frozenset({"FIND", "COUNT", "REPORT_INFO"})

#: Intents físicos cujos slots obrigatórios também podem ser completados
#: a partir do texto do comando quando o LLM os deixa ``null``.
PHYSICAL_SLOT_INTENTS = frozenset({"ESCORT", "GRASP", "BRING", "ANSWER_QUESTION"})

#: Alvo genérico "tudo o que estiver visível" ("identify the items").
GENERIC_OBJECTS_TOKEN = "objects"
#: Alvo genérico de pessoas ("how many people are there").
PEOPLE_TOKEN = "people"
#: Pessoa genérica para ESCORT/ANSWER sem nome próprio ("the person pointing").
PERSON_TOKEN = "person"

_GENERIC_OBJECT_WORDS = frozenset({
    "item", "items", "object", "objects", "thing", "things",
    "everything", "stuff",
})
_PERSON_WORDS = frozenset({
    "people", "person", "persons", "someone", "anyone", "everyone",
})


def _object_candidates(vocab: Dict[str, Set[str]]) -> Dict[str, str]:
    """Mapa normalizado → canónico de objetos + categorias GPSR."""
    candidates = dict(vocab.get("objects_canonical", {}))
    for cat_norm, cat in vocab.get("categories_canonical", {}).items():
        candidates[cat_norm] = cat
    return candidates


def _fill_locations_from_entities(
    out: Dict[str, Any],
    entities: Dict[str, Optional[str]],
    rules: List[str],
) -> None:
    """Copia locais de ``entities`` para slots ainda nulos em ``out``."""
    if not out.get("source_location") and entities.get("source_location"):
        out["source_location"] = entities["source_location"]
        rules.append("source_from_command")
    if not out.get("destination_location") and entities.get("destination_location"):
        out["destination_location"] = entities["destination_location"]
        rules.append("destination_from_entities")


def _complete_escort_slots(
    command: str,
    out: Dict[str, Any],
    vocab: Dict[str, Set[str]],
) -> List[str]:
    """Preenche ``target_person`` / locais em ESCORT a partir do comando."""
    rules: List[str] = []
    entities = extract_entities(command, vocab)
    _fill_locations_from_entities(out, entities, rules)

    if out.get("target_person"):
        return rules

    if entities.get("target_person"):
        out["target_person"] = entities["target_person"]
        rules.append("escort_person_from_command")
        return rules

    person = _find_phrase(command, vocab.get("people_canonical", {}))
    if person:
        out["target_person"] = person
        rules.append("escort_person_from_command")
        return rules

    words = set(_normalize_match(command).split())
    if words & _PERSON_WORDS:
        out["target_person"] = PERSON_TOKEN
        rules.append("escort_generic_person")
    return rules


def _complete_object_intent_slots(
    command: str,
    out: Dict[str, Any],
    vocab: Dict[str, Set[str]],
    rule_prefix: str,
) -> List[str]:
    """Preenche ``target_object`` / locais para GRASP ou BRING."""
    rules: List[str] = []
    entities = extract_entities(command, vocab)
    _fill_locations_from_entities(out, entities, rules)

    if out.get("target_object"):
        return rules

    if entities.get("target_object"):
        out["target_object"] = entities["target_object"]
        rules.append(f"{rule_prefix}_object_from_command")
        return rules

    found = _find_phrase(command, _object_candidates(vocab))
    if found:
        out["target_object"] = found
        rules.append(f"{rule_prefix}_object_from_command")
    return rules


def _complete_answer_question_slots(
    command: str,
    out: Dict[str, Any],
    vocab: Dict[str, Set[str]],
) -> List[str]:
    """Preenche ``target_person`` em ANSWER_QUESTION a partir do comando."""
    rules: List[str] = []
    entities = extract_entities(command, vocab)
    _fill_locations_from_entities(out, entities, rules)

    if out.get("target_person"):
        return rules

    if entities.get("target_person"):
        out["target_person"] = entities["target_person"]
        rules.append("answer_person_from_command")
        return rules

    person = _find_phrase(command, vocab.get("people_canonical", {}))
    if person:
        out["target_person"] = person
        rules.append("answer_person_from_command")
        return rules

    words = set(_normalize_match(command).split())
    if words & _PERSON_WORDS:
        out["target_person"] = PERSON_TOKEN
        rules.append("answer_generic_person")
    return rules


def complete_perception_slots(
    command: str,
    plan: Dict[str, Any],
    vocab: Optional[Dict[str, Set[str]]] = None,
) -> Tuple[Dict[str, Any], List[str]]:
    """Completa slots omitidos pelo LLM a partir do texto do comando.

    Cobre intents de percepção (FIND/COUNT/REPORT_INFO), NAVIGATE e
    intents físicos (ESCORT/GRASP/BRING/ANSWER_QUESTION). Cada correção
    só usa evidência lexical do próprio comando — nunca inventa entidades
    fora do vocabulário GPSR ou de tokens genéricos explícitos.

    Em NAVIGATE só o destino é completado ("go to the bedroom" às vezes
    volta sem local nenhum).

    Returns:
        ``(plano, regras_aplicadas)``; o plano original não é alterado.
    """
    if vocab is None:
        vocab = load_vocabulary()

    intent = plan.get("intent")
    if intent == "NAVIGATE":
        if plan.get("source_location") or plan.get("destination_location"):
            return plan, []
        place = _place_from_command(command, vocab)
        if not place:
            # Último recurso: extract_entities (from/to, in/at).
            entities = extract_entities(command, vocab)
            place = (
                entities.get("destination_location")
                or entities.get("source_location")
            )
            if not place:
                return plan, []
            return (
                {**plan, "destination_location": place},
                ["destination_from_entities"],
            )
        return {**plan, "destination_location": place}, ["destination_from_command"]

    if intent == "ESCORT":
        out = dict(plan)
        rules = _complete_escort_slots(command, out, vocab)
        return (out, rules) if rules else (plan, [])

    if intent == "GRASP":
        out = dict(plan)
        rules = _complete_object_intent_slots(command, out, vocab, "grasp")
        return (out, rules) if rules else (plan, [])

    if intent == "BRING":
        out = dict(plan)
        rules = _complete_object_intent_slots(command, out, vocab, "bring")
        return (out, rules) if rules else (plan, [])

    if intent == "ANSWER_QUESTION":
        out = dict(plan)
        rules = _complete_answer_question_slots(command, out, vocab)
        return (out, rules) if rules else (plan, [])

    if intent not in PERCEPTION_INTENTS:
        return plan, []

    out = dict(plan)
    rules: List[str] = []
    norm_cmd = _normalize_match(command)
    words = set(norm_cmd.split())

    # Nome próprio / objeto concreto omitidos pelo LLM.
    if not out.get("target_person") and not out.get("target_object"):
        entities = extract_entities(command, vocab)
        if entities.get("target_person"):
            out["target_person"] = entities["target_person"]
            rules.append("person_from_command")
        elif entities.get("target_object"):
            out["target_object"] = entities["target_object"]
            rules.append("object_from_command")
        else:
            person = _find_phrase(command, vocab.get("people_canonical", {}))
            if person:
                out["target_person"] = person
                rules.append("person_from_command")
            else:
                found_obj = _find_phrase(command, _object_candidates(vocab))
                if found_obj:
                    out["target_object"] = found_obj
                    rules.append("object_from_command")

    obj = out.get("target_object")
    if obj:
        norm_obj = _normalize_match(obj)
        obj_words = norm_obj.split()
        if obj_words and obj_words[0] in _GENERIC_OBJECT_WORDS:
            out["target_object"] = GENERIC_OBJECTS_TOKEN
            rules.append("generic_object_phrase")
        elif words & _GENERIC_OBJECT_WORDS and norm_obj not in norm_cmd:
            out["target_object"] = GENERIC_OBJECTS_TOKEN
            rules.append("ungrounded_object")
    elif not out.get("target_person"):
        if words & _GENERIC_OBJECT_WORDS:
            out["target_object"] = GENERIC_OBJECTS_TOKEN
            rules.append("generic_object_target")
        elif words & _PERSON_WORDS:
            out["target_object"] = PEOPLE_TOKEN
            rules.append("people_target")

    if not out.get("source_location") and not out.get("destination_location"):
        place = _place_from_command(command, vocab)
        if place:
            out["source_location"] = place
            rules.append("location_from_command")
        else:
            entities = extract_entities(command, vocab)
            _fill_locations_from_entities(out, entities, rules)

    return (out, rules) if rules else (plan, [])


def _place_from_command(
    command: str,
    vocab: Optional[Dict[str, Set[str]]] = None,
) -> Optional[str]:
    """Local/cômodo mais longo citado no comando (rooms + locations)."""
    if vocab is None:
        vocab = load_vocabulary()
    places = {
        **vocab.get("rooms_canonical", {}),
        **vocab.get("locations_canonical", {}),
    }
    return _find_phrase(command, places)


def build_plan_from_command(
    command: str,
    intent: str,
    vocab: Optional[Dict[str, Set[str]]] = None,
) -> Dict[str, Any]:
    """Monta plano estrito combinando intent e extração heurística."""
    if vocab is None:
        vocab = load_vocabulary()
    entities = extract_entities(command, vocab)
    plan = to_strict_plan({"intent": intent, **entities})
    people = vocab.get("people", set())
    fixed = fix_person_location_fields(
        {k: plan[k] for k in entities},
        people,
    )
    plan.update(fixed)
    return plan


def build_compound_plans(
    command: str,
    classify_intent_fn: Any,
    vocab: Optional[Dict[str, Set[str]]] = None,
) -> Optional[List[Dict[str, Any]]]:
    """Gera lista de planos se o comando é composto; ``None`` se simples."""
    parts = split_compound_command(command)
    if len(parts) <= 1:
        return None
    if vocab is None:
        vocab = load_vocabulary()
    plans: List[Dict[str, Any]] = []
    for part in parts:
        intent = classify_intent_fn(part)
        plans.append(build_plan_from_command(part, intent, vocab))
    return plans
