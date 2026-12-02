"""Lógica pura do orquestrador (Validation Gate, KB, construtores de BT).

Extraída do nó ROS para poder ser testada sem ``rclpy``. O
``yasmin_orchestrator_node`` reexporta estes símbolos e só acrescenta
pub/sub e o ciclo de vida do nó.
"""
from __future__ import annotations

import json
import os
import re
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional, Set, Tuple

from lara_nlp.entity_extraction import fix_person_location_fields
from lara_nlp.schema import (
    OPERATOR_TOKEN,
    canonicalize_intent,
    coerce_strict_params,
    extract_intent_source,
    flatten_parameters,
)


# ---------------------------------------------------------------------------
# Sprint 2 — Validation Gate: campos obrigatórios por intent.
# ---------------------------------------------------------------------------

#: Regras de completude por intent canônico.
#:
#: * ``all_of`` -> todos os campos listados devem estar presentes (não None).
#: * ``any_of`` -> pelo menos um dos campos listados deve estar presente.
#:
#: Falha em qualquer regra é HARD: o orquestrador rejeita o plano.
_REQUIRED_FIELDS_BY_INTENT: Dict[str, Dict[str, Tuple[str, ...]]] = {
    "NAVIGATE":        {"any_of": ("destination_location", "source_location")},
    "BRING":           {"all_of": ("target_object",)},
    "ESCORT":          {"all_of": ("target_person",)},
    "FIND":            {"any_of": ("target_object", "target_person")},
    "GRASP":           {"all_of": ("target_object",)},
    "COUNT":           {"any_of": ("target_object", "target_person")},
    "ANSWER_QUESTION": {"all_of": ("target_person",)},
    "REPORT_INFO":     {"any_of": ("target_object", "target_person")},
    "INTERACT":        {},
}


def _validate_completeness(
    intent: str, params: Dict[str, Optional[str]]
) -> List[Dict[str, Any]]:
    """Valida campos obrigatórios para o intent canônico recebido.

    Args:
        intent: Intent canônico (já normalizado).
        params: Dicionário com as 4 chaves estritas.

    Returns:
        Lista (possivelmente vazia) de violações estruturadas, cada uma com
        ``{"rule": "all_of"|"any_of", "fields": [...], "missing": [...]}``.
    """
    spec = _REQUIRED_FIELDS_BY_INTENT.get(intent, {})
    violations: List[Dict[str, Any]] = []

    all_of = spec.get("all_of", ())
    missing_all = [f for f in all_of if not params.get(f)]
    if missing_all:
        violations.append({
            "rule": "all_of",
            "fields": list(all_of),
            "missing": missing_all,
        })

    any_of = spec.get("any_of", ())
    if any_of and not any(params.get(f) for f in any_of):
        violations.append({
            "rule": "any_of",
            "fields": list(any_of),
            "missing": list(any_of),
        })

    return violations


def _validate_semantic(
    params: Dict[str, Optional[str]],
    kb: Optional[Dict[str, Set[str]]],
) -> List[Dict[str, Any]]:
    """Avisos quando entidades parecem no campo errado (SOFT)."""
    if kb is None:
        return []
    warnings: List[Dict[str, Any]] = []
    dest = params.get("destination_location")
    if dest and dest != OPERATOR_TOKEN:
        norm = _normalize_for_kb(dest)
        if norm in kb.get("people", set()) and norm not in kb.get("rooms", set()):
            if norm not in kb.get("locations", set()):
                warnings.append({
                    "rule": "person_in_destination",
                    "field": "destination_location",
                    "value": dest,
                    "hint": "use target_person for people names",
                })
    return warnings

_KB_ENV = os.environ.get("LARA_KB_VALIDATION", "false").strip().lower()
KB_VALIDATION_ENABLED = _KB_ENV in ("1", "true", "yes", "on")

#: Path opcional onde estão os Markdown da arena. Default segue o layout do
#: CommandGenerator clonado pelo entrypoint.sh.
_DEFAULT_KB_BASE = (
    Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
    / "src" / "lara_nlp" / "CommandGenerator" / "data"
)


def _normalize_for_kb(value: Optional[str]) -> Optional[str]:
    """Normalização agressiva para comparar com o vocabulário KB."""
    if value is None:
        return None
    return re.sub(r"[^a-z0-9 ]+", "", value.lower()).strip() or None


