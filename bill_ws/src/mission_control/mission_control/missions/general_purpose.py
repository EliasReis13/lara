"""Missão GPSR (General Purpose Service Robot) via LARA.

Fluxo por viagem: ir ao instruction point → ouvir UMA instrução →
interpret/orchestrate LARA → despachar skills → voltar ao ponto →
repetir até INSTRUCTION_LIMIT.
"""
from __future__ import annotations

from enum import Enum, auto

from mission_control.generate_pdf.save_pdf import SavePDF
from mission_control.missions.lara_support import LaraMixin
from mission_control.missions.mission import Mission


class GeneralPurpose(LaraMixin, Mission):
    INSTRUCTION_LIMIT = 3

    class Steps(Enum):
        START = auto()
        GO_TO_INSTRUCTION_POINT = auto()
        HEAR_INSTRUCTION = auto()
        INTERPRET = auto()
        ORCHESTRATE = auto()
        DISPATCH = auto()
        SPEAK_REJECT = auto()
        GO_BACK_TO_POINT = auto()
        END = auto()

    @property
    def required_services(self) -> list[str]:
        return [
            'speak',
            'hear',
            'go_to_location',
            'recognize_faces',
            'recognize_object',
        ]

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.START
        self.flow_finished = False
        self.instruction_counter = 0
        self._hear_prompted = False
        self._return_spoken = False

        self.pdf_saver = SavePDF(mission_name='general_purpose')
        self._lara_init(log_prefix='GeneralPurpose')

    def execute(self):
        if self.flow_finished:
            return True

        match self.current_step:
            case self.Steps.START:
                if self.skills_manager.execute(
                    'Speak',
                    text='Hello, my name is Bill. I am going to the Instruction Point.',
                ):
                    self.current_step = self.Steps.GO_TO_INSTRUCTION_POINT

            case self.Steps.GO_TO_INSTRUCTION_POINT:
                if self.skills_manager.execute(
                    'GoToLocation', location_name='instruction_point'
                ):
                    self._hear_prompted = False
                    self.current_step = self.Steps.HEAR_INSTRUCTION

            case self.Steps.HEAR_INSTRUCTION:
                if not self._hear_prompted:
                    prompt = (
                        'I arrived at the Instruction Point. '
                        'Please tell me the instruction.'
                        if self.instruction_counter == 0
                        else (
                            f'Please tell me instruction number '
                            f'{self.instruction_counter + 1}.'
                        )
                    )
                    if not self.skills_manager.execute('Speak', text=prompt):
                        return False
                    self._hear_prompted = True
                    return False

                if self.skills_manager.execute('Hear'):
                    heard = self.skills_manager.get_skill_object('Hear').get_heard_text()
                    self.command_text = (heard or '').strip()
                    if not self.command_text:
                        self.logger.warning(
                            'GeneralPurpose: hear vazio; a repetir o prompt.'
                        )
                        self._hear_prompted = False
                    else:
                        self.logger.info(
                            f'GeneralPurpose: comando="{self.command_text}" '
                            f'(#{self.instruction_counter + 1})'
                        )
                        self.current_step = self.Steps.INTERPRET

            case self.Steps.INTERPRET:
                if not self._interpret_started:
                    if not self._start_interpret(self.command_text or ''):
                        if self.rejection_text:
                            self.current_step = self.Steps.SPEAK_REJECT
                        return False
                    return False
                if not self._interpret_done:
                    return False
                if not self._interpret_ok or not self.plan_json:
                    self.rejection_text = (
                        self._interpret_error or 'I could not interpret that command.'
                    )
                    self.current_step = self.Steps.SPEAK_REJECT
                else:
                    self.current_step = self.Steps.ORCHESTRATE

            case self.Steps.ORCHESTRATE:
                if not self._orchestrate_started:
                    if not self._start_orchestrate(self.plan_json or ''):
                        if self.rejection_text:
                            self.current_step = self.Steps.SPEAK_REJECT
                        return False
                    return False
                if not self._orchestrate_done:
                    return False
                if not self._orchestrate_ok:
                    if not self.rejection_text:
                        self.rejection_text = self._orchestrate_error or 'Plan rejected.'
                    self.current_step = self.Steps.SPEAK_REJECT
                elif not self.actions:
                    self.rejection_text = 'The plan had no executable actions.'
                    self.current_step = self.Steps.SPEAK_REJECT
                else:
                    self.action_index = 0
                    self._prepare_action(self.actions[0])
                    self.current_step = self.Steps.DISPATCH

            case self.Steps.DISPATCH:
                if self._dispatch_step():
                    self.current_step = self.Steps.GO_BACK_TO_POINT

            case self.Steps.SPEAK_REJECT:
                text = self.rejection_text or 'I could not execute that command.'
                if self.skills_manager.execute('Speak', text=text):
                    self.current_step = self.Steps.GO_BACK_TO_POINT

            case self.Steps.GO_BACK_TO_POINT:
                if not self._return_spoken:
                    if not self.skills_manager.execute(
                        'Speak',
                        text=(
                            'I finished the instruction. '
                            'I am going back to the Instruction Point.'
                        ),
                    ):
                        return False
                    self._return_spoken = True
                    return False

                if self.skills_manager.execute(
                    'GoToLocation', location_name='instruction_point'
                ):
                    self.instruction_counter += 1
                    self._reset_lara_cycle()
                    self._hear_prompted = False
                    self._return_spoken = False
                    if self.instruction_counter < self.INSTRUCTION_LIMIT:
                        self.current_step = self.Steps.HEAR_INSTRUCTION
                    else:
                        self.current_step = self.Steps.END

            case self.Steps.END:
                if self.skills_manager.execute('Speak', text='Mission complete.'):
                    self.pdf_saver.generate_pdf()
                    self.flow_finished = True
                    return True

        return False
