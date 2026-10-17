#!/usr/bin/env python3
import rclpy
from rclpy.node import Node
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup
from rclpy.executors import MultiThreadedExecutor

from sensor_msgs.msg import Image
from cv_bridge import CvBridge
import torch
import torch.nn as nn
from torchvision import models, transforms
import dlib
import cv2
import os
import numpy as np
import threading
from datetime import datetime
from ament_index_python.packages import get_package_share_directory
from PIL import Image as PILImage

from bill_interfaces.srv import RecognizeDemographicsSrv 

class DemographicsRecognitionNode(Node):
    # CAMERA_TOPIC = '/camera/image_raw'        # WEBCAM
    # CAMERA_TOPIC = '/kinect/image_raw'        # KINECT
    CAMERA_TOPIC = '/camera/rgb/image_raw' # Tópico da sua câmera ASUS

    def __init__(self):
        super().__init__('demographics_recognition_node')
        
        self.bridge = CvBridge()
        self.device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")
        self.share_dir = get_package_share_directory('vision')
        
        # Inicialização dos Modelos FairFace
        self.get_logger().info("Carregando modelos FairFace...")
        self.model_7 = self._load_fairface_model(num_classes=18,model_path='fairface_alldata_20191111.pt')

        
        # Dlib para detecção e alinhamento 
        self.detector = dlib.get_frontal_face_detector()
        self.sp = dlib.shape_predictor(os.path.join(self.share_dir, 'shape_predictor_68_face_landmarks.dat'))
        
        self.transform = transforms.Compose([
            transforms.Resize((224, 224)),
            transforms.ToTensor(),
            transforms.Normalize(mean=[0.485, 0.456, 0.406], std=[0.229, 0.224, 0.225])
        ])
        

        self.current_frame = None
        self.frame_lock = threading.Lock()

        # Subscrição da Câmera
        self.callback_group_input = MutuallyExclusiveCallbackGroup()
        self.create_subscription(Image, self.CAMERA_TOPIC, self.image_callback, 1, callback_group=self.callback_group_input)

        # Serviço de Reconhecimento
        self.callback_group_srv = MutuallyExclusiveCallbackGroup()
        self.srv = self.create_service(RecognizeDemographicsSrv, 'recognize_demographics', self.recognize_callback, callback_group=self.callback_group_srv)
        
        self.get_logger().info("Nó de Demografia (FairFace) pronto.")

    def _load_fairface_model(self, num_classes, model_path):
        model = models.resnet34(pretrained=False)
        model.fc = nn.Linear(model.fc.in_features, num_classes)

        full_path = os.path.join(self.share_dir, model_path)

        if not os.path.exists(full_path):
            raise FileNotFoundError(f"FairFace não encontrado: {full_path}")

        self.get_logger().info(f"Carregando FairFace de: {full_path}")

        model.load_state_dict(torch.load(full_path, map_location=self.device))
        model.to(self.device)
        model.eval()
        return model

    def image_callback(self, msg):
        try:
            frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding='bgr8')
            with self.frame_lock:
                self.current_frame = frame
        except Exception as e:
            self.get_logger().error(f"Erro ao converter imagem: {e}")

    def recognize_callback(self, request, response):
        with self.frame_lock:
            if self.current_frame is None:
                return response
            frame_to_draw = self.current_frame.copy()

        gray = cv2.cvtColor(frame_to_draw, cv2.COLOR_BGR2GRAY)
        dets = self.detector(gray, 1)  # upsampling leve

        if len(dets) > 0:
            # pega a maior face (mais confiável)
            d = max(dets, key=lambda rect: rect.width() * rect.height())

            # bounding box
            x, y, w, h = d.left(), d.top(), d.width(), d.height()

            # margem para melhorar contexto
            margin = 0.2
            x1 = max(0, int(x - w * margin))
            y1 = max(0, int(y - h * margin))
            x2 = min(frame_to_draw.shape[1], int(x + w * (1 + margin)))
            y2 = min(frame_to_draw.shape[0], int(y + h * (1 + margin)))

            # crop da face
            face_crop = frame_to_draw[y1:y2, x1:x2]

            # validação simples
            if face_crop.size == 0:
                return response

            # resize padrão do modelo
            face_crop = cv2.resize(face_crop, (224, 224))
            face_rgb = cv2.cvtColor(face_crop, cv2.COLOR_BGR2RGB)

            # converter para PIL
            face_pil = PILImage.fromarray(face_rgb)
            input_tensor = self.transform(face_pil).unsqueeze(0).to(self.device)

            # inferência
            with torch.no_grad():
                outputs = self.model_7(input_tensor)
                probs = torch.softmax(outputs, dim=1).cpu().numpy().squeeze()

            # separação das classes (FairFace padrão)
            races = ['White', 'Black', 'Latino_Hispanic', 'East Asian', 'Southeast Asian', 'Indian', 'Middle Eastern']
            genders = ['Male', 'Female']
            ages = ['0-2', '3-9', '10-19', '20-29', '30-39', '40-49', '50-59', '60-69', '70+']

            race_probs = probs[:7]
            gender_probs = probs[7:9]
            age_probs = probs[9:]

            race_idx = np.argmax(race_probs)
            gender_idx = np.argmax(gender_probs)
            age_idx = np.argmax(age_probs)

            race = races[race_idx]
            gender = genders[gender_idx]
            age = ages[age_idx]

            conf = max(np.max(race_probs), np.max(gender_probs), np.max(age_probs))

            labels = [
                ("White", "Male", "0-2"),
                ("White", "Male", "3-9"),
                ("White", "Male", "10-19"),
                ("White", "Male", "20-29"),
                ("White", "Male", "30-39"),
                ("White", "Male", "40-49"),
                ("White", "Male", "50-59"),
                ("White", "Male", "60-69"),
                ("White", "Male", "70+"),

                ("White", "Female", "0-2"),
                ("White", "Female", "3-9"),
                ("White", "Female", "10-19"),
                ("White", "Female", "20-29"),
                ("White", "Female", "30-39"),
                ("White", "Female", "40-49"),
                ("White", "Female", "50-59"),
                ("White", "Female", "60-69"),
                ("White", "Female", "70+"),
            ]

            THRESHOLD = 0.4
            if np.max(race_probs) < THRESHOLD:
                race = "Unknown"

            if np.max(gender_probs) < THRESHOLD:
                gender = "Unknown"

            if np.max(age_probs) < THRESHOLD:
                age = "Unknown"

            response.race = race
            response.gender = gender
            response.age = age
            # label com confidence

            # desenho na imagem
            cv2.rectangle(frame_to_draw, (x1, y1), (x2, y2), (0, 255, 0), 2)
            cv2.rectangle(frame_to_draw, (x1, y1 - 35), (x1 + 350, y1), (0, 0, 0), -1)
            text = f"{race}, {gender}, {age} ({conf:.2f})"

            cv2.putText(frame_to_draw, text, (x1, y1 - 10),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.7, (0, 255, 0), 2)
            # salvar imagem
            self.save_annotated_image(frame_to_draw, response)

            # logs úteis
            self.get_logger().info(f"Detectado: {text}")
            self.get_logger().info(f"Probs: {probs}")

        return response

    def save_annotated_image(self, frame, data):
        output_dir = os.path.join(os.getcwd(), 'facial_classification')
        if not os.path.exists(output_dir):
            os.makedirs(output_dir)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{data.race}_{timestamp}.jpg"
        filepath = os.path.join(output_dir, filename)

        cv2.imwrite(filepath, frame)

def main(args=None):
    rclpy.init(args=args)
    node = DemographicsRecognitionNode()
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    executor.spin()
    rclpy.shutdown()

if __name__ == '__main__':
    main()
