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

"""Testes das métricas campo a campo em :mod:`lara_nlp.metrics`."""
from lara_nlp.metrics import aggregate, score_plan, slot_match


def test_exact_match_requires_all_five_keys():
    """Exact match só vale quando intent e as quatro entidades batem."""
    expected = {
        "intent": "BRING",
        "source_location": "shelf",
        "destination_location": "operator",
        "target_person": None,
        "target_object": "Brush",
    }
    generated = dict(expected)
    score = score_plan(expected, generated)
    assert score["intent_match"] == 1
    assert score["exact_match"] == 1
    assert score["slot_f1"] == 1.0

    generated["target_object"] = "Nescau"
    score = score_plan(expected, generated)
    assert score["intent_match"] == 1
    assert score["exact_match"] == 0
    assert "target_object" in score["slots_errados"]


def test_tolerant_slot_absorbs_plural():
    """Modo tolerante aceita 'snack' vs 'snacks'."""
    assert slot_match("snack", "snacks", tolerant=True)
    assert not slot_match("snack", "snacks", tolerant=False)


def test_no_gabarito_is_flagged():
    """Plano de referência vazio não entra na acurácia."""
    score = score_plan({}, {"intent": "FIND"})
    assert score["has_gabarito"] == 0


def test_aggregate_micro_f1():
    """A F1 agregada soma TP/FP/FN antes de dividir (micro-média)."""
    rows = [
        score_plan(
            {"intent": "COUNT", "source_location": "kitchen",
             "destination_location": None, "target_person": None,
             "target_object": "snacks"},
            {"intent": "COUNT", "source_location": "kitchen",
             "destination_location": None, "target_person": None,
             "target_object": "snacks"},
        ),
        score_plan(
            {"intent": "ESCORT", "source_location": "sink",
             "destination_location": "kitchen", "target_person": "Heitor",
             "target_object": None},
            {"intent": "FIND", "source_location": "sink",
             "destination_location": None, "target_person": "Heitor",
             "target_object": None},
        ),
    ]
    summary = aggregate(rows)
    assert summary["total"] == 2
    assert summary["intent_accuracy"] == 0.5
    assert 0.0 < summary["slot_f1"] <= 1.0
