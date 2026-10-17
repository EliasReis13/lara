#!/usr/bin/env python3
from functools import partial
from threading import Lock

import cv2
import rclpy
from rclpy.node import Node
from bill_interfaces.srv import RecognizeObjectSrv

from rclpy.executors import MultiThreadedExecutor
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup
from cv_bridge import CvBridge
from sensor_msgs.msg import Image

class RecognizeObjectTestNode(Node):
    # CAMERA_TOPIC = '/camera/image_raw'
    # CAMERA_TOPIC = '/kinect/image_raw'
    CAMERA_TOPIC = '/camera/rgb/image_raw'  # ASUS

    def __init__(self):
        super().__init__('recognize_object_test')

        self.frame_lock = Lock()

        self.object_lock = Lock()

        self.current_frame = None

        self.currently_recognized_objects = {
            'names': [],
            'x1': [],
            'x2': [],
            'y1': [],
            'y2': []
        }


        self.client_recognize_object = self.create_client(
            srv_type=RecognizeObjectSrv,
            srv_name='recognize_object',
            callback_group=MutuallyExclusiveCallbackGroup()
        )

        self.callback_group_camera_subscription = MutuallyExclusiveCallbackGroup()
        self.camera_subscription = self.create_subscription(
            msg_type=Image, 
            topic=self.CAMERA_TOPIC, 
            callback=self.callback_update_current_frame, 
            qos_profile=1, 
            callback_group=self.callback_group_camera_subscription
        )

        self.bridge = CvBridge()

        self.timer_imshow = self.create_timer( #dummy timer, could be another thread (there's an infinite loop inside)
            1, 
            self.timer_imshow_callback, 
            callback_group=MutuallyExclusiveCallbackGroup()
        )

        while not self.client_recognize_object.wait_for_service(timeout_sec=1.0):
            self.get_logger().info('Waiting recognize_object service to be available...')
        
    def callback_update_current_frame(self, msg):
        self.get_logger().warn("Updating frame")

        frame = None
        try:
            frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
        except Exception as e:
            self.get_logger().error(f"Error converting image: {e}")

        if frame is not None:
            with self.frame_lock:
                self.current_frame = frame
        else:
            self.get_logger().warn("Frame is None before updating current frame")

    def call_recognize_objects(self):
        request = RecognizeObjectSrv.Request()
        self.get_logger().info(f'Calling recognize object')
        future = self.client_recognize_object.call_async(request)
        future.add_done_callback(partial(self.recognize_object_service_done_callback,request=request))

    def recognize_object_service_done_callback(self, future, request):
        try:
            response=future.result()
            recognized_objects = response.recognized_objects

            with self.object_lock:
                self.currently_recognized_objects = {
                    'names': recognized_objects,
                    'x1': response.x1,
                    'x2': response.x2,
                    'y1': response.y1,
                    'y2': response.y2
                }
                
            self.get_logger().info(f'Recognized objects -> {recognized_objects}')
            self.get_logger().info(f'Recognized x1 -> {response.x1}')
            self.get_logger().info(f'Recognized y1 -> {response.y1}')
            self.get_logger().info(f'Recognized x2 -> {response.x2}')
            self.get_logger().info(f'Recognized y2 -> {response.y2}')
        except Exception as e:
            self.get_logger().error("Call to recognize objects failed: "+str(e))

    # def recognize_object_service_done_callback(self, future, request):
    #     try:
    #         response=future.result()
    #         recognized_objects = response.recognized_objects

    #         with self.object_lock:
    #             self.currently_recognized_objects = {
    #                 'names': recognized_objects,
    #                 'x1': response.x1,
    #                 'x2': response.x2,
    #                 'y1': response.y1,
    #                 'y2': response.y2
    #             }
                
    #         self.get_logger().info(f'Recognized objects -> {recognized_objects}')
    #         self.get_logger().info(f'Recognized x1 -> {response.x1}')
    #         self.get_logger().info(f'Recognized y1 -> {response.y1}')
    #         self.get_logger().info(f'Recognized x2 -> {response.x2}')
    #         self.get_logger().info(f'Recognized y2 -> {response.y2}')

    #         # 🔽 Chamada aqui, sem alterar estrutura
    #         positions = self.analyze_positions(
    #             recognized_objects,
    #             response.x1,
    #             response.x2,
    #             "Pantry Items - Coffe-Filter"
    #         )
    #         for msg in positions:
    #             self.get_logger().info(msg)

    #     except Exception as e:
    #         self.get_logger().error("Call to recognize objects failed: "+str(e))

    # def analyze_positions(self, names, x1_list, x2_list, drink_name):
    #     recognized_objects = []
    #     for i in range(len(names)):
    #         recognized_objects.append({
    #             "name": names[i],
    #             "x1": x1_list[i],
    #             "x2": x2_list[i]
    #         })

    #     target = None
    #     for i, obj in enumerate(recognized_objects):
    #         if obj["name"].lower() == drink_name.lower():
    #             target = (i, obj)
    #             break

    #     if not target:
    #         return [f"{drink_name} não está na imagem"]

    #     index, obj = target
    #     total_objects = len(recognized_objects)

    #     if total_objects == 1:
    #         center_x = (obj["x1"] + obj["x2"]) / 2
    #         if center_x < 640 / 3:
    #             relative_position = "Esquerda"
    #         elif center_x < 2 * 640 / 3:
    #             relative_position = "Centro"
    #         else:
    #             relative_position = "Direita"
    #     elif total_objects == 2:
    #         relative_position = "Esquerda" if index == 0 else "Direita"
    #     else:
    #         middle = total_objects / 2
    #         if index < middle:
    #             relative_position = "Esquerda"
    #         elif index > middle:
    #             relative_position = "Direita"
    #         else:
    #             relative_position = "Centro"

    #     return [f"{obj['name']}: {relative_position}"]


    def timer_imshow_callback(self):
        rate = self.create_rate(60)
        while True:
            frame = None
            with self.frame_lock:
                if self.current_frame is not None:
                    frame = self.current_frame.copy()
                else:
                    return 

            self.call_recognize_objects()

            with self.object_lock:
                names = self.currently_recognized_objects['names']
                x1 = self.currently_recognized_objects['x1']
                y1 = self.currently_recognized_objects['y1']
                x2 = self.currently_recognized_objects['x2']
                y2 = self.currently_recognized_objects['y2']

                for i in range(len(names)):
                    cv2.rectangle(frame, (x1[i], y1[i]), (x2[i], y2[i]), (0, 255, 0), 2)
                    cv2.putText(frame, names[i], (x1[i], y1[i] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)


            cv2.imshow("Current Frame", frame)
            cv2.waitKey(1) 
            rate.sleep()
            self.get_logger().info(f'Showing frame')

class Object():
    def __init__(self, names, x1, y1, x2, y2):
        self.names = names
        self.x1 = x1
        self.y1 = y1
        self.x2 = y2
        self.y2 = y2

def main(args=None):
    rclpy.init(args=args)
    node = RecognizeObjectTestNode()
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    executor.spin()
    rclpy.shutdown()
