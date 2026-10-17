#!/usr/bin/env python3

# DNN

# ALTERNATIVA DE MODELO, VER SE A DETECÇAO DE PESSOAS MELHORA E COMO VAI SER O DESEMPENHO DENTRO DO DOCKER

import os
import cv2
import dlib
import numpy as np
import rclpy
from datetime import datetime

from rclpy.node import Node
from cv_bridge import CvBridge
from rclpy.executors import MultiThreadedExecutor
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup

from sensor_msgs.msg import Image
from bill_interfaces.srv import RegisterFaceSrv
from bill_interfaces.srv import RecognizeFacesSrv

from threading import Lock

from ament_index_python.packages import get_package_share_directory

class FaceRecognitionNode(Node): 
    
    MAX_CAPTURES: int = 3
    CAPTURE_DELAY: float = 2

    # CAMERA_TOPIC = '/camera/image_raw'        # WEBCAM
    # CAMERA_TOPIC = '/kinect/image_raw'        # KINECT
    CAMERA_TOPIC = '/camera/rgb/image_raw'      # ASUS

    def __init__(self) -> None:
        super().__init__("face_recognition") 

        self.callback_group_camera_subscription = MutuallyExclusiveCallbackGroup()
        self.camera_subscription = self.create_subscription(
            msg_type=Image, 
            topic=self.CAMERA_TOPIC, 
            callback=self.callback_update_current_frame, 
            qos_profile=1, 
            callback_group=self.callback_group_camera_subscription
        )

        self.callback_group_register_face_service = MutuallyExclusiveCallbackGroup()
        self.register_face_service=self.create_service(
            srv_type=RegisterFaceSrv,
            srv_name="register_face",
            callback=self.callback_register_face,
            callback_group=self.callback_group_register_face_service
        ) 

        self.recognize_faces_service=self.create_service(
            srv_type=RecognizeFacesSrv,
            srv_name="recognize_faces",
            callback=self.callback_recognize_faces,
            callback_group=self.callback_group_register_face_service #Mutually exclusive to registering
        ) 

        self.current_frame = None

        self.frame_lock = Lock()
        
        self.bridge = CvBridge()

        self.face_recognition: FaceRecognition = FaceRecognition(self.get_logger)

        self.share_directory = get_package_share_directory('vision')

        self.get_logger().info("Face Recognition Node has started")
   
    def callback_update_current_frame(self, msg):
        # self.get_logger().warn("Updating frame")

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

    def callback_register_face(self, request, response):
        name_to_register: str = request.name
        was_registration_successful: bool = self.__register_face(name_to_register)
        response.success = was_registration_successful   
        return response
    
    def save_recognized_faces(self, frame, name, face):
        if frame is None or not isinstance(frame, np.ndarray):
            self.get_logger().error("Frame inválido")
            return None
        
        x1, y1, x2, y2 = face.left(), face.top(), face.right(), face.bottom()

        cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)
        cv2.putText(frame, name, (x1, y1 - 10), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 2)
        predict_dir = 'recognized_faces'
        os.makedirs(predict_dir, exist_ok=True)

        # file_name = os.path.join(predict_dir, f"{name}.jpg")
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_name = os.path.join(predict_dir, f"{name}_{timestamp}.jpg")

        count = 1
        while os.path.exists(file_name):
            file_name = os.path.join(predict_dir, f"{name}_{count}.jpg")
            count += 1
        if cv2.imwrite(file_name, frame):
            self.get_logger().info(f"Rosto reconhecido salvo: {file_name}")
            return file_name 
        else:
            self.get_logger().error(f"Falha ao salvar a imagem: {file_name}")
            return None

    def count_faces(self, frame, detections):
        if frame is None or not isinstance(frame, np.ndarray):
            self.get_logger().error("Frame inválido")
            return 0
        
        total_faces = len(detections)
        self.get_logger().info(f"Total de rostos detectados: {total_faces}")
        return total_faces

    def callback_recognize_faces(self, request, response):
        with self.frame_lock:
            frame_copy = self.current_frame.copy() if self.current_frame is not None else None

        image_paths = []  # Lista para guardar os caminhos
        file_path = None 
        individual_image_path = []
        if frame_copy is None:
            self.get_logger().warn("Nenhum frame disponível.")
            recognized_faces, recognized_names = [], []
        else:
            recognized_faces, recognized_names = self.__recognize_faces()

            if recognized_names:
                self.get_logger().info(f"Detectado(s) {len(recognized_names)} rosto(s). Salvando imagens...")
                for i in range(len(recognized_names)):
                    if recognized_names[i] != 'Unknown':
                        img_to_save = frame_copy.copy()
                        file_path = self.save_recognized_faces(
                            img_to_save,
                            recognized_names[i],
                            recognized_faces[i]
                        )
                        if file_path:
                            individual_image_path.append(os.path.abspath(file_path)) 
                        else:
                            individual_image_path.append("")
                    else:
                        individual_image_path.append("")

            self.count_faces(frame_copy, recognized_faces)

        frame_to_save = None
        with self.frame_lock:
            if self.current_frame is not None:
                frame_to_save = self.current_frame.copy()

        if frame_to_save is not None and recognized_faces:
            for face, name in zip(recognized_faces, recognized_names):
                cv2.rectangle(frame_to_save, (face.left(), face.top()), (face.right(), face.bottom()), (0, 255, 0), 2)
                label = name if name else "Unknown"
                cv2.putText(frame_to_save, label, (face.left(), face.top() - 10),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 0), 2)

            save_dir = 'recognized_faces'
            os.makedirs(save_dir, exist_ok=True)

            file_name = os.path.join(save_dir, "recognized_faces.jpg")
            count = 1
            while os.path.exists(file_name):
                file_name = os.path.join(save_dir, f"recognized_faces_{count}.jpg")
                count += 1
            
            if file_path:
                image_paths.append(os.path.abspath(file_name)) 
            else:
                image_paths.append("")

            response.recognized_names = recognized_names
            response.x_positions = [] if len(recognized_faces) == 0 else [face.left() for face in recognized_faces]
            response.y_positions = [] if len(recognized_faces) == 0 else [face.top() for face in recognized_faces]
            response.widths = [] if len(recognized_faces) == 0 else [face.width() for face in recognized_faces]
            response.heights = [] if len(recognized_faces) == 0 else [face.height() for face in recognized_faces]
            response.image_paths = image_paths  # Preenche o novo campo da resposta
            response.individual_image_path = individual_image_path # nao sei se ta funcionando corretamente mas decidi manter caso em algum momento queira o bbox so de uma pessoa

            try:
                cv2.imwrite(file_name, frame_to_save)
                self.get_logger().info(f"[FaceRecognition] Saved image with recognized faces to {save_dir}")
            except Exception as e:
                self.get_logger().error(f"[FaceRecognition] Failed to save image: {e}")
        else:
            self.get_logger().warn("No frame or faces available to save")

        return response


    def __register_face(self, name_to_register: str) -> bool:
        self.get_logger().info("Face registration started")

        frames = self.__capture_frame_sequence(self.MAX_CAPTURES, self.CAPTURE_DELAY)

        was_successful: bool = self.face_recognition.generate_and_store_embeddings(frames=frames, name_to_register=name_to_register)

        self.get_logger().info("Face registration finished")

        return was_successful

    def __recognize_faces(self) -> list:
        frame = None
        with self.frame_lock:
            if self.current_frame is not None:
                frame = self.current_frame.copy()

        if frame is not None:
            recognized_faces, recognized_names = self.face_recognition.recognize(frame)

            return recognized_faces, recognized_names
        else:
            return [], []

    def __capture_frame_sequence(self, sequence_size: int = 1, delay_between_captures: float = 0.1) -> list:
        
        frames = []

        rate = self.create_rate(
            frequency=float(1/max(delay_between_captures, 1e-4))
        ) 

        while len(frames) < sequence_size:
            with self.frame_lock:
                self.get_logger().info("Accessing frame")
                if self.current_frame is not None:
                    self.get_logger().info("Appending frame")
                    frames.append(self.current_frame.copy())
            self.get_logger().info("Sleeping")
            rate.sleep()
            self.get_logger().info("Woke")

        rate.destroy()

        return frames