def _load_competition_kb(
    base: Path = _DEFAULT_KB_BASE,
) -> Optional[Dict[str, Set[str]]]:
    """Carrega o vocabulário GPSR (people/rooms/locations/objects).

    Returns:
        Dicionário ``{"people": set, "rooms": set, "locations": set,
        "objects": set}`` quando todos os arquivos existem, ou ``None`` se
        algum arquivo está ausente (KB cai automaticamente em "off").
    """
    files = {
        "people":    base / "names" / "names.md",
        "rooms":     base / "maps" / "room_names.md",
        "locations": base / "maps" / "location_names.md",
        "objects":   base / "objects" / "objects.md",
    }
    if not all(p.is_file() for p in files.values()):
        return None

    def _read(p: Path) -> str:
        return p.read_text(encoding="utf-8", errors="ignore")

    people_raw = re.findall(r"\|\s*([A-Za-z]+)\s*\|", _read(files["people"]))
    people = {_normalize_for_kb(n) for n in people_raw[1:]}

    rooms_raw = re.findall(
        r"\|\s*([A-Za-z]+(?:\s+[A-Za-z]+)*)\s*\|", _read(files["rooms"]))
    rooms = {_normalize_for_kb(r) for r in rooms_raw[1:]}

    loc_pairs = re.findall(
        r"\|\s*([0-9]+)\s*\|\s*([A-Za-z,\s, \(,\)]+)\|", _read(files["locations"])
    )
    locations = {
        _normalize_for_kb(b.replace("(p)", "")) for _, b in loc_pairs
    }

    obj_raw = re.findall(r"\|\s*(\w+)\s*\|", _read(files["objects"]))
    objects = {
        _normalize_for_kb(o.replace("_", " "))
        for o in obj_raw if o != "Objectname"
    }

    kb = {
        "people": {x for x in people if x},
        "rooms": {x for x in rooms if x},
        "locations": {x for x in locations if x},
        "objects": {x for x in objects if x},
    }
    return kb


def _validate_kb(
    params: Dict[str, Optional[str]],
    kb: Optional[Dict[str, Set[str]]],
) -> List[Dict[str, Any]]:
    """Confronta entidades com o vocabulário KB; gera avisos SOFT.

    O pronome ``operator`` e o valor ``unknown`` são sempre aceitos
    (são contratos internos do pipeline, não entidades de arena).

    Returns:
        Lista de warnings ``{"field": ..., "value": ..., "kb_category": ...}``.
        Vazia se a KB está desabilitada/ausente ou se tudo bate.
    """
    if kb is None:
        return []

    warnings: List[Dict[str, Any]] = []
    checks = [
        ("source_location",
         lambda v: v in kb["locations"] or v in kb["rooms"],
         "locations|rooms"),
        ("destination_location",
         lambda v: v in kb["locations"] or v in kb["rooms"],
         "locations|rooms"),
        ("target_person", lambda v: v in kb["people"], "people"),
        ("target_object", lambda v: v in kb["objects"], "objects"),
    ]
    for field, predicate, category in checks:
        raw = params.get(field)
        if not raw:
            continue
        if raw == OPERATOR_TOKEN:
            continue
        norm = _normalize_for_kb(raw)
        if norm is None or norm == "unknown":
            continue
        if not predicate(norm):
            warnings.append({
                "field": field,
                "value": raw,
                "kb_category": category,
            })
    return warnings


# ---------------------------------------------------------------------------
# Pipeline E–H (parsing e snapshot).
# ---------------------------------------------------------------------------

def _stage_e_parse(raw: str) -> Tuple[Optional[Dict[str, Any]], Optional[str]]:
    """Decodifica o JSON do plano (bloco E)."""
    try:
        return json.loads(raw), None
    except json.JSONDecodeError as e:
        return None, str(e)


def _stage_f_extract(
    plan: Dict[str, Any],
    kb: Optional[Dict[str, Set[str]]] = None,
) -> Dict[str, Any]:
    """Extrai intent canônico e parâmetros estritos do plano (bloco F)."""
    people = kb.get("people", set()) if kb else set()
    plans_raw = plan.get("plans")
    if isinstance(plans_raw, list) and len(plans_raw) > 1:
        extracted: List[Dict[str, Any]] = []
        for sub in plans_raw:
            if not isinstance(sub, dict):
                continue
            flat = flatten_parameters(sub)
            params = coerce_strict_params(flat)
            if people:
                params = fix_person_location_fields(params, people)
            extracted.append({
                "intent": canonicalize_intent(extract_intent_source(flat)),
                "parameters": params,
            })
        if extracted:
            primary = extracted[0]
            return {
                "intent": primary["intent"],
                "parameters": primary["parameters"],
                "plans": extracted,
            }

    flat = flatten_parameters(plan)
    params = coerce_strict_params(flat)
    if people:
        params = fix_person_location_fields(params, people)
    return {
        "intent": canonicalize_intent(extract_intent_source(flat)),
        "parameters": params,
    }


