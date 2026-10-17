#!/usr/bin/env python3
from functools import partial
from threading import Lock

import cv2
import rclpy
from rclpy.node import Node
from bill_interfaces.srv import RecognizeFacesSrv

from rclpy.executors import MultiThreadedExecutor
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup
from cv_bridge import CvBridge
from sensor_msgs.msg import Image

class RecognizeFaceTestNode(Node):
    # CAMERA_TOPIC = '/camera/image_raw'        # WEBCAM
    # CAMERA_TOPIC = '/kinect/image_raw'        # KINECT
    CAMERA_TOPIC = '/camera/rgb/image_raw'      # ASUS
    
    def __init__(self):
        super().__init__('recognize_faces_test')

        self.frame_lock = Lock()

        self.face_lock = Lock()

        self.current_frame = None

        self.currently_recognized_faces: list = []

        self.client = self.create_client(
            RecognizeFacesSrv,
            'recognize_faces',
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

        while not self.client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info('Waiting recognize_faces service to be available...')
        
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

    def call_recognize_faces(self):
        request = RecognizeFacesSrv.Request()
        self.get_logger().info(f'Calling recognize face')
        future = self.client.call_async(request)
        future.add_done_callback(partial(self.recognize_faces_service_done_callback,request=request))

    def recognize_faces_service_done_callback(self, future, request):
        try:
            response=future.result()
            recognized_names = response.recognized_names

            with self.face_lock:
                self.currently_recognized_faces = []
                for idx, name in enumerate(recognized_names):
                    self.currently_recognized_faces.append(
                        Face(
                            name=name,
                            x_position=response.x_positions[idx],
                            y_position=response.y_positions[idx],
                            width=response.widths[idx],
                            height=response.heights[idx]
                        )
                    )

            self.get_logger().info(f'Recognized faces -> {recognized_names}')
            self.get_logger().info(f'Recognized x positions -> {response.x_positions}')
            self.get_logger().info(f'Recognized y positions -> {response.y_positions}')
            self.get_logger().info(f'Recognized widths -> {response.widths}')
            self.get_logger().info(f'Recognized heights -> {response.heights}')
        except Exception as e:
            self.get_logger().error("Call to recognize faces failed: "+str(e))

    def timer_imshow_callback(self):
        rate = self.create_rate(60)
        while True:
            frame = None
            with self.frame_lock:
                if self.current_frame is not None:
                    frame = self.current_frame.copy()
                else:
                    return 

            self.call_recognize_faces()

            with self.face_lock:
                for face in self.currently_recognized_faces:
                    x, y, w, h = face.x_position, face.y_position, face.height, face.width
                    cv2.rectangle(frame, (x, y), (x + w, y + h), (0, 255, 0), 2)
                    cv2.putText(frame, face.name, (x, y - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)

            cv2.imshow("Current Frame", frame)
            cv2.waitKey(1) 
            rate.sleep()
            self.get_logger().info(f'Showing frame')

class Face():
    def __init__(self, name, x_position, y_position, width, height):
        self.name = name
        self.x_position = x_position
        self.y_position = y_position
        self.width = width
        self.height = height

def main(args=None):
    rclpy.init(args=args)
    node = RecognizeFaceTestNode()
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    executor.spin()
    rclpy.shutdown()