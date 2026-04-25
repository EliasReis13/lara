"""Nó ROS 2 que executa bateria de testes contra o interpretador LARA.

Lê um dataset JSONL, publica cada instrução em ``/comando_voz``, aguarda
``/plano_json`` (ou timeout), grava métricas em CSV e encerra o processo ROS.

Environment:
    LARA_WORKSPACE: Raiz do workspace (default: ``/root/lara``). Dataset em
        ``src/lara_nlp/data/dataset_robocup_novo.jsonl``; saída em
        ``outputs/resultados_tcc_lara.csv``.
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


class LaraEvaluator(Node):
    """Avaliador automático: envia comandos do dataset e registra respostas.

    Attributes:
        dataset_path: Caminho absoluto do arquivo JSONL de testes.
        output_csv: Caminho absoluto do CSV de resultados.
        publisher_: Publicador em ``/comando_voz``.
        subscription: Inscrição em ``/plano_json``.
        test_cases: Fila de casos ``{"input": str, "expected": dict}`` (expected
            carregado mas não usado na métrica sintática atual).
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
        self.dataset_path = str(
            workspace / "src" / "lara_nlp" / "data" / "dataset_robocup_novo.jsonl")
        self.output_csv = str(workspace / "outputs" / "resultados_tcc_lara.csv")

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
            f"📊 Dataset carregado: {len(self.test_cases)} comandos em inglês.")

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
        try:
            generated_json = json.loads(msg.data)
            has_task = any(
                key in generated_json for key in ('task', 'action', 'command', 'intent'))
            success = 1 if has_task else 0
            compliance = 1
        except (json.JSONDecodeError, TypeError, ValueError):
            success = 0
            compliance = 0

        self.results.append({
            "comando": self.current_test['input'],
            "latencia_ms": round(latency, 2),
            "sucesso_planejamento": success,
            "conformidade_sintatica": compliance,
            "json_gerado": msg.data,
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
