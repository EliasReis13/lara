"""Nó ROS 2 que executa bateria de testes contra o interpretador LARA.

Lê um dataset JSONL, publica cada instrução em ``/comando_voz``, aguarda
``/plano_json`` (ou timeout), grava métricas em CSV e encerra o processo ROS.

Environment:
    LARA_WORKSPACE: Raiz do workspace (default: ``/root/lara``).
    LARA_EVAL_DATASET: Nome do JSONL dentro de ``src/lara_nlp/data/`` ou caminho
        absoluto (default: ``dataset_validacao.jsonl``).
    LARA_EVAL_OUTPUT_CSV: Nome do CSV em ``outputs/`` (default: pareado ao
        dataset de validação: ``resultados_validacao.csv``; para a bateria
        completa use ``dataset_robocup_novo.jsonl`` e
        ``resultados_tcc_lara.csv``).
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

JSONLine = Dict[str, Any]
TestCase = Dict[str, Any]
ResultRow = Dict[str, Any]

_DEFAULT_EVAL_DATASET = "dataset_validacao.jsonl"
_DEFAULT_EVAL_CSV_VALIDACAO = "resultados_validacao.csv"
_DEFAULT_EVAL_CSV_TREINO = "resultados_tcc_lara.csv"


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


def _primary_task_token(d: Dict[str, Any]) -> str:
    """Normaliza o primeiro entre ``task``, ``command`` ou ``intent`` presente."""
    if not isinstance(d, dict):
        return ""
    for key in ("task", "command", "intent"):
        val = d.get(key)
        if val is not None and str(val).strip():
            return str(val).strip().lower()
    return ""


def _match_gabarito_score(
        expected: Dict[str, Any],
        generated: Optional[Dict[str, Any]]) -> int:
    """Compara intenção principal ao gabarito.

    Returns:
        ``-1`` se não houver gabarito útil (``expected`` vazio ou sem token);
        ``1`` se o token de tarefa coincidir; ``0`` se houver gabarito mas não
        coincidir ou JSON gerado inválido; ``-2`` reservado para timeout (linha
        registada em ``on_timeout``).
    """
    if generated is None:
        return 0
    if not expected:
        return -1
    exp_t = _primary_task_token(expected)
    if not exp_t:
        return -1
    gen_t = _primary_task_token(generated)
    if not gen_t:
        return 0
    return 1 if exp_t == gen_t else 0


class LaraEvaluator(Node):
    """Avaliador automático: envia comandos do dataset e registra respostas.

    Attributes:
        dataset_path: Caminho absoluto do arquivo JSONL de testes.
        output_csv: Caminho absoluto do CSV de resultados.
        publisher_: Publicador em ``/comando_voz``.
        subscription: Inscrição em ``/plano_json``.
        test_cases: Fila de casos ``{"input": str, "expected": dict}``. O CSV
            inclui ``match_gabarito`` (-1 sem gabarito, 0/1 match do token
            ``task``/``command``/``intent``, -2 timeout).
        results: Linhas acumuladas para o CSV.
        current_test: Caso em execução ou None.
        start_time: Timestamp (segundos) do envio do comando atual.
        total_tests: Quantidade inicial de testes.
        current_count: Índice do teste atual (1-based para log).
        response_timeout_s: Tempo máximo de espera por resposta.
        watchdog_timer: Timer one-shot de timeout ou None.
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
        self.response_timeout_s = 20.0
        self.watchdog_timer = None

        self.get_logger().info(
            f"📊 Dataset: {self.dataset_path} ({len(self.test_cases)} comandos). "
            f"CSV: {self.output_csv}"
        )

        self.get_logger().info("⏳ Aguardando 2s para sincronizar tópicos...")
        self.timer = self.create_timer(2.0, self.start_evaluation)

    def load_dataset(self) -> List[TestCase]:
        """Carrega casos de teste a partir do JSONL no disco.

        Cada linha deve conter ``instruction`` e ``output_yasmin`` (string JSON).
        Linhas com JSON inválido ou campos ausentes são ignoradas.

        Returns:
            Lista de dicionários com chaves ``input`` (str) e ``expected`` (dict).
        """
        cases: List[TestCase] = []
        try:
            with open(self.dataset_path, 'r', encoding='utf-8') as f:
                for line in f:
                    data: JSONLine = json.loads(line)
                    try:
                        raw_expected = data['output_yasmin']
                        expected_dict = json.loads(raw_expected)
                        cases.append({
                            "input": data['instruction'],
                            "expected": expected_dict,
                        })
                    except (json.JSONDecodeError, KeyError, TypeError):
                        continue
            return cases
        except OSError as e:
            self.get_logger().error(f"❌ Erro ao ler dataset: {e}")
            return []

    def start_evaluation(self) -> None:
        """Cancela o timer de arranque e inicia a primeira publicação de teste."""
        self.timer.cancel()
        self.run_next_test()

    def callback(self, msg: String) -> None:
        """Recebe o plano JSON, mede latência e enfileira o próximo teste.

        Args:
            msg: Plano publicado pelo interpretador (``msg.data`` = JSON string).

        Returns:
            None: sempre avança para ``run_next_test`` após registrar o resultado.
        """
        if self.watchdog_timer is not None:
            self.watchdog_timer.cancel()
            self.watchdog_timer = None
        latency = (time.time() - self.start_time) * 1000
        generated_json: Optional[Dict[str, Any]] = None
        try:
            generated_json = json.loads(msg.data)
            has_task = any(
                key in generated_json for key in ('task', 'action', 'command', 'intent'))
            success = 1 if has_task else 0
            compliance = 1
        except (json.JSONDecodeError, TypeError, ValueError):
            success = 0
            compliance = 0

        expected = self.current_test.get("expected") or {}
        if not isinstance(expected, dict):
            expected = {}
        match_gb = _match_gabarito_score(expected, generated_json)

        self.results.append({
            "comando": self.current_test['input'],
            "latencia_ms": round(latency, 2),
            "sucesso_planejamento": success,
            "conformidade_sintatica": compliance,
            "json_gerado": msg.data,
            "match_gabarito": match_gb,
        })
        self.run_next_test()

    def on_timeout(self) -> None:
        """Registra falha por timeout e avança para o próximo comando."""
        if self.watchdog_timer is not None:
            self.watchdog_timer.cancel()
            self.watchdog_timer = None
        self.get_logger().warning(
            f"⚠️ Timeout no teste {self.current_count}/{self.total_tests}; "
            "seguindo para o próximo.")
        self.results.append({
            "comando": self.current_test['input'],
            "latencia_ms": round(self.response_timeout_s * 1000, 2),
            "sucesso_planejamento": 0,
            "conformidade_sintatica": 0,
            "json_gerado": "TIMEOUT",
            "match_gabarito": -2,
        })
        self.run_next_test()

    def run_next_test(self) -> None:
        """Publica o próximo comando da fila ou persiste o CSV e encerra."""
        if not self.test_cases:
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
            f"[TESTE {self.current_count}/{self.total_tests}] Enviando: {msg.data}")

    def save_to_csv(self) -> None:
        """Grava ``self.results`` em ``self.output_csv`` e chama ``rclpy.shutdown``."""
        os.makedirs(os.path.dirname(self.output_csv), exist_ok=True)

        with open(self.output_csv, 'w', newline='', encoding='utf-8') as f:
            if self.results:
                writer = csv.DictWriter(f, fieldnames=self.results[0].keys())
                writer.writeheader()
                writer.writerows(self.results)

        self.get_logger().info(
            f"✅ Avaliação concluída! Resultados em: {self.output_csv}")
        rclpy.shutdown()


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
