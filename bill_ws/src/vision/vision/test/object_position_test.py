import rclpy
from rclpy.node import Node
from bill_interfaces.srv import ObjectPositionSrv


class ObjectPositionClient(Node):
    def __init__(self):
        super().__init__('object_position_client')
        self.client = self.create_client(ObjectPositionSrv, 'object_position')

        while not self.client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info('Aguardando serviço "object_position"...')

        self.get_logger().info('Serviço encontrado, enviando requisição...')
        self.send_request()

    def send_request(self):
        request = ObjectPositionSrv.Request()

        # Bboxes fictícias (x1, y1, x2, y2) em pixels
        request.x1 = [100]
        request.y1 = [150]
        request.x2 = [140]
        request.y2 = [190]

        future = self.client.call_async(request)
        future.add_done_callback(self.callback)

    def callback(self, future):
        try:
            response = future.result()
            self.get_logger().info(f"Posições X: {response.x}")
            self.get_logger().info(f"Posições Y: {response.y}")
            self.get_logger().info(f"Posições Z: {response.z}")
        except Exception as e:
            self.get_logger().error(f'Falha ao chamar serviço: {e}')


def main(args=None):
    rclpy.init(args=args)
    node = ObjectPositionClient()
    rclpy.spin(node)
    rclpy.shutdown()


if __name__ == '__main__':
    main()
