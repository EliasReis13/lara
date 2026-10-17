#!/usr/bin/env python3
import os
import threading

import cv2
import numpy as np
import rclpy
import torch
from ament_index_python.packages import get_package_share_directory
from bill_interfaces.srv import RecognizeObjectSrv
from cv_bridge import CvBridge
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from sensor_msgs.msg import Image
from ultralytics import YOLO


class ObjectRecognition:

    def __init__(self, model_name: str):
        package_path = get_package_share_directory("vision")
        package_path = get_package_share_directory("vision")
        self.model = YOLO(os.path.join(package_path, model_name))
        self.classNames = list(self.model.names.values())

    # detecta o objeto na imagem, retorna o nome do objeto, as coordenadas da bounding box e a confianca da deteccao
    def detect(self, frame):
        # roda o YOLO passando como parametro o frame, a confiança mínima e *opcional* o dispositivo (CPU ou GPU)
        device = 0 if torch.cuda.is_available() else "cpu"
        results = self.model(frame, conf=0.6, device=device, verbose=False)
        # se nao reconhecer objetos, retorna listas vazias
        if len(results[0].boxes) == 0:
            return [], [], [], [], [], []
        # listas para armazenar os nomes, coordenadas e confiancas dos objetos detectados
        names, x1, y1, x2, y2, confs = [], [], [], [], [], []
        # percorre as caixas detectadas e armazena as informações nas listas
        for box in results[0].boxes:
            # id da classe
            cls = int(box.cls[0])
            # nome da classe usando o id
            name = self.classNames[cls]
            # confianca da deteccao
            conf = float(box.conf[0])
            # coordenada da bounding box
            _x1, _y1, _x2, _y2 = map(int, box.xyxy[0])

            names.append(name)
            x1.append(_x1)
            y1.append(_y1)
            x2.append(_x2)
            y2.append(_y2)
            confs.append(conf)
        return names, x1, y1, x2, y2, confs


class ObjectRecognitionNode(Node):
    # CAMERA_TOPIC = '/camera/image_raw'                      # WEBCAM
    # CAMERA_TOPIC = '/kinect/image_raw'                      # KINECT
    CAMERA_TOPIC = "/camera/rgb/image_raw"  # ASUS

    def __init__(self):
        super().__init__("object_recognition_node")
        package_path = get_package_share_directory("vision")
        self.predict_dir = "predict_object"
        self.model_path = os.path.join(package_path, "preCBR.pt")

        self.bridge = CvBridge()
        self.recognizer = None

        self.current_frame = None
        self.frame_lock = threading.Lock()

        self.callback_group_camera_subscription = MutuallyExclusiveCallbackGroup()

        self.camera_sub = self.create_subscription(
            msg_type=Image, topic=self.CAMERA_TOPIC, callback=self.callback_update_current_frame, qos_profile=1, callback_group=self.callback_group_camera_subscription
        )

        self.callback_group_recognize_object_service = MutuallyExclusiveCallbackGroup()
        self.service = self.create_service(
            srv_type=RecognizeObjectSrv, srv_name="recognize_object", callback=self.recognize_object_callback, callback_group=self.callback_group_recognize_object_service
        )

        self.get_logger().info("Servidor de reconhecimento de objeto iniciado.")

    def callback_update_current_frame(self, msg):
        # self.get_logger().warn("Atualizando frame.")
        try:
            frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
            # frame = cv2.resize(frame, (640, 640))
        except Exception as e:
            self.get_logger().error(f"Erro ao converter imagem: {e}")
            return

        with self.frame_lock:
            self.current_frame = frame

    # desenha a bounding box e o nome do objeto reconhecido, salva a imagem no diretório "predict_object"
    def save_recognized_object(self, frame, name, x1, y1, x2, y2):
        if frame is None or not isinstance(frame, np.ndarray):
            self.get_logger().error("Frame inválido")
            return None

        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
        cv2.putText(frame, name, (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
        predict_dir = "predict_object"
        os.makedirs(predict_dir, exist_ok=True)

        file_name = os.path.join(predict_dir, f"{name}.jpg")
        count = 1
        while os.path.exists(file_name):
            file_name = os.path.join(predict_dir, f"{name}_{count}.jpg")
            count += 1

        if cv2.imwrite(file_name, frame):
            self.get_logger().info(f"Objeto reconhecido salvo: {file_name}")
            return os.path.abspath(file_name)
        else:
            self.get_logger().error(f"Falha ao salvar a imagem: {file_name}")
            return None

    def recognize_object_callback(self, request, response):
        model_name = request.model_name
        self.recognizer = ObjectRecognition(model_name=model_name)
        with self.frame_lock:
            frame_copy = self.current_frame.copy() if self.current_frame is not None else None

        if frame_copy is None:
            self.get_logger().warn("Nenhum frame disponível.")
            return response
        names, x1, y1, x2, y2, confs = self.recognizer.detect(frame_copy)

        image_path = []
        filtered_objects = []
        if names:
            self.get_logger().info(f"Detectado(s) {len(names)} objeto(s). Salvando imagem com todos os objetos.")
            img_to_save = frame_copy.copy()
            saved_path = None
            for i in range(len(names)):
                filtered_objects.append((names[i], x1[i], y1[i], x2[i], y2[i], confs[i]))
                cv2.rectangle(img_to_save, (x1[i], y1[i]), (x2[i], y2[i]), (0, 255, 0), 2)
                cv2.putText(img_to_save, names[i], (x1[i], y1[i] - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
                saved_path = self.save_final_image(img_to_save, all_objects=False)
                self.get_logger().info(f"Confiança: {confs[i]}")
                if saved_path:
                    image_path.append(saved_path)
                    self.get_logger().info(f"Saved path: {saved_path}")

                self.image_path = saved_path
                self.objects_log = [(name, saved_path) for name in names]
            for obj in filtered_objects:
                name, x1_, y1_, x2_, y2_, conf = obj

                cv2.rectangle(img_to_save, (x1_, y1_), (x2_, y2_), (0, 255, 0), 2)
                cv2.putText(img_to_save, name, (x1_, y1_ - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 255, 0), 2)
            saved_path = self.save_final_image(img_to_save, all_objects=True)

        names = [obj[0] for obj in filtered_objects]
        x1 = [obj[1] for obj in filtered_objects]
        y1 = [obj[2] for obj in filtered_objects]
        x2 = [obj[3] for obj in filtered_objects]
        y2 = [obj[4] for obj in filtered_objects]
        confs = [obj[5] for obj in filtered_objects]
        response.recognized_objects = names
        response.x1 = x1
        response.y1 = y1
        response.x2 = x2
        response.y2 = y2
        response.image_paths = image_path

        return response

    def save_final_image(self, frame, all_objects):
        if frame is None or not isinstance(frame, np.ndarray):
            self.get_logger().error("Frame inválido")
            return None

        predict_dir = "predict_object"
        os.makedirs(predict_dir, exist_ok=True)

        file_path = os.path.join(predict_dir)
        if all_objects:
            file_path = os.path.join(predict_dir, "all_objects.jpg")

            if cv2.imwrite(file_path, frame):
                self.get_logger().info(f"Imagem final salva: {file_path}")
                return os.path.abspath(file_path)
            else:
                self.get_logger().error(f"Falha ao salvar a imagem: {file_path}")
                return None
        else:
            return None


def main(args=None):
    rclpy.init(args=args)
    node = ObjectRecognitionNode()
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    executor.spin()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
