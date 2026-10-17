from functools import partial
import rclpy
from rclpy.node import Node
import numpy as np
from bill_interfaces.srv import SetMotorPositionSrv

class ManipulationTest(Node):
    def __init__(self):
        super().__init__('manipulation_test')
        self.client = self.create_client(SetMotorPositionSrv, 'set_motor_position')

        while not self.client.wait_for_service(timeout_sec= 1.0):
            self.get_logger().info('Waiting manipulation service to be avaible...')
            
        self.call_manipulation(position_requested=0)

    def call_manipulation(self, position_requested):
        request = SetMotorPositionSrv.Request()
        request.position = position_requested
        self.get_logger().info(f'Calling manipulation...')
        future = self.client.call_async(request)
        future.add_done_callback(partial(self.manipulation_service_done_callback, request=position_requested))

    def manipulation_service_done_callback(self, future, request):
        try:
            response=future.result()
            was_sucessful = response.success
            self.get_logger().info(f'Sucessfully pass {request} to motors' if was_sucessful else f'Moviment failed')
        except Exception as e:
            self.get_logger().error("Call to speak service failed:" + str(e))
    

        
def main(args=None):
    rclpy.init(args=args)
    test_client_node = ManipulationTest()
    try:
        rclpy.spin(test_client_node)
    except KeyboardInterrupt:
        pass
    finally:
        test_client_node.destroy_node()
        rclpy.shutdown()
    
    if __name__ == '__main__':
        main()