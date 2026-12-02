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

"""Testes dos agregados por ação em :mod:`lara_nlp.metrics_collector`."""
from lara_nlp.metrics_collector import (
    build_divergences,
    summarize_actions,
    summarize_perception,
)
from lara_nlp.metrics_report import (
    after_tip_flags,
    build_report_markdown,
    nav_failure_reason,
    pipeline_fields,
    run_failure_reason,
)

_LARA_DONE = {"stages_ok": {"A_receive": True, "B_LLM": True, "J_plano_execucao_fisica": True}}

_EVENTS = [
    {"action": "NAVIGATE", "outcome": "ok", "phase": "dispatch"},
    {"action": "NAVIGATE", "outcome": "success", "phase": "result",
     "skill": "GoToLocation", "success": True, "duration_s": 80.5},
    {"action": "VISION_SEARCH", "outcome": "ok", "phase": "dispatch"},
    {"action": "VISION_SEARCH", "outcome": "success", "phase": "result",
     "skill": "RecognizeObject", "success": True, "duration_s": 1.2,
     "target": "items", "location": "shelf",
     "detected": ["Sponge", "Soap"], "matches": ["Sponge", "Soap"], "count": 2},
]


def test_summarize_actions_keeps_only_results():
    """Só eventos ``phase='result'`` viram linhas de ação."""
    rows = summarize_actions(_EVENTS)
    assert [r["action"] for r in rows] == ["NAVIGATE", "VISION_SEARCH"]
    assert rows[1]["detected"] == ["Sponge", "Soap"]
    assert rows[0]["duration_s"] == 80.5


def test_summarize_perception():
    """Agregado de visão soma duração e exige sucesso em todas as chamadas."""
    summary = summarize_perception(summarize_actions(_EVENTS))
    assert summary == {
        "vision_calls": 1, "vision_success": True, "vision_duration_s": 1.2,
    }
    assert summarize_perception([])["vision_success"] is None


def test_divergences_ignore_result_events():
    """Eventos de resultado não desalinham a fila BT↔MC."""
    events = [
        {"action": "NAVIGATE", "outcome": "location_unresolved", "phase": "dispatch"},
        {"action": "NAVIGATE", "outcome": "failed", "phase": "result"},
    ]
    actions = [{"name": "NAVIGATE", "params": {"location": "moon"}}]
    div = build_divergences("SUCCESS", actions, events)
    assert len(div) == 1
    assert div[0]["mc_outcome"] == "location_unresolved"


def test_report_lists_actions():
    """O relatório ganha a tabela de ações executadas."""
    run = {
        "run_id": "r1", "comando": "go to the shelf and identify the items",
        "acoes": summarize_actions(_EVENTS), "vision_calls": 1,
        "vision_success": True,
    }
    md = build_report_markdown([run])
    assert "## Ações executadas (mission_control)" in md
    assert "Sponge, Soap" in md
    assert "Visão: sucesso 1/1" in md


def test_nav_failure_reason_priorities():
    """Tombamento vence o erro do Nav2; runs antigos caem no ``result``."""
    tipped = {
        "success": False, "result": "FAILED",
        "failure_reason": "NO_VALID_PATH",
        "ground_truth": {"tipped": True, "tilt_deg": 92.0},
    }
    assert nav_failure_reason(tipped) == "ROBOT_TIPPED"
    nav2 = {"success": False, "result": "FAILED", "failure_reason": "NO_VALID_PATH"}
    assert nav_failure_reason(nav2) == "NO_VALID_PATH"
    legacy = {"success": False, "result": "FAILED"}
    assert nav_failure_reason(legacy) == "FAILED (sem motivo registrado)"
    assert nav_failure_reason({"success": True}) is None


def test_run_failure_reason_and_summary():
    """Motivo por run aparece na tabela de intents e no resumo agregado."""
    rejected = {
        "run_id": "a", "status": "REJECTED",
        "violations": [{"rule": "any_of", "missing": ["destination_location"]}],
    }
    nav_fail = {
        **_LARA_DONE,
        "run_id": "b", "status": "FAILURE", "bt_status": "FAILURE", "bt_mission_id": 1,
        "navegacao": [{"success": False, "result": "FAILED",
                       "ground_truth": {"tipped": True}}],
        "acoes": [{"action": "NAVIGATE", "success": False,
                   "detail": "could not reach kitchen"}],
    }
    timeout = {"run_id": "c", "status": "timeout", "close_reason": "timeout"}
    ok = {**_LARA_DONE, "run_id": "d", "status": "SUCCESS", "bt_status": "SUCCESS",
          "bt_mission_id": 2}
    assert run_failure_reason(rejected) == (
        "REJECTED: validation gate (falta destination_location)"
    )
    assert run_failure_reason(nav_fail) == "NAVIGATE: ROBOT_TIPPED"
    assert run_failure_reason(timeout) == "run timeout"
    assert run_failure_reason(ok) is None

    md = build_report_markdown([rejected, nav_fail, timeout, ok])
    assert "## Pipeline por execução" in md
    assert "### Falhas da LARA (pipeline não OK)" in md
    assert "| validation gate (falta destination_location) | 1 |" in md
    assert "| pipeline incompleto (último: —); run timeout | 1 |" in md
    assert "### Falhas de execução (LARA OK, missão ≠ SUCCESS)" in md
    assert "| NAV: ROBOT_TIPPED | 1 | 0 |" in md
    assert "Pipeline LARA OK (plano publicado, sem REJECTED): 2/4" in md
    assert "Execução iniciada (mission_control STARTED): 2/4" in md
    assert "Missão completa (bt_status SUCCESS): 1/4" in md


