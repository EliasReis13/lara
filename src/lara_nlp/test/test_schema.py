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

"""Testes do contrato estrito em :mod:`lara_nlp.schema`."""
from lara_nlp.schema import (
    ALLOWED_INTENTS,
    DEFAULT_INTENT,
    NULL_LIKE,
    OPERATOR_TOKEN,
    STRICT_KEYS,
    canonicalize_intent,
    coerce_strict_params,
    normalize_location,
    normalize_scalar,
    to_strict_plan,
)


def test_allowed_intents_has_nine_canonical_values():
    """O enum fechado cobre os 6 físicos + 3 de resposta + INTERACT."""
    assert "COUNT" in ALLOWED_INTENTS
    assert "ANSWER_QUESTION" in ALLOWED_INTENTS
    assert "REPORT_INFO" in ALLOWED_INTENTS
    assert len(ALLOWED_INTENTS) == 9


def test_unknown_is_null_like():
    """``unknown`` e ``null`` colapsam para ausência, nos dois nós."""
    assert "unknown" in NULL_LIKE
    assert normalize_scalar("unknown") is None
    assert normalize_scalar("null") is None
    assert normalize_scalar("  ") is None


def test_pronouns_become_operator():
    """Pronomes de localização são reduzidos ao token canónico."""
    assert normalize_location("me") == OPERATOR_TOKEN
    assert normalize_location("Them") == OPERATOR_TOKEN
    assert normalize_location("kitchen") == "kitchen"


def test_intent_aliases():
    """Variantes legadas e canónicas caem no mesmo enum."""
    assert canonicalize_intent("follow") == "ESCORT"
    assert canonicalize_intent("NAVIGATE") == "NAVIGATE"
    assert canonicalize_intent("how_many") == "COUNT"
    assert canonicalize_intent("not_a_real_intent") == DEFAULT_INTENT


def test_entity_pollution_prefers_strict_keys():
    """Chave estrita ganha de alias quando as duas estão preenchidas."""
    params = coerce_strict_params({
        "source_location": "kitchen",
        "location": "bedroom",
        "object": "apple",
        "target_object": "banana",
    })
    assert params["source_location"] == "kitchen"
    assert params["target_object"] == "banana"


def test_to_strict_plan_always_has_five_keys():
    """Qualquer entrada vira exatamente :data:`STRICT_KEYS`."""
    plan = to_strict_plan({
        "task": "bring",
        "parameters": {"object": "Brush", "from": "me"},
        "destination_room": "office",
    })
    assert tuple(plan.keys()) == STRICT_KEYS
    assert plan["intent"] == "BRING"
    assert plan["source_location"] == OPERATOR_TOKEN
    assert plan["destination_location"] == "office"
    assert plan["target_object"] == "Brush"
    assert plan["target_person"] is None


def test_to_strict_plan_rejects_non_dict():
    """Entrada não-dicionário devolve o plano vazio com intent default."""
    plan = to_strict_plan("not json")
    assert plan["intent"] == DEFAULT_INTENT
    assert all(plan[k] is None for k in STRICT_KEYS if k != "intent")
