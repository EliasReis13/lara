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
    build_plan_from_command,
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
