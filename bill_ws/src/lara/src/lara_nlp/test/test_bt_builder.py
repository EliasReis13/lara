# Copyright 2026 Elias Reis
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

"""Testes dos construtores de Behavior Tree por intent."""
from lara_nlp.orchestration import _build_bt_json
from lara_nlp.schema import OPERATOR_TOKEN


def _params(**overrides):
    """Parâmetros estritos com os overrides pedidos."""
    base = {
        "source_location": None,
        "destination_location": None,
        "target_person": None,
        "target_object": None,
    }
    base.update(overrides)
    return base


def _action_names(tree):
    """Lista os nomes ACTION em profundidade (pré-ordem)."""
    if not isinstance(tree, dict):
        return []
    if tree.get("type") == "ACTION":
        return [tree.get("name")]
    names = []
    for child in tree.get("children") or []:
        names.extend(_action_names(child))
    child = tree.get("child")
    if child:
        names.extend(_action_names(child))
    return names


def test_escort_sequence():
    """ESCORT: NAVIGATE -> VISION_SEARCH -> FOLLOW."""
    tree = _build_bt_json("ESCORT", _params(
        source_location="sink",
        destination_location="kitchen",
        target_person="Heitor",
    ))
    assert _action_names(tree) == ["NAVIGATE", "VISION_SEARCH", "FOLLOW"]
    follow = tree["children"][-1]
    assert follow["params"]["destination"] == "kitchen"


def test_bring_defaults_destination_to_operator():
    """BRING sem destino entrega ao operador."""
    tree = _build_bt_json("BRING", _params(
        source_location="shelf",
        target_object="Peanuts",
    ))
    names = _action_names(tree)
    assert names == ["NAVIGATE", "GRASP", "NAVIGATE"]
    assert tree["children"][-1]["params"]["location"] == OPERATOR_TOKEN


def test_count_ends_with_speech():
    """COUNT termina em SPEAK_RESULT para o operador receber o número."""
    tree = _build_bt_json("COUNT", _params(
        source_location="shelf",
        target_object="cleaning supplies",
    ))
    assert "COUNT_ENTITIES" in _action_names(tree)
    assert _action_names(tree)[-1] == "SPEAK_RESULT"


def test_find_navigates_to_destination_when_no_source():
    """FIND com o cômodo em destination_location navega antes de procurar."""
    tree = _build_bt_json("FIND", _params(
        destination_location="kitchen",
        target_person="Samuel",
    ))
    assert _action_names(tree) == ["NAVIGATE", "VISION_SEARCH"]
    assert tree["children"][0]["params"]["location"] == "kitchen"


def test_count_does_not_navigate_to_operator():
    """'me' como destino não vira lugar de contagem."""
    tree = _build_bt_json("COUNT", _params(
        destination_location="me",
        target_object="fruits",
    ))
    assert _action_names(tree) == ["COUNT_ENTITIES", "SPEAK_RESULT"]


def test_answer_question_searches_then_answers():
    """ANSWER_QUESTION localiza a pessoa e responde o quiz."""
    tree = _build_bt_json("ANSWER_QUESTION", _params(
        source_location="living room",
        target_person="person raising their left arm",
    ))
    assert _action_names(tree) == [
        "NAVIGATE", "VISION_SEARCH", "ANSWER_QUESTION",
    ]


def test_report_info_speaks():
    """REPORT_INFO inspeciona a entidade e fala o atributo."""
    tree = _build_bt_json("REPORT_INFO", _params(
        source_location="office table",
        target_object="object",
    ))
    assert _action_names(tree)[-1] == "SPEAK_INFO"


def test_bring_delivers_to_person_not_location():
    """BRING para pessoa usa VISION_SEARCH + DELIVER, não NAVIGATE(nome)."""
    tree = _build_bt_json("BRING", _params(
        source_location="kitchen",
        target_object="cup of water",
        target_person="Gael",
    ))
    names = _action_names(tree)
    assert names == ["NAVIGATE", "GRASP", "VISION_SEARCH", "DELIVER"]
    nav_locs = [
        c["params"].get("location")
        for c in tree["children"]
        if c.get("name") == "NAVIGATE"
    ]
    assert "Gael" not in nav_locs


def test_compound_command_builds_sequence_of_bts():
    """Plano composto gera SEQUENCE com duas sub-árvores."""
    from lara_nlp.orchestration import build_bt_json

    f_out = {
        "intent": "BRING",
        "parameters": _params(
            source_location="kitchen",
            target_object="cup of water",
            target_person="Gael",
        ),
        "plans": [
            {
                "intent": "BRING",
                "parameters": _params(
                    source_location="kitchen",
                    target_object="cup of water",
                    target_person="Gael",
                ),
            },
            {
                "intent": "COUNT",
                "parameters": _params(
                    source_location="bedroom",
                    target_object="pillow",
                ),
            },
        ],
    }
    tree = build_bt_json("BRING", f_out["parameters"], f_out)
    assert tree["type"] == "SEQUENCE"
    assert len(tree["children"]) == 2


def test_pronoun_in_location_becomes_operator():
    """Pronomes nas chaves de localização são convertidos antes da BT."""
    tree = _build_bt_json("BRING", _params(
        destination_location="me",
        target_object="Brush",
    ))
    dest = tree["children"][-1]["params"]["location"]
    assert dest == OPERATOR_TOKEN
