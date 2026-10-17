"""Missão de simulação: texto em ``/lara/text_command`` → LARA → skills do BILL.

Igual ao ``OperatorCommand``, mas o comando chega por tópico (``SimTextHear``)
em vez de microfone, o robô não volta ao ponto de instrução entre comandos,
e cada ciclo publica ``STARTED``/``SUCCESS``/``FAILURE`` em ``/bt_status``
para o ``metrics_collector`` fechar uma execução por comando.

Uso::

    ros2 run mission_control mission_control --ros-args -p mission:=SimOperatorCommand
    ros2 topic pub --once /lara/text_command std_msgs/msg/String \\
      "{data: 'go to the shelf and identify the items on it'}"
"""
from __future__ import annotations

import math
import re
import shutil
import subprocess
from enum import Enum, auto

from std_msgs.msg import String

from mission_control.missions.lara_support import LaraMixin
from mission_control.missions.mission import Mission

MISSION_STATUS_TOPIC = '/bt_status'

GZ_MODEL_NAME = 'bill_robot'
GZ_SET_POSE_SERVICE = '/world/default/set_pose'
GZ_SPAWN_Z = 0.15
TIPPED_THRESHOLD_DEG = 30.0
_GZ_TRIPLE_RE = re.compile(r'\[\s*(\S+)\s+(\S+)\s+(\S+)\s*\]')


