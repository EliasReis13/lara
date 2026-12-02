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

"""Testes de extração heurística de entidades GPSR."""
from lara_nlp.entity_extraction import (
    GENERIC_OBJECTS_TOKEN,
    PEOPLE_TOKEN,
    PERSON_TOKEN,
    build_plan_from_command,
    complete_perception_slots,
    fix_person_location_fields,
    split_compound_command,
)
from lara_nlp.schema import OPERATOR_TOKEN


def test_split_compound_command():
    """Conectores 'then' separam sub-comandos."""
    parts = split_compound_command(
        "Go to the kitchen and bring water to Gael, "
        "then go to the bedroom and tell me how many pillows are on the bed"
    )
    assert len(parts) == 2


def test_fix_person_in_destination():
    """Nome de pessoa em destination_location migra a target_person."""
    params = {
        "source_location": "kitchen",
        "destination_location": "gael",
        "target_person": None,
        "target_object": "water",
    }
    fixed = fix_person_location_fields(params, {"gael"})
    assert fixed["target_person"] == "gael"
    assert fixed["destination_location"] is None


def test_build_plan_extracts_escort_slots():
    """Follow X from Y to Z preenche origem, destino e pessoa."""
    plan = build_plan_from_command(
        "Follow Samuel from the sink to the kitchen",
        "ESCORT",
    )
    assert plan["intent"] == "ESCORT"
    assert plan["target_person"] == "Samuel"
    assert plan["source_location"] == "sink"
    assert plan["destination_location"] == "kitchen"


def test_bring_me_sets_operator_destination():
    """Bring me X define destino como operador."""
    plan = build_plan_from_command(
        "Give me a Peanuts from the shelf",
        "BRING",
    )
    assert plan["destination_location"] == OPERATOR_TOKEN


def _llm_plan(intent, **slots):
    plan = {
        "intent": intent,
        "source_location": None,
        "destination_location": None,
        "target_person": None,
        "target_object": None,
    }
    plan.update(slots)
    return plan


def test_identify_items_gets_generic_target_and_location():
    """'identify the items' vira alvo genérico e o local sai do comando."""
    plan, rules = complete_perception_slots(
        "go to the shelf and identify the items on it",
        _llm_plan("FIND", target_object="item"),
    )
    assert plan["target_object"] == GENERIC_OBJECTS_TOKEN
    assert plan["source_location"] == "shelf"
    assert "location_from_command" in rules


def test_object_phrase_and_hallucinated_object_become_generic():
    """Frases genéricas e objetos ausentes do comando viram alvo genérico."""
    plan, _ = complete_perception_slots(
        "tell me what objects are on the shelf",
        _llm_plan("REPORT_INFO", target_object="object on the shelf"),
    )
    assert plan["target_object"] == GENERIC_OBJECTS_TOKEN
    plan, rules = complete_perception_slots(
        "navigate to the dining room and identify the objects there",
        _llm_plan("FIND", destination_location="dining room", target_object="OIL"),
    )
    assert plan["target_object"] == GENERIC_OBJECTS_TOKEN
    assert rules == ["ungrounded_object"]


def test_how_many_people_gets_people_target():
    """COUNT de pessoas sem nome recebe alvo 'people' e passa no gate."""
    plan, _ = complete_perception_slots(
        "go to the living room and tell me how many people are there",
        _llm_plan("COUNT", source_location="living room"),
    )
    assert plan["target_object"] == PEOPLE_TOKEN


def test_specific_targets_and_other_intents_untouched():
    """Alvos presentes no comando e intents físicos não são alterados."""
    original = _llm_plan("FIND", destination_location="shelf", target_object="Sponge")
    plan, rules = complete_perception_slots("look for a sponge on the shelf", original)
    assert plan == original and rules == []
    nav = _llm_plan("NAVIGATE", destination_location="kitchen")
    assert complete_perception_slots("go to the kitchen", nav) == (nav, [])


def test_navigate_without_location_gets_destination():
    """NAVIGATE sem local recebe o destino citado no comando."""
    plan, rules = complete_perception_slots("go to the bedroom", _llm_plan("NAVIGATE"))
    assert plan["destination_location"] == "bedroom"
    assert rules == ["destination_from_command"]


def test_escort_fills_named_person_and_locations():
    """ESCORT com slots null recupera pessoa e locais do comando."""
    plan, rules = complete_perception_slots(
        "Follow Samuel from the sink to the kitchen",
        _llm_plan("ESCORT"),
    )
    assert plan["target_person"] == "Samuel"
    assert plan["source_location"] == "sink"
    assert plan["destination_location"] == "kitchen"
    assert "escort_person_from_command" in rules


def test_escort_generic_person_when_unnamed():
    """ESCORT sem nome próprio usa token genérico 'person'."""
    plan, rules = complete_perception_slots(
        "Lead the person pointing to the right from the exit to the kitchen",
        _llm_plan("ESCORT", source_location="exit", destination_location="kitchen"),
    )
    assert plan["target_person"] == PERSON_TOKEN
    assert "escort_generic_person" in rules


def test_grasp_fills_object_from_command():
    """GRASP com target_object null recupera o objeto do texto."""
    plan, rules = complete_perception_slots(
        "Grasp the Apple from the kitchen",
        _llm_plan("GRASP"),
    )
    assert plan["target_object"] == "Apple"
    assert "grasp_object_from_command" in rules


def test_find_named_person_from_command():
    """FIND sem alvo recupera nome próprio citado no comando."""
    plan, rules = complete_perception_slots(
        "Meet Heitor at the office cabinet then locate them in the living room",
        _llm_plan("FIND"),
    )
    assert plan["target_person"] == "Heitor"
    assert "person_from_command" in rules
