import rclpy
from rclpy.node import Node
from rclpy.executors import MultiThreadedExecutor
import threading

from sensor_msgs.msg import Image, CameraInfo
from cv_bridge import CvBridge
from bill_interfaces.srv import ObjectPositionSrv
from vision.utils.camera_3d_converter import Camera3DConverter
from rclpy.qos import qos_profile_sensor_data

class ObjectPositionNode(Node):

    # CAMERA_TOPIC = '/kinect/image_raw'                      # KINECT
    # DEPTH_IMAGE_TOPIC = '/kinect/depth/image_raw'           # KINECT
    # DEPTH_CAMERA_INFO_TOPIC = '/kinect/depth/camera_info'   # KINECT

    CAMERA_TOPIC = '/camera/rgb/image_raw'                    # ASUS
    DEPTH_IMAGE_TOPIC = '/camera/depth/image_raw'             # ASUS
    DEPTH_CAMERA_INFO_TOPIC = '/camera/depth/camera_info'     # ASUS

    def __init__(self):
        super().__init__('object_position_server')
        self.bridge = CvBridge()
        self.camera_3d_converter = Camera3DConverter()

        # Última depth image
        self.depth_image_msg = None
        self.lock = threading.Lock() # trava de segurança
        # Garante conexão com a câmera (Sensor Data / Best Effort)
        self.create_subscription(Image, self.DEPTH_IMAGE_TOPIC, self.depth_callback, qos_profile=qos_profile_sensor_data)
        self.create_subscription(CameraInfo, self.DEPTH_CAMERA_INFO_TOPIC, self.camera_info_callback, qos_profile=qos_profile_sensor_data)

        # Serviço
        self.srv = self.create_service(ObjectPositionSrv, 'recognize_object_position', self.handle_object_position)

        self.get_logger().info("Servidor de posição do objeto iniciado.")

    def camera_info_callback(self, msg):
        self.camera_3d_converter.set_camera_info(msg)

    def depth_callback(self, msg):
        with self.lock:
            self.depth_image_msg = msg
            self.camera_3d_converter.set_depth_image(msg, self.bridge)

    def handle_object_position(self, request, response):
        with self.lock:

            if self.depth_image_msg is None:
                self.get_logger().warn("Sem imagem de profundidade disponível.")
                return response

            xs, ys, zs = [], [], []

            # Para cada bbox recebida no serviço
            for x1, y1, x2, y2 in zip(request.x1, request.y1, request.x2, request.y2):
                try:
                    # Garantimos int para evitar erros de tipo
                    bbox = (int(x1), int(y1), int(x2), int(y2))
                    pos3d = self.camera_3d_converter.get_3d_position(bbox)
                    
                    if pos3d:
                        x, y, z = pos3d
                        xs.append(float(x))
                        ys.append(float(y))
                        zs.append(float(z))
                        # Debug simples para saber que funcionou
                        self.get_logger().info(f"Calculado: {x}, {y}, {z}")
                    else:
                        self.get_logger().warn(f"Posição 3D falhou para bbox {bbox}")
                        # Retornar 0.0 mantém as listas alinhadas
                        xs.append(0.0); ys.append(0.0); zs.append(0.0)

                except Exception as e:
                    self.get_logger().error(f"Erro no cálculo: {e}")
                    xs.append(0.0); ys.append(0.0); zs.append(0.0)

            response.x = xs
            response.y = ys
            response.z = zs

            return response


def main(args=None):
    rclpy.init(args=args)
    node = ObjectPositionNode()
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    executor.spin()
    rclpy.shutdown()


if __name__ == '__main__':
    main()
