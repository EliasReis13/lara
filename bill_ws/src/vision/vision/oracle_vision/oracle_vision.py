#!/usr/bin/env python3
"""Visão oráculo para a simulação: responde ``recognize_object`` e
``recognize_faces`` a partir de um gabarito do mundo, sem câmera nem YOLO.

O local atual do robô é o último destino alcançado com sucesso, lido de
``/go_to_location/result``. A resposta tem o mesmo formato dos serviços
reais, então o ``mission_control`` não distingue oráculo de visão real.

Parâmetros:
    world_file (str): YAML com ``locations`` (default: share/vision/oracle_world.yaml).
    initial_location (str): local assumido antes da primeira navegação.
    latency_min_s / latency_max_s (float): latência artificial por chamada.
    detection_probability (float): chance de cada entidade ser detectada.
    seed (int): semente do sorteio (latência e detecção); <0 = aleatória.

Uso::

    ros2 run vision oracle_vision
    ros2 service call /recognize_object bill_interfaces/srv/RecognizeObjectSrv "{model_name: 'preCBR.pt'}"
"""
from __future__ import annotations

import json
import os
import random
import threading
import time
from typing import Any, Dict, List, Optional

import yaml

WORLD_TOPIC_RESULT = '/go_to_location/result'
ORACLE_STATUS_TOPIC = '/oracle_vision/detections'


def load_world(path: str) -> Dict[str, Dict[str, List[str]]]:
    """Lê o YAML e resolve ``same_as`` em ``{local: {objects, people}}``."""
    with open(path, 'r', encoding='utf-8') as f:
        raw = yaml.safe_load(f) or {}
    entries: Dict[str, Any] = raw.get('locations') or {}

    def resolve(name: str, seen: frozenset) -> Dict[str, List[str]]:
        entry = entries.get(name) or {}
        ref = entry.get('same_as')
        if ref:
            if ref in seen:
                raise ValueError(f'same_as cíclico em {name!r}')
            return resolve(ref, seen | {name})
        return {
            'objects': [str(o) for o in entry.get('objects') or []],
            'people': [str(p) for p in entry.get('people') or []],
        }

    return {name: resolve(name, frozenset()) for name in entries}


def observe(
    world: Dict[str, Dict[str, List[str]]],
    location: Optional[str],
    kind: str,
    detection_probability: float = 1.0,
    rng: Optional[random.Random] = None,
) -> List[str]:
    """Entidades (``objects``/``people``) visíveis em ``location``."""
    if not location or location not in world:
        return []
    items = list(world[location].get(kind) or [])
    if detection_probability >= 1.0:
        return items
    rng = rng or random.Random()
    return [i for i in items if rng.random() < detection_probability]


def fake_boxes(n: int, width: int = 640, height: int = 480) -> List[List[int]]:
    """Caixas ``[x1, y1, x2, y2]`` lado a lado, só para preencher a resposta."""
    if n <= 0:
        return []
    step = max(1, width // n)
    return [
        [i * step, height // 4, min(width, (i + 1) * step - 1), 3 * height // 4]
        for i in range(n)
    ]


def main(args=None) -> None:
    """Ponto de entrada do executável ``oracle_vision``."""
    import rclpy
    from ament_index_python.packages import get_package_share_directory
    from bill_interfaces.srv import RecognizeFacesSrv, RecognizeObjectSrv
    from rclpy.callback_groups import ReentrantCallbackGroup
    from rclpy.executors import MultiThreadedExecutor
    from rclpy.node import Node
    from std_msgs.msg import String

    class OracleVisionNode(Node):
        def __init__(self) -> None:
            super().__init__('oracle_vision')
            default_world = os.path.join(
                get_package_share_directory('vision'), 'oracle_world.yaml')
            self.declare_parameter('world_file', default_world)
            self.declare_parameter('initial_location', 'instruction_point')
            self.declare_parameter('latency_min_s', 0.5)
            self.declare_parameter('latency_max_s', 2.5)
            self.declare_parameter('detection_probability', 1.0)
            self.declare_parameter('seed', -1)

            world_file = self.get_parameter('world_file').value
            self._world = load_world(world_file)
            self._location: Optional[str] = self.get_parameter('initial_location').value
            self._lat_min = float(self.get_parameter('latency_min_s').value)
            self._lat_max = max(self._lat_min, float(self.get_parameter('latency_max_s').value))
            self._p_detect = float(self.get_parameter('detection_probability').value)
            seed = int(self.get_parameter('seed').value)
            self._rng = random.Random(None if seed < 0 else seed)
            self._lock = threading.Lock()

            group = ReentrantCallbackGroup()
            self.create_subscription(
                String, WORLD_TOPIC_RESULT, self._on_nav_result, 10,
                callback_group=group)
            self._pub = self.create_publisher(String, ORACLE_STATUS_TOPIC, 10)
            self.create_service(
                RecognizeObjectSrv, 'recognize_object', self._on_objects,
                callback_group=group)
            self.create_service(
                RecognizeFacesSrv, 'recognize_faces', self._on_faces,
                callback_group=group)

            self.get_logger().info(
                f'oracle_vision pronto: {len(self._world)} locais de {world_file}; '
                f'local inicial={self._location!r}, latência='
                f'[{self._lat_min}, {self._lat_max}] s, p_detect={self._p_detect}')

        def _on_nav_result(self, msg: String) -> None:
            try:
                ev = json.loads(msg.data)
            except (json.JSONDecodeError, TypeError):
                return
            with self._lock:
                self._location = ev.get('location') if ev.get('success') else None
            self.get_logger().info(f'Local atual: {self._location!r}')

        def _sample(self, kind: str) -> tuple:
            with self._lock:
                location = self._location
                latency = self._rng.uniform(self._lat_min, self._lat_max)
                found = observe(self._world, location, kind, self._p_detect, self._rng)
            time.sleep(latency)
            payload = {
                'kind': kind,
                'location': location,
                'detected': found,
                'latency_s': round(latency, 3),
                'ts': time.time(),
            }
            out = String()
            out.data = json.dumps(payload, ensure_ascii=False)
            self._pub.publish(out)
            self.get_logger().info(
                f'[{kind}] local={location!r} -> {found} ({latency:.2f}s)')
            return found, fake_boxes(len(found))

        def _on_objects(self, request, response):
            names, boxes = self._sample('objects')
            response.recognized_objects = names
            response.x1 = [b[0] for b in boxes]
            response.y1 = [b[1] for b in boxes]
            response.x2 = [b[2] for b in boxes]
            response.y2 = [b[3] for b in boxes]
            response.image_paths = []
            return response

        def _on_faces(self, request, response):
            names, boxes = self._sample('people')
            response.recognized_names = names
            response.x_positions = [b[0] for b in boxes]
            response.y_positions = [b[1] for b in boxes]
            response.widths = [b[2] - b[0] for b in boxes]
            response.heights = [b[3] - b[1] for b in boxes]
            response.image_paths = []
            if hasattr(response, 'individual_image_paths'):
                response.individual_image_paths = []
            return response

    rclpy.init(args=args)
    node = OracleVisionNode()
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        executor.shutdown()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
