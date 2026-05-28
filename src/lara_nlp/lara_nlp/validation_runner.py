#!/usr/bin/env python3
"""Bateria de validação ponta-a-ponta da LARA + YASMIN.

Lê um arquivo de comandos em texto puro (um comando por linha), publica cada
comando em ``/comando_voz`` e captura:

* ``/plano_json``              -> saída estrita do ``lara_interpretation_node``
* ``/plano_execucao_fisica``   -> Behavior Tree montada pelo orquestrador YASMIN

Para cada comando, mede latências (interpretação, orquestração, total),
valida o schema estrito e grava uma linha CSV. Avança para o próximo comando
assim que **ambas** as mensagens chegam ou quando o watchdog dispara.

Environment:
    LARA_WORKSPACE: Raiz do workspace (default: ``/root/lara``).
    LARA_VALIDATION_COMMANDS: Nome do .txt em ``src/lara_nlp/data/`` ou caminho
        absoluto (default: ``comandos_validacao.txt``).
    LARA_VALIDATION_OUTPUT_CSV: Nome do CSV em ``outputs/`` ou caminho
        absoluto (default: ``resultados_validacao_comandos.csv``).
    LARA_VALIDATION_TIMEOUT: Segundos máximos por comando (default: ``30``).
    LARA_VALIDATION_WARMUP:  Segundos antes de iniciar (default: ``2``).

Execução::

    ros2 run lara_nlp validation_runner

Pré-requisito: ``lara_interpretation_node`` **e** ``yasmin_orchestrator_node``
já em execução no mesmo domínio ROS.
"""
from __future__ import annotations

import csv
import json
import os
import time
from pathlib import Path
from typing import Any, Dict, List, Optional

import rclpy
from rclpy.node import Node

from std_msgs.msg import String


_DEFAULT_COMMANDS_FILE = "comandos_validacao.txt"
_DEFAULT_OUTPUT_CSV = "resultados_validacao_comandos.csv"

#: Schema estrito esperado em ``/plano_json``.
_STRICT_KEYS = (
    "intent",
    "source_location",
    "destination_location",
    "target_person",
    "target_object",
)

#: Enum fechado de intents (espelhado de :mod:`lara_interpretation_node`).
_ALLOWED_INTENTS = {
    "NAVIGATE", "BRING", "ESCORT", "FIND", "GRASP", "INTERACT",
}


def _resolve_commands_path(workspace: Path) -> Path:
    """Resolve o arquivo .txt de comandos (relativo a ``data/`` ou absoluto)."""
    raw = os.environ.get(
        "LARA_VALIDATION_COMMANDS", _DEFAULT_COMMANDS_FILE).strip()
    candidate = Path(raw)
    if candidate.is_absolute():
        return candidate
    return workspace / "src" / "lara_nlp" / "data" / candidate.name


def _resolve_output_csv(workspace: Path) -> Path:
    """Resolve caminho do CSV de saída (relativo a ``outputs/`` ou absoluto)."""
    raw = os.environ.get(
        "LARA_VALIDATION_OUTPUT_CSV", _DEFAULT_OUTPUT_CSV).strip()
    candidate = Path(raw)
    if candidate.is_absolute():
        return candidate
    return workspace / "outputs" / candidate.name


def _load_commands(path: Path) -> List[str]:
    """Lê comandos do arquivo, descartando linhas em branco e comentários."""
    commands: List[str] = []
    with open(path, "r", encoding="utf-8") as f:
        for raw_line in f:
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            commands.append(line)
    return commands


def _validate_strict_schema(plan: Optional[Dict[str, Any]]) -> int:
    """Retorna 1 se ``plan`` obedece ao schema estrito; caso contrário 0."""
    if not isinstance(plan, dict):
        return 0
    for key in _STRICT_KEYS:
        if key not in plan:
            return 0
    if plan.get("intent") not in _ALLOWED_INTENTS:
        return 0
    return 1


def _bt_summary(bt: Any) -> str:
    """Compacta a BT como `NAVIGATE(kitchen) > GRASP(apple) > NAVIGATE(operator)`."""
    if not isinstance(bt, dict):
        return ""
    node_type = bt.get("type")
    if node_type == "ACTION":
        name = bt.get("name", "ACTION")
        params = bt.get("params", {}) or {}
        arg = (
            params.get("location")
            or params.get("target")
            or params.get("object")
            or ""
        )
        return f"{name}({arg})" if arg else name
    if node_type == "SEQUENCE":
        return " > ".join(
            _bt_summary(child) for child in bt.get("children", [])
        )
    return ""