def _stage_g_kb_stub(f_out: Dict[str, Any]) -> Dict[str, Any]:
    """Define placeholder de consulta à base de conhecimento (bloco G)."""
    return {
        "kb_hit": True,
        "notes": "stub até integração com KB real",
        "intent": f_out.get("intent", ""),
    }


def _stage_h_blackboard(
    plan: Dict[str, Any],
    f_out: Dict[str, Any],
    kb: Dict[str, Any],
) -> Dict[str, Any]:
    """Monta snapshot de blackboard de alto nível (bloco H)."""
    return {
        "mission": plan,
        "params": f_out.get("parameters", {}),
        "intent": f_out.get("intent", ""),
        "kb": kb,
    }


# ---------------------------------------------------------------------------
# Construção da Behavior Tree (bloco I) – um handler estrito por intent.
# ---------------------------------------------------------------------------

_UNKNOWN_TOKEN = "unknown"


def _action(name: str, **params: Any) -> Dict[str, Any]:
    """Constrói um nó ``ACTION`` com apenas parâmetros não-nulos."""
    return {
        "type": "ACTION",
        "name": name,
        "params": {k: v for k, v in params.items() if v is not None},
    }


def _build_navigate(p: Dict[str, Optional[str]]) -> List[Dict[str, Any]]:
    """``NAVIGATE``: vai ao destino (ou à origem, se não houver destino)."""
    target = p["destination_location"] or p["source_location"] or _UNKNOWN_TOKEN
    return [_action("NAVIGATE", location=target)]


def _build_bring(p: Dict[str, Optional[str]]) -> List[Dict[str, Any]]:
    """``BRING``: NAVIGATE(source)? -> GRASP -> entrega (pessoa ou local)."""
    children: List[Dict[str, Any]] = []
    if p["source_location"]:
        children.append(_action("NAVIGATE", location=p["source_location"]))
    children.append(
        _action("GRASP", object=p["target_object"] or _UNKNOWN_TOKEN)
    )
    if p["target_person"]:
        if p["destination_location"]:
            children.append(
                _action("NAVIGATE", location=p["destination_location"])
            )
        children.append(_action("VISION_SEARCH", target=p["target_person"]))
        children.append(_action("DELIVER", target=p["target_person"]))
    else:
        final_dest = p["destination_location"] or OPERATOR_TOKEN
        children.append(_action("NAVIGATE", location=final_dest))
    return children


def _build_escort(p: Dict[str, Optional[str]]) -> List[Dict[str, Any]]:
    """``ESCORT``: NAVIGATE(source) -> VISION_SEARCH(person) -> FOLLOW(person, destination)."""
    children: List[Dict[str, Any]] = []
    if p["source_location"]:
        children.append(_action("NAVIGATE", location=p["source_location"]))
    person = p["target_person"] or _UNKNOWN_TOKEN
    children.append(_action("VISION_SEARCH", target=person))
    children.append(
        _action("FOLLOW", target=person, destination=p["destination_location"])
    )
    return children


def _search_place(p: Dict[str, Optional[str]]) -> Optional[str]:
    """Local onde procurar/contar: a origem ou, na falta dela, o destino.

    Em "go to the kitchen and find Samuel" o LLM costuma pôr o cômodo em
    ``destination_location``; sem este fallback o robô procuraria parado.
    """
    place = p["source_location"] or p["destination_location"]
    return None if place == OPERATOR_TOKEN else place


def _build_find(p: Dict[str, Optional[str]]) -> List[Dict[str, Any]]:
    """``FIND``: NAVIGATE(local)? -> VISION_SEARCH(person/object)."""
    children: List[Dict[str, Any]] = []
    place = _search_place(p)
    if place:
        children.append(_action("NAVIGATE", location=place))
    search = _action(
        "VISION_SEARCH",
        target=p["target_person"],
        object=p["target_object"],
    )
    if not search["params"]:
        search["params"]["target"] = _UNKNOWN_TOKEN
    children.append(search)
    return children


def _build_grasp(p: Dict[str, Optional[str]]) -> List[Dict[str, Any]]:
    """``GRASP``: NAVIGATE(source)? -> GRASP(object)."""
    children: List[Dict[str, Any]] = []
    if p["source_location"]:
        children.append(_action("NAVIGATE", location=p["source_location"]))
    children.append(
        _action("GRASP", object=p["target_object"] or _UNKNOWN_TOKEN)
    )
    return children


def _build_interact(p: Dict[str, Optional[str]]) -> List[Dict[str, Any]]:
    """``INTERACT``: NAVIGATE(source)? -> INTERACT(target_person, target_object)."""
    children: List[Dict[str, Any]] = []
    if p["source_location"]:
        children.append(_action("NAVIGATE", location=p["source_location"]))
    interact = _action(
        "INTERACT",
        target=p["target_person"],
        object=p["target_object"],
    )
    if not interact["params"]:
        interact["params"]["target"] = OPERATOR_TOKEN
    children.append(interact)
    return children


