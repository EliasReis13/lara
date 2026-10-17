#!/usr/bin/env python3
from functools import partial
from threading import Lock

import cv2
import rclpy
from rclpy.node import Node
from rclpy.executors import MultiThreadedExecutor
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup

from sensor_msgs.msg import Image
from cv_bridge import CvBridge
from bill_interfaces.srv import RecognizeDemographicsSrv

# CAMERA_TOPIC = '/camera/image_raw'
# CAMERA_TOPIC = '/kinect/image_raw'
CAMERA_TOPIC = '/camera/rgb/image_raw'  # ASUS


class RecognizeDemographicsTestNode(Node):

    def __init__(self):
        super().__init__('recognize_demographics_test')

        # Locks
        self.frame_lock = Lock()
        self.data_lock = Lock()

        # Estado
        self.current_frame = None
        self.service_ready = False
        self.request_in_flight = False

        # Resultado FairFace
        self.demographics_data = {
            'race': '',
            'gender': '',
            'age': ''
        }

        self.bridge = CvBridge()

        # Cliente do serviço
        self.client_demographics = self.create_client(
            RecognizeDemographicsSrv,
            'recognize_demographics',
            callback_group=MutuallyExclusiveCallbackGroup()
        )

        # Subscriber da câmera
        self.camera_subscription = self.create_subscription(
            Image,
            CAMERA_TOPIC,
            self.callback_update_current_frame,
            10,
            callback_group=MutuallyExclusiveCallbackGroup()
        )

        # Timer para checar serviço
        self.service_check_timer = self.create_timer(
            1.0,
            self.check_service_available
        )

        # Timer de visualização (30 FPS)
        self.imshow_timer = self.create_timer(
            1.0 / 30.0,
            self.timer_imshow_callback,
            callback_group=MutuallyExclusiveCallbackGroup()
        )

        self.get_logger().info('RecognizeDemographicsTestNode iniciado.')

    # =========================
    # Callbacks
    # =========================

    def check_service_available(self):
        if self.client_demographics.wait_for_service(timeout_sec=0.0):
            self.service_ready = True
            self.service_check_timer.cancel()
            self.get_logger().info('Serviço de demografia disponível.')

    def callback_update_current_frame(self, msg):
        try:
            frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
            with self.frame_lock:
                self.current_frame = frame
        except Exception as e:
            self.get_logger().error(f'Erro ao converter imagem: {e}')

    def call_demographics_service(self):
        if self.request_in_flight:
            return

        request = RecognizeDemographicsSrv.Request()
        self.request_in_flight = True

        future = self.client_demographics.call_async(request)
        future.add_done_callback(self.service_done_callback)

    def service_done_callback(self, future):
        self.request_in_flight = False
        try:
            response = future.result()
            with self.data_lock:
                self.demographics_data = {
                    'race': response.race,
                    'gender': response.gender,
                    'age': response.age
                }

            self.get_logger().info(
                f"FairFace → {response.race}, {response.gender}, {response.age}"
            )

        except Exception as e:
            self.get_logger().error(f'Falha na chamada do serviço: {e}')

    def timer_imshow_callback(self):
        with self.frame_lock:
            if self.current_frame is None:
                return
            frame = self.current_frame.copy()

        # Chama o serviço só quando estiver pronto
        if self.service_ready:
            self.call_demographics_service()

        with self.data_lock:
            race = self.demographics_data['race']
            gender = self.demographics_data['gender']
            age = self.demographics_data['age']

        if race:
            label = f'{race}, {gender}, {age}'
            cv2.rectangle(frame, (10, 10), (500, 55), (0, 0, 0), -1)
            cv2.putText(
                frame,
                label,
                (20, 45),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.9,
                (255, 255, 255),
                2
            )

        cv2.imshow('Demographics Test (FairFace)', frame)
        cv2.waitKey(1)


def main(args=None):
    rclpy.init(args=args)
    node = RecognizeDemographicsTestNode()
    
    # Executor em background para os callbacks do ROS
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    
    import threading
    thread = threading.Thread(target=executor.spin, daemon=True)
    thread.start()

    try:
        while rclpy.ok():
            with node.frame_lock:
                if node.current_frame is not None:
                    frame = node.current_frame.copy()
                else:
                    frame = None
                    
            if frame is not None:
                if node.service_ready:
                    node.call_demographics_service()

                with node.data_lock:
                    race = node.demographics_data['race']
                    gender = node.demographics_data['gender']
                    age = node.demographics_data['age']

                if race:
                    label = f'{race}, {gender}, {age}'
                    cv2.rectangle(frame, (10, 10), (500, 55), (0, 0, 0), -1)
                    cv2.putText(frame, label, (20, 45), 
                                cv2.FONT_HERSHEY_SIMPLEX, 0.9, (255, 255, 255), 2)

                cv2.imshow('Demographics Test (FairFace)', frame)

            if cv2.waitKey(1) & 0xFF == ord('q'):
                break
    except KeyboardInterrupt:
        pass
    finally:
        cv2.destroyAllWindows()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
