import rclpy
import time
from rclpy.node import Node
from bill_interfaces.srv import FollowPersonSrv
from geometry_msgs.msg import PoseStamped, Point

class TestFollowPersonClient(Node):

    def __init__(self):
        super().__init__('test_follow_person_client')
        self.cli = self.create_client(FollowPersonSrv, 'follow_person')
        
        while not self.cli.wait_for_service(timeout_sec=1.0):
            self.get_logger().info('Serviço "follow_person" indisponível, aguardando...')
        
        self.req = FollowPersonSrv.Request()

    def send_test_goal(self, distance_x, distance_y):
        self.req.target_pose = PoseStamped()
        
        self.req.target_pose.header.frame_id = 'map'
        self.req.target_pose.header.stamp = self.get_clock().now().to_msg()
        self.req.target_pose.pose.position = Point(x=float(distance_x), y=float(distance_y), z=0.0)
        self.req.target_pose.pose.orientation.w = 1.0
        
        self.get_logger().info(f'Enviando requisição: Pessoa a {distance_x}m (X) e {distance_y}m (Y).')
        
        self.future = self.cli.call_async(self.req)
        rclpy.spin_until_future_complete(self, self.future)
        return self.future.result()

def main(args=None):
    rclpy.init(args=args)

    test_node = TestFollowPersonClient()
    
    # Trajetória simulada da pessoa (coordenadas seguras no turtlebot3_world, que vai de aprox -2 a 2)
    trajectory = [
        (1.0, 0.0),
        (1.5, 0.5),
        (1.5, 1.0),
        (0.5, 1.5),
        (-0.5, 1.0),
        (-1.0, 0.0),
        (0.0, -1.0)
    ]

    try:
        for i, (dist_x, dist_y) in enumerate(trajectory):
            print(f"\n--- Movimento {i+1}/{len(trajectory)}: Pessoa em X={dist_x}, Y={dist_y} ---")
            response = test_node.send_test_goal(distance_x=dist_x, distance_y=dist_y)
            
            if response.success:
                print(f"[SUCESSO] O robô atualizou o objetivo para a pessoa em ({dist_x}, {dist_y}).")
            else:
                print(f"[AVISO] O serviço retornou False (pessoa muito perto ou erro).")
                
            # Aguarda 3 segundos antes do próximo movimento para simular a pessoa caminhando
            time.sleep(3.0)
            
    except Exception as e:
        print(f"[ERRO] Falha ao chamar o serviço: {e}")

    test_node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()