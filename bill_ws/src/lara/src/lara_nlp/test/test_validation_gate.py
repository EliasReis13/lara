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

"""Testes do Validation Gate (campos obrigatórios por intent)."""
from lara_nlp.orchestration import (
    _REQUIRED_FIELDS_BY_INTENT,
    _validate_completeness,
)


def test_nine_intents_have_rules():
    """Os nove intents canónicos têm entrada no gate (mesmo que vazia)."""
    expected = {
        "NAVIGATE", "BRING", "ESCORT", "FIND", "GRASP",
        "COUNT", "ANSWER_QUESTION", "REPORT_INFO", "INTERACT",
    }
    assert set(_REQUIRED_FIELDS_BY_INTENT) == expected


def _params(**overrides):
    """Plano estrito vazio com os overrides pedidos."""
    base = {
        "source_location": None,
        "destination_location": None,
        "target_person": None,
        "target_object": None,
    }
    base.update(overrides)
    return base


def test_navigate_requires_a_location():
    """NAVIGATE sem origem nem destino é rejeitado."""
    assert _validate_completeness("NAVIGATE", _params())
    assert not _validate_completeness(
        "NAVIGATE", _params(destination_location="kitchen"))


def test_bring_requires_object():
    """BRING sem objeto é rejeitado; com objeto passa."""
    assert _validate_completeness("BRING", _params())
    assert not _validate_completeness("BRING", _params(target_object="Brush"))


def test_escort_requires_person():
    """ESCORT sem pessoa é rejeitado."""
    assert _validate_completeness("ESCORT", _params())
    assert not _validate_completeness("ESCORT", _params(target_person="Samuel"))


def test_count_requires_entity():
    """COUNT precisa de objeto ou pessoa."""
    assert _validate_completeness("COUNT", _params())
    assert not _validate_completeness(
        "COUNT", _params(target_object="cleaning supplies"))


def test_answer_question_requires_person():
    """ANSWER_QUESTION sem pessoa é rejeitado."""
    assert _validate_completeness("ANSWER_QUESTION", _params())
    assert not _validate_completeness(
        "ANSWER_QUESTION",
        _params(target_person="person raising their left arm"),
    )


def test_report_info_requires_entity():
    """REPORT_INFO precisa de objeto ou pessoa."""
    assert _validate_completeness("REPORT_INFO", _params())
    assert not _validate_completeness(
        "REPORT_INFO", _params(target_object="snack"))


def test_semantic_person_in_destination_warning():
    """Pessoa em destination_location gera aviso SOFT."""
    from lara_nlp.orchestration import _validate_semantic

    kb = {
        "people": {"gael"},
        "rooms": {"kitchen"},
        "locations": {"shelf"},
        "objects": {"brush"},
    }
    warnings = _validate_semantic({
        "destination_location": "Gael",
        "target_person": None,
        "target_object": "water",
        "source_location": "kitchen",
    }, kb)
    assert any(w["rule"] == "person_in_destination" for w in warnings)
