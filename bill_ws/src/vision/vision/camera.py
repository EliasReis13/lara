#!/usr/bin/env python3
import cv2
import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge

class CameraNode(Node):

    CAMERA_HZ: int = 60

    def __init__(self):
        super().__init__("camera_node") 

        self.camera = cv2.VideoCapture(0)

        if not self.camera.isOpened():
            self.get_logger().error("Failed to open camera.")
            self.destroy_node()
            return

        self.image_publisher = self.create_publisher(Image, '/camera/image_raw', 10)

        self.bridge = CvBridge()

        self.timer = self.create_timer(int(1/self.CAMERA_HZ), self.publish_frame)

        self.get_logger().info("Camera Node has started")

    def read_frame(self):
        ret, frame = self.camera.read()
        if ret:
            return frame
        else:
            return None

    def publish_frame(self):
        frame = self.read_frame()
        if frame is not None:
            image_msg = self.bridge.cv2_to_imgmsg(frame, encoding="bgr8")
            self.image_publisher.publish(image_msg)
    
    def destroy_node(self):
        self.camera.release() 
        super().destroy_node()

def main(args=None):
    rclpy.init(args=args)
    node = CameraNode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()