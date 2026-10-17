import rclpy
from rclpy.node import Node
from bill_interfaces.srv import RecognizePoseSrv
class PoseRecognitionClient(Node):

    def __init__(self):
        super().__init__('pose_recognition_client')
        self.cli = self.create_client(RecognizePoseSrv, 'recognize_pose')
        while not self.cli.wait_for_service(timeout_sec=1.0):
            self.get_logger().info('Serviço "recognize_pose" não disponível, esperando...')
        self.req = RecognizePoseSrv.Request()

    def send_request(self):
        self.get_logger().info('Enviando requisição para reconhecimento de pose...')
        self.future = self.cli.call_async(self.req)
        rclpy.spin_until_future_complete(self, self.future)
        return self.future.result()

    def send_multiple_requests(self, num_requests):
        for i in range(num_requests):
            self.get_logger().info(f'Enviando requisição {i+1} de {num_requests}')
            response = self.send_request()
            if response:
                self.get_logger().info(f'Pose reconhecida: {response.pose_name}')
            else:
                self.get_logger().error(f'Falha ao chamar o serviço de reconhecimento de pose na requisição {i+1}.')

def main(args=None):
    rclpy.init(args=args)

    client_node = PoseRecognitionClient()

    num_requests = 50000
    client_node.send_multiple_requests(num_requests)

    client_node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()
