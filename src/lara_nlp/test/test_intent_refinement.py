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

"""Testes da camada neuro-simbólica :mod:`lara_nlp.intent_refinement`."""
from lara_nlp.intent_refinement import refine_intent

#: Os 30 comandos limpos de ``comandos_validacao.txt`` e o intent esperado
#: quando o LLM colapsa pedidos de informação em ``FIND``.
_HOLD_OUT = (
    ("Tell me what is the thinnest snack on the oficce cabinet",
     "FIND", "REPORT_INFO"),
    ("Answer the quiz of the person raising their left arm in the living room",
     "FIND", "ANSWER_QUESTION"),
    ("Tell me what is the thinnest object on the tv stand",
     "FIND", "REPORT_INFO"),
    ("Tell me what is the smallest object on the office table",
     "FIND", "REPORT_INFO"),
    ("Tell me the pose of the person in the office",
     "FIND", "REPORT_INFO"),
    ("Grasp a Nescau from the shelf and give it to Gael in the office",
     "BRING", "BRING"),
    ("Navigate to the kitchen then meet Heitor and say the day of the month",
     "FIND", "REPORT_INFO"),
    ("Meet Arthur in the office and follow them",
     "ESCORT", "ESCORT"),
    ("Navigate to the bedroom then meet Samuel and escort them to the kitchen",
     "ESCORT", "ESCORT"),
    ("Tell me how many sitting persons are in the kitchen",
     "FIND", "COUNT"),
    ("Answer the quiz of the person pointing to the right in the office",
     "FIND", "ANSWER_QUESTION"),
    ("Tell me what is the smallest cleaning supply on the shelf",
     "FIND", "REPORT_INFO"),
    ("Tell me how many cleaning supplies there are on the oficce cabinet",
     "FIND", "COUNT"),
    ("Go to the office then find a cleaning supply and take it and put it on the bed",
     "BRING", "BRING"),
    ("Bring me a Brush from the kitchen table",
     "BRING", "BRING"),
    ("Tell me how many people in the office are wearing white shirts",
     "FIND", "COUNT"),
    ("Bring me a Gatorede from the kitchen table",
     "BRING", "BRING"),
    ("Tell me how many cleaning supplies there are on the shelf",
     "FIND", "COUNT"),
    ("Follow Samuel from the trashbin to the bedroom",
     "ESCORT", "ESCORT"),
    ("Tell me how many waving persons are in the kitchen",
     "FIND", "COUNT"),
    ("Go to the living room then meet Gabriel and follow them to the exit",
     "ESCORT", "ESCORT"),
    ("Guide the person raising their left arm from the sofa to the bedroom",
     "ESCORT", "ESCORT"),
    ("Follow the person pointing to the left at the kitchen table",
     "ESCORT", "ESCORT"),
    ("Go to the trashbin then locate the standing person and say what day is today",
     "FIND", "REPORT_INFO"),
    ("Tell me what is the biggest object on the office table",
     "FIND", "REPORT_INFO"),
    ("Follow Samuel from the office chair to the living room",
     "ESCORT", "ESCORT"),
    ("Follow Heitor from the sink to the kitchen",
     "ESCORT", "ESCORT"),
    ("Give me a Peanuts from the shelf",
     "BRING", "BRING"),
    ("Follow Heloisa from the exit to the bedroom",
     "ESCORT", "ESCORT"),
    ("Take a snack from the oficce cabinet and bring it to me",
     "BRING", "BRING"),
)


def test_holdout_intents():
    """Cada um dos 30 comandos de validação cai no intent esperado."""
    for command, llm_intent, expected in _HOLD_OUT:
        params = {"target_person": "person"} if expected == "ANSWER_QUESTION" else {}
        got, _rule = refine_intent(command, llm_intent, params)
        assert got == expected, (
            f"{command!r}: {llm_intent} -> {got}, esperado {expected}"
        )


def test_never_overrides_physical_intents():
    """BRING/ESCORT/NAVIGATE/GRASP não são sobrescritos por 'tell me'."""
    command = "Bring me a snack and tell me what it is"
    got, rule = refine_intent(command, "BRING", {})
    assert got == "BRING"
    assert rule is None


def test_noisy_how_many_still_counts():
    """Ruído de digitação não impede o casamento de 'how many'."""
    got, rule = refine_intent(
        "Tell me how many clening supplies there are on the oficce cabnet",
        "FIND",
        {},
    )
    assert got == "COUNT"
    assert rule == "how_many"


def test_noisy_answer_quiz():
    """'answr' / 'qiz' ainda disparam ANSWER_QUESTION."""
    got, rule = refine_intent(
        "Answr the qiz of the person raising thr left arm in the livinroom",
        "FIND",
        {"target_person": "person raising their left arm"},
    )
    assert got == "ANSWER_QUESTION"
    assert rule == "answer_question"


def test_answer_without_person_falls_back_to_report():
    """Sem pessoa alvo o quiz é rebaixado para REPORT_INFO (plano executável)."""
    got, _rule = refine_intent(
        "Answer the quiz of the person in the office",
        "FIND",
        {},
    )
    assert got == "REPORT_INFO"
