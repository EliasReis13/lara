#!/usr/bin/env python3
import threading
import rclpy
from rclpy.node import Node
from rclpy.action import ActionClient
from rclpy.executors import MultiThreadedExecutor
from rclpy.callback_groups import ReentrantCallbackGroup
from control_msgs.action import FollowJointTrajectory
from trajectory_msgs.msg import JointTrajectoryPoint
from bill_interfaces.srv import ExecuteTrajectorySrv


class B26ManipulationNode(Node):
    def __init__(self):
        super().__init__("b26_manipulation")

        self._cb_group = ReentrantCallbackGroup()

        self._action_client = ActionClient(
            self, FollowJointTrajectory, '/arm_controller/follow_joint_trajectory',
            callback_group=self._cb_group)

        self._gripper_client = ActionClient(
            self, FollowJointTrajectory, '/gripper_controller/follow_joint_trajectory',
            callback_group=self._cb_group)

        self.srv = self.create_service(
            ExecuteTrajectorySrv, "execute_b26_trajectory",
            self.handle_trajectory,
            callback_group=self._cb_group)

        self.get_logger().info("Nodo B26 Point (Manipulation Bridge) pronto.")

    def _send_and_wait(self, action_client, goal_msg, timeout_sec: float) -> bool:
        """
        Envia um goal e BLOQUEIA usando threading.Event até o movimento completar.
        O executor em background processa os callbacks e o Event desbloqueia.
        """
        done_event = threading.Event()
        success = [False]

        def on_result(future):
            self.get_logger().info(">>> [b26point] on_result chamado - movimento concluído!")
            success[0] = True
            done_event.set()

        def on_goal_response(future):
            self.get_logger().info(">>> [b26point] on_goal_response chamado")
            goal_handle = future.result()
            if not goal_handle.accepted:
                self.get_logger().error(">>> [b26point] Goal REJEITADO pelo controlador.")
                done_event.set()
                return
            self.get_logger().info(">>> [b26point] Goal ACEITO, aguardando resultado...")
            result_future = goal_handle.get_result_async()
            result_future.add_done_callback(on_result)

        self.get_logger().info(">>> [b26point] Chamando send_goal_async...")
        send_future = action_client.send_goal_async(goal_msg)
        send_future.add_done_callback(on_goal_response)

        self.get_logger().info(f">>> [b26point] Aguardando done_event (timeout={timeout_sec:.0f}s)...")
        finished = done_event.wait(timeout=timeout_sec)
        if not finished:
            self.get_logger().warn(f">>> [b26point] TIMEOUT de {timeout_sec:.0f}s - done_event nunca foi sinalizado!")
        return finished and success[0]

    def handle_trajectory(self, request, response):
        if not self._action_client.wait_for_server(timeout_sec=2.0):
            response.success = False
            response.message = "Erro: Controlador arm_controller não encontrado."
            return response
        
        if not self._gripper_client.wait_for_server(timeout_sec=2.0):
            response.success = False
            response.message = "Erro: Controlador gripper_controller não encontrado."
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
        TRAJECTORY_SECONDS = 10.0
        point.time_from_start = rclpy.duration.Duration(seconds=int(TRAJECTORY_SECONDS)).to_msg()
        goal_msg.trajectory.points = [point]

        gripper_goal = FollowJointTrajectory.Goal()
        gripper_goal.trajectory.joint_names = ['gripper_joint']
        gripper_point = JointTrajectoryPoint()
        gripper_point.positions = [1.0]
        gripper_point.time_from_start = rclpy.duration.Duration(seconds=2).to_msg()
        gripper_goal.trajectory.points = [gripper_point]
        self._gripper_client.send_goal_async(gripper_goal)

        self.get_logger().info(f">>> Enviando trajetória e aguardando até {TRAJECTORY_SECONDS:.0f}s...")
        success = self._send_and_wait(
            self._action_client, goal_msg,
            timeout_sec=TRAJECTORY_SECONDS + 5.0)

        self.get_logger().info(f">>> Trajetória {'concluída com sucesso' if success else 'com timeout/erro'}.")
        response.success = success
        response.message = "" if success else "Timeout aguardando conclusão do movimento."
        return response


def main():
    rclpy.init()
    node = B26ManipulationNode()
    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(node)
    try:
        executor.spin()
    finally:
        executor.shutdown()
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()