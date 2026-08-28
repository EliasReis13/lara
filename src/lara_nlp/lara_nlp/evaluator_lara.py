"""Nó ROS 2 que executa bateria de testes contra o interpretador LARA.

Lê um dataset JSONL, publica cada instrução em ``/comando_voz``, aguarda
``/plano_json`` (ou timeout), pontua a resposta contra o gabarito e grava as
métricas em CSV.

A pontuação é feita por :mod:`lara_nlp.metrics` campo a campo (intent + as
quatro entidades), em duas leituras: *estrita* e *tolerante* a ruído de
digitação. Além disso, o CSV registra a **ablação** da camada de refinamento
simbólico, comparando o intent bruto do LLM (``intent_llm_raw``) com o intent
final publicado — é isso que quantifica quanto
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
import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import json
import time
import csv
import os
from pathlib import Path
from typing import Any, Dict, List, Optional

from lara_nlp.metrics import aggregate, score_plan

JSONLine = Dict[str, Any]
TestCase = Dict[str, Any]
ResultRow = Dict[str, Any]

_DEFAULT_EVAL_DATASET = "dataset_validacao.jsonl"
_DEFAULT_EVAL_CSV_VALIDACAO = "resultados_validacao.csv"
_DEFAULT_EVAL_CSV_TREINO = "resultados_tcc_lara.csv"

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
        ``0`` caso contrário. ``-2`` fica reservado para timeout, registado
        diretamente em :meth:`LaraEvaluator.on_timeout`.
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
    """Avaliador automático: envia comandos do dataset e pontua as respostas.

    Attributes:
        dataset_path: Caminho absoluto do arquivo JSONL de testes.
        output_csv: Caminho absoluto do CSV de resultados.
        publisher_: Publicador em ``/comando_voz``.
        subscription: Inscrição em ``/plano_json``.
        test_cases: Fila de casos ``{"input": str, "expected": dict}``.
        results: Linhas acumuladas para o CSV.
        current_test: Caso em execução ou ``None``.
        start_time: Timestamp (segundos) do envio do comando atual.
        total_tests: Quantidade inicial de testes.
        current_count: Índice do teste atual (1-based para log).
        response_timeout_s: Tempo máximo de espera por resposta.
        watchdog_timer: Timer one-shot de timeout ou ``None``.
        timer: Timer inicial de sincronização de tópicos.
    """

    def __init__(self) -> None:
        super().__init__('lara_evaluator')

        workspace = Path(os.environ.get("LARA_WORKSPACE", "/root/lara"))
        dataset_path = _resolve_eval_dataset_path(workspace)
        self.dataset_path = str(dataset_path)
        self.output_csv = _resolve_eval_output_csv(workspace, dataset_path)

        self.publisher_ = self.create_publisher(String, '/comando_voz', 10)
        self.subscription = self.create_subscription(
            String, '/plano_json', self.callback, 10)

        self.test_cases = self.load_dataset()
        self.results: List[ResultRow] = []
        self.current_test: Optional[TestCase] = None
        self.start_time = 0.0
        self.total_tests = len(self.test_cases)
        self.current_count = 0
        self.response_timeout_s = float(
            os.environ.get("LARA_EVAL_TIMEOUT_S", "20"))
        self.watchdog_timer = None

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

        self.get_logger().info("Aguardando 2s para sincronizar tópicos...")
        self.timer = self.create_timer(2.0, self.start_evaluation)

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

    def start_evaluation(self) -> None:
        """Cancela o timer de arranque e inicia a primeira publicação."""
        self.timer.cancel()
        self.run_next_test()

    def callback(self, msg: String) -> None:
        """Recebe o plano, mede latência, pontua e enfileira o próximo teste.

        Args:
            msg: Plano publicado pelo interpretador (JSON em ``msg.data``).
        """
        if self.current_test is None:
            return
        if self.watchdog_timer is not None:
            self.watchdog_timer.cancel()
            self.watchdog_timer = None

        latency = (time.time() - self.start_time) * 1000
        generated: Optional[Dict[str, Any]] = None
        try:
            generated = json.loads(msg.data)
            has_task = any(
                key in generated
                for key in ('task', 'action', 'command', 'intent'))
            success = 1 if has_task else 0
            compliance = 1
        except (json.JSONDecodeError, TypeError, ValueError):
            success = 0
            compliance = 0

        expected = self.current_test.get("expected") or {}
        if not isinstance(expected, dict):
            expected = {}

        row: ResultRow = {
            "comando": self.current_test['input'],
            "latencia_ms": round(latency, 2),
            "sucesso_planejamento": success,
            "conformidade_sintatica": compliance,
            "json_gerado": msg.data,
            "match_gabarito": _match_gabarito_score(expected, generated),
        }
        row.update(self._score_row(expected, generated))
        self.results.append(row)
        self.run_next_test()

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

    def on_timeout(self) -> None:
        """Registra falha por timeout e avança para o próximo comando."""
        if self.watchdog_timer is not None:
            self.watchdog_timer.cancel()
            self.watchdog_timer = None
        self.get_logger().warning(
            f"Timeout no teste {self.current_count}/{self.total_tests}; "
            "seguindo para o próximo.")
        row: ResultRow = {
            "comando": self.current_test['input'],
            "latencia_ms": round(self.response_timeout_s * 1000, 2),
            "sucesso_planejamento": 0,
            "conformidade_sintatica": 0,
            "json_gerado": "TIMEOUT",
            "match_gabarito": -2,
        }
        row.update(_blank_metrics())
        self.results.append(row)
        self.run_next_test()

    def run_next_test(self) -> None:
        """Publica o próximo comando da fila ou persiste o CSV e encerra."""
        if not self.test_cases:
            self.current_test = None
            self.save_to_csv()
            return

        self.current_test = self.test_cases.pop(0)
        self.current_count += 1

        msg = String()
        msg.data = self.current_test['input']

        self.start_time = time.time()
        self.publisher_.publish(msg)
        if self.watchdog_timer is not None:
            self.watchdog_timer.cancel()
        self.watchdog_timer = self.create_timer(
            self.response_timeout_s, self.on_timeout)
        self.get_logger().info(
            f"[TESTE {self.current_count}/{self.total_tests}] "
            f"Enviando: {msg.data}")

    def save_to_csv(self) -> None:
        """Grava o CSV, loga o resumo agregado e encerra o processo ROS."""
        os.makedirs(os.path.dirname(self.output_csv) or ".", exist_ok=True)

        with open(self.output_csv, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=_CSV_FIELDS)
            writer.writeheader()
            for row in self.results:
                writer.writerow({k: row.get(k, "") for k in _CSV_FIELDS})

        self._log_summary()
        self.get_logger().info(
            f"Avaliação concluída! Resultados em: {self.output_csv}")
        rclpy.shutdown()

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
        rclpy.spin(node)
    except SystemExit:
        pass
    except KeyboardInterrupt:
        pass


if __name__ == '__main__':
    main()
