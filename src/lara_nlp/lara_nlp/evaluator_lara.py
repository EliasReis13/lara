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
        
        # 1. Caminhos Fixos para Visibilidade no VS Code
        self.dataset_path = "/root/tcc_ws/src/lara_nlp/dataset_robocup_bill.jsonl"
        # Alterado para salvar dentro da pasta src/lara_nlp
        self.output_csv = "/root/tcc_ws/src/lara_nlp/resultados_tcc_lara.csv"
        
        # 2. Comunicação ROS 2
        self.publisher_ = self.create_publisher(String, '/comando_voz', 10)
        self.subscription = self.create_subscription(String, '/plano_json', self.callback, 10)
        
        # 3. Carga do Dataset
        self.test_cases = self.load_dataset()
        self.results = []
        self.current_test = None
        self.start_time = 0
        
        self.get_logger().info(f"📊 Dataset carregado: {len(self.test_cases)} comandos em inglês.")
        self.run_next_test()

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

    def callback(self, msg):
        # Métrica de Latência em ms
        latency = (time.time() - self.start_time) * 1000
        
        try:
            generated_json = json.loads(msg.data)
            
            # Lógica de Sucesso Semântico (Keywords)
            gen_task = str(generated_json.get('task', '')).lower()
            exp_cmd = str(self.current_test['expected'].get('command', '')).lower()
            
            success = 0
            # Quebra 'take_trash' em ['take', 'trash'] e procura no comando original
            keywords = gen_task.split('_')
            for word in keywords:
                if len(word) > 2 and (word in exp_cmd): 
                    success = 1
                    break
            
            compliance = 1 # Se chegou aqui, o JSON é válido
        except Exception as e:
            success = 0
            compliance = 0
            self.get_logger().error(f"Erro no processamento: {e}")

        self.results.append({
            "comando": self.current_test['input'],
            "latencia_ms": round(latency, 2),
            "sucesso_planejamento": success,
            "conformidade_sintatica": compliance,
            "json_gerado": msg.data
        })
        
        # Pausa curta para estabilidade do ROS
        time.sleep(0.2)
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