import time
import math
import threading

import rclpy
from rclpy.node import Node
from rclpy.executors import MultiThreadedExecutor
from rclpy.callback_groups import ReentrantCallbackGroup
from bill_interfaces.srv import GoToPersonSrv
from geometry_msgs.msg import PoseStamped, Point
from nav2_simple_commander.robot_navigator import BasicNavigator, TaskResult

import tf2_ros
import tf2_geometry_msgs

class GoToPersonNode(Node):
    def __init__(self):
        super().__init__('go_to_person_node')
        self._cb_group = ReentrantCallbackGroup()
        self.navigator = BasicNavigator()
        self.nav_lock = threading.Lock()
        self.goal_counter = 0

        # TF para transformar poses de base_footprint → map
        self.tf_buffer = tf2_ros.Buffer()
        self.tf_listener = tf2_ros.TransformListener(self.tf_buffer, self)
        self.srv = self.create_service(
            GoToPersonSrv, "go_to_person",
            self.go_to_person_callback,
            callback_group=self._cb_group,
        )
        # Prevents BasicNavigator from publishing a default initial pose (0,0,0)
        self.navigator.initial_pose_received = True
        self.navigator.waitUntilNav2Active()
        self.safe_distance = 0.3 # em metros
        self.get_logger().info("Go To Person Node has started. Ready to receive goal.")

    def go_to_person_callback(self, request, response):
        try:
            person_pose = self.tf_buffer.transform(request.target_pose, 'base_footprint', timeout=rclpy.duration.Duration(seconds=1.0))
        except (tf2_ros.LookupException, tf2_ros.ConnectivityException, tf2_ros.ExtrapolationException) as e:
            self.get_logger().error(f'Falha na transformação TF da pessoa para base_footprint: {e}')
            response.success = False
            return response

        op_x = person_pose.pose.position.x
        op_y = person_pose.pose.position.y

        current_distance = math.sqrt(op_x**2 + op_y**2)

        if current_distance < self.safe_distance or op_x < 0:
            self.get_logger().info(f"Person is too close ({current_distance: .2f}m). Stoping the robot")
            with self.nav_lock:
                if not self.navigator.isTaskComplete():
                    self.navigator.cancelTask()
            response.success = True
            return response

        goal_travel_distance = current_distance - self.safe_distance

        ratio = 0.0

        if current_distance > 0:
            ratio = goal_travel_distance / current_distance

        goal_x = op_x * ratio
        goal_y = op_y * ratio

        # monta o goal pose em base_footprint
        goal_in_base = PoseStamped()
        goal_in_base.header.frame_id = 'base_footprint'
        goal_in_base.header.stamp = self.get_clock().now().to_msg()
        goal_in_base.pose.position = Point(x=goal_x, y=goal_y, z=0.0)
        
        yaw = math.atan2(op_y, op_x)
        goal_in_base.pose.orientation.z = math.sin(yaw / 2.0)
        goal_in_base.pose.orientation.w = math.cos(yaw / 2.0)

        # transforma para o frame map
        try:
            goal_in_map = self.tf_buffer.transform(goal_in_base, 'map', timeout=rclpy.duration.Duration(seconds=1.0))
        except (tf2_ros.LookupException, tf2_ros.ConnectivityException, tf2_ros.ExtrapolationException) as e:
            self.get_logger().error(f'Falha na transformação TF base_footprint → map: {e}')
            response.success = False
            return response

        self.get_logger().info(f"Person at {current_distance: .2f}m. Sending objective to {goal_travel_distance: .2f}m ahead.")
        self.get_logger().info(f"Goal in map: x={goal_in_map.pose.position.x:.2f}, y={goal_in_map.pose.position.y:.2f}")

        with self.nav_lock:
            self.goal_counter += 1
            my_goal_id = self.goal_counter
            
            if not self.navigator.isTaskComplete():
                self.navigator.cancelTask()
                
            self.navigator.goToPose(goal_in_map)

        while True:
            with self.nav_lock:
                if self.goal_counter != my_goal_id:
                    self.get_logger().info('Goal preempted by a new request.')
                    response.success = False
                    return response
                    
                if self.navigator.isTaskComplete():
                    break
                    
                feedback = self.navigator.getFeedback()
                if feedback:
                    self.get_logger().info(f'Distance remaining: {feedback.distance_remaining}')
            time.sleep(0.1)
            
        with self.nav_lock:
            if self.goal_counter != my_goal_id:
                response.success = False
                return response
            result = self.navigator.getResult()
        if result == TaskResult.SUCCEEDED:
            self.get_logger().info('Reach the person!')
            response.success = True
        elif result == TaskResult.CANCELED:
            self.get_logger().info('Goal was canceled!')
            response.success = False
        elif result == TaskResult.FAILED:
            self.get_logger().info('Goal failed!')
            response.success = False
        else:
            self.get_logger().info('Goal has an invalid return status!')
            response.success = False

        return response

def main(args=None):
    rclpy.init(args=args)
    go_to_person_node = GoToPersonNode()
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(go_to_person_node)
    try:
        executor.spin()
    finally:
        executor.shutdown()
        go_to_person_node.navigator.lifecycleShutdown()
        go_to_person_node.destroy_node()
        rclpy.shutdown()

if __name__ == '__main__':
    main()