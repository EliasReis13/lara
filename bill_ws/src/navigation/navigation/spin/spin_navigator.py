import time
import math

import rclpy
from rclpy.node import Node
from rclpy.executors import MultiThreadedExecutor
from rclpy.callback_groups import ReentrantCallbackGroup
from bill_interfaces.srv import ExecuteSpinSrv
from nav2_simple_commander.robot_navigator import BasicNavigator, TaskResult

class SpinNavigatorNode(Node):
    def __init__(self):
        super().__init__('spin_navigator_node')
        self._cb_group = ReentrantCallbackGroup()
        self.navigator = BasicNavigator()
        self.srv = self.create_service(
            ExecuteSpinSrv, "spin",
            self.spin_callback,
            callback_group=self._cb_group,
        )
        self.get_logger().info("Spin Navigator Node has started. Ready to receive spin requests.")

    def spin_callback(self, request: ExecuteSpinSrv.Request, response: ExecuteSpinSrv.Response) -> ExecuteSpinSrv.Response:
        degrees = request.degrees
        radians = math.radians(degrees)
        self.get_logger().info(f"Received request to spin for {degrees} degrees ({radians:.2f} radians).")

        self.navigator.spin(spin_dist=radians)

        while not self.navigator.isTaskComplete():
            feedback = self.navigator.getFeedback()
            if feedback:
                self.get_logger().info(f"Spin progress: {feedback.progress * 100:.2f}%")
                self.get_logger().info(f"Remaining angle: {feedback.remaining_angle:.2f} radians")
            time.sleep(0.1)

        result = self.navigator.getResult()

        if result == TaskResult.SUCCEEDED:
            self.get_logger().info("Spin action succeeded.")
            response.success = True
        else:
            self.get_logger().error(f"Spin action failed with result: {result.name}")
            response.success = False
        
        return response
    
def main(args=None):
    rclpy.init(args=args)
    spin_navigator_node = SpinNavigatorNode()
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(spin_navigator_node)
    try:
        executor.spin()
    finally:
        executor.shutdown()
        spin_navigator_node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()