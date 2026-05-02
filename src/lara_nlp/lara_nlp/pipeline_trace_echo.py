"""Nó que imprime em stdout cada mensagem publicada em ``/pipeline/trace``.

Uso típico (com ``LARA_PIPELINE_TRACE=1`` nos outros nós):

    export LARA_PIPELINE_TRACE=1
    ros2 run lara_nlp pipeline_trace_echo
"""
import json
import sys
from typing import Any

import rclpy
from rclpy.node import Node

from std_msgs.msg import String


class PipelineTraceEcho(Node):
    """Ecoa eventos de rastreio do pipeline em formato legível."""

    def __init__(self) -> None:
        """Inscreve em ``/pipeline/trace`` e prepara logging."""
        super().__init__('pipeline_trace_echo')
        self.create_subscription(String, '/pipeline/trace', self._cb, 10)
        self.get_logger().info('Ouvindo /pipeline/trace (stdout + log)')

    def _cb(self, msg: String) -> None:
        try:
            obj: Any = json.loads(msg.data)
            pretty = json.dumps(obj, indent=2, ensure_ascii=False)
        except (json.JSONDecodeError, TypeError):
            pretty = msg.data
        print(pretty, flush=True)
        sys.stdout.flush()


def main() -> None:
    """Inicializa ROS e entra em ``spin`` até interrupção."""
    rclpy.init()
    node = PipelineTraceEcho()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    node.destroy_node()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
