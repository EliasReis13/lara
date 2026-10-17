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

"""Executa a suíte pytest via descoberta unittest de ``colcon test``."""
import subprocess
import sys
import unittest
from pathlib import Path

_PKG_ROOT = Path(__file__).resolve().parent


class RunPytest(unittest.TestCase):
    """Delega ``colcon test`` à suíte pytest em ``test/``."""

    def test_pytest_suite(self):
        result = subprocess.run(
            [sys.executable, "-m", "pytest", "test/", "-q", "--tb=short"],
            cwd=str(_PKG_ROOT),
            capture_output=True,
            text=True,
        )
        if result.stdout:
            print(result.stdout)
        if result.stderr:
            print(result.stderr, file=sys.stderr)
        self.assertEqual(result.returncode, 0, result.stdout or result.stderr)
