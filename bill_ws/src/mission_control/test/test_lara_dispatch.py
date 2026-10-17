"""Despacho LARA → skills com percepção (sem rclpy/Nav2: skills e nó falsos)."""
import json
import sys
import types
from typing import Any, Dict, List


def _stub_ros_modules() -> None:
    """Permite importar lara_support fora do ambiente ROS."""
    if 'ament_index_python.packages' not in sys.modules:
        try:
            import ament_index_python.packages  # noqa: F401
        except ImportError:
            pkg = types.ModuleType('ament_index_python')
            sub = types.ModuleType('ament_index_python.packages')
            sub.get_package_share_directory = lambda name: '/nonexistent'
            pkg.packages = sub
            sys.modules['ament_index_python'] = pkg
            sys.modules['ament_index_python.packages'] = sub
    try:
        import std_msgs.msg  # noqa: F401
    except ImportError:
        pkg = types.ModuleType('std_msgs')
        sub = types.ModuleType('std_msgs.msg')

        class String:  # noqa: D401
            def __init__(self):
                self.data = ''

        sub.String = String
        pkg.msg = sub
        sys.modules['std_msgs'] = pkg
        sys.modules['std_msgs.msg'] = sub
    try:
        import mission_control.locations  # noqa: F401
    except Exception:  # noqa: BLE001 — geometry_msgs ausente
        loc = types.ModuleType('mission_control.locations')
        loc.locations = {
            'shelf': object(), 'shelf cozinha': object(), 'living_room': object(),
            'bedroom': object(), 'dining_room': object(),
        }
        sys.modules['mission_control.locations'] = loc


_stub_ros_modules()

from mission_control.missions import lara_support  # noqa: E402
from mission_control.missions.lara_support import (  # noqa: E402
    LaraMixin, describe_perception, match_detections,
)


class _Named:
    def __init__(self, name: str):
        self.name = name


class _FakeSkill:
    def __init__(self):
        self.success = True
        self.items: List[_Named] = []

    def get_last_success(self):
        return self.success

    def get_recognized_objects(self):
        return self.items

    def get_recognized_faces(self):
        return self.items


class _FakeSkillsManager:
    """Cada skill termina na segunda chamada (a primeira é o reset)."""

    def __init__(self):
        self.calls: List[tuple] = []
        self.skills = {n: _FakeSkill() for n in (
            'GoToLocation', 'RecognizeObject', 'RecognizeFaces', 'Speak')}
        self._current = None

    def execute(self, name: str, **kwargs) -> bool:
        if self._current != name:
            self._current = name
            self.calls.append((name, kwargs))
            return False
        self._current = None
        return True

    def get_skill_object(self, name: str):
        return self.skills[name]


class _Pub:
    def __init__(self):
        self.events: List[Dict[str, Any]] = []

    def publish(self, msg):
        self.events.append(json.loads(msg.data))


class _Logger:
    def info(self, *a, **k):
        pass

    warning = error = info


class _Mission(LaraMixin):
    def __init__(self):
        self.logger = _Logger()
        self.node = types.SimpleNamespace(_lara_status_pub=_Pub())
        self.skills_manager = _FakeSkillsManager()
        self.command_text = 'cmd'
        self._reset_action_tracking()
        self._lara_log_prefix = 'Test'
        self.qna = None

    def run(self, actions: List[Dict[str, Any]], limit: int = 100) -> None:
        self.actions = actions
        self.action_index = 0
        self._prepare_action(actions[0])
        for _ in range(limit):
            if self._dispatch_step():
                return
        raise AssertionError('dispatch não terminou')


def _act(name: str, **params) -> Dict[str, Any]:
    return {'type': 'ACTION', 'name': name, 'params': params}


def _results(m: _Mission) -> List[Dict[str, Any]]:
    return [e for e in m.node._lara_status_pub.events if e.get('phase') == 'result']


def test_match_by_name_category_and_generic():
    detected = ['Sponge', 'Soap', 'Apple']
    assert match_detections('items', detected) == detected
    assert match_detections('soap', detected) == ['Soap']
    assert match_detections('cleaning supplies', detected) == ['Sponge', 'Soap']
    assert match_detections('fruits', detected) == ['Apple']
    assert match_detections('Juice', detected) == []


def test_describe_generic_and_count():
    assert describe_perception(
        'VISION_SEARCH', 'items', ['Sponge', 'Soap'], ['Sponge', 'Soap'], 'shelf',
    ) == 'I found Sponge and Soap at the shelf.'
    assert describe_perception(
        'COUNT_ENTITIES', 'fruits', ['Apple'], ['Apple'], 'kitchen',
    ) == 'I counted 1 fruits at the kitchen.'


def test_navigate_then_identify_items_speaks_detections():
    m = _Mission()
    m.skills_manager.skills['RecognizeObject'].items = [_Named('Sponge'), _Named('Soap')]
    m.run([_act('NAVIGATE', location='shelf'), _act('VISION_SEARCH', object='items')])

    skills = [c[0] for c in m.skills_manager.calls]
    assert skills == ['GoToLocation', 'RecognizeObject', 'Speak']
    assert m.skills_manager.calls[-1][1]['text'] == 'I found Sponge and Soap at the shelf.'
    res = _results(m)
    assert [r['action'] for r in res] == ['NAVIGATE', 'VISION_SEARCH']
    assert res[1]['detected'] == ['Sponge', 'Soap'] and res[1]['success']
    assert all('duration_s' in r for r in res)
    assert m.plan_succeeded


def test_navigation_failure_aborts_plan():
    m = _Mission()
    m.skills_manager.skills['GoToLocation'].success = False
    m.run([_act('NAVIGATE', location='shelf'), _act('VISION_SEARCH', object='items')])

    skills = [c[0] for c in m.skills_manager.calls]
    assert skills == ['GoToLocation', 'Speak']
    assert not m.plan_succeeded


def test_find_person_uses_faces_and_reports_missing():
    m = _Mission()
    m.skills_manager.skills['RecognizeFaces'].items = [_Named('Alice')]
    m.run([_act('NAVIGATE', location='kitchen'), _act('VISION_SEARCH', target='Samuel')])

    assert [c[0] for c in m.skills_manager.calls] == ['GoToLocation', 'RecognizeFaces', 'Speak']
    assert m.skills_manager.calls[-1][1]['text'] == 'I could not find Samuel at the kitchen.'
    assert not m.plan_succeeded


def test_count_then_speak_result_uses_count():
    m = _Mission()
    m.skills_manager.skills['RecognizeObject'].items = [
        _Named('Apple'), _Named('Orange'), _Named('Juice')]
    m.run([
        _act('NAVIGATE', location='kitchen'),
        _act('COUNT_ENTITIES', object='fruits'),
        _act('SPEAK_RESULT', destination='operator'),
    ])

    assert [c[0] for c in m.skills_manager.calls] == ['GoToLocation', 'RecognizeObject', 'Speak']
    assert m.skills_manager.calls[-1][1]['text'] == 'I counted 2 fruits at the kitchen.'
    assert m.plan_succeeded


def test_unsupported_action_marks_failure_but_continues():
    m = _Mission()
    m.run([_act('GRASP', object='Apple'), _act('SPEAK_INFO', object='Apple')])
    assert [c[0] for c in m.skills_manager.calls] == ['Speak', 'Speak']
    assert not m.plan_succeeded
    assert 'COUNT_ENTITIES' not in lara_support.UNSUPPORTED_ACTIONS
