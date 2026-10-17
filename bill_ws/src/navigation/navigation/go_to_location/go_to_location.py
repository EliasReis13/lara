"""Serviço go_to_location → Nav2 NavigateToPose.

O serviço é anunciado *antes* de o Nav2 estar activo para o LARA/BT não
ficarem pendurados enquanto o SLAM sobe. A espera pelo Nav2 consulta
``<nó>/get_state`` a partir deste nó (MultiThreadedExecutor) e regista o
estado periodicamente, em vez de ``BasicNavigator.waitUntilNav2Active``
(bloqueia sem timeout nem diagnóstico).

O BasicNavigator NÃO pode entrar em nenhum executor: os seus métodos fazem
``rclpy.spin_until_future_complete(self, ...)`` no executor global, e ter o
nó também noutro executor corrompe o wait set ("wait set index ... out of
bounds"). As chamadas ao navigator são serializadas por ``nav_lock``.

Ao terminar cada goal, publica JSON em ``/go_to_location/result``.
"""
from __future__ import annotations

import importlib
import json
import math
import re
import subprocess
import threading
import time

import rclpy
from bill_interfaces.srv import GoToLocationSrv
from geometry_msgs.msg import PoseStamped
from lifecycle_msgs.srv import GetState
from nav2_simple_commander.robot_navigator import BasicNavigator, TaskResult
from rclpy.callback_groups import ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from rclpy.parameter import Parameter
from std_msgs.msg import String


def _load_locations():
    import mission_control.locations as loc_mod

    importlib.reload(loc_mod)
    return loc_mod.locations


def _yaw_from_quat(q) -> float:
    return math.atan2(
        2.0 * (q.w * q.z + q.x * q.y),
        1.0 - 2.0 * (q.y * q.y + q.z * q.z),
    )


def _pose_xy_yaw(pose) -> tuple[float, float, float]:
    return (
        float(pose.position.x),
        float(pose.position.y),
        _yaw_from_quat(pose.orientation),
    )


