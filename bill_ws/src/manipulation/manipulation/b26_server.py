#!/usr/bin/env python3
import rclpy
from rclpy.node import Node
from rclpy.action import ActionClient
from control_msgs.action import FollowJointTrajectory
from trajectory_msgs.msg import JointTrajectoryPoint
from bill_interfaces.srv import ExecuteTrajectorySrv

class B26ManipulationNode(Node):
    def __init__(self):
        super().__init__("b26_manipulation_server")
        
        self._action_client = ActionClient(self, FollowJointTrajectory, '/arm_controller/follow_joint_trajectory')
        
        # O MoveArm e o B26Point chamam este mesmo serviço
        self.srv = self.create_service(ExecuteTrajectorySrv, "execute_b26_trajectory", self.handle_trajectory)
        
        self.get_logger().info("Servidor de Manipulação B26 (Bridge) pronto.")

    def handle_trajectory(self, request, response):
        if not self._action_client.wait_for_server(timeout_sec=2.0):
            response.success = False
            response.message = "Erro: Controlador arm_controller não encontrado."
            return response

        joint_names = [
            'elevator_to_base_joint', 
            'shoulder_pan_joint', 
            'shoulder_pan_to_tilt_joint',
            'shoulder_to_elbow_joint', 
            'elbow_tilt_to_pan_joint', 
            'elbow_to_wrist_joint',
            'wrist_tilt_to_pan_joint'
        ]

        goal_msg = FollowJointTrajectory.Goal()
        goal_msg.trajectory.joint_names = joint_names

        point = JointTrajectoryPoint()
        point.positions = request.joint_positions
        # Tempo de movimento (10s para ser suave)
        point.time_from_start = rclpy.duration.Duration(seconds=10).to_msg()
        
        goal_msg.trajectory.points = [point]
        self._action_client.send_goal_async(goal_msg)
        
        response.success = True
        return response

def main():
    rclpy.init()
    node = B26ManipulationNode()
    rclpy.spin(node)
    rclpy.shutdown()

if __name__ == "__main__":
    main()