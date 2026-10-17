import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image, CameraInfo
from rclpy.qos import qos_profile_sensor_data
import cv2
import numpy as np
from cv_bridge import CvBridge

class IRNormalizer(Node):
    def __init__(self):
        super().__init__('ir_normalizer')
        self.bridge = CvBridge()
        
        # Subscritores com QoS apropriado para o driver OpenNI2
        self.sub_img = self.create_subscription(Image, '/camera/ir/image', self.img_cb, qos_profile_sensor_data)
        self.sub_info = self.create_subscription(CameraInfo, '/camera/ir/camera_info', self.info_cb, qos_profile_sensor_data)
        
        # Publicadores com QoS padrão (Reliable) suportados pelo calibrador
        self.pub_img = self.create_publisher(Image, '/camera/ir/image_norm', 10)
        self.pub_info = self.create_publisher(CameraInfo, '/camera/ir/camera_info_norm', 10)

    def img_cb(self, msg):
        try:
            # Converter de ROS para matriz OpenCV (16-bit)
            cv_img = self.bridge.imgmsg_to_cv2(msg, desired_encoding='passthrough')
            
            # Normalizar a imagem para utilizar todo o espetro de 8 bits
            cv_img_norm = cv2.normalize(cv_img, None, 0, 255, cv2.NORM_MINMAX, dtype=cv2.CV_8U)
            
            # Converter de volta para ROS (formato mono8)
            msg_norm = self.bridge.cv2_to_imgmsg(cv_img_norm, encoding='mono8')
            msg_norm.header = msg.header
            
            self.pub_img.publish(msg_norm)
        except Exception as e:
            self.get_logger().error(f'Erro a processar imagem: {e}')

    def info_cb(self, msg):
        self.pub_info.publish(msg)

def main(args=None):
    rclpy.init(args=args)
    node = IRNormalizer()
    print("A normalizar imagem IR para 8 bits... Inicie o calibrador.")
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()

if __name__ == '__main__':
    main()
