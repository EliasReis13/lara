"""Rastreio estruturado dos estágios do pipeline LARA (ROS 2).

Publica eventos JSON em ``/pipeline/trace`` quando ``LARA_PIPELINE_TRACE`` está
definido no ambiente (qualquer valor não vazio).
"""
from __future__ import annotations

import json
import os
import time
import uuid
from typing import Any, Optional

from std_msgs.msg import String

_TRACE_TOPIC = '/pipeline/trace'
_MAX_NESTED_CHARS = 6000


def trace_enabled() -> bool:
    """Retorna True se rastreio via tópico e log estruturado está ativo."""
    return bool(os.environ.get('LARA_PIPELINE_TRACE', '').strip())


def new_trace_id() -> str:
    """Identificador único para correlacionar eventos de um mesmo comando."""
    return str(uuid.uuid4())


def _squash(val: Any, max_chars: int = _MAX_NESTED_CHARS) -> Any:
    """Limita tamanho de strings e estruturas aninhadas para logs/tópico."""
    if isinstance(val, str):
        if len(val) > max_chars:
            omitted = len(val) - max_chars
            return val[:max_chars] + f'...(+{omitted} chars)'
        return val
    if isinstance(val, (int, float, bool)) or val is None:
        return val
    if isinstance(val, dict):
        return {str(k): _squash(v, max_chars) for k, v in val.items()}
    if isinstance(val, (list, tuple)):
        return [_squash(x, max_chars) for x in val]
    try:
        s = json.dumps(val, ensure_ascii=False, default=str)
    except TypeError:
        s = str(val)
    return _squash(s, max_chars)


def _ensure_trace_publisher(node: Any) -> Any:
    if not hasattr(node, '_pipeline_trace_pub'):
        node._pipeline_trace_pub = node.create_publisher(
            String, _TRACE_TOPIC, 10)
    return node._pipeline_trace_pub


def emit_trace(
    node: Any,
    stage: str,
    entrada: Any,
    saida: Any,
    ok: bool = True,
    trace_id: Optional[str] = None,
) -> None:
    """Registra um estágio: log JSON e publicação em ``/pipeline/trace``.

    Args:
        node: Instância ``rclpy.node.Node`` com ``get_logger``.
        stage: Identificador do bloco (ex.: ``B_LLM``, ``E_parse``).
        entrada: Payload de entrada (serializado e truncado).
        saida: Payload de saída.
        ok: Se o estágio concluiu sem erro lógico.
        trace_id: Opcional; correlaciona eventos do mesmo fluxo.
    """
    if not trace_enabled():
        return

    payload = {
        'stage': stage,
        'ok': ok,
        'trace_id': trace_id,
        'entrada': _squash(entrada),
        'saida': _squash(saida),
        'ts': time.time(),
    }
    line = json.dumps(payload, ensure_ascii=False, default=str)
    node.get_logger().info(f'[PIPELINE_TRACE] {line}')

    pub = _ensure_trace_publisher(node)
    msg = String()
    msg.data = line
    pub.publish(msg)