def _euclid(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _yaw_err(a: float, b: float) -> float:
    d = (a - b + math.pi) % (2.0 * math.pi) - math.pi
    return abs(d)


# nav2_msgs/action/{FollowPath,ComputePathToPose} (Jazzy). O bt_navigator
# repassa o código da ação que falhou e costuma deixar error_msg vazio.
NAV2_ERROR_NAMES = {
    100: "FOLLOW_PATH_UNKNOWN",
    101: "INVALID_CONTROLLER",
    102: "CONTROLLER_TF_ERROR",
    103: "INVALID_PATH",
    104: "PATIENCE_EXCEEDED",
    105: "FAILED_TO_MAKE_PROGRESS",
    106: "NO_VALID_CONTROL",
    107: "CONTROLLER_TIMED_OUT",
    200: "PLANNER_UNKNOWN",
    201: "INVALID_PLANNER",
    202: "PLANNER_TF_ERROR",
    203: "START_OUTSIDE_MAP",
    204: "GOAL_OUTSIDE_MAP",
    205: "START_OCCUPIED",
    206: "GOAL_OCCUPIED",
    207: "PLANNER_TIMEOUT",
    208: "NO_VALID_PATH",
}

_GZ_TRIPLE_RE = re.compile(r"\[\s*(\S+)\s+(\S+)\s+(\S+)\s*\]")
TIPPED_THRESHOLD_DEG = 30.0


def _gz_model_tilt(model_name: str, timeout_s: float = 5.0) -> dict | None:
    """Inclinação real do modelo no Gazebo (``gz model -p``); None se indisponível.

    O /odom do plugin mecanum é 2D e o robô não tem IMU: só o Gazebo sabe
    se o robô tombou.
    """
    try:
        out = subprocess.run(
            ["gz", "model", "-m", model_name, "-p"],
            capture_output=True, text=True, timeout=timeout_s,
        ).stdout
    except (OSError, subprocess.TimeoutExpired):
        return None
    idx = out.find("Pose [")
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
    (_x, _y, z), (roll, pitch, _yaw) = triples[0], triples[1]
    cos_tilt = max(-1.0, min(1.0, math.cos(roll) * math.cos(pitch)))
    tilt_deg = math.degrees(math.acos(cos_tilt))
    return {
        "z": round(z, 3),
        "roll": round(roll, 3),
        "pitch": round(pitch, 3),
        "tilt_deg": round(tilt_deg, 1),
        "tipped": tilt_deg > TIPPED_THRESHOLD_DEG,
    }


class GoToLocationNode(Node):
    def __init__(self):
        super().__init__("go_to_location_node")
        self._cb_group = ReentrantCallbackGroup()

        # "" ou "robot_localization" = não é lifecycle, não se espera por ele.
        self.declare_parameter("nav2_localizer", "slam_toolbox")
        self.declare_parameter("nav_ready_timeout_s", 300.0)
        # Modelo no Gazebo para checar tombamento em falhas ("" desliga).
        self.declare_parameter("sim_model_name", "bill_robot")
        # use_sim_time já é declarado pelo rclpy (TimeSource); redeclarar lança
        # ParameterAlreadyDeclaredException.
        self._use_sim = (
            self.get_parameter("use_sim_time").get_parameter_value().bool_value
        )
        self._localizer = (
            self.get_parameter("nav2_localizer").get_parameter_value().string_value
        )
        self._nav_ready_timeout = float(
            self.get_parameter("nav_ready_timeout_s").get_parameter_value().double_value
        )
        self._sim_model_name = (
            self.get_parameter("sim_model_name").get_parameter_value().string_value
        )

        self._nav_ready = threading.Event()
        self.nav_lock = threading.Lock()
        self.goal_counter = 0
        self.navigator = None

        self._result_pub = self.create_publisher(String, "/go_to_location/result", 10)
        # Anunciar cedo — BT/LARA encontram o serviço mesmo com SLAM a subir.
        self.srv = self.create_service(
            GoToLocationSrv,
            "go_to_location",
            self.go_to_location_callback,
            callback_group=self._cb_group,
        )
        self.get_logger().info(
            f"go_to_location anunciado (à espera de Nav2/"
            f"{self._localizer}, use_sim_time={self._use_sim})..."
        )

    def _lifecycle_nodes(self) -> list[str]:
        nodes = []
        if self._localizer and self._localizer != "robot_localization":
            nodes.append(self._localizer)
        nodes.append("bt_navigator")
        return nodes

    def _get_lifecycle_state(self, client) -> str:
        if not client.service_is_ready():
            return "service_unavailable"
        done = threading.Event()
        future = client.call_async(GetState.Request())
        future.add_done_callback(lambda _f: done.set())
        if not done.wait(timeout=5.0):
            future.cancel()
            return "no_response"
        result = future.result()
        return result.current_state.label if result is not None else "no_response"

    def _wait_for_active(self, node_name: str, log_period_s: float = 10.0) -> None:
        """Bloqueia até ``node_name`` estar ``active``. Corre fora do executor."""
        client = self.create_client(
            GetState, f"{node_name}/get_state", callback_group=self._cb_group
        )
        t0 = time.monotonic()
        last_log = -log_period_s
        try:
            while rclpy.ok():
                state = self._get_lifecycle_state(client)
                if state == "active":
                    self.get_logger().info(f"{node_name} active")
                    return
                elapsed = time.monotonic() - t0
                if elapsed - last_log >= log_period_s:
                    self.get_logger().info(
                        f"À espera de {node_name} (estado={state}, {elapsed:.0f}s)"
                    )
                    last_log = elapsed
                time.sleep(1.0)
        finally:
            self.destroy_client(client)

    def wait_for_nav2(self) -> None:
        self.get_logger().info(
            f"Waiting for Nav2 (lifecycle={self._lifecycle_nodes()}, "
            f"use_sim_time={self._use_sim})..."
        )
        for node_name in self._lifecycle_nodes():
            self._wait_for_active(node_name)
        if not rclpy.ok():
            return

        navigator = BasicNavigator()
        if self._use_sim:
            navigator.set_parameters(
                [Parameter("use_sim_time", Parameter.Type.BOOL, True)]
            )
        navigator.initial_pose_received = True
        self.navigator = navigator
        self._nav_ready.set()
        self.get_logger().info(
            f"Go To Location Node has started (localizer={self._localizer}). "
            "Ready to receive goals."
        )

    def go_to_location_callback(self, request, response):
        # Espera Nav2 (sim com RTF baixo pode demorar)
        timeout = self._nav_ready_timeout
        if not self._nav_ready.wait(timeout=timeout) or self.navigator is None:
            self.get_logger().error(
                f"Nav2/SLAM não prontos em {timeout:.0f}s "
                f"(lifecycle={self._lifecycle_nodes()}). Veja os logs "
                "'À espera de ...' e verifique TF map→odom→base_footprint."
            )
            response.success = False
            self._publish_result(
                {
                    "location": request.location_name,
                    "success": False,
                    "result": "NAV2_NOT_READY",
                    "duration_s": timeout,
                    "retries": 0,
                    "path_length_m": 0.0,
                    "final_error_m": None,
                    "final_yaw_error_rad": None,
                    "goal_pose": None,
                    "final_pose": None,
                    "failure_reason": "NAV2_NOT_READY",
                    "ts": time.time(),
                }
            )
            return response

        location_name = request.location_name
        self.get_logger().info(f"Received request to go to location: {location_name}")
        t0 = time.monotonic()
        retries = 0
        path_length = 0.0
        last_xy = None
        final_pose = None

        locations = _load_locations()
        if location_name not in locations:
            self.get_logger().error(
                f"Location '{location_name}' not found! "
                f"Known: {sorted(locations.keys())}"
            )
            response.success = False
            self._publish_result(
                {
                    "location": location_name,
                    "success": False,
                    "result": "UNKNOWN_LOCATION",
                    "duration_s": round(time.monotonic() - t0, 3),
                    "retries": 0,
                    "path_length_m": 0.0,
                    "final_error_m": None,
                    "final_yaw_error_rad": None,
                    "goal_pose": None,
                    "final_pose": None,
                    "failure_reason": f"UNKNOWN_LOCATION ({location_name})",
                    "ts": time.time(),
                }
            )
            return response

        pose = locations[location_name]
        goal_xy_yaw = _pose_xy_yaw(pose)
        goal_pose = PoseStamped()
        goal_pose.header.frame_id = "map"
        goal_pose.header.stamp.sec = 0
        goal_pose.header.stamp.nanosec = 0
        goal_pose.pose = pose

        self.get_logger().info(
            f"NavigateToPose → {location_name} "
            f"map=({pose.position.x:.2f}, {pose.position.y:.2f})"
        )

        with self.nav_lock:
            self.goal_counter += 1
            my_goal_id = self.goal_counter

            if not self.navigator.isTaskComplete():
                self.navigator.cancelTask()
                time.sleep(0.3)

            try:
                self.navigator.clearLocalCostmap()
            except Exception as exc:  # noqa: BLE001
                self.get_logger().warn(f"clearLocalCostmap: {exc}")

            self.navigator.goToPose(goal_pose)

        time.sleep(0.5)

        result, path_length, last_xy, final_pose = self._wait_result(
            my_goal_id, path_length, last_xy, final_pose
        )
        first_attempt_error = None
        if result == TaskResult.FAILED:
            code, msg = self._nav2_error()
            first_attempt_error = {
                "error_code": code,
                "error_name": NAV2_ERROR_NAMES.get(code),
                "error_msg": msg,
            }
            self.get_logger().warn(
                f"Primeira tentativa falhou (code={code} msg={msg!r}) — clear + retry"
            )
            retries = 1
            with self.nav_lock:
                if self.goal_counter != my_goal_id:
                    response.success = False
                    self._publish_nav_metrics(
                        location_name, False, "CANCELED", t0, retries,
                        path_length, goal_xy_yaw, final_pose,
                        first_attempt_error=first_attempt_error,
                    )
                    return response
                try:
                    self.navigator.clearAllCostmaps()
                except Exception:  # noqa: BLE001
                    try:
                        self.navigator.clearLocalCostmap()
                    except Exception as exc:  # noqa: BLE001
                        self.get_logger().warn(f"clear costmaps: {exc}")
                time.sleep(0.5)
                self.navigator.goToPose(goal_pose)
            time.sleep(0.5)
            result, path_length, last_xy, final_pose = self._wait_result(
                my_goal_id, path_length, last_xy, final_pose
            )

        error_code, error_msg = None, ""
        if result == TaskResult.SUCCEEDED:
            self.get_logger().info(f"Goal succeeded! location={location_name}")
            response.success = True
            result_name = "SUCCEEDED"
        elif result == TaskResult.CANCELED:
            self.get_logger().warn(f"Goal canceled! location={location_name}")
            response.success = False
            result_name = "CANCELED"
        elif result == TaskResult.FAILED:
            error_code, error_msg = self._nav2_error()
            self.get_logger().error(
                f"Goal FAILED location={location_name} "
                f"code={error_code} msg={error_msg!r}"
            )
            response.success = False
            result_name = "FAILED"
        else:
            response.success = False
            result_name = "INVALID"

        self._publish_nav_metrics(
            location_name, response.success, result_name, t0, retries,
            path_length, goal_xy_yaw, final_pose,
            error_code=error_code, error_msg=error_msg,
            first_attempt_error=first_attempt_error,
        )
        return response

    def _nav2_error(self) -> tuple[int | None, str]:
        """``error_code``/``error_msg`` do último resultado de NavigateToPose."""
        try:
            res = self.navigator.result_future.result().result
            return int(res.error_code), str(res.error_msg)
        except Exception:  # noqa: BLE001
            return None, ""

    def _wait_result(self, my_goal_id, path_length, last_xy, final_pose):
        while True:
            with self.nav_lock:
                if self.goal_counter != my_goal_id:
                    return TaskResult.CANCELED, path_length, last_xy, final_pose
                if self.navigator.isTaskComplete():
                    return self.navigator.getResult(), path_length, last_xy, final_pose

                feedback = self.navigator.getFeedback()
                if feedback:
                    self.get_logger().info(
                        f"Distance remaining: {feedback.distance_remaining}"
                    )
                    cur = getattr(feedback, "current_pose", None)
                    if cur is not None and hasattr(cur, "pose"):
                        xy = (float(cur.pose.position.x), float(cur.pose.position.y))
                        if last_xy is not None:
                            path_length += _euclid(last_xy, xy)
                        last_xy = xy
                        final_pose = cur.pose
            time.sleep(0.1)

    def _publish_nav_metrics(
        self, location_name, success, result_name, t0, retries,
        path_length, goal_xy_yaw, final_pose,
        error_code=None, error_msg="", first_attempt_error=None,
    ) -> None:
        duration = round(time.monotonic() - t0, 3)
        ground_truth = None
        if not success and self._use_sim and self._sim_model_name:
            ground_truth = _gz_model_tilt(self._sim_model_name)
            if ground_truth and ground_truth["tipped"]:
                self.get_logger().error(
                    f"ROBÔ TOMBADO no Gazebo: tilt={ground_truth['tilt_deg']}° "
                    f"(roll={ground_truth['roll']}, pitch={ground_truth['pitch']})"
                )
        if success:
            failure_reason = None
        elif ground_truth and ground_truth["tipped"]:
            failure_reason = "ROBOT_TIPPED"
        elif error_code:
            name = NAV2_ERROR_NAMES.get(error_code, f"NAV2_ERROR_{error_code}")
            failure_reason = f"{name}: {error_msg}" if error_msg else name
        elif error_msg:
            failure_reason = error_msg
        else:
            failure_reason = result_name
        final_error = None
        yaw_error = None
        final_dict = None
        goal_dict = None
        if goal_xy_yaw is not None:
            goal_dict = {
                "x": round(goal_xy_yaw[0], 4),
                "y": round(goal_xy_yaw[1], 4),
                "yaw": round(goal_xy_yaw[2], 4),
            }
        if final_pose is not None and goal_xy_yaw is not None:
            fx, fy, fyaw = _pose_xy_yaw(final_pose)
            final_dict = {"x": round(fx, 4), "y": round(fy, 4), "yaw": round(fyaw, 4)}
            final_error = round(_euclid((fx, fy), goal_xy_yaw[:2]), 4)
            yaw_error = round(_yaw_err(fyaw, goal_xy_yaw[2]), 4)

        self._publish_result(
            {
                "location": location_name,
                "success": bool(success),
                "result": result_name,
                "duration_s": duration,
                "retries": int(retries),
                "path_length_m": round(float(path_length), 4),
                "final_error_m": final_error,
                "final_yaw_error_rad": yaw_error,
                "goal_pose": goal_dict,
                "final_pose": final_dict,
                "error_code": error_code,
                "error_msg": error_msg,
                "first_attempt_error": first_attempt_error,
                "failure_reason": failure_reason,
                "ground_truth": ground_truth,
                "ts": time.time(),
            }
        )

    def _publish_result(self, payload: dict) -> None:
        msg = String()
        msg.data = json.dumps(payload, ensure_ascii=False)
        self._result_pub.publish(msg)
        self.get_logger().info(
            f"[metrics] location={payload.get('location')} "
            f"success={payload.get('success')} "
            f"err={payload.get('final_error_m')} dur={payload.get('duration_s')}s"
        )


def main(args=None):
    rclpy.init(args=args)
    node = GoToLocationNode()
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(node)

    def _boot():
        try:
            node.wait_for_nav2()
        except Exception as exc:  # noqa: BLE001
            node.get_logger().error(
                f"Falha Nav2: {exc}. Serviço continua anunciado."
            )

    threading.Thread(target=_boot, daemon=True).start()

    try:
        executor.spin()
    finally:
        executor.shutdown()
        if node.navigator is not None:
            node.navigator.destroy_node()
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