class ValidationRunner(Node):
    """Dispara comandos em sequência e correlaciona as respostas dos 2 nós."""

    def __init__(self) -> None:
        super().__init__("validation_runner")

        workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
        self.commands_path = _resolve_commands_path(workspace)
        self.output_csv = _resolve_output_csv(workspace)
        self.response_timeout_s = float(
            os.environ.get("LARA_VALIDATION_TIMEOUT", "30"))
        warmup_s = float(os.environ.get("LARA_VALIDATION_WARMUP", "2"))

        self.publisher_ = self.create_publisher(String, "/comando_voz", 10)
        self.sub_plano = self.create_subscription(
            String, "/plano_json", self.on_plano_json, 10)
        self.sub_exec = self.create_subscription(
            String, "/plano_execucao_fisica", self.on_plano_execucao, 10)
        self.sub_rejected = self.create_subscription(
            String, "/plano_rejeitado", self.on_plano_rejeitado, 10)

        try:
            self.commands: List[str] = _load_commands(self.commands_path)
        except OSError as e:
            self.get_logger().error(
                f"Falha lendo {self.commands_path}: {e}")
            self.commands = []

        self.results: List[Dict[str, Any]] = []
        self.total = len(self.commands)
        self.current_idx = 0

        self.current_command: Optional[str] = None
        self.t_publish: float = 0.0
        self.t_plano_json: float = 0.0
        self.plano_json_raw: Optional[str] = None
        self.plano_json_dict: Optional[Dict[str, Any]] = None
        self.plano_exec_raw: Optional[str] = None
        self.plano_exec_dict: Optional[Dict[str, Any]] = None
        self.plano_rejected_raw: Optional[str] = None
        self.plano_rejected_dict: Optional[Dict[str, Any]] = None

        self.watchdog = None

        self.get_logger().info(
            f"Comandos: {self.commands_path} ({self.total} casos). "
            f"CSV: {self.output_csv}. Timeout: {self.response_timeout_s}s.")

        if self.total == 0:
            self.get_logger().warning(
                "Nenhum comando para executar. Encerrando.")
            self._timer = self.create_timer(0.1, self._shutdown_idle)
            return

        self.get_logger().info(
            f"Aguardando {warmup_s:.1f}s para sincronizar tópicos...")
        self._timer = self.create_timer(warmup_s, self._kickoff)

    # -- ciclo principal -----------------------------------------------------

    def _kickoff(self) -> None:
        self._timer.cancel()
        self._run_next()

    def _shutdown_idle(self) -> None:
        self._timer.cancel()
        rclpy.shutdown()

    def _run_next(self) -> None:
        if not self.commands:
            self._finalize()
            return

        self.current_command = self.commands.pop(0)
        self.current_idx += 1

        self.plano_json_raw = None
        self.plano_json_dict = None
        self.plano_exec_raw = None
        self.plano_exec_dict = None
        self.plano_rejected_raw = None
        self.plano_rejected_dict = None
        self.t_plano_json = 0.0

        msg = String()
        msg.data = self.current_command
        self.t_publish = time.time()
        self.publisher_.publish(msg)

        if self.watchdog is not None:
            self.watchdog.cancel()
        self.watchdog = self.create_timer(
            self.response_timeout_s, self._on_timeout)

        self.get_logger().info(
            f"[{self.current_idx}/{self.total}] -> {self.current_command}")

    # -- callbacks ROS -------------------------------------------------------

    def on_plano_json(self, msg: String) -> None:
        if self.current_command is None:
            return
        self.t_plano_json = time.time()
        self.plano_json_raw = msg.data
        try:
            self.plano_json_dict = json.loads(msg.data)
        except (json.JSONDecodeError, TypeError, ValueError):
            self.plano_json_dict = None
        self._maybe_advance()

    def on_plano_execucao(self, msg: String) -> None:
        if self.current_command is None:
            return
        self.plano_exec_raw = msg.data
        try:
            self.plano_exec_dict = json.loads(msg.data)
        except (json.JSONDecodeError, TypeError, ValueError):
            self.plano_exec_dict = None
        self._maybe_advance()

    def on_plano_rejeitado(self, msg: String) -> None:
        """Captura rejeições do Validation Gate (Sprint 2)."""
        if self.current_command is None:
            return
        self.plano_rejected_raw = msg.data
        try:
            self.plano_rejected_dict = json.loads(msg.data)
        except (json.JSONDecodeError, TypeError, ValueError):
            self.plano_rejected_dict = None
        self._record("REJECTED")
        self._run_next()

    def _maybe_advance(self) -> None:
        if self.plano_json_raw is None or self.plano_exec_raw is None:
            return
        self._record("OK")
        self._run_next()

    def _on_timeout(self) -> None:
        if self.plano_json_raw is not None:
            status = "TIMEOUT_ORCH"
        else:
            status = "TIMEOUT_LARA"
        self.get_logger().warning(
            f"[{self.current_idx}/{self.total}] {status} "
            f"para: {self.current_command}")
        self._record(status)
        self._run_next()

    # -- persistência --------------------------------------------------------

    def _record(self, status: str) -> None:
        if self.watchdog is not None:
            self.watchdog.cancel()
            self.watchdog = None

        now = time.time()
        latency_lara_ms = (
            round((self.t_plano_json - self.t_publish) * 1000, 2)
            if self.t_plano_json > 0 else None
        )
        if self.plano_exec_raw is not None and self.t_plano_json > 0:
            latency_orch_ms = round((now - self.t_plano_json) * 1000, 2)
        else:
            latency_orch_ms = None
        latency_total_ms = round((now - self.t_publish) * 1000, 2)

        plan = self.plano_json_dict if isinstance(
            self.plano_json_dict, dict) else {}
        exec_dict = self.plano_exec_dict if isinstance(
            self.plano_exec_dict, dict) else None
        rej_dict = self.plano_rejected_dict if isinstance(
            self.plano_rejected_dict, dict) else None

        bt = exec_dict.get("behavior_tree") if exec_dict else None
        warnings = exec_dict.get("warnings") if exec_dict else None

        rejection_reason = rej_dict.get("reason", "") if rej_dict else ""
        violations = rej_dict.get("violations", []) if rej_dict else []
        violations_summary = "; ".join(
            f"{v.get('rule', '?')}({','.join(v.get('missing', []))})"
            for v in violations
        ) if violations else ""

        kb_warnings_summary = ", ".join(
            f"{w.get('field')}={w.get('value')}"
            for w in (warnings or [])
        )

        self.results.append({
            "indice": self.current_idx,
            "comando": self.current_command,
            "status": status,
            "intent": plan.get("intent", ""),
            "source_location": plan.get("source_location", ""),
            "destination_location": plan.get("destination_location", ""),
            "target_person": plan.get("target_person", ""),
            "target_object": plan.get("target_object", ""),
            "schema_valido": _validate_strict_schema(self.plano_json_dict),
            "rejection_reason": rejection_reason,
            "violations": violations_summary,
            "kb_warnings": kb_warnings_summary,
            "latencia_lara_ms": latency_lara_ms,
            "latencia_orchestrator_ms": latency_orch_ms,
            "latencia_total_ms": latency_total_ms,
            "bt_resumo": _bt_summary(bt) if bt else "",
            "plano_json": self.plano_json_raw or "",
            "behavior_tree": json.dumps(bt, ensure_ascii=False) if bt else "",
        })

        self.current_command = None

    def _finalize(self) -> None:
        os.makedirs(os.path.dirname(self.output_csv) or ".", exist_ok=True)

        fieldnames = [
            "indice", "comando", "status", "intent",
            "source_location", "destination_location",
            "target_person", "target_object",
            "schema_valido",
            "rejection_reason", "violations", "kb_warnings",
            "latencia_lara_ms", "latencia_orchestrator_ms",
            "latencia_total_ms",
            "bt_resumo", "plano_json", "behavior_tree",
        ]
        with open(self.output_csv, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for row in self.results:
                writer.writerow(row)

        total = len(self.results)
        ok = sum(1 for r in self.results if r["status"] == "OK")
        rejected = sum(1 for r in self.results if r["status"] == "REJECTED")
        timeouts = sum(
            1 for r in self.results if r["status"].startswith("TIMEOUT"))
        valid = sum(1 for r in self.results if r["schema_valido"] == 1)
        with_warnings = sum(
            1 for r in self.results if r["kb_warnings"])
        self.get_logger().info(
            f"Concluído: OK={ok}/{total} | REJECTED={rejected} | "
            f"TIMEOUT={timeouts} | schema_válido={valid}/{total} | "
            f"com_kb_warnings={with_warnings}. CSV: {self.output_csv}")
        if rclpy.ok():
            rclpy.shutdown()


def main() -> None:
    """Ponto de entrada do executável ``validation_runner``."""
    rclpy.init()
    node = ValidationRunner()
    try:
        rclpy.spin(node)
    except (KeyboardInterrupt, SystemExit):
        pass
    finally:
        try:
            node.destroy_node()
        except Exception:
            pass
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
