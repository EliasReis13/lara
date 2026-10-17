import rclpy
from rclpy.node import Node
from sensor_msgs.msg import Image
from cv_bridge import CvBridge
import cv2
from datetime import datetime
import os

class KinectRGBCapture(Node):
    def __init__(self):
        super().__init__('kinect_rgb_capture')
        self.subscription = self.create_subscription(
            Image,
            '/camera/rgb/image_raw',
            self.listener_callback,
            10)
        self.bridge = CvBridge()
        self.latest_frame = None
        self.get_logger().info('RGB Capture Node Started.')

    def listener_callback(self, msg):
        try:
            cv_image = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
            self.latest_frame = cv_image.copy()
            cv2.imshow('Kinect RGB', cv_image)

            key = cv2.waitKey(1)
            if key == ord('s'):  # Pressione 's' para salvar a foto
                self.capture_photo(cv_image)

        except Exception as e:
            self.get_logger().error(f'Erro ao converter imagem: {e}')

    def capture_photo(self, frame):
        save_dir = os.path.join(os.getcwd(), 'captures')  # pasta "captures" no diretório atual

        if not os.path.exists(save_dir):
            os.makedirs(save_dir)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f'kinect_photo_{timestamp}.png'
        full_path = os.path.join(save_dir, filename)

        cv2.imwrite(full_path, frame)
        self.get_logger().info(f'Foto salva: {full_path}')


def main(args=None):
    rclpy.init(args=args)
    node = KinectRGBCapture()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()
        cv2.destroyAllWindows()

if __name__ == '__main__':
    main()
