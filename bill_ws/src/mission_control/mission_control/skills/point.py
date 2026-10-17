import math
from mission_control.skills.skill import Skill
from bill_interfaces.srv import ExecuteTrajectorySrv 
from geometry_msgs.msg import PointStamped
from rclpy.duration import Duration
from threading import Lock
from tf2_ros import Buffer, TransformListener
import tf2_geometry_msgs.tf2_geometry_msgs

class Point(Skill): 

    @property
    def description(self) -> str:
        return self._description
    
    def __init__(self, skills_manager):
        super().__init__(skills_manager=skills_manager)
        self._description = "Calcula o ângulo da base e aponta com o B26."
        self.__done = True
        self.__lock_done = Lock()
        self.tf_buffer = Buffer()
        self.tf_listener = TransformListener(self.tf_buffer, self.node)

    def _done_callback(self, future, request) -> None:
        with self.__lock_done:
            self.__done = True

    def execute(self, reset: bool, *args, **kwargs) -> bool:
        if not reset:
            with self.__lock_done:
                return self.__done

        target_point = kwargs.get('target_point')
        if target_point is None:
            self.get_logger().error("Target point não fornecido para Point.")
            return True
        
        t_stamped = PointStamped()
        t_stamped.point = target_point
        #t_stamped.header.frame_id = "camera_link"
        t_stamped.header.frame_id = "base_link"
        t_stamped.header.stamp = self.node.get_clock().now().to_msg()

        try:
            transformed = self.tf_buffer.transform(t_stamped, "base_link", timeout=Duration(seconds=1.0))
            
            # y>0 = esquerda do robô → shoulder_pan_joint positivo (motor > 100°)
            # y<0 = direita do robô  → shoulder_pan_joint negativo (motor < 100°)
            target_yaw = math.atan2(transformed.point.y, transformed.point.x)
            
            self.get_logger().info(f">>> SKILL: Apontando para X:{transformed.point.x:.2f} Y:{transformed.point.y:.2f}")
            self.get_logger().info(f">>> SKILL: Ângulo calculado para a base: {target_yaw:.2f} radianos")
            
            #Monta o vetor de 8 juntas com as posições fixas
            arm_positions = [
                0.0,         # elevator_to_base_joint
                target_yaw,  # shoulder_pan_joint
                0.0,         # shoulder_pan_to_tilt_joint
                -1.39,        # shoulder_to_elbow_joint
                0.0,         # elbow_tilt_to_pan_joint
                0.0,         # elbow_to_wrist_joint
                0.0          # wrist_tilt_to_pan_joint
            ]

            self.node.call_b26_trajectory(done_callback=self._done_callback, joint_positions=arm_positions)
            
            with self.__lock_done:
                self.__done = False
            return False

        except Exception as e:
            self.get_logger().error(f"Falha na transformação TF: {e}")
            return True

    def is_ready(self) -> bool:
        with self.__lock_done:
            return self.__done