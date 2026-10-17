"""Testes leves do flatten de BT e grounding de locations (sem rclpy/GPU)."""
from typing import Any, Dict, List, Optional, Tuple

import pytest


def _flatten_actions(node: Dict[str, Any]) -> List[Dict[str, Any]]:
    if not isinstance(node, dict):
        return []
    tipo = str(node.get('type', '')).upper()
    if tipo == 'ACTION':
        return [node]
    if tipo in ('SEQUENCE', 'SELECTOR', 'PARALLEL'):
        out: List[Dict[str, Any]] = []
        for child in node.get('children', []) or []:
            out.extend(_flatten_actions(child))
        return out
    if tipo in ('RETRY', 'TIMEOUT'):
        child = node.get('child')
        return _flatten_actions(child) if isinstance(child, dict) else []
    return []


# Espelho mínimo das constantes/helpers de operator_command para teste de contrato.
_LOCATION_ALIASES: Dict[str, str] = {
    'kitchen': 'shelf cozinha',
    'living room': 'living_room',
    'table': 'table',
    'home': 'home',
}

_BILL_KEYS = {
    'home', 'shelf cozinha', 'living_room', 'table', 'mesa_nav', 'operator',
}
_FUZZY_LOCATION_THRESHOLD = 70


def _resolve_location(
    name: str,
    keys=None,
    aliases=None,
) -> Tuple[Optional[str], str]:
    keys = list(keys if keys is not None else _BILL_KEYS)
    aliases = aliases if aliases is not None else _LOCATION_ALIASES
    raw = (name or '').strip()
    if not raw:
        return None, 'empty location name'
    if raw in keys:
        return raw, 'exact'
    aliased = aliases.get(raw.lower())
    if aliased is not None:
        if aliased in keys:
            return aliased, f'alias:{raw.lower()}'
        return None, f'alias target missing: {aliased}'
    try:
        from thefuzz import process as fuzz_process
    except ImportError:
        return None, 'no match'
    match = fuzz_process.extractOne(raw, keys)
    if match is not None:
        candidate, score = match[0], int(match[1])
        if score >= _FUZZY_LOCATION_THRESHOLD:
            return candidate, f'fuzzy:{score}'
        return None, f'fuzzy too weak:{candidate}={score}'
    return None, 'no match'


def test_flatten_single_action():
    actions = _flatten_actions(
        {'type': 'ACTION', 'name': 'NAVIGATE', 'params': {'location': 'kitchen'}}
    )
    assert len(actions) == 1
    assert actions[0]['name'] == 'NAVIGATE'


def test_flatten_sequence():
    bt = {
        'type': 'SEQUENCE',
        'children': [
            {'type': 'ACTION', 'name': 'NAVIGATE', 'params': {'location': 'kitchen'}},
            {'type': 'ACTION', 'name': 'VISION_SEARCH', 'params': {'target': 'John'}},
            {'type': 'ACTION', 'name': 'GRASP', 'params': {'object': 'cup'}},
        ],
    }
    actions = _flatten_actions(bt)
    assert [a['name'] for a in actions] == ['NAVIGATE', 'VISION_SEARCH', 'GRASP']


def test_flatten_nested():
    bt = {
        'type': 'SEQUENCE',
        'children': [
            {
                'type': 'SEQUENCE',
                'children': [
                    {'type': 'ACTION', 'name': 'NAVIGATE', 'params': {}},
                ],
            },
            {'type': 'ACTION', 'name': 'SPEAK_INFO', 'params': {}},
        ],
    }
    assert [a['name'] for a in _flatten_actions(bt)] == ['NAVIGATE', 'SPEAK_INFO']


def test_resolve_exact():
    key, reason = _resolve_location('home')
    assert key == 'home'
    assert reason == 'exact'


def test_resolve_alias_kitchen():
    key, reason = _resolve_location('kitchen')
    assert key == 'shelf cozinha'
    assert reason.startswith('alias:')


def test_resolve_unknown_speaks_fallback():
    key, reason = _resolve_location('moon base alpha')
    assert key is None
    assert reason  # any rejection reason is fine; must not invent a key


def test_resolve_fuzzy_living_room_typo():
    pytest.importorskip('thefuzz')
    # "living_rom" is close to "living_room"
    key, reason = _resolve_location('living_rom')
    assert key == 'living_room'
    assert reason.startswith('fuzzy:')
