#!/usr/bin/env python3
"""Calibração de waypoints no frame ``map`` (boas práticas Nav2 / SLAM).

Fluxo
-----
1. ``sim_lara_nav`` a correr; RViz com Fixed Frame = ``map``.
2. Neste nó a correr::

       ros2 run mission_control calibrate_locations --ros-args \\
         -p location_name:=kitchen -p use_sim_time:=true

3. No RViz: **2D Goal Pose** no chão livre em frente ao local alvo.
4. O script:
   * imprime snippet Python / YAML;
   * grava/atualiza ``config/locations_calibrated.yaml``;
   * opcionalmente ecoa a pose atual do robô (TF ``map→base_footprint``).

Validação
---------
::

    ros2 service call /go_to_location bill_interfaces/srv/GoToLocationSrv \\
      "{location_name: 'kitchen'}"

Confirmar no Gazebo que o robô parou no local semântico (não só
``Goal succeeded``).
"""
from __future__ import annotations

import math
from pathlib import Path
from typing import Any, Dict, Optional

import rclpy
from geometry_msgs.msg import PoseStamped
from rclpy.node import Node
from tf2_ros import Buffer, TransformListener


def _yaw_from_quat(q) -> float:
    return math.atan2(
        2.0 * (q.w * q.z + q.x * q.y),
        1.0 - 2.0 * (q.y * q.y + q.z * q.z),
    )


def _repo_config_path() -> Path:
    """Path gravável no source tree (symlink-install)."""
    # .../mission_control/mission_control/calibrate_locations.py → package root
    pkg_root = Path(__file__).resolve().parent.parent
    cfg = pkg_root / "config"
    cfg.mkdir(parents=True, exist_ok=True)
    return cfg / "locations_calibrated.yaml"


class CalibrateLocationsNode(Node):
    def __init__(self) -> None:
        super().__init__("calibrate_locations")
        self.declare_parameter("location_name", "kitchen")
        self.declare_parameter("also_alias", "")  # ex.: "shelf cozinha"
        self.declare_parameter("write_file", True)
        self.declare_parameter("echo_robot_pose", True)

        self._name = (
            self.get_parameter("location_name")
            .get_parameter_value()
            .string_value.strip()
        )
        self._alias = (
            self.get_parameter("also_alias").get_parameter_value().string_value.strip()
        )
        self._write = (
            self.get_parameter("write_file").get_parameter_value().bool_value
        )
        self._echo_robot = (
            self.get_parameter("echo_robot_pose").get_parameter_value().bool_value
        )

        self._tf_buffer = Buffer()
        self._tf_listener = TransformListener(self._tf_buffer, self)

        # RViz "2D Goal Pose" → /goal_pose (Nav2)
        self.create_subscription(PoseStamped, "/goal_pose", self._on_goal, 10)
        # Compat: alguns configs publicam em /move_base_simple/goal
        self.create_subscription(
            PoseStamped, "/move_base_simple/goal", self._on_goal, 10
        )

        if self._echo_robot:
            self.create_timer(2.0, self._print_robot_pose)

        self.get_logger().info(
            f"Aguardando 2D Goal Pose no RViz para location='{self._name}'. "
            "Fixed Frame deve ser 'map'."
        )

    def _print_robot_pose(self) -> None:
        try:
            t = self._tf_buffer.lookup_transform(
                "map", "base_footprint", rclpy.time.Time()
            )
        except Exception:  # noqa: BLE001
            return
        x = t.transform.translation.x
        y = t.transform.translation.y
        yaw = _yaw_from_quat(t.transform.rotation)
        self.get_logger().info(
            f"[robot] map→base_footprint  x={x:.3f} y={y:.3f} yaw={yaw:.3f} rad"
        )

    def _on_goal(self, msg: PoseStamped) -> None:
        if msg.header.frame_id and msg.header.frame_id.lstrip("/") not in (
            "map",
            "",
        ):
            self.get_logger().warn(
                f"Goal em frame '{msg.header.frame_id}' — use Fixed Frame=map."
            )

        x = msg.pose.position.x
        y = msg.pose.position.y
        yaw = _yaw_from_quat(msg.pose.orientation)
        names = [self._name]
        if self._alias:
            names.append(self._alias)
        # Aliases LARA habituais para kitchen
        if self._name == "kitchen" and "shelf cozinha" not in names:
            names.append("shelf cozinha")

        self.get_logger().info("=" * 60)
        self.get_logger().info(
            f"CALIBRATED  names={names}  x={x:.4f} y={y:.4f} yaw={yaw:.4f}"
        )
        self.get_logger().info("Python snippet:")
        for n in names:
            self.get_logger().info(
                f"  '{n}': pose_xy({x:.4f}, {y:.4f}, {yaw:.4f}),"
            )
        self.get_logger().info("YAML snippet:")
        for n in names:
            self.get_logger().info(
                f"  {n}:\n    x: {x:.4f}\n    y: {y:.4f}\n    yaw: {yaw:.4f}"
            )

        if self._write:
            path = _repo_config_path()
            self._merge_yaml(path, names, x, y, yaw)
            self.get_logger().info(f"Atualizado: {path}")
            self.get_logger().info(
                "Reinicie go_to_location (ou sim_lara_nav) para carregar o overlay."
            )
        self.get_logger().info("=" * 60)

    def _merge_yaml(
        self, path: Path, names: list[str], x: float, y: float, yaw: float
    ) -> None:
        data: Dict[str, Any] = {"frame_id": "map", "locations": {}}
        if path.is_file():
            try:
                import yaml

                loaded = yaml.safe_load(path.read_text(encoding="utf-8")) or {}
                if isinstance(loaded, dict):
                    data.update({k: v for k, v in loaded.items() if k != "locations"})
                    locs = loaded.get("locations") or {}
                    if isinstance(locs, dict):
                        data["locations"] = dict(locs)
            except Exception as exc:  # noqa: BLE001
                self.get_logger().warn(f"YAML existente ilegível, a recriar: {exc}")

        for n in names:
            data["locations"][n] = {
                "x": round(x, 4),
                "y": round(y, 4),
                "yaw": round(yaw, 4),
                "status": "CALIBRATED",
            }

        try:
            import yaml

            path.write_text(
                yaml.safe_dump(data, default_flow_style=False, sort_keys=False),
                encoding="utf-8",
            )
        except ImportError:
            # Fallback mínimo sem PyYAML
            lines = ["frame_id: map", "locations:"]
            for n, entry in data["locations"].items():
                lines.append(f"  {n}:")
                lines.append(f"    x: {entry['x']}")
                lines.append(f"    y: {entry['y']}")
                lines.append(f"    yaw: {entry['yaw']}")
                lines.append(f"    status: {entry.get('status', 'CALIBRATED')}")
            path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def main(args: Optional[list] = None) -> None:
    rclpy.init(args=args)
    node = CalibrateLocationsNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
