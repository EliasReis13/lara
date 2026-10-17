"""Missão GPSR-style: Hear → LARA interpret/orchestrate → skills físicas do BILL.

Cobre intents com skill 1:1 disponível hoje. BRING/GRASP/COUNT_ENTITIES/DELIVER
recebem fallback seguro (Speak + log), sem fingir execução.
"""
from __future__ import annotations

from enum import Enum, auto

from mission_control.missions.lara_support import LaraMixin
from mission_control.missions.mission import Mission


class OperatorCommand(LaraMixin, Mission):
    """Loop contínuo de comando de voz livre via LARA + skills do bill_ws."""

    class Steps(Enum):
        START = auto()
        PROMPT = auto()
        HEAR = auto()
        INTERPRET = auto()
        ORCHESTRATE = auto()
        DISPATCH = auto()
        SPEAK_REJECT = auto()
        IDLE_AFTER = auto()

    @property
    def required_services(self) -> list[str]:
        return ['hear', 'speak', 'go_to_location']

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.START
        self._lara_init(log_prefix='OperatorCommand')

    def execute(self):
        match self.current_step:
            case self.Steps.START:
                if self.skills_manager.execute(
                    'Speak',
                    text='Operator command mode ready. Please give me a command.',
                ):
                    self.current_step = self.Steps.HEAR

            case self.Steps.PROMPT:
                if self.skills_manager.execute(
                    'Speak', text='I am ready for the next command.'
                ):
                    self.current_step = self.Steps.HEAR

            case self.Steps.HEAR:
                if self.skills_manager.execute('Hear'):
                    heard = self.skills_manager.get_skill_object('Hear').get_heard_text()
                    self.command_text = (heard or '').strip()
                    if not self.command_text:
                        self.logger.warning('OperatorCommand: hear vazio; a repetir.')
                        self.current_step = self.Steps.PROMPT
                    else:
                        self.logger.info(f'OperatorCommand: comando="{self.command_text}"')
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
                    self.current_step = self.Steps.IDLE_AFTER

            case self.Steps.SPEAK_REJECT:
                text = self.rejection_text or 'I could not execute that command.'
                if self.skills_manager.execute('Speak', text=text):
                    self._reset_lara_cycle()
                    self.current_step = self.Steps.PROMPT

            case self.Steps.IDLE_AFTER:
                self._reset_lara_cycle()
                self.current_step = self.Steps.PROMPT

        return False