def _gz_model_pose(model_name: str) -> tuple[float, float, float, float, float, float] | None:
    """(x, y, z, roll, pitch, yaw) do modelo no Gazebo; None se indisponível."""
    try:
        out = subprocess.run(
            ['gz', 'model', '-m', model_name, '-p'],
            capture_output=True, text=True, timeout=5.0,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    idx = out.find('Pose [')
    if idx < 0:
        return None
    triples = []
    for m in _GZ_TRIPLE_RE.finditer(out[idx:]):
        try:
            triples.append(tuple(float(v) for v in m.groups()))
        except ValueError:
            continue
    if len(triples) < 2:
        return None
    return (*triples[0], *triples[1])


class SimOperatorCommand(LaraMixin, Mission):
    """Loop contínuo de comandos de texto via LARA + skills (Nav2 + visão)."""

    class Steps(Enum):
        WAIT_LARA = auto()
        LISTEN = auto()
        INTERPRET = auto()
        ORCHESTRATE = auto()
        DISPATCH = auto()
        SPEAK_REJECT = auto()
        FINISH = auto()
        RESET = auto()

    @property
    def required_services(self) -> list[str]:
        return ['speak', 'go_to_location', 'recognize_object', 'recognize_faces']

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.WAIT_LARA
        self._lara_init(log_prefix='SimOperatorCommand')
        self._status_pub = node.create_publisher(String, MISSION_STATUS_TOPIC, 10)
        self._mission_id = 0
        self._publish_on_reject = False

    def _publish_status(self, status: str) -> None:
        msg = String()
        msg.data = f'{status} mission_id={self._mission_id}'
        self._status_pub.publish(msg)
        self.logger.info(f'SimOperatorCommand: {msg.data}')

    def _lara_ready(self) -> bool:
        clients = (self._interpret_client, self._orchestrate_client)
        return all(c is not None and c.service_is_ready() for c in clients)

    def execute(self):
        match self.current_step:
            case self.Steps.WAIT_LARA:
                if self._lara_ready():
                    self.skills_manager.get_skill_object('SimTextHear').ensure_subscribed()
                    self.logger.info('SimOperatorCommand: LARA pronta, à espera de comandos em /lara/text_command.')
                    self.current_step = self.Steps.LISTEN
                else:
                    self.logger.info(
                        'SimOperatorCommand: à espera de /lara_nlp/interpret e /lara_nlp/orchestrate...',
                        throttle_duration_sec=10.0,
                    )

            case self.Steps.LISTEN:
                if self.skills_manager.execute('SimTextHear'):
                    heard = self.skills_manager.get_skill_object('SimTextHear').get_heard_text()
                    self.command_text = (heard or '').strip()
                    if self.command_text:
                        self._mission_id += 1
                        self.logger.info(
                            f'SimOperatorCommand: comando #{self._mission_id} = "{self.command_text}"'
                        )
                        self.current_step = self.Steps.INTERPRET

            case self.Steps.INTERPRET:
                if not self._interpret_started:
                    if not self._start_interpret(self.command_text or ''):
                        self._publish_on_reject = True
                        self.current_step = self.Steps.SPEAK_REJECT
                    return False
                if not self._interpret_done:
                    return False
                if not self._interpret_ok or not self.plan_json:
                    self.rejection_text = self._interpret_error or 'I could not interpret that command.'
                    # O orquestrador não chegou a correr: nada fecha a execução nas métricas.
                    self._publish_on_reject = True
                    self.current_step = self.Steps.SPEAK_REJECT
                else:
                    self.current_step = self.Steps.ORCHESTRATE

            case self.Steps.ORCHESTRATE:
                if not self._orchestrate_started:
                    if not self._start_orchestrate(self.plan_json or ''):
                        self._publish_on_reject = True
                        self.current_step = self.Steps.SPEAK_REJECT
                    return False
                if not self._orchestrate_done:
                    return False
                if not self._orchestrate_ok:
                    # Rejeição do Validation Gate já sai em /plano_rejeitado.
                    if not self.rejection_text:
                        self.rejection_text = self._orchestrate_error or 'Plan rejected.'
                    self.current_step = self.Steps.SPEAK_REJECT
                elif not self.actions:
                    self.rejection_text = 'The plan had no executable actions.'
                    self._publish_on_reject = True
                    self.current_step = self.Steps.SPEAK_REJECT
                else:
                    self._publish_status('STARTED')
                    self.action_index = 0
                    self._prepare_action(self.actions[0])
                    self.current_step = self.Steps.DISPATCH

            case self.Steps.DISPATCH:
                if self._dispatch_step():
                    if self.plan_succeeded:
                        self._publish_status('SUCCESS')
                    else:
                        self._publish_status('FAILURE')
                        self.logger.warning(
                            f'SimOperatorCommand: plano com falhas: {self._plan_failures}'
                        )
                    self.current_step = self.Steps.FINISH

            case self.Steps.SPEAK_REJECT:
                if self._publish_on_reject:
                    self._publish_status('FAILURE')
                    self._publish_on_reject = False
                text = self.rejection_text or 'I could not execute that command.'
                if self.skills_manager.execute('Speak', text=text):
                    self.current_step = self.Steps.FINISH

            case self.Steps.FINISH:
                self._reset_lara_cycle()
                self.current_step = self.Steps.RESET

            case self.Steps.RESET:
                self._gz_upright_if_tipped()
                self.current_step = self.Steps.LISTEN

        return False

    def _gz_upright_if_tipped(self) -> None:
        """Endireita o robô no Gazebo se tombou, mantendo x, y e yaw.

        Teleportar para o spawn quebraria o SLAM (mapping): odom e map→odom
        continuariam no cômodo antigo. Endireitar no lugar evita o efeito
        cascata sem perder a localização.
        """
        if shutil.which('gz') is None:
            return
        pose = _gz_model_pose(GZ_MODEL_NAME)
        if pose is None:
            self.logger.warning('SimOperatorCommand: pose do Gazebo indisponível, sem reset.')
            return
        x, y, _z, roll, pitch, yaw = pose
        tilt_deg = math.degrees(math.acos(max(-1.0, min(1.0, math.cos(roll) * math.cos(pitch)))))
        if tilt_deg <= TIPPED_THRESHOLD_DEG:
            return
        qz, qw = math.sin(yaw / 2.0), math.cos(yaw / 2.0)
        req = (
            f'name: "{GZ_MODEL_NAME}" '
            f'position: {{x: {x:.4f} y: {y:.4f} z: {GZ_SPAWN_Z}}} '
            f'orientation: {{x: 0.0 y: 0.0 z: {qz:.6f} w: {qw:.6f}}}'
        )
        try:
            res = subprocess.run(
                ['gz', 'service', '-s', GZ_SET_POSE_SERVICE,
                 '--reqtype', 'gz.msgs.Pose', '--reptype', 'gz.msgs.Boolean',
                 '--timeout', '2000', '--req', req],
                capture_output=True, text=True, timeout=5.0,
            )
        except (OSError, subprocess.TimeoutExpired) as exc:
            self.logger.warning(f'SimOperatorCommand: reset falhou ({exc}), continuando.')
            return
        ok = 'data: true' in (res.stdout or '')
        self.logger.warning(
            f'SimOperatorCommand: robô tombado ({tilt_deg:.0f}°) em x={x:.2f} y={y:.2f}; '
            f'endireitado={ok}.'
        )
