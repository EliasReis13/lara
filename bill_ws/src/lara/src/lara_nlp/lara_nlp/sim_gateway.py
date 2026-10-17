#!/usr/bin/env python3
"""Gateway de texto para o pipeline LARA na simulação.

Subscreve ``/lara/text_command`` (std_msgs/String), encadeia
``/lara_nlp/interpret`` → ``/lara_nlp/orchestrate`` e publica status em
``/lara/gateway_status``. O orquestrador já publica
``/plano_execucao_fisica``; o ``behavior_tree_executor`` executa NAVIGATE
via ``go_to_location``.

Uso::

    ros2 topic pub --once /lara/text_command std_msgs/msg/String \\
      "{data: 'go to the kitchen'}"
"""
from __future__ import annotations

import json
from typing import Optional

import rclpy
from rclpy.node import Node
from std_msgs.msg import String

from lara_interfaces.srv import InterpretCommand, OrchestrateCommand


class SimGatewayNode(Node):
    """Aceita comandos de texto e dispara interpret → orchestrate."""

    def __init__(self) -> None:
        super().__init__("lara_sim_gateway")
        self._busy = False
        self._last_command = ""

        self._interpret_cli = self.create_client(
            InterpretCommand, "/lara_nlp/interpret"
        )
        self._orchestrate_cli = self.create_client(
            OrchestrateCommand, "/lara_nlp/orchestrate"
        )
        self._status_pub = self.create_publisher(String, "/lara/gateway_status", 10)
        self.create_subscription(
            String, "/lara/text_command", self._on_command, 10
        )

        self.get_logger().info(
            "sim_gateway pronto — publique em /lara/text_command "
            "(ex.: \"go to the kitchen\")."
        )

    def _publish_status(self, payload: dict) -> None:
        msg = String()
        msg.data = json.dumps(payload, ensure_ascii=False)
        self._status_pub.publish(msg)

    def _on_command(self, msg: String) -> None:
        command = (msg.data or "").strip()
        if not command:
            self.get_logger().warning("Comando vazio ignorado.")
            return

        if self._busy:
            self.get_logger().warning(
                f"Gateway ocupado (comando actual: '{self._last_command}'); "
                f"descartando '{command}'."
            )
            self._publish_status(
                {
                    "stage": "busy",
                    "ok": False,
                    "command": command,
                    "detail": f"busy with: {self._last_command}",
                }
            )
            return

        if not self._interpret_cli.service_is_ready():
            self.get_logger().error(
                "/lara_nlp/interpret indisponível — aguarde o interpretation_node."
            )
            self._publish_status(
                {
                    "stage": "interpret",
                    "ok": False,
                    "command": command,
                    "detail": "interpret service not ready",
                }
            )
            return

        self._busy = True
        self._last_command = command
        self.get_logger().info(f"Comando recebido: '{command}'")
        self._publish_status(
            {"stage": "interpret_start", "ok": True, "command": command}
        )

        req = InterpretCommand.Request()
        req.command = command
        future = self._interpret_cli.call_async(req)
        future.add_done_callback(self._on_interpret)

    def _on_interpret(self, future) -> None:
        command = self._last_command
        try:
            resp = future.result()
        except Exception as exc:  # noqa: BLE001
            self.get_logger().error(f"Interpret falhou: {exc}")
            self._publish_status(
                {
                    "stage": "interpret",
                    "ok": False,
                    "command": command,
                    "detail": str(exc),
                }
            )
            self._busy = False
            return

        if not resp.success or not resp.plan_json:
            detail = resp.error_message or "interpret failed"
            self.get_logger().error(f"Interpret rejeitou: {detail}")
            self._publish_status(
                {
                    "stage": "interpret",
                    "ok": False,
                    "command": command,
                    "detail": detail,
                }
            )
            self._busy = False
            return

        self.get_logger().info(
            f"Interpret OK — a orquestrar ({len(resp.plan_json)} chars)..."
        )
        self._publish_status(
            {
                "stage": "orchestrate_start",
                "ok": True,
                "command": command,
                "plan_json": resp.plan_json,
            }
        )

        if not self._orchestrate_cli.service_is_ready():
            self.get_logger().error("/lara_nlp/orchestrate indisponível.")
            self._publish_status(
                {
                    "stage": "orchestrate",
                    "ok": False,
                    "command": command,
                    "detail": "orchestrate service not ready",
                }
            )
            self._busy = False
            return

        req = OrchestrateCommand.Request()
        req.plan_json = resp.plan_json
        orch_future = self._orchestrate_cli.call_async(req)
        orch_future.add_done_callback(self._on_orchestrate)

    def _on_orchestrate(self, future) -> None:
        command = self._last_command
        try:
            resp = future.result()
        except Exception as exc:  # noqa: BLE001
            self.get_logger().error(f"Orchestrate falhou: {exc}")
            self._publish_status(
                {
                    "stage": "orchestrate",
                    "ok": False,
                    "command": command,
                    "detail": str(exc),
                }
            )
            self._busy = False
            return

        if not resp.success:
            detail = resp.rejection_reason or "plan rejected"
            self.get_logger().warning(f"Plano rejeitado: {detail}")
            self._publish_status(
                {
                    "stage": "orchestrate",
                    "ok": False,
                    "command": command,
                    "detail": detail,
                }
            )
            self._busy = False
            return

        self.get_logger().info(
            "Orchestrate OK — plano publicado em /plano_execucao_fisica "
            "(BT executor deve navegar)."
        )
        self._publish_status(
            {
                "stage": "done",
                "ok": True,
                "command": command,
                "detail": "plan published to /plano_execucao_fisica",
            }
        )
        self._busy = False


def main(args: Optional[list] = None) -> None:
    rclpy.init(args=args)
    node = SimGatewayNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
