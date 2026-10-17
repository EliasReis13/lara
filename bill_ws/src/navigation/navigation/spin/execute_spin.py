import rclpy
from rclpy.node import Node
from bill_interfaces.srv import ExecuteSpinSrv
from geometry_msgs.msg import Twist
import time
import math

class SpinNode(Node):
    def __init__(self):
        super().__init__('spin_node')

        # Parâmetros
        self.declare_parameter('linear_speed', 1.0) # rad/s
        self.linear_speed = self.get_parameter('linear_speed').value

        # Estado
        self.is_spinning = False

        # ROS2
        self.srv = self.create_service(ExecuteSpinSrv, "spin", self.spin_callback)
        self.cmd_vel_pub = self.create_publisher(Twist, 'cmd_vel', 10)

        self.get_logger().info("Spin Node has started. Ready to receive spin requests.")

    def spin_callback(self, request: ExecuteSpinSrv.Request, response: ExecuteSpinSrv.Response) -> ExecuteSpinSrv.Response:
        if self.is_spinning:
            self.get_logger().warn("Already perfoming a spin. Please wait.")
            response.success = False
            return response
        
        degrees = request.degrees
        self.get_logger().info(f"Received request to spin for {degrees} degrees.")

        # 1.Calcular a duração e a direção da rotação
        angle_radians = math.radians(degrees)
        #duration = abs(angle_radians / self.linear_speed)
        #duration = abs(self.linear_speed / angle_radians)
        duration = 13
        direction = 1.0 if degrees > 0 else -1.0

        self.is_spinning = True

        # 2.Iniciar a rotação
        self.get_logger().info(f"Spinning for {duration: .2f} seconds")
        self.start_spin(direction)

        # 3.Espera a duração do giro
        # time.sleep(duration)
        for i in range(duration):
            self.start_spin(direction)
            time.sleep(.2)
            # self.stop_spin()
            self.get_logger().info(f"Spinning for {i+1} seconds")
        

        # 4.Parar o robô 
        self.stop_spin()
        self.get_logger().info("Spin action finished.")

        self.is_spinning = False
        response.success = True
        return response
    
    def start_spin(self, direction: float):
        msg = Twist()
        #msg.linear.x = self.linear_speed * direction
        # msg.linear.y = self.linear_speed * direction
        msg.angular.z = self.linear_speed * direction
        self.cmd_vel_pub.publish(msg)

    def stop_spin(self):
        msg = Twist()
        self.cmd_vel_pub.publish(msg)

def main(args=None):
    rclpy.init(args=args)
    spin_node = SpinNode()
    rclpy.spin(spin_node)
    spin_node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()