import rclpy
from rclpy.node import Node
from std_msgs.msg import String
import json
import time
import csv
import os

class LaraEvaluator(Node):
    def __init__(self):
        super().__init__('lara_evaluator')
        
        # 1. Configuração de Caminhos (Conforme sua estrutura no VS Code)
        self.dataset_path = "/root/tcc_ws/src/lara_nlp/dataset_robocup_bill.jsonl"
        self.output_csv = "/root/tcc_ws/resultados_tcc_lara.csv"
        
        # 2. Comunicação ROS 2 (Figura 7 da Monografia)
        self.publisher_ = self.create_publisher(String, '/comando_voz', 10)
        self.subscription = self.create_subscription(String, '/plano_json', self.callback, 10)
        
        # 3. Carga do Dataset (Capítulo 3.3)
        self.test_cases = self.load_dataset()
        self.results = []
        self.current_test = None
        self.start_time = 0
        
        self.get_logger().info(f"📊 Dataset carregado: {len(self.test_cases)} comandos em inglês prontos para teste.")
        self.run_next_test()

    def load_dataset(self):
        cases = []
        try:
            with open(self.dataset_path, 'r', encoding='utf-8') as f:
                for line in f:
                    data = json.loads(line)
                    # 1. Chave correta: 'instruction'
                    # 2. Resposta esperada: 'output_yasmin' (convertida de string para dict)
                    try:
                        expected_dict = json.loads(data['output_yasmin'])
                        cases.append({
                            "input": data['instruction'], 
                            "expected": expected_dict
                        })
                    except:
                        continue # Pula se o JSON interno do dataset estiver malformado
            return cases
        except Exception as e:
            self.get_logger().error(f"❌ Erro ao ler dataset: {e}")
            return []

    def callback(self, msg):
        latency = (time.time() - self.start_time) * 1000 # em ms
        
        try:
            generated_json = json.loads(msg.data)
            
            # Métrica: Sucesso de Planejamento (Capítulo 3.5)
            # Comparamos o comando gerado com o comando do gabarito YASMIN
            # Use 'command' ou 'task' dependendo de como o modelo foi treinado
            expected_cmd = self.current_test['expected'].get('command') or self.current_test['expected'].get('task')
            generated_cmd = generated_json.get('command') or generated_json.get('task')
            
            success = 1 if generated_cmd == expected_cmd else 0
            compliance = 1 
        except Exception as e:
            success = 0
            compliance = 0
            generated_json = f"ERRO: {e}"

        self.results.append({
            "comando": self.current_test['input'],
            "latencia_ms": round(latency, 2),
            "sucesso": success,
            "conformidade": compliance,
            "json_gerado": msg.data
        })
        
        self.run_next_test()
    def run_next_test(self):
        if not self.test_cases:
            self.save_to_csv()
            return

        self.current_test = self.test_cases.pop(0)
        msg = String()
        msg.data = self.current_test['input']
        
        self.start_time = time.time()
        self.publisher_.publish(msg)
        self.get_logger().info(f"📤 [TESTE {52 - len(self.test_cases)}/52] Enviando: {msg.data}")

    def callback(self, msg):
        latency = time.time() - self.start_time
        
        try:
            generated_json = json.loads(msg.data)
            # Métrica: Sucesso de Planejamento (Exact Match - Capítulo 3.5)
            # Verifica se a intenção gerada pela RTX 5060 Ti bate com o gabarito
            success = 1 if generated_json.get('intent') == self.current_test['expected']['intent'] else 0
            compliance = 1 
        except:
            success = 0
            compliance = 0

        self.results.append({
            "comando": self.current_test['input'],
            "latencia_ms": round(latency * 1000, 2),
            "sucesso_planejamento": success,
            "conformidade_sintatica": compliance,
            "json_gerado": msg.data
        })
        
        # Pequena pausa para o ROS 2 processar a fila antes do próximo
        time.sleep(0.5) 
        self.run_next_test()

    def save_to_csv(self):
        with open(self.output_csv, 'w', newline='', encoding='utf-8') as f:
            writer = csv.DictWriter(f, fieldnames=self.results[0].keys())
            writer.writeheader()
            writer.writerows(self.results)
        self.get_logger().info(f"✅ Avaliação concluída! Resultados salvos em: {self.output_csv}")
        rclpy.shutdown()

def main():
    rclpy.init()
    node = LaraEvaluator()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass

if __name__ == '__main__':
    main()