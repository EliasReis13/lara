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

"""Testes do gerador de ``dataset_lara.jsonl`` (supervisão fraca, sem leakage)."""
import json
from pathlib import Path

from lara_nlp.utils.build_dataset_lara import build_rows, classify_intent, weak_label


def test_classify_physical_and_answer_intents():
    """Última ação física vence; pedidos de informação caem no intent de resposta."""
    assert classify_intent(
        "Look for a fruit then take it and give it to Valentina"
    ) == "BRING"
    assert classify_intent("Follow Samuel from the sink to the kitchen") == "ESCORT"
    assert classify_intent(
        "Tell me how many drinks there are on the kitchen table"
    ) == "COUNT"


def test_weak_label_fills_entities():
    """weak_label extrai slots heurísticos, não só intent."""
    plan = weak_label("Follow Samuel from the sink to the kitchen", None)
    assert plan["intent"] == "ESCORT"
    assert plan["target_person"] == "Samuel"
    assert plan["source_location"] == "sink"


def test_weak_label_reuses_existing_plan():
    """``weak_label`` preserva entidades de um plano JSON já existente."""
    existing = json.dumps({
        "intent": "GRASP",
        "source_location": "shelf",
        "destination_location": None,
        "target_person": None,
        "target_object": "Nescau",
    })
    plan = weak_label("Bring me a Nescau from the shelf", existing)
    assert plan["intent"] == "GRASP"
    assert plan["target_object"] == "Nescau"


def test_holdout_instructions_are_excluded(tmp_path: Path):
    """Instruções do holdout não entram no dataset de treino."""
    source = tmp_path / "src.jsonl"
    source.write_text(
        json.dumps({"instruction": "keep me", "output_yasmin": "{}"}) + "\n"
        + json.dumps({"instruction": "hold me", "output_yasmin": "{}"}) + "\n",
        encoding="utf-8",
    )
    rows = build_rows([source], holdout={"hold me"})
    assert [r["instruction"] for r in rows] == ["keep me"]
