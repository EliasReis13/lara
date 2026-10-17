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

"""Linter flake8 sobre o diretório de testes."""
from pathlib import Path

import pytest

pytest.importorskip("ament_flake8")
from ament_flake8.main import main_with_errors  # noqa: E402,I100

_PKG_ROOT = Path(__file__).resolve().parent.parent
_FLAKE8_CONFIG = _PKG_ROOT / ".flake8"


@pytest.mark.flake8
@pytest.mark.linter
def test_flake8():
    """O diretório ``test/`` não deve ter violações flake8."""
    rc, errors = main_with_errors(
        argv=["--config", str(_FLAKE8_CONFIG), "test"],
    )
    assert rc == 0, (
        "Found %d code style errors / warnings:\n" % len(errors)
        + "\n".join(errors)
    )
