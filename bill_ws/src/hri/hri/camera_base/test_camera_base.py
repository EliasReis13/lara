import time

import rclpy
from bill_interfaces.srv import SetMotorPositionSrv
from rclpy.node import Node


class TestCameraBaseNode(Node):
    def __init__(self):
        super().__init__("test_camera_base_node")
        self.cli = self.create_client(SetMotorPositionSrv, "/set_camera_position")
        while not self.cli.wait_for_service(timeout_sec=1.0):
            self.get_logger().info("Serviço set_camera_position não disponível, aguardando...")
        self.req = SetMotorPositionSrv.Request()

    def send_request(self, position):
        self.req.position = position
        self.future = self.cli.call_async(self.req)
        rclpy.spin_until_future_complete(self, self.future)
        return self.future.result()


def main(args=None):
    rclpy.init(args=args)

    tester = TestCameraBaseNode()

    # 0=VERY_LOW (0.54 rad), 1=LOW (0.40 rad), 2=DEFAULT (0.27 rad), 3=HIGH (0.13 rad), 4=VERY_HIGH (0.0 rad)
    positions = [
        (4, "MUITO ALTO / VERY_HIGH (0.00 rad)"),
        (3, "ALTO / HIGH (0.13 rad)"),
        (2, "PADRÃO / DEFAULT (0.27 rad)"),
        (1, "BAIXO / LOW (0.40 rad)"),
        (0, "MUITO BAIXO / VERY_LOW (0.54 rad)"),
        (2, "RETORNANDO AO PADRÃO / DEFAULT (0.27 rad)"),
    ]

    for pos, label in positions:
        tester.get_logger().info(f"Testando câmera para posição {pos} - {label}...")
        tester.send_request(pos)
        time.sleep(2)

    tester.get_logger().info("Teste finalizado.")

    tester.destroy_node()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
