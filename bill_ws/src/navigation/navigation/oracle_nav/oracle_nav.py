"""Navegação oráculo: ``go_to_location`` sem física, para validar a LARA.

Anuncia o mesmo serviço ``go_to_location`` (``GoToLocationSrv``) que o nó real,
espera ``nav_duration_s`` e responde sucesso (com probabilidade
``success_rate``) se o local existir em ``mission_control.locations``.
Publica em ``/go_to_location/result`` o mesmo JSON do nó real, com
``"nav_mode": "oracle"``, para o ``oracle_vision`` e o ``metrics_collector``.

Uso::

    ros2 run navigation oracle_nav --ros-args -p nav_duration_s:=1.0
"""
import importlib
import json
import math
import random
import time

import rclpy
from bill_interfaces.srv import GoToLocationSrv
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from std_msgs.msg import String

RESULT_TOPIC = "/go_to_location/result"


def _load_locations() -> dict:
    import mission_control.locations as locations_mod

    importlib.reload(locations_mod)
    return dict(locations_mod.locations)


def _pose_dict(pose) -> dict:
    q = pose.orientation
    yaw = math.atan2(2.0 * (q.w * q.z + q.x * q.y), 1.0 - 2.0 * (q.y * q.y + q.z * q.z))
    return {
        "x": round(pose.position.x, 4),
        "y": round(pose.position.y, 4),
        "yaw": round(yaw, 4),
    }


class OracleNavNode(Node):
    def __init__(self):
        super().__init__("oracle_nav")
        self.declare_parameter("nav_duration_s", 1.0)
        self.declare_parameter("success_rate", 1.0)
        self.declare_parameter("seed", -1)
        seed = int(self.get_parameter("seed").value)
        self._rng = random.Random(None if seed < 0 else seed)
        self._result_pub = self.create_publisher(String, RESULT_TOPIC, 10)
        self.create_service(
            GoToLocationSrv,
            "go_to_location",
            self._callback,
            callback_group=ReentrantCallbackGroup(),
        )
        self.get_logger().info("oracle_nav pronto: go_to_location sem física.")

    def _callback(self, request, response):
        location_name = request.location_name
        start = time.time()
        locations = _load_locations()
        pose = locations.get(location_name)
        if pose is None:
            self.get_logger().warning(f"Local desconhecido: {location_name}")
            self._publish_result(
                {
                    "location": location_name,
                    "success": False,
                    "result": "UNKNOWN_LOCATION",
                    "duration_s": 0.0,
                    "retries": 0,
                    "failure_reason": f"UNKNOWN_LOCATION: '{location_name}' não existe em locations.py",
                    "nav_mode": "oracle",
                    "ts": time.time(),
                }
            )
            response.success = False
            return response

        time.sleep(max(0.0, float(self.get_parameter("nav_duration_s").value)))
        success = self._rng.random() < float(self.get_parameter("success_rate").value)
        goal = _pose_dict(pose)
        self._publish_result(
            {
                "location": location_name,
                "success": success,
                "result": "SUCCEEDED" if success else "FAILED",
                "duration_s": round(time.time() - start, 3),
                "retries": 0,
                "path_length_m": 0.0,
                "final_error_m": 0.0 if success else None,
                "final_yaw_error_rad": 0.0 if success else None,
                "goal_pose": goal,
                "final_pose": goal if success else None,
                "failure_reason": None if success else "ORACLE_SIMULATED_FAILURE (success_rate)",
                "nav_mode": "oracle",
                "ts": time.time(),
            }
        )
        response.success = success
        return response

    def _publish_result(self, payload: dict) -> None:
        msg = String()
        msg.data = json.dumps(payload, ensure_ascii=False)
        self._result_pub.publish(msg)
        self.get_logger().info(
            f"[metrics] location={payload.get('location')} "
            f"success={payload.get('success')} dur={payload.get('duration_s')}s (oracle)"
        )


def main(args=None):
    rclpy.init(args=args)
    node = OracleNavNode()
    executor = MultiThreadedExecutor(num_threads=2)
    executor.add_node(node)
    try:
        executor.spin()
    finally:
        executor.shutdown()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
