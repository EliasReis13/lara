"""Shared LARA integration helpers for bill_ws missions.

Provides flatten/resolve helpers and a LaraMixin that missions can inherit
to call /lara_nlp/interpret + /lara_nlp/orchestrate and dispatch skills.
"""
from __future__ import annotations

import json
import time
from typing import Any, Dict, List, Optional, Tuple

from ament_index_python.packages import get_package_share_directory
from std_msgs.msg import String

LARA_STATUS_TOPIC = '/mission_control/lara_status'

try:
    from lara_interfaces.srv import InterpretCommand, OrchestrateCommand
except ImportError:  # pragma: no cover — pacote ainda não compilado
    InterpretCommand = None  # type: ignore
    OrchestrateCommand = None  # type: ignore

try:
    from mission_control.locations import locations as _BILL_LOCATIONS
except ImportError:  # pragma: no cover — ambiente de teste sem geometry_msgs
    _BILL_LOCATIONS: Dict[str, Any] = {}

try:
    from thefuzz import process as _fuzz_process
except ImportError:  # pragma: no cover
    _fuzz_process = None


UNSUPPORTED_ACTIONS = frozenset({
    'BRING', 'GRASP', 'DELIVER',
})

PERCEPTION_ACTIONS = frozenset({'VISION_SEARCH', 'COUNT_ENTITIES'})
SPEAK_ACTIONS = frozenset({'SPEAK_RESULT', 'SPEAK_INFO'})

FALLBACK_SPEECH = 'Sorry, I still cannot do that action.'
UNKNOWN_LOCATION_SPEECH = "I don't know that location."

# Alvos que significam "qualquer coisa visível" (ex.: "identify the items").
GENERIC_TARGETS = frozenset({
    '', 'unknown', 'object', 'objects', 'item', 'items', 'thing', 'things',
    'everything', 'anything', 'stuff',
    'person', 'people', 'persons', 'someone', 'anyone', 'everyone',
})
PERSON_WORDS = frozenset({'person', 'people', 'persons', 'someone', 'anyone', 'everyone'})

# Categorias GPSR (lara_nlp/data/objects/objects.md), em minúsculas.
OBJECT_CATEGORIES: Dict[str, frozenset] = {
    'drink': frozenset({
        'gatorede', 'guarana', 'juice', 'nescau', 'uaizinho cola', 'uaizinho lemon',
    }),
    'fruit': frozenset({'apple', 'green apple', 'lemon', 'orange', 'passion fruit'}),
    'snack': frozenset({
        'gummy bear', 'peanuts', 'torcida pepper', 'torcida vinaigrette', 'tucs',
        'wavy potatos',
    }),
    'cleaning supply': frozenset({'brush', 'cloth', 'oil', 'soap', 'sponge', 'steel wool'}),
}


def _norm(text: Optional[str]) -> str:
    return ' '.join(str(text or '').lower().replace('_', ' ').split())


def _singular(text: str) -> str:
    if text.endswith('ies'):
        return text[:-3] + 'y'
    if text.endswith('s') and not text.endswith('ss'):
        return text[:-1]
    return text


def is_generic_target(target: Optional[str]) -> bool:
    return _norm(target) in GENERIC_TARGETS


def match_detections(target: Optional[str], detected: List[str]) -> List[str]:
    """Entidades de ``detected`` que satisfazem ``target`` (nome ou categoria GPSR)."""
    t = _norm(target)
    if t in GENERIC_TARGETS:
        return list(detected)
    category = OBJECT_CATEGORIES.get(_singular(t))
    matches = []
    for name in detected:
        n = _norm(name)
        if n == t or _singular(n) == _singular(t) or t in n or (category and n in category):
            matches.append(name)
    return matches


def join_names(names: List[str]) -> str:
    if not names:
        return ''
    if len(names) == 1:
        return names[0]
    return ', '.join(names[:-1]) + ' and ' + names[-1]