def test_pipeline_fields_lara_ok():
    """Plano publicado e executado com sucesso: LARA OK, sem motivos."""
    run = {**_LARA_DONE, "status": "SUCCESS", "bt_status": "SUCCESS", "bt_mission_id": 3}
    assert pipeline_fields(run, after_tip=False) == {
        "lara_pipeline_ok": True, "plano_publicado": True, "exec_started": True,
        "after_tip": False, "lara_failure_reason": None, "exec_failure_reason": None,
    }
    md = build_report_markdown([{**run, "run_id": "ok1", "comando": "go to the kitchen"}])
    assert "| ok1 | go to the kitchen |  | sim | sim | sim | SUCCESS | — | — | não |" in md


def test_pipeline_fields_rejected():
    """Rejeição no validation gate é falha da LARA, não da execução."""
    run = {
        "status": "REJECTED", "bt_status": "REJECTED",
        "stages_ok": {"A_receive": True, "F5_validation_gate": False},
        "violations": [{"missing": ["destination_location", "source_location"]}],
    }
    fields = pipeline_fields(run, after_tip=False)
    assert fields["lara_pipeline_ok"] is False
    assert fields["plano_publicado"] is False
    assert fields["exec_started"] is False
    assert fields["lara_failure_reason"] == (
        "validation gate (falta destination_location, source_location)"
    )
    assert fields["exec_failure_reason"] is None


def test_pipeline_fields_after_tip():
    """Falha logo após um tombo é marcada como herdada e contada à parte."""
    tipped = {
        **_LARA_DONE, "run_id": "t1", "status": "FAILURE", "bt_status": "FAILURE",
        "bt_mission_id": 4,
        "navegacao": [{"location": "bedroom", "success": False, "failure_reason": "ROBOT_TIPPED",
                       "ground_truth": {"tipped": True}}],
    }
    after = {
        **_LARA_DONE, "run_id": "t2", "status": "FAILURE", "bt_status": "FAILURE",
        "bt_mission_id": 5,
        "navegacao": [{"location": "living_room", "success": False,
                       "failure_reason": "NO_VALID_PATH"}],
    }
    assert after_tip_flags([tipped, after]) == [False, True]
    fields = pipeline_fields(after, after_tip=True)
    assert fields["after_tip"] is True
    assert fields["lara_pipeline_ok"] is True
    assert fields["exec_failure_reason"] == "HERDADO: NAV: NO_VALID_PATH"

    md = build_report_markdown([tipped, {**after, **fields}])
    assert "| NAV: ROBOT_TIPPED | 1 | 0 |" in md
    assert "| NAV: NO_VALID_PATH | 1 | 1 |" in md
    assert "Navegação real sem after_tip: sucesso 0/1; execuções com tombamento: 1" in md


def test_report_separates_oracle_navigation():
    """Navegação oracle tem coluna ``modo`` e contador próprio no resumo."""
    real = {
        "run_id": "r", "status": "SUCCESS", "nav_success": True,
        "nav_final_error_m": 0.2, "nav_duration_s": 40.0,
        "navegacao": [{"location": "kitchen", "success": True, "result": "SUCCEEDED"}],
    }
    oracle = {
        "run_id": "o", "status": "SUCCESS", "nav_success": True,
        "nav_final_error_m": 0.0, "nav_duration_s": 1.0,
        "navegacao": [{"location": "shelf", "success": True, "result": "SUCCEEDED",
                       "nav_mode": "oracle"}],
    }
    md = build_report_markdown([real, oracle])
    assert "| o | shelf | oracle (sem física) | ok |" in md
    assert "| r | kitchen | real | ok |" in md
    assert "Navegação real: sucesso 1/1 (erro final médio 0.200 m" in md
    assert "Navegação oracle (sem física): sucesso 1/1" in md


def test_report_groups_by_block_tag():
    """Execuções com ``LARA_METRICS_TAG`` ganham a tabela "Por bloco"."""
    def run(run_id, tag, ok, tipped=False):
        nav = {"location": "kitchen", "success": ok}
        if tipped:
            nav["ground_truth"] = {"tipped": True}
        return {
            **_LARA_DONE, "run_id": run_id, "bt_mission_id": 1,
            "status": "SUCCESS" if ok else "FAILURE",
            "bt_status": "SUCCESS" if ok else "FAILURE",
            "nav_success": ok, "navegacao": [nav], "after_tip": False,
            "ambiente": {"LARA_METRICS_TAG": tag},
        }

    md = build_report_markdown([
        run("a", "noite_b01", True),
        run("b", "noite_b01", False, tipped=True),
        run("c", "noite_b02", True),
    ])
    assert "### Por bloco (LARA_METRICS_TAG)" in md
    assert "| noite_b01 | 2 | 2 | 2 | 1 | 1/2 | 1 | 0 |" in md
    assert "| noite_b02 | 1 | 1 | 1 | 1 | 1/1 | 0 | 0 |" in md
    assert "Por bloco" not in build_report_markdown([run("x", "", True)])
