import math
import rclpy
from rclpy.node import Node
from bill_interfaces.srv import SetMotorPositionSrv
from std_msgs.msg import Float64MultiArray # Importante para comunicar com o JointGroupPositionController

class CameraBaseNode(Node):
    def __init__(self):
        super().__init__('camera_base_node')

        # Serviço para receber comando de movimento
        self.srv = self.create_service(
            SetMotorPositionSrv, '/set_camera_position', self.set_position_callback
        )

        # Publicador para o ros2_control
        self.pub = self.create_publisher(
            Float64MultiArray, 
            '/cam_position_controller/commands', 
            10
        )

        # angulos da câmera, se alterar, mude também em simulation_description/common_properties.xacro
        self.min_angle  = -0.230
        self.base_angle =  0.0
        self.max_angle  =  0.748

        self.position_very_high = self.min_angle
        self.position_high      = self.min_angle * 0.50
        self.position_default   = self.base_angle
        self.position_low       = self.max_angle * 0.50
        self.position_very_low  = self.max_angle

        self.position_map = {
            4: self.position_very_high,
            3: self.position_high,
            2: self.position_default,
            1: self.position_low,
            0: self.position_very_low,
        }

        self.get_logger().info("Camera base node (ros2_control bridge) started.")

    def set_position_callback(self, request, response):
        target_angle = self.position_map.get(request.position, self.position_default)

        self.get_logger().info(
            f"Posição solicitada: {request.position}. "
            f"Enviando target_angle {target_angle:.2f} rad ao ros2_control."
        )

        # Criar a mensagem para o controlador
        msg = Float64MultiArray()
        msg.data = [target_angle]
        self.pub.publish(msg)

        response.success = True
        return response

def main(args=None):
    rclpy.init(args=args)
    node = CameraBaseNode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()