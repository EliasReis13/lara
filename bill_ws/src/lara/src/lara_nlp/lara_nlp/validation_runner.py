#!/usr/bin/env python3
"""Bateria de validação ponta-a-ponta da LARA + YASMIN via serviços ROS 2.

Lê um arquivo de comandos em texto puro (um comando por linha) e, para cada
comando, chama em sequência:

* ``/lara_nlp/interpret``   -> saída estrita do ``lara_interpretation_node``
* ``/lara_nlp/orchestrate`` -> Behavior Tree montada pelo orquestrador YASMIN

Para cada comando, mede latências (interpretação, orquestração, total),
valida o schema estrito e grava uma linha CSV.

Environment:
    LARA_WORKSPACE: Raiz do workspace (default: ``/root/lara``).
    LARA_VALIDATION_COMMANDS: Nome do .txt em ``src/lara_nlp/data/`` ou caminho
        absoluto (default: ``comandos_validacao.txt``).
    LARA_VALIDATION_OUTPUT_CSV: Nome do CSV em ``outputs/`` ou caminho
        absoluto (default: ``resultados_validacao_comandos.csv``).
    LARA_VALIDATION_TIMEOUT: Segundos máximos por chamada de serviço
        (default: ``30``).

Execução::

    ros2 run lara_nlp validation_runner

Pré-requisito: ``lara_interpretation_node`` **e** ``yasmin_orchestrator_node``
já em execução no mesmo domínio ROS.

Para capturar métricas automaticamente a cada comando do lote, suba também o
coletor (``metrics:=1`` no launch, ou ``ros2 run lara_nlp metrics_collector``)
com ``pipeline_trace:=1``.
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

from lara_interfaces.srv import InterpretCommand, OrchestrateCommand

from lara_nlp.schema import ALLOWED_INTENTS, STRICT_KEYS


_DEFAULT_COMMANDS_FILE = "comandos_validacao.txt"
_DEFAULT_OUTPUT_CSV = "resultados_validacao_comandos.csv"

INTERPRET_SERVICE = "/lara_nlp/interpret"
ORCHESTRATE_SERVICE = "/lara_nlp/orchestrate"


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
    for key in STRICT_KEYS:
        if key not in plan:
            return 0
    if plan.get("intent") not in ALLOWED_INTENTS:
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
    """Dispara comandos em sequência via clientes de serviço."""

    def __init__(self) -> None:
        super().__init__("validation_runner")

        workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
        self.commands_path = _resolve_commands_path(workspace)
        self.output_csv = _resolve_output_csv(workspace)
        self.response_timeout_s = float(
            os.environ.get("LARA_VALIDATION_TIMEOUT", "30"))

        self.interpret_client = self.create_client(
            InterpretCommand, INTERPRET_SERVICE)
        self.orchestrate_client = self.create_client(
            OrchestrateCommand, ORCHESTRATE_SERVICE)

        try:
            self.commands: List[str] = _load_commands(self.commands_path)
        except OSError as e:
            self.get_logger().error(
                f"Falha lendo {self.commands_path}: {e}")
            self.commands = []

        self.results: List[Dict[str, Any]] = []
        self.total = len(self.commands)

        self.get_logger().info(
            f"Comandos: {self.commands_path} ({self.total} casos). "
            f"CSV: {self.output_csv}. Timeout: {self.response_timeout_s}s.")

    def wait_for_services(self, timeout_sec: float = 60.0) -> bool:
        """Aguarda os dois serviços do pipeline."""
        self.get_logger().info(f"Aguardando {INTERPRET_SERVICE}...")
        if not self.interpret_client.wait_for_service(timeout_sec=timeout_sec):
            self.get_logger().error(
                f"Serviço {INTERPRET_SERVICE} indisponível.")
            return False
        self.get_logger().info(f"Aguardando {ORCHESTRATE_SERVICE}...")
        if not self.orchestrate_client.wait_for_service(
                timeout_sec=timeout_sec):
            self.get_logger().error(
                f"Serviço {ORCHESTRATE_SERVICE} indisponível.")
            return False
        return True

    def run(self) -> None:
        """Percorre todos os comandos e grava o CSV."""
        if self.total == 0:
            self.get_logger().warning(
                "Nenhum comando para executar. Encerrando.")
            return

        if not self.wait_for_services():
            return

        for idx, command in enumerate(self.commands, start=1):
            self.get_logger().info(f"[{idx}/{self.total}] -> {command}")
            self._run_one(idx, command)

        self._finalize()

    def _call_service(self, client, request, label: str):
        """Chamada síncrona com timeout; devolve (result|None, latency_ms)."""
        t0 = time.time()
        future = client.call_async(request)
        rclpy.spin_until_future_complete(
            self, future, timeout_sec=self.response_timeout_s)
        latency_ms = round((time.time() - t0) * 1000, 2)
        if not future.done() or future.result() is None:
            self.get_logger().warning(
                f"Timeout em {label} para: {request}")
            return None, latency_ms
        return future.result(), latency_ms

    def _run_one(self, idx: int, command: str) -> None:
        """Interpreta + orquestra um comando e regista o resultado."""
        t_total0 = time.time()

        interpret_req = InterpretCommand.Request()
        interpret_req.command = command
        interpret_resp, latency_lara_ms = self._call_service(
            self.interpret_client, interpret_req, INTERPRET_SERVICE)

        plano_json_raw: Optional[str] = None
        plano_json_dict: Optional[Dict[str, Any]] = None
        plano_exec_raw: Optional[str] = None
        plano_exec_dict: Optional[Dict[str, Any]] = None
        plano_rejected_dict: Optional[Dict[str, Any]] = None
        latency_orch_ms: Optional[float] = None
        status = "OK"

        if interpret_resp is None:
            status = "TIMEOUT_LARA"
        elif not interpret_resp.success:
            status = "TIMEOUT_LARA"
            plano_json_raw = interpret_resp.error_message or "ERROR"
        else:
            plano_json_raw = interpret_resp.plan_json
            try:
                plano_json_dict = json.loads(plano_json_raw)
            except (json.JSONDecodeError, TypeError, ValueError):
                plano_json_dict = None

            orch_req = OrchestrateCommand.Request()
            orch_req.plan_json = plano_json_raw
            orch_resp, latency_orch_ms = self._call_service(
                self.orchestrate_client, orch_req, ORCHESTRATE_SERVICE)

            if orch_resp is None:
                status = "TIMEOUT_ORCH"
            elif not orch_resp.success:
                status = "REJECTED"
                try:
                    plano_rejected_dict = json.loads(
                        orch_resp.rejection_reason or "{}")
                except (json.JSONDecodeError, TypeError, ValueError):
                    plano_rejected_dict = {
                        "reason": orch_resp.rejection_reason or "rejected",
                        "violations": [],
                    }
            else:
                plano_exec_raw = orch_resp.execution_plan
                try:
                    plano_exec_dict = json.loads(plano_exec_raw)
                except (json.JSONDecodeError, TypeError, ValueError):
                    plano_exec_dict = None

        latency_total_ms = round((time.time() - t_total0) * 1000, 2)
        self._record(
            idx=idx,
            command=command,
            status=status,
            plano_json_raw=plano_json_raw,
            plano_json_dict=plano_json_dict,
            plano_exec_raw=plano_exec_raw,
            plano_exec_dict=plano_exec_dict,
            plano_rejected_dict=plano_rejected_dict,
            latency_lara_ms=latency_lara_ms if interpret_resp is not None
            else None,
            latency_orch_ms=latency_orch_ms,
            latency_total_ms=latency_total_ms,
        )

    def _record(
        self,
        *,
        idx: int,
        command: str,
        status: str,
        plano_json_raw: Optional[str],
        plano_json_dict: Optional[Dict[str, Any]],
        plano_exec_raw: Optional[str],
        plano_exec_dict: Optional[Dict[str, Any]],
        plano_rejected_dict: Optional[Dict[str, Any]],
        latency_lara_ms: Optional[float],
        latency_orch_ms: Optional[float],
        latency_total_ms: float,
    ) -> None:
        plan = plano_json_dict if isinstance(plano_json_dict, dict) else {}
        exec_dict = plano_exec_dict if isinstance(
            plano_exec_dict, dict) else None
        rej_dict = plano_rejected_dict if isinstance(
            plano_rejected_dict, dict) else None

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
            "indice": idx,
            "comando": command,
            "status": status,
            "intent": plan.get("intent", ""),
            "intent_llm_raw": plan.get("intent_llm_raw", ""),
            "source_location": plan.get("source_location", ""),
            "destination_location": plan.get("destination_location", ""),
            "target_person": plan.get("target_person", ""),
            "target_object": plan.get("target_object", ""),
            "schema_valido": _validate_strict_schema(plano_json_dict),
            "rejection_reason": rejection_reason,
            "violations": violations_summary,
            "kb_warnings": kb_warnings_summary,
            "latencia_lara_ms": latency_lara_ms,
            "latencia_orchestrator_ms": latency_orch_ms,
            "latencia_total_ms": latency_total_ms,
            "bt_resumo": _bt_summary(bt) if bt else "",
            "plano_json": plano_json_raw or "",
            "behavior_tree": json.dumps(bt, ensure_ascii=False) if bt else "",
        })

    def _finalize(self) -> None:
        os.makedirs(os.path.dirname(self.output_csv) or ".", exist_ok=True)

        fieldnames = [
            "indice", "comando", "status", "intent", "intent_llm_raw",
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


def main() -> None:
    """Ponto de entrada do executável ``validation_runner``."""
    rclpy.init()
    node = ValidationRunner()
    try:
        node.run()
    except KeyboardInterrupt:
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
