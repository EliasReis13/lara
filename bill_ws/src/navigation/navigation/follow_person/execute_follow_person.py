import math

import rclpy
from rclpy.node import Node
from rclpy.executors import MultiThreadedExecutor
from rclpy.callback_groups import ReentrantCallbackGroup
from bill_interfaces.srv import FollowPersonSrv
from geometry_msgs.msg import PoseStamped, Point
from nav2_simple_commander.robot_navigator import BasicNavigator

import tf2_ros
import tf2_geometry_msgs


class FollowPersonNode(Node):
    def __init__(self):
        super().__init__('follow_person_node')
        self._cb_group = ReentrantCallbackGroup()
        self.navigator = BasicNavigator()

        # TF para transformar poses entre frames
        self.tf_buffer = tf2_ros.Buffer()
        self.tf_listener = tf2_ros.TransformListener(self.tf_buffer, self)

        self.srv = self.create_service(
            FollowPersonSrv,
            "follow_person",
            self.follow_person_callback,
            callback_group=self._cb_group,
        )

        self.safe_distance = 0.6  # distância de segurança em metros
        self.goal_distance_threshold = 0.25  # metros
        self.last_goal_time = self.get_clock().now()
        self.update_interval = rclpy.duration.Duration(seconds=1.0)
        self.last_goal_pose = None

        # Prevents BasicNavigator from publishing a default initial pose (0,0,0)
        self.navigator.initial_pose_received = True
        self.navigator.waitUntilNav2Active()
        self.get_logger().info("=== Nó Follow Person pronto e aguardando chamadas ===")

    def follow_person_callback(self, request, response):
        # 1. Transforma a pose do operador para base_footprint para checar a distância
        try:
            person_pose = self.tf_buffer.transform(
                request.target_pose, 'base_footprint',
                timeout=rclpy.duration.Duration(seconds=1.0)
            )
        except (tf2_ros.LookupException, tf2_ros.ConnectivityException, tf2_ros.ExtrapolationException) as e:
            self.get_logger().error(f'Falha na transformação TF da pessoa para base_footprint: {e}')
            response.success = False
            return response

        op_x = person_pose.pose.position.x
        op_y = person_pose.pose.position.y

        current_distance = math.sqrt(op_x**2 + op_y**2)

        # Se a pessoa está dentro da zona de segurança ou atrás do robô, para a navegação
        if current_distance < self.safe_distance or op_x < 0:
            self.get_logger().info(
                f"STATUS: Alvo dentro da zona de segurança ({current_distance:.2f}m). Parando."
            )
            if not self.navigator.isTaskComplete():
                self.navigator.cancelTask()
            self.last_goal_pose = None
            response.success = True
            return response

        # Calcula o ponto alvo: para a safe_distance metros antes do operador
        goal_travel_distance = current_distance - self.safe_distance

        ratio = 0.0
        if current_distance > 0:
            ratio = goal_travel_distance / current_distance

        goal_x = op_x * ratio
        goal_y = op_y * ratio

        # Monta o goal pose em base_footprint orientado em direção ao operador
        goal_in_base = PoseStamped()
        goal_in_base.header.frame_id = 'base_footprint'
        goal_in_base.header.stamp = self.get_clock().now().to_msg()
        goal_in_base.pose.position = Point(x=goal_x, y=goal_y, z=0.0)

        yaw = math.atan2(op_y, op_x)
        goal_in_base.pose.orientation.z = math.sin(yaw / 2.0)
        goal_in_base.pose.orientation.w = math.cos(yaw / 2.0)

        # 2. Transforma o goal para o frame map para enviar ao Nav2
        try:
            goal_in_map = self.tf_buffer.transform(
                goal_in_base, 'map',
                timeout=rclpy.duration.Duration(seconds=1.0)
            )
        except (tf2_ros.LookupException, tf2_ros.ConnectivityException, tf2_ros.ExtrapolationException) as e:
            self.get_logger().error(f'Falha na transformação TF base_footprint → map: {e}')
            response.success = False
            return response

        now = self.get_clock().now()
        send_new_goal = False

        if self.last_goal_pose is None:
            send_new_goal = True
        else:
            dx = goal_in_map.pose.position.x - self.last_goal_pose.pose.position.x
            dy = goal_in_map.pose.position.y - self.last_goal_pose.pose.position.y
            dist_change = math.sqrt(dx**2 + dy**2)
            time_elapsed = now - self.last_goal_time

            if dist_change > self.goal_distance_threshold or time_elapsed > self.update_interval:
                send_new_goal = True

        if not send_new_goal:
            # Continua indo pro goal anterior
            response.success = True
            return response

        self.get_logger().info(
            f"STATUS: Pessoa a {current_distance:.2f}m. Enviando goal a {goal_travel_distance:.2f}m à frente."
        )
        self.get_logger().info(
            f"Goal no map: x={goal_in_map.pose.position.x:.2f}, y={goal_in_map.pose.position.y:.2f}"
        )

        # goToPose já preempta a task anterior no action server do Nav2,
        # portanto chamar cancelTask antes causa resets contínuos (parando o robô).
        self.navigator.goToPose(goal_in_map)
        self.last_goal_pose = goal_in_map
        self.last_goal_time = now

        # Retorna imediatamente — não espera a navegação terminar.
        response.success = True
        return response


def main(args=None):
    rclpy.init(args=args)
    follow_person_node = FollowPersonNode()

    executor = MultiThreadedExecutor(num_threads=4)
    executor.add_node(follow_person_node)

    try:
        executor.spin()
    except KeyboardInterrupt:
        follow_person_node.get_logger().info("Nó interrompido pelo usuário.")
    finally:
        executor.shutdown()
        follow_person_node.navigator.lifecycleShutdown()
        follow_person_node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()