def describe_perception(
    action: str,
    target: Optional[str],
    detected: List[str],
    matches: List[str],
    location: Optional[str],
) -> str:
    """Frase falada com o resultado da percepção."""
    where = f' at the {location}' if location else ''
    if action == 'COUNT_ENTITIES':
        label = target if not is_generic_target(target) else 'items'
        return f'I counted {len(matches)} {label}{where}.'
    if is_generic_target(target):
        if detected:
            return f'I found {join_names(detected)}{where}.'
        return f'I did not find anything{where}.'
    if matches:
        return f'I found {join_names(matches)}{where}.'
    return f'I could not find {target}{where}.'

# Aliases GPSR / linguagem natural → chave em locations.py
# Planta arena: vermelho=cozinha, azul=quarto, verde=sala, roxo=jantar
LOCATION_ALIASES: Dict[str, str] = {
    # vermelho — cozinha
    'kitchen': 'shelf cozinha',
    'cozinha': 'shelf cozinha',
    # verde — sala
    'living room': 'living_room',
    'livingroom': 'living_room',
    'sala': 'living_room',
    'sala de estar': 'living_room',
    # azul — quarto
    'bedroom': 'bedroom',
    'quarto': 'bedroom',
    'home': 'bedroom',
    'start': 'instruction_point',
    # roxo — sala de jantar (office = GPSR / cmds E3 → mesma pose)
    'dining room': 'dining_room',
    'diningroom': 'dining_room',
    'sala de jantar': 'dining_room',
    'jantar': 'dining_room',
    'table': 'dining_room',
    'mesa': 'dining_room',
    'office': 'dining_room',
    'escritorio': 'dining_room',
    'escritório': 'dining_room',
    'desk': 'mesa_nav',
    'escrivaninha': 'mesa_nav',
    'entrance': 'entrance_door',
    'entrance door': 'entrance_door',
    'exit': 'exit door',
    'exit door': 'exit door',
    'door': 'entrance_door',
    'shelf': 'shelf',
    'operator': 'operator',
    'instruction point': 'instruction_point',
    'instruction_point': 'instruction_point',
}

FUZZY_LOCATION_THRESHOLD = 70


