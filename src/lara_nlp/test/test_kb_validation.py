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

"""Testes do loader e da validação SOFT contra o vocabulário GPSR."""
from pathlib import Path

from lara_nlp.orchestration import (
    _load_competition_kb,
    _normalize_for_kb,
    _validate_kb,
)
from lara_nlp.schema import OPERATOR_TOKEN


def test_normalize_for_kb_strips_punctuation():
    """Comparação com a KB ignora maiúsculas e pontuação."""
    assert _normalize_for_kb("Kitchen") == "kitchen"
    assert _normalize_for_kb("Office-Cabinet!") == "officecabinet"
    assert _normalize_for_kb(None) is None


def _write_kb(tmp_path: Path) -> Path:
    """Monta um vocabulário GPSR mínimo no formato Markdown esperado."""
    (tmp_path / "names").mkdir()
    (tmp_path / "maps").mkdir()
    (tmp_path / "objects").mkdir()
    (tmp_path / "names" / "names.md").write_text(
        "| Name |\n| --- |\n| Samuel |\n| Gael |\n", encoding="utf-8")
    (tmp_path / "maps" / "room_names.md").write_text(
        "| Name |\n| --- |\n| kitchen |\n| office |\n", encoding="utf-8")
    (tmp_path / "maps" / "location_names.md").write_text(
        "| Num | Name |\n| --- | --- |\n| 1 | shelf (p) |\n| 2 | sink |\n",
        encoding="utf-8")
    (tmp_path / "objects" / "objects.md").write_text(
        "| Objectname |\n| --- |\n| Brush |\n| Nescau |\n", encoding="utf-8")
    return tmp_path


def test_load_competition_kb_reads_markdown(tmp_path: Path):
    """O loader devolve as quatro categorias quando os ficheiros existem."""
    kb = _load_competition_kb(_write_kb(tmp_path))
    assert kb is not None
    assert "samuel" in kb["people"]
    assert "kitchen" in kb["rooms"]
    assert "shelf" in kb["locations"]
    assert "brush" in kb["objects"]


def test_load_returns_none_when_files_missing(tmp_path: Path):
    """KB ausente desliga a validação em vez de rebentar."""
    assert _load_competition_kb(tmp_path) is None


def test_operator_and_unknown_are_accepted():
    """``operator`` e ``unknown`` são contratos internos, não entidades."""
    kb = {
        "people": {"samuel"},
        "rooms": {"kitchen"},
        "locations": {"shelf"},
        "objects": {"brush"},
    }
    warnings = _validate_kb(
        {
            "source_location": OPERATOR_TOKEN,
            "destination_location": "unknown",
            "target_person": "Samuel",
            "target_object": "Brush",
        },
        kb,
    )
    assert warnings == []


def test_unknown_entity_emits_soft_warning():
    """Entidade fora do vocabulário vira warning, sem bloquear."""
    kb = {
        "people": set(),
        "rooms": {"kitchen"},
        "locations": {"shelf"},
        "objects": set(),
    }
    warnings = _validate_kb(
        {
            "source_location": "kitchen",
            "destination_location": None,
            "target_person": None,
            "target_object": "unicorn",
        },
        kb,
    )
    assert len(warnings) == 1
    assert warnings[0]["field"] == "target_object"
    assert warnings[0]["value"] == "unicorn"