def _build_count(p: Dict[str, Optional[str]]) -> List[Dict[str, Any]]:
    """``COUNT``: NAVIGATE(local)? -> COUNT_ENTITIES -> SPEAK_RESULT.

    O nó final é o que diferencia este intent de um ``FIND``: sem ele o robô
    contaria em silêncio e o operador jamais receberia a resposta.
    """
    children: List[Dict[str, Any]] = []
    place = _search_place(p)
    if place:
        children.append(_action("NAVIGATE", location=place))
    count = _action(
        "COUNT_ENTITIES",
        target=p["target_person"],
        object=p["target_object"],
    )
    if not count["params"]:
        count["params"]["object"] = _UNKNOWN_TOKEN
    children.append(count)
    children.append(_action("SPEAK_RESULT", destination=OPERATOR_TOKEN))
    return children


def _build_answer_question(p: Dict[str, Optional[str]]) -> List[Dict[str, Any]]:
    """``ANSWER_QUESTION``: NAVIGATE? -> VISION_SEARCH -> ANSWER_QUESTION."""
    children: List[Dict[str, Any]] = []
    if p["source_location"]:
        children.append(_action("NAVIGATE", location=p["source_location"]))
    person = p["target_person"] or _UNKNOWN_TOKEN
    children.append(_action("VISION_SEARCH", target=person))
    children.append(_action("ANSWER_QUESTION", target=person))
    return children


def _build_report_info(p: Dict[str, Optional[str]]) -> List[Dict[str, Any]]:
    """``REPORT_INFO``: NAVIGATE? -> VISION_SEARCH? -> SPEAK_INFO.

    A busca visual só entra quando há uma entidade a inspecionar; pedidos
    como "say what day is today" não dependem de percepção.
    """
    children: List[Dict[str, Any]] = []
    if p["source_location"]:
        children.append(_action("NAVIGATE", location=p["source_location"]))

    if p["target_person"] or p["target_object"]:
        children.append(_action(
            "VISION_SEARCH",
            target=p["target_person"],
            object=p["target_object"],
        ))

    children.append(_action(
        "SPEAK_INFO",
        target=p["target_person"],
        object=p["target_object"],
        destination=OPERATOR_TOKEN,
    ))
    return children


#: Dispatch estrito: cada intent canônico tem exatamente um construtor.
_INTENT_BUILDERS: Dict[
    str, Callable[[Dict[str, Optional[str]]], List[Dict[str, Any]]]
] = {
    "NAVIGATE": _build_navigate,
    "BRING": _build_bring,
    "ESCORT": _build_escort,
    "FIND": _build_find,
    "GRASP": _build_grasp,
    "COUNT": _build_count,
    "ANSWER_QUESTION": _build_answer_question,
    "REPORT_INFO": _build_report_info,
    "INTERACT": _build_interact,
}


def _build_bt_json(intent: str, params: Dict[str, Any]) -> Dict[str, Any]:
    """Constrói a Behavior Tree para um intent canônico e parâmetros estritos.

    Args:
        intent: Um valor de :data:`ALLOWED_INTENTS`. Se não bater, recai em
            ``INTERACT`` como fallback seguro.
        params: Dicionário possivelmente vindo do estágio F. É renormalizado
            internamente para garantir presença das 4 chaves estritas e
            substituição de pronomes nas chaves de localização.

    Returns:
        Um nó ``ACTION`` único se a árvore tiver só um filho; caso contrário,
        um nó ``SEQUENCE`` envolvendo os filhos. O formato é o mesmo
        consumido por ``lara_nlp.core.agente_bt.montar_arvore_recursiva``.
    """
    canonical_intent = canonicalize_intent(intent)
    strict_params = coerce_strict_params(
        params if isinstance(params, dict) else {})

    builder = _INTENT_BUILDERS.get(canonical_intent, _build_interact)
    children = builder(strict_params)

    if len(children) == 1:
        return children[0]
    return {"type": "SEQUENCE", "children": children}


def build_bt_json(
    intent: str,
    params: Dict[str, Any],
    f_out: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Constrói BT para plano simples ou composto (``plans`` em ``f_out``)."""
    sub_plans = (f_out or {}).get("plans")
    if isinstance(sub_plans, list) and len(sub_plans) > 1:
        roots = [
            _build_bt_json(sp["intent"], sp["parameters"])
            for sp in sub_plans
        ]
        return {"type": "SEQUENCE", "children": roots}
    return _build_bt_json(intent, params)
