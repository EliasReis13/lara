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
        
        # 1. Caminhos
        self.dataset_path = "/root/tcc_ws/src/lara_nlp/dataset_robocup_novo.jsonl"
        self.output_csv = "/root/tcc_ws/src/lara_nlp/resultados_tcc_lara.csv"
        
        # 2. Comunicação ROS 2
        self.publisher_ = self.create_publisher(String, '/comando_voz', 10)
        self.subscription = self.create_subscription(String, '/plano_json', self.callback, 10)
        
        # 3. Carga do Dataset
        self.test_cases = self.load_dataset()
        self.results = []
        self.current_test = None
        self.start_time = 0
        self.total_tests = len(self.test_cases)
        self.current_count = 0
                
        self.get_logger().info(f"📊 Dataset carregado: {len(self.test_cases)} comandos em inglês.")
        
        self.get_logger().info("⏳ Aguardando 2s para sincronizar tópicos...")
        self.timer = self.create_timer(2.0, self.start_evaluation)

    def load_dataset(self):
        cases = []
        try:
            with open(self.dataset_path, 'r', encoding='utf-8') as f:
                for line in f:
                    data = json.loads(line)
                    try:
                        expected_dict = json.loads(data['output_yasmin'])
                        cases.append({
                            "input": data['instruction'], 
                            "expected": expected_dict
                        })
                    except:
                        continue
            return cases
        except Exception as e:
            self.get_logger().error(f"❌ Erro ao ler dataset: {e}")
            return []
        
    def start_evaluation(self):
        self.timer.cancel() # Para o timer para não rodar de novo
        self.run_next_test()
        
    def callback(self, msg):
        latency = (time.time() - self.start_time) * 1000
        try:
            generated_json = json.loads(msg.data)
            
            has_task = any(key in generated_json for key in ['task', 'action', 'command', 'intent'])
            
            success = 1 if has_task else 0
            compliance = 1
        except Exception as e:
            success = 0
            compliance = 0

        self.results.append({
            "comando": self.current_test['input'],
            "latencia_ms": round(latency, 2),
            "sucesso_planejamento": success,
            "conformidade_sintatica": compliance,
            "json_gerado": msg.data
        })
        self.run_next_test()
        
    def run_next_test(self):
        if not self.test_cases:
            self.save_to_csv()
            return

        self.current_test = self.test_cases.pop(0)
        
        self.current_count += 1
        
        msg = String()
        msg.data = self.current_test['input']
        
        self.start_time = time.time()
        self.publisher_.publish(msg)
        self.get_logger().info(f"📤 [TESTE {self.current_count}/{self.total_tests}] Enviando: {msg.data}")

    def save_to_csv(self):
        # Cria a pasta se não existir
        os.makedirs(os.path.dirname(self.output_csv), exist_ok=True)
        
        with open(self.output_csv, 'w', newline='', encoding='utf-8') as f:
            if self.results:
                writer = csv.DictWriter(f, fieldnames=self.results[0].keys())
                writer.writeheader()
                writer.writerows(self.results)
                
        self.get_logger().info(f"✅ Avaliação concluída! Resultados em: {self.output_csv}")
        # Encerra o nó para liberar o terminal
        rclpy.shutdown()

def main():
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