"""Nó ROS 2 que executa bateria de testes contra o interpretador LARA.

Lê um dataset JSONL, chama o serviço ``/lara_nlp/interpret`` para cada
instrução, pontua a resposta contra o gabarito e grava as métricas em CSV.

A pontuação é feita por :mod:`lara_nlp.metrics` campo a campo (intent + as
quatro entidades), em duas leituras: *estrita* e *tolerante* a ruído de
digitação. Além disso, o CSV registra a **ablação** da camada de refinamento
simbólico, comparando o intent bruto do LLM (``intent_llm_raw``) com o intent
final — é isso que quantifica quanto
:mod:`lara_nlp.intent_refinement` contribui para a acurácia.

Environment:
    LARA_WORKSPACE: Raiz do workspace (default: ``/root/lara``).
    LARA_EVAL_DATASET: Nome do JSONL dentro de ``src/lara_nlp/data/`` ou caminho
        absoluto (default: ``dataset_validacao.jsonl``).
    LARA_EVAL_OUTPUT_CSV: Nome do CSV em ``outputs/`` (default: pareado ao
        dataset de validação: ``resultados_validacao.csv``; para a bateria
        completa use ``dataset_robocup_novo.jsonl`` e
        ``resultados_tcc_lara.csv``).
    LARA_EVAL_TIMEOUT_S: Tempo máximo de espera por resposta (default 20).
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

from lara_interfaces.srv import InterpretCommand

from lara_nlp.metrics import aggregate, score_plan

JSONLine = Dict[str, Any]
TestCase = Dict[str, Any]
ResultRow = Dict[str, Any]

_DEFAULT_EVAL_DATASET = "dataset_validacao.jsonl"
_DEFAULT_EVAL_CSV_VALIDACAO = "resultados_validacao.csv"
_DEFAULT_EVAL_CSV_TREINO = "resultados_tcc_lara.csv"

INTERPRET_SERVICE = "/lara_nlp/interpret"

#: Ordem das colunas do CSV. As seis primeiras são consumidas por
#: ``resumo_avaliacao_csv.py`` e ``analisar_resultados.py``; as demais são as
#: métricas por campo introduzidas junto com o gabarito.
_CSV_FIELDS = [
    "comando",
    "latencia_ms",
    "sucesso_planejamento",
    "conformidade_sintatica",
    "json_gerado",
    "match_gabarito",
    "intent_esperado",
    "intent_obtido",
    "intent_llm_raw",
    "intent_match",
    "intent_match_llm",
    "refinamento_ajudou",
    "slot_precision",
    "slot_recall",
    "slot_f1",
    "slot_f1_tolerante",
    "exact_match",
    "exact_match_tolerante",
    "slots_errados",
    "slot_tp",
    "slot_fp",
    "slot_fn",
    "has_gabarito",
]


def _resolve_eval_dataset_path(workspace: Path) -> Path:
    """Resolve JSONL de testes (relativo a ``data/`` ou caminho absoluto)."""
    raw = os.environ.get("LARA_EVAL_DATASET", _DEFAULT_EVAL_DATASET).strip()
    candidate = Path(raw)
    if candidate.is_absolute():
        return candidate
    return workspace / "src" / "lara_nlp" / "data" / candidate.name


def _resolve_eval_output_csv(workspace: Path, dataset_path: Path) -> str:
    """Resolve ficheiro CSV em ``outputs/``."""
    raw = os.environ.get("LARA_EVAL_OUTPUT_CSV", "").strip()
    if raw:
        return str(workspace / "outputs" / Path(raw).name)
    if dataset_path.name == "dataset_robocup_novo.jsonl":
        return str(workspace / "outputs" / _DEFAULT_EVAL_CSV_TREINO)
    if dataset_path.name == "dataset_validacao.jsonl":
        return str(workspace / "outputs" / _DEFAULT_EVAL_CSV_VALIDACAO)
    stem = dataset_path.stem.replace("dataset_", "") or "eval"
    return str(workspace / "outputs" / f"resultados_{stem}.csv")


def _match_gabarito_score(
        expected: Dict[str, Any],
        generated: Optional[Dict[str, Any]]) -> int:
    """Mantém a coluna legada ``match_gabarito`` usada pelos gráficos.

    Args:
        expected: Plano de referência.
        generated: Plano produzido, ou ``None`` se a inferência falhou.

    Returns:
        ``-1`` se não houver gabarito útil; ``1`` se o intent coincidir;
        ``0`` caso contrário. ``-2`` fica reservado para timeout.
    """
    if not expected or not expected.get("intent"):
        return -1
    if generated is None:
        return 0
    return int(expected.get("intent") == generated.get("intent"))


def _blank_metrics() -> Dict[str, Any]:
    """Colunas de métrica zeradas, para linhas de timeout."""
    return {
        "intent_esperado": "", "intent_obtido": "", "intent_llm_raw": "",
        "intent_match": 0, "intent_match_llm": 0, "refinamento_ajudou": 0,
        "slot_precision": 0.0, "slot_recall": 0.0, "slot_f1": 0.0,
        "slot_f1_tolerante": 0.0, "exact_match": 0,
        "exact_match_tolerante": 0, "slots_errados": "",
        "slot_tp": 0, "slot_fp": 0, "slot_fn": 0, "has_gabarito": 0,
    }


class LaraEvaluator(Node):
    """Avaliador automático via cliente do serviço InterpretCommand.

    Attributes:
        dataset_path: Caminho absoluto do arquivo JSONL de testes.
        output_csv: Caminho absoluto do CSV de resultados.
        client: Cliente ROS 2 do serviço ``/lara_nlp/interpret``.
        test_cases: Fila de casos ``{"input": str, "expected": dict}``.
        results: Linhas acumuladas para o CSV.
        response_timeout_s: Tempo máximo de espera por resposta.
    """

    def __init__(self) -> None:
        super().__init__('lara_evaluator')

        workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
        dataset_path = _resolve_eval_dataset_path(workspace)
        self.dataset_path = str(dataset_path)
        self.output_csv = _resolve_eval_output_csv(workspace, dataset_path)

        self.client = self.create_client(InterpretCommand, INTERPRET_SERVICE)
        self.test_cases = self.load_dataset()
        self.results: List[ResultRow] = []
        self.total_tests = len(self.test_cases)
        self.response_timeout_s = float(
            os.environ.get("LARA_EVAL_TIMEOUT_S", "20"))

        com_gabarito = sum(
            1 for c in self.test_cases if c.get("expected", {}).get("intent"))
        self.get_logger().info(
            f"Dataset: {self.dataset_path} ({len(self.test_cases)} comandos, "
            f"{com_gabarito} com gabarito). CSV: {self.output_csv}"
        )
        if not com_gabarito:
            self.get_logger().warning(
                "Nenhuma linha tem 'output_yasmin' preenchido: as métricas de "
                "acurácia sairão vazias e só a latência será útil."
            )

    def load_dataset(self) -> List[TestCase]:
        """Carrega casos de teste a partir do JSONL no disco.

        Cada linha deve conter ``instruction`` e ``output_yasmin`` (string
        JSON). Linhas sem gabarito útil entram na fila mesmo assim, para que
        a latência continue sendo medida.

        Returns:
            Lista de dicionários com chaves ``input`` (str) e ``expected``
            (dict, possivelmente vazio).
        """
        cases: List[TestCase] = []
        try:
            with open(self.dataset_path, 'r', encoding='utf-8') as f:
                for line in f:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        data: JSONLine = json.loads(line)
                        instruction = data['instruction']
                    except (json.JSONDecodeError, KeyError, TypeError):
                        continue
                    expected: Dict[str, Any] = {}
                    try:
                        parsed = json.loads(data.get('output_yasmin') or '{}')
                        if isinstance(parsed, dict):
                            expected = parsed
                    except (json.JSONDecodeError, TypeError):
                        expected = {}
                    cases.append({"input": instruction, "expected": expected})
            return cases
        except OSError as e:
            self.get_logger().error(f"Erro ao ler dataset: {e}")
            return []

    def wait_for_interpret_service(self, timeout_sec: float = 60.0) -> bool:
        """Bloqueia até o serviço de interpretação estar disponível."""
        self.get_logger().info(
            f"Aguardando serviço {INTERPRET_SERVICE}...")
        ready = self.client.wait_for_service(timeout_sec=timeout_sec)
        if not ready:
            self.get_logger().error(
                f"Serviço {INTERPRET_SERVICE} indisponível após "
                f"{timeout_sec:.0f}s.")
        return ready

    def run_evaluation(self) -> None:
        """Percorre todos os casos via cliente síncrono e grava o CSV."""
        if not self.wait_for_interpret_service():
            return

        for idx, case in enumerate(self.test_cases, start=1):
            command = case["input"]
            expected = case.get("expected") or {}
            if not isinstance(expected, dict):
                expected = {}

            self.get_logger().info(
                f"[TESTE {idx}/{self.total_tests}] Enviando: {command}")

            request = InterpretCommand.Request()
            request.command = command
            start = time.time()
            future = self.client.call_async(request)
            rclpy.spin_until_future_complete(
                self, future, timeout_sec=self.response_timeout_s)
            latency = (time.time() - start) * 1000

            if not future.done() or future.result() is None:
                self.get_logger().warning(
                    f"Timeout no teste {idx}/{self.total_tests}; "
                    "seguindo para o próximo.")
                row: ResultRow = {
                    "comando": command,
                    "latencia_ms": round(self.response_timeout_s * 1000, 2),
                    "sucesso_planejamento": 0,
                    "conformidade_sintatica": 0,
                    "json_gerado": "TIMEOUT",
                    "match_gabarito": -2,
                }
                row.update(_blank_metrics())
                self.results.append(row)
                continue

            srv_resp = future.result()
            generated: Optional[Dict[str, Any]] = None
            json_text = ""

            if not srv_resp.success:
                success = 0
                compliance = 0
                json_text = srv_resp.error_message or "ERROR"
            else:
                json_text = srv_resp.plan_json
                try:
                    generated = json.loads(json_text)
                    has_task = any(
                        key in generated
                        for key in ('task', 'action', 'command', 'intent'))
                    success = 1 if has_task else 0
                    compliance = 1
                except (json.JSONDecodeError, TypeError, ValueError):
                    success = 0
                    compliance = 0

            row = {
                "comando": command,
                "latencia_ms": round(latency, 2),
                "sucesso_planejamento": success,
                "conformidade_sintatica": compliance,
                "json_gerado": json_text,
                "match_gabarito": _match_gabarito_score(expected, generated),
            }
            row.update(self._score_row(expected, generated))
            self.results.append(row)

        self.save_to_csv()

    def _score_row(
        self,
        expected: Dict[str, Any],
        generated: Optional[Dict[str, Any]],
    ) -> Dict[str, Any]:
        """Calcula métricas estritas, tolerantes e a ablação do refinamento."""
        estrito = score_plan(expected, generated, tolerant=False)
        tolerante = score_plan(expected, generated, tolerant=True)

        intent_llm = str((generated or {}).get("intent_llm_raw", "")).strip()
        intent_esperado = estrito["intent_esperado"]
        # Sem 'intent_llm_raw' o plano é anterior à camada de refinamento;
        # nesse caso o intent publicado É o do LLM.
        baseline = intent_llm or estrito["intent_obtido"]
        intent_match_llm = int(
            bool(intent_esperado) and baseline == intent_esperado)

        return {
            "intent_esperado": intent_esperado,
            "intent_obtido": estrito["intent_obtido"],
            "intent_llm_raw": intent_llm,
            "intent_match": estrito["intent_match"],
            "intent_match_llm": intent_match_llm,
            "refinamento_ajudou": int(
                estrito["intent_match"] == 1 and intent_match_llm == 0),
            "slot_precision": estrito["slot_precision"],
            "slot_recall": estrito["slot_recall"],
            "slot_f1": estrito["slot_f1"],
            "slot_f1_tolerante": tolerante["slot_f1"],
            "exact_match": estrito["exact_match"],
            "exact_match_tolerante": tolerante["exact_match"],
            "slots_errados": estrito["slots_errados"],
            "slot_tp": estrito["slot_tp"],
            "slot_fp": estrito["slot_fp"],
            "slot_fn": estrito["slot_fn"],
            "has_gabarito": estrito["has_gabarito"],
        }

    def save_to_csv(self) -> None:
        """Grava o CSV e loga o resumo agregado."""
        os.makedirs(os.path.dirname(self.output_csv) or ".", exist_ok=True)

        with open(self.output_csv, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=_CSV_FIELDS)
            writer.writeheader()
            for row in self.results:
                writer.writerow({k: row.get(k, "") for k in _CSV_FIELDS})

        self._log_summary()
        self.get_logger().info(
            f"Avaliação concluída! Resultados em: {self.output_csv}")

    def _log_summary(self) -> None:
        """Emite o resumo agregado das métricas de acurácia."""
        resumo = aggregate(self.results)
        if not resumo["total"]:
            self.get_logger().warning(
                "Sem linhas com gabarito: nenhuma métrica de acurácia "
                "calculada.")
            return

        com_refino = sum(
            int(r.get("refinamento_ajudou", 0)) for r in self.results)
        acc_llm = sum(
            int(r.get("intent_match_llm", 0)) for r in self.results
        ) / resumo["total"]

        self.get_logger().info(
            f"Acurácia de intent: {resumo['intent_accuracy']:.1%} "
            f"(LLM puro: {acc_llm:.1%}; refinamento corrigiu {com_refino})"
        )
        self.get_logger().info(
            f"Slots — P={resumo['slot_precision']:.3f} "
            f"R={resumo['slot_recall']:.3f} F1={resumo['slot_f1']:.3f}"
        )
        self.get_logger().info(
            f"Exact match: {resumo['exact_match_rate']:.1%} "
            f"({resumo['total']} comandos com gabarito)"
        )


def main() -> None:
    """Ponto de entrada do executável ``evaluator_node``."""
    rclpy.init()
    node = LaraEvaluator()
    try:
        node.run_evaluation()
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