def flatten_actions(node: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extrai nós ACTION em ordem a partir de uma BT (SEQUENCE/ACTION)."""
    if not isinstance(node, dict):
        return []
    tipo = str(node.get('type', '')).upper()
    if tipo == 'ACTION':
        return [node]
    if tipo in ('SEQUENCE', 'SELECTOR', 'PARALLEL'):
        out: List[Dict[str, Any]] = []
        for child in node.get('children', []) or []:
            out.extend(flatten_actions(child))
        return out
    if tipo in ('RETRY', 'TIMEOUT'):
        child = node.get('child')
        return flatten_actions(child) if isinstance(child, dict) else []
    return []


def resolve_location(name: str) -> Tuple[Optional[str], str]:
    """Resolve nome GPSR/LARA para chave de locations.py.

    Ordem: match exato → alias → fuzzy (thefuzz). Retorna (chave|None, motivo).
    """
    raw = (name or '').strip()
    if not raw:
        return None, 'empty location name'

    keys = list(_BILL_LOCATIONS.keys()) if _BILL_LOCATIONS else []
    if raw in keys:
        return raw, 'exact'

    alias_key = raw.lower()
    aliased = LOCATION_ALIASES.get(alias_key)
    if aliased is not None:
        if not keys or aliased in keys:
            return aliased, f'alias:{alias_key}'
        return None, f'alias target missing: {aliased}'

    if _fuzz_process is not None and keys:
        match = _fuzz_process.extractOne(raw, keys)
        if match is not None:
            candidate, score = match[0], int(match[1])
            if score >= FUZZY_LOCATION_THRESHOLD:
                return candidate, f'fuzzy:{score}'
            return None, f'fuzzy too weak:{candidate}={score}'

    return None, 'no match'


class LaraMixin:
    """Mixin with async LARA clients, action prep and per-command cycle reset.

    Expects the host class to provide ``self.logger`` and ``self.node``
    (as Mission does). Call ``_lara_init()`` from the mission ``__init__``.
    """

    def _lara_init(self, log_prefix: str = 'LaraMixin') -> None:
        self.command_text: Optional[str] = None
        self.plan_json: Optional[str] = None
        self.rejection_text: Optional[str] = None
        self.answer_text: Optional[str] = None
        self.actions: List[Dict[str, Any]] = []
        self.action_index: int = 0
        self._pending_skill: Optional[str] = None
        self._pending_args: Dict[str, Any] = {}

        self._interpret_started = False
        self._interpret_done = False
        self._interpret_ok = False
        self._interpret_error = ''
        self._orchestrate_started = False
        self._orchestrate_done = False
        self._orchestrate_ok = False
        self._orchestrate_error = ''
        self._reset_action_tracking()

        self._lara_log_prefix = log_prefix

        self.qna = None
        try:
            from mission_control.context.answer_qwen import ContextualQuestionAnswering
            self.qna = ContextualQuestionAnswering()
            share = get_package_share_directory('mission_control')
            self.qna.load_context_from_file(f'{share}/bill.txt')
        except Exception as exc:  # noqa: BLE001
            self.logger.warning(f'{log_prefix}: contexto QnA não carregado: {exc}')

        self._interpret_client = None
        self._orchestrate_client = None
        if InterpretCommand is not None and OrchestrateCommand is not None:
            self._interpret_client = self.node.create_client(
                InterpretCommand, '/lara_nlp/interpret')
            self._orchestrate_client = self.node.create_client(
                OrchestrateCommand, '/lara_nlp/orchestrate')
        else:
            self.logger.error(
                f'{log_prefix}: lara_interfaces não disponível. '
                'Compile lara_interfaces/lara_nlp e source o overlay.'
            )

        if not hasattr(self.node, '_lara_status_pub'):
            self.node._lara_status_pub = self.node.create_publisher(
                String, LARA_STATUS_TOPIC, 10)

    def _on_interpret(self, future) -> None:
        try:
            resp = future.result()
            self._interpret_ok = bool(resp.success)
            self.plan_json = resp.plan_json if resp.success else None
            self._interpret_error = (
                '' if resp.success else (resp.error_message or 'interpret failed')
            )
        except Exception as exc:  # noqa: BLE001
            self._interpret_ok = False
            self.plan_json = None
            self._interpret_error = str(exc)
        self._interpret_done = True

    def _on_orchestrate(self, future) -> None:
        try:
            resp = future.result()
            self._orchestrate_ok = bool(resp.success)
            if resp.success:
                payload = json.loads(resp.execution_plan)
                bt = payload.get('behavior_tree') or {}
                self.actions = flatten_actions(bt)
                self.action_index = 0
                self._orchestrate_error = ''
            else:
                self.actions = []
                reason = resp.rejection_reason or 'rejected'
                try:
                    parsed = json.loads(reason)
                    intent = parsed.get('intent', '?')
                    missing: List[str] = []
                    for v in parsed.get('violations', []) or []:
                        missing.extend(v.get('missing', []) or [])
                    self.rejection_text = (
                        f'I could not execute intent {intent}. '
                        f"Missing: {', '.join(missing) or 'unknown fields'}."
                    )
                except Exception:  # noqa: BLE001
                    self.rejection_text = f'I could not understand the plan: {reason}'
                self._orchestrate_error = reason
        except Exception as exc:  # noqa: BLE001
            self._orchestrate_ok = False
            self.actions = []
            self._orchestrate_error = str(exc)
            self.rejection_text = f'Orchestration failed: {exc}'
        self._orchestrate_done = True

    def _start_interpret(self, command: str) -> bool:
        if self._interpret_client is None:
            self.rejection_text = 'LARA interpret service is not available.'
            return False
        if not self._interpret_client.service_is_ready():
            self.logger.warning('Waiting for /lara_nlp/interpret...')
            return False
        req = InterpretCommand.Request()
        req.command = command
        self._interpret_started = True
        self._interpret_done = False
        self._interpret_ok = False
        self._interpret_error = ''
        future = self._interpret_client.call_async(req)
        future.add_done_callback(self._on_interpret)
        return True

    def _start_orchestrate(self, plan_json: str) -> bool:
        if self._orchestrate_client is None:
            self.rejection_text = 'LARA orchestrate service is not available.'
            return False
        if not self._orchestrate_client.service_is_ready():
            self.logger.warning('Waiting for /lara_nlp/orchestrate...')
            return False
        req = OrchestrateCommand.Request()
        req.plan_json = plan_json
        self._orchestrate_started = True
        self._orchestrate_done = False
        self._orchestrate_ok = False
        self._orchestrate_error = ''
        future = self._orchestrate_client.call_async(req)
        future.add_done_callback(self._on_orchestrate)
        return True

    def _publish_lara_status(
        self,
        action: str,
        params: Dict[str, Any],
        outcome: str,
        detail: str = '',
        **extra: Any,
    ) -> None:
        """Publica o resultado real de uma ação em ``/mission_control/lara_status``.

        Eventos ``phase='dispatch'`` saem quando a ação é preparada (um por
        ação, consumidos pela comparação BT↔MC do metrics_collector); eventos
        ``phase='result'`` saem quando a skill termina, com duração e o que
        foi percebido.
        """
        pub = getattr(self.node, '_lara_status_pub', None)
        if pub is None:
            return
        payload = {
            'action': action,
            'params': params,
            'outcome': outcome,
            'detail': detail,
            'phase': 'dispatch',
            'ts': time.time(),
            'command': self.command_text or '',
            'prefix': getattr(self, '_lara_log_prefix', 'LaraMixin'),
            **extra,
        }
        msg = String()
        msg.data = json.dumps(payload, ensure_ascii=False, default=str)
        pub.publish(msg)

    def _prepare_action(self, action: Dict[str, Any]) -> None:
        name = str(action.get('name', '')).upper()
        params = action.get('params') or {}
        self._pending_skill = None
        self._pending_args = {}
        self.answer_text = None
        self._current_action = {'name': name, 'params': params}
        self._action_started_at = time.time()
        self._prepared_outcome = 'ok'
        prefix = getattr(self, '_lara_log_prefix', 'LaraMixin')

        if name in UNSUPPORTED_ACTIONS:
            self.logger.warning(
                f'{prefix}: ação não suportada no bill_ws ainda: {name} {params}'
            )
            self._prepared_outcome = 'unsupported'
            self._publish_lara_status(
                name, params, 'unsupported',
                detail='ação não suportada no bill_ws ainda',
            )
            self._pending_skill = 'Speak'
            self._pending_args = {'text': FALLBACK_SPEECH}
            return

        if name == 'NAVIGATE':
            raw_location = str(params.get('location') or '').strip()
            self._last_location = raw_location or None
            resolved, reason = resolve_location(raw_location)
            if resolved is None:
                self.logger.warning(
                    f'{prefix}: location não resolvida '
                    f'"{raw_location}" ({reason})'
                )
                self._prepared_outcome = 'location_unresolved'
                self._publish_lara_status(
                    name, params, 'location_unresolved', detail=reason,
                )
                self._pending_skill = 'Speak'
                self._pending_args = {'text': UNKNOWN_LOCATION_SPEECH}
                return
            self.logger.info(
                f'{prefix}: NAVIGATE "{raw_location}" -> "{resolved}" ({reason})'
            )
            self._publish_lara_status(
                name, params, 'ok',
                detail=f'{raw_location} -> {resolved} ({reason})',
            )
            self._pending_skill = 'GoToLocation'
            self._pending_args = {'location_name': resolved}
            return

        if name in PERCEPTION_ACTIONS:
            target, wants_people = self._perception_target(params)
            if wants_people:
                self._pending_skill = 'RecognizeFaces'
                self._pending_args = {}
            else:
                # RecognizeObject exige model_name (padrão GPSR / arena)
                self._pending_skill = 'RecognizeObject'
                self._pending_args = {'model_name': 'preCBR.pt'}
            self._publish_lara_status(
                name, params, 'ok',
                detail=f'{self._pending_skill} queued (target={target!r})',
            )
            return

        if name == 'FOLLOW':
            self.logger.warning(
                f'{prefix}: FOLLOW parcial — RecognizeFaces '
                '(FollowPerson exige PoseStamped ainda não ligado).'
            )
            self._publish_lara_status(
                name, params, 'ok',
                detail='FOLLOW parcial — RecognizeFaces',
            )
            self._pending_skill = 'RecognizeFaces'
            self._pending_args = {}
            return

        if name in SPEAK_ACTIONS and self._last_perception is not None:
            self._pending_skill = 'Speak'
            self._pending_args = {'text': self._last_perception['summary']}
            self._publish_lara_status(name, params, 'ok', detail='speak perception result')
            return

        if name in SPEAK_ACTIONS or name == 'INTERACT':
            target = params.get('target') or params.get('object') or 'operator'
            self._pending_skill = 'Speak'
            self._pending_args = {
                'text': f'I completed the interaction regarding {target}.'
            }
            self._publish_lara_status(name, params, 'ok', detail='speak queued')
            return

        if name == 'ANSWER_QUESTION':
            question = self.command_text or 'what can you tell me'
            try:
                if self.qna is None:
                    raise RuntimeError('ContextualQuestionAnswering unavailable')
                self.answer_text = self.qna.ask_question(question)
            except Exception as exc:  # noqa: BLE001
                self.logger.error(f'QnA failed: {exc}')
                self.answer_text = 'I could not answer that question.'
            self._pending_skill = 'Speak'
            self._pending_args = {'text': self.answer_text}
            self._publish_lara_status(name, params, 'ok', detail='qna answered')
            return

        self.logger.warning(f'{prefix}: ação desconhecida {name}; fallback Speak.')
        self._prepared_outcome = 'unsupported'
        self._publish_lara_status(
            name, params, 'unsupported', detail='ação desconhecida',
        )
        self._pending_skill = 'Speak'
        self._pending_args = {'text': FALLBACK_SPEECH}

    @staticmethod
    def _perception_target(params: Dict[str, Any]) -> Tuple[Optional[str], bool]:
        """(alvo, procura pessoas?) a partir dos params de VISION_SEARCH/COUNT_ENTITIES."""
        person = params.get('target')
        obj = params.get('object')
        if person and not is_generic_target(person):
            return person, True
        if obj:
            return obj, _norm(obj) in PERSON_WORDS
        if person:
            return person, True
        return None, False

    def _read_perception(self, action: str, params: Dict[str, Any]) -> Dict[str, Any]:
        target, _ = self._perception_target(params)
        if self._pending_skill == 'RecognizeFaces':
            items = self.skills_manager.get_skill_object('RecognizeFaces').get_recognized_faces()
        else:
            items = self.skills_manager.get_skill_object('RecognizeObject').get_recognized_objects()
        detected = [str(n) for n in (getattr(i, 'name', None) for i in items or []) if n]
        matches = match_detections(target, detected)
        if action == 'COUNT_ENTITIES':
            success = True
        else:
            success = bool(matches)
        return {
            'action': action,
            'target': target,
            'detected': detected,
            'matches': matches,
            'count': len(matches),
            'success': success,
            'location': self._last_location,
            'summary': describe_perception(action, target, detected, matches, self._last_location),
        }

    def _next_action_name(self) -> str:
        nxt = self.action_index + 1
        if nxt < len(self.actions):
            return str(self.actions[nxt].get('name', '')).upper()
        return ''

    def _finish_action(self) -> Optional[Tuple[str, Dict[str, Any]]]:
        """Avalia a skill que acabou de terminar; devolve (skill, args) de seguimento ou None."""
        action = self._current_action or {}
        name = action.get('name', '')
        params = action.get('params') or {}
        skill = self._pending_skill
        result: Dict[str, Any] = {
            'phase': 'result',
            'skill': skill,
            'duration_s': round(time.time() - (self._action_started_at or time.time()), 3),
        }
        followup: Optional[Tuple[str, Dict[str, Any]]] = None
        success = True
        detail = ''

        if self._prepared_outcome != 'ok':
            success = False
            detail = self._prepared_outcome
            if self._prepared_outcome == 'location_unresolved':
                self._plan_aborted = True
        elif name == 'NAVIGATE' and skill == 'GoToLocation':
            success = self.skills_manager.get_skill_object('GoToLocation').get_last_success()
            if not success:
                detail = f'could not reach {self._last_location}'
                self._plan_aborted = True
                followup = ('Speak', {'text': f'I could not reach the {self._last_location}.'})
        elif name in PERCEPTION_ACTIONS and skill in ('RecognizeObject', 'RecognizeFaces'):
            perception = self._read_perception(name, params)
            self._last_perception = perception
            success = perception['success']
            detail = perception['summary']
            result.update({
                k: perception[k] for k in ('target', 'detected', 'matches', 'count', 'location')
            })
            if not success and not is_generic_target(perception['target']):
                self._plan_aborted = True
            if name == 'VISION_SEARCH' and self._next_action_name() not in SPEAK_ACTIONS:
                followup = ('Speak', {'text': perception['summary']})

        if not success:
            self._plan_failures.append(f'{name}:{detail or "failed"}')
        result['success'] = success
        self._publish_lara_status(
            name, params, 'success' if success else 'failed', detail=detail, **result,
        )
        prefix = getattr(self, '_lara_log_prefix', 'LaraMixin')
        self.logger.info(
            f'{prefix}: {name} terminou em {result["duration_s"]}s '
            f'success={success} {detail}'
        )
        return followup

    def _dispatch_step(self) -> bool:
        """Avança um tick do despacho das ações; True quando o plano terminou."""
        if self._pending_skill is None:
            return True
        if not self.skills_manager.execute(self._pending_skill, **self._pending_args):
            return False
        if self._followup_active:
            self._followup_active = False
        else:
            followup = self._finish_action()
            if followup is not None:
                self._pending_skill, self._pending_args = followup
                self._followup_active = True
                return False
        if self._plan_aborted:
            self._pending_skill = None
            return True
        self.action_index += 1
        if self.action_index >= len(self.actions):
            self._pending_skill = None
            return True
        self._prepare_action(self.actions[self.action_index])
        return False

    @property
    def plan_succeeded(self) -> bool:
        return not self._plan_failures

    def _reset_action_tracking(self) -> None:
        self._current_action: Optional[Dict[str, Any]] = None
        self._action_started_at: Optional[float] = None
        self._prepared_outcome = 'ok'
        self._followup_active = False
        self._plan_aborted = False
        self._plan_failures: List[str] = []
        self._last_perception: Optional[Dict[str, Any]] = None
        self._last_location: Optional[str] = None

    def _reset_lara_cycle(self) -> None:
        self.command_text = None
        self.plan_json = None
        self.rejection_text = None
        self.answer_text = None
        self.actions = []
        self.action_index = 0
        self._pending_skill = None
        self._pending_args = {}
        self._interpret_started = False
        self._interpret_done = False
        self._interpret_ok = False
        self._interpret_error = ''
        self._orchestrate_started = False
        self._orchestrate_done = False
        self._orchestrate_ok = False
        self._orchestrate_error = ''
        self._reset_action_tracking()