class FaceRecognition():

    UNKWOWN_THRESHOLD: float = 0.5
    CONFIDENCE_THRESHOLD: float = 0.6 # Limiar para a detecção do rosto

    def __init__(self, get_logger) -> None:

        self.embeddings_path: str = os.path.abspath('embeddings')
        os.makedirs(self.embeddings_path, exist_ok=True)

        package_path = get_package_share_directory('vision')
        
        # Carregando o modelo DNN do OpenCV para detecção de faces
        prototxt_path = os.path.join(package_path, 'deploy.prototxt.txt')
        weights_path = os.path.join(package_path, 'res10_300x300_ssd_iter_140000.caffemodel')
        self.dnn_net = cv2.dnn.readNetFromCaffe(prototxt_path, weights_path)

        self.shape_predictor = dlib.shape_predictor(os.path.join(package_path,'shape_predictor_68_face_landmarks.dat'))
        self.face_recognition = dlib.face_recognition_model_v1(os.path.join(package_path,'dlib_face_recognition_resnet_model_v1.dat'))

        self.get_logger = get_logger


    def __detect_faces_dnn(self, frame) -> list:
        (h, w) = frame.shape[:2]
        blob = cv2.dnn.blobFromImage(cv2.resize(frame, (300, 300)), 1.0, (300, 300), (104.0, 177.0, 123.0))
        self.dnn_net.setInput(blob)
        detections = self.dnn_net.forward()
        
        faces = []
        for i in range(0, detections.shape[2]):
            confidence = detections[0, 0, i, 2]
            if confidence > self.CONFIDENCE_THRESHOLD:
                box = detections[0, 0, i, 3:7] * np.array([w, h, w, h])
                (startX, startY, endX, endY) = box.astype("int")
                # Garante que as coordenadas não saiam da imagem
                startX, startY = max(0, startX), max(0, startY)
                endX, endY = min(w - 1, endX), min(h - 1, endY)
                # Converte para dlib.rectangle para compatibilidade com o resto do pipeline
                faces.append(dlib.rectangle(startX, startY, endX, endY))
        return faces


    def generate_and_store_embeddings(self, frames: list, name_to_register: str) -> bool:
        person_dir = os.path.join(self.embeddings_path, name_to_register)

        was_successful: bool = False        

        for idx, frame in enumerate(frames):
            embedding_path = os.path.join(person_dir, f"{idx}.npy")
            self.get_logger().warn(f"Saving embeddings to {embedding_path}")

            faces = self.__detect_faces_dnn(frame)
            
            if len(faces) > 1:
                self.get_logger().error(f"Detected multiple faces in the same frame")
                continue

            if len(faces) == 0:
                self.get_logger().error(f"No faces detected")
                continue

            face = faces[0]

            try:
                shape = self.shape_predictor(frame, face) # frame original, não o gray pois esse modelo nao precisa
                face_descriptor = self.face_recognition.compute_face_descriptor(frame, shape)
                embedding = np.array(face_descriptor)
                os.makedirs(person_dir, exist_ok=True) # only creates folder if embedding creation was successful
                np.save(embedding_path, embedding)
                was_successful = True
                self.get_logger().info(f"Saved embedding to {embedding_path}")
            except Exception as e:
                self.get_logger().error(f"Failed to save embedding {idx} -> {e}")
        
        return was_successful
    
    def recognize(self, frame) -> list:
        labeled_embeddings = self.__load_labeled_embeddings()

        if labeled_embeddings is None or len(labeled_embeddings) == 0:
            self.get_logger().error(f"Embeddings could either be not loaded or there is nobody registered yet.")
            return [], []
        
        faces = self.__detect_faces_dnn(frame)

        if len(faces) == 0:
            self.get_logger().info(f"No faces detected")
            return [], []

        detected_names: list = []
        detected_faces: list = []

        for face in faces:
            shape = self.shape_predictor(frame, face) # frame original, não o gray pois esse modelo nao precisa
            face_descriptor = self.face_recognition.compute_face_descriptor(frame, shape)
            embedding = np.array(face_descriptor)

            name = self.__match_face(labeled_embeddings=labeled_embeddings, embedding_to_match=embedding)

            # Lógica para evitar nomes duplicados pode ser melhorada, mas mantida por enquanto
            if name not in detected_names or name == 'Unknown':
                detected_names.append(name)
                detected_faces.append(face)
            
        return detected_faces, detected_names

    def __match_face(self, labeled_embeddings, embedding_to_match) -> str:
        min_embedding = min(labeled_embeddings, key=lambda x: np.linalg.norm(x[0] - embedding_to_match))
        distance_to_min_embedding = np.linalg.norm(min_embedding[0] - embedding_to_match)
        self.get_logger().info(f'Closest face distance (test) -> {distance_to_min_embedding:.4f} to {min_embedding[1]}')

        return 'Unknown' if distance_to_min_embedding > self.UNKWOWN_THRESHOLD else min_embedding[1]

    def __load_labeled_embeddings(self) -> list:
        if not os.path.exists(self.embeddings_path):
            self.get_logger().error(f"Data folder {self.embeddings_path} does not exist.")
            return None

        labeled_embeddings = []

        for label in os.listdir(self.embeddings_path):
            person_dir = os.path.join(self.embeddings_path, label)
            if not os.path.isdir(person_dir):
                self.get_logger().warning(f"{person_dir} is not a directory.")
                continue

            for embedding_name in os.listdir(person_dir):
                embedding_path = os.path.join(person_dir, embedding_name)
                embedding = np.load(embedding_path)
                if embedding is None:
                    self.get_logger().warning(f"Could not read image {embedding_path}. Skipping.")
                    continue
                
                labeled_embeddings.append((embedding, label))

        return labeled_embeddings
    
def main(args=None):
    rclpy.init(args=args)
    node = FaceRecognitionNode()
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    executor.spin()
    rclpy.shutdown()
