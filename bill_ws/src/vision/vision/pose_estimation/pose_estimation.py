#!/usr/bin/env python3

import os
import warnings
from datetime import datetime
from threading import Lock

import cv2
import joblib
import numpy as np
import rclpy
import torch
from ament_index_python.packages import get_package_share_directory
from bill_interfaces.srv import RecognizePoseSrv
from cv_bridge import CvBridge
from pydantic import BaseModel
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node
from sensor_msgs.msg import Image
from ultralytics import YOLO


class GetKeypoint(BaseModel):
    LEFT_EAR: int = 3
    RIGHT_EAR: int = 4
    LEFT_SHOULDER: int = 5
    RIGHT_SHOULDER: int = 6
    LEFT_ELBOW: int = 7
    RIGHT_ELBOW: int = 8
    LEFT_WRIST: int = 9
    RIGHT_WRIST: int = 10
    LEFT_HIP: int = 11
    RIGHT_HIP: int = 12
    LEFT_KNEE: int = 13
    RIGHT_KNEE: int = 14
    LEFT_ANKLE: int = 15
    RIGHT_ANKLE: int = 16


class PersonTracker:
    """
    Rastreia uma única pessoa entre frames consecutivos usando centroide.

      1. Se já existe uma pessoa sendo rastreada (centroide anterior valido):
        Encontra o candidato com centroide mais próximo ao centroide anterior
           desde que a distância não supere MAX_CENTROID_DISTANCE
        Se nenhum candidato estiver próximo o suficiente, redefine o alvo
           para a pessoa com maior bounding box (mais próxima da camera)
      2. Se não há histórico (primeiro frame):
        Seleciona a pessoa com maior bounding box (mais proxima da camera)

    Isso evita a troca de alvo quando outra pessoa passa na frente
    ou se aproxima, mantendo a identidade da pessoa seguida
    """

    # Distância máxima (em pixels) que o centroide pode ter se movido entre frames
    # para ainda ser considerado a mesma pessoa.
    MAX_CENTROID_DISTANCE: float = 150.0

    # Fator de suavização do centroide (EMA: Exponential Moving Average)
    # 1.0 = sem suavização (usa posição atual), 0.0 = nunca atualiza
    SMOOTHING_ALPHA: float = 0.6

    def __init__(self):
        self._tracked_centroid: np.ndarray | None = None  # (cx, cy) do ultimo frame
        self._lost_frames: int = 0
        self._MAX_LOST_FRAMES: int = 5  # quantos frames sem detecção antes de resetar

    @property
    def is_tracking(self) -> bool:
        return self._tracked_centroid is not None

    def reset(self):
        self._tracked_centroid = None
        self._lost_frames = 0

    @staticmethod
    def _centroid(box: tuple) -> np.ndarray:
        x1, y1, x2, y2 = box
        return np.array([(x1 + x2) / 2.0, (y1 + y2) / 2.0])

    @staticmethod
    def _area(box: tuple) -> float:
        x1, y1, x2, y2 = box
        return (x2 - x1) * (y2 - y1)

    def select(self, boxes: list[tuple]) -> int:
        """
        Recebe uma lista de bounding boxes [(x1,y1,x2,y2), ...] e retorna
        o índice da pessoa que deve ser seguida.
        """
        if not boxes:
            self._lost_frames += 1
            if self._lost_frames >= self._MAX_LOST_FRAMES:
                self.reset()
            return -1

        centroids = [self._centroid(b) for b in boxes]

        # sem histórico -> pega a maior bbox
        if not self.is_tracking:
            best_idx = max(range(len(boxes)), key=lambda i: self._area(boxes[i]))
            self._update_centroid(centroids[best_idx])
            self._lost_frames = 0
            return best_idx

        # com histórico -> busca o mais próximo do centroide anterior
        distances = [np.linalg.norm(c - self._tracked_centroid) for c in centroids]
        min_dist = min(distances)
        nearest_idx = distances.index(min_dist)

        if min_dist <= self.MAX_CENTROID_DISTANCE:
            # mantém rastreamento
            self._update_centroid(centroids[nearest_idx])
            self._lost_frames = 0
            return nearest_idx
        else:
            # Nenhum candidato próximo: pode ter havido oclusão total -> incrementa contador de frames perdidos
            self._lost_frames += 1
            if self._lost_frames >= self._MAX_LOST_FRAMES:
                # Perdeu definitivamente -> redefine para a maior bbox
                best_idx = max(range(len(boxes)), key=lambda i: self._area(boxes[i]))
                self.reset()
                self._update_centroid(centroids[best_idx])
                return best_idx
            else:
                # Ainda dentro da tolerância: retorna o mais próximo (melhor palpite)
                self._update_centroid(centroids[nearest_idx])
                return nearest_idx

    def _update_centroid(self, new_centroid: np.ndarray):
        """Atualiza o centroide com suavização EMA."""
        if self._tracked_centroid is None:
            self._tracked_centroid = new_centroid.copy()
        else:
            self._tracked_centroid = self.SMOOTHING_ALPHA * new_centroid + (1 - self.SMOOTHING_ALPHA) * self._tracked_centroid


class PoseDetector:
    def __init__(self, get_logger, model_dataset: str = "dataset_follow"):
        """
        model_dataset: nome do subdiretório em share/vision/models/ que
        contém pose_classifier_model.joblib e label_encoder.joblib
        """
        self.get_logger = get_logger
        self.get_keypoint = GetKeypoint()
        self.tracker = PersonTracker()

        self.get_logger().info(f"Carregando modelos de detecção de pose (dataset: '{model_dataset}')...")
        try:
            package_path = get_package_share_directory("vision")
            models_dir = os.path.join(package_path, "models", model_dataset)
            self.model = YOLO(os.path.join(package_path, "models/yolov8m-pose.pt"))
            self.pose_classifier = joblib.load(os.path.join(models_dir, "pose_classifier_model.joblib"))
            self.label_encoder = joblib.load(os.path.join(models_dir, "label_encoder.joblib"))
            self.get_logger().info("Modelos carregados com sucesso.")
        except Exception as e:
            self.get_logger().error(f"Erro ao carregar os modelos: {e}")

    def reset_tracker(self):
        self.tracker.reset()
        self.get_logger().info("Rastreamento de pessoa reiniciado.")

    def extract_keypoint(self, keypoint: np.ndarray) -> dict:
        return {
            "left_ear": keypoint[self.get_keypoint.LEFT_EAR],
            "right_ear": keypoint[self.get_keypoint.RIGHT_EAR],
            "left_shoulder": keypoint[self.get_keypoint.LEFT_SHOULDER],
            "right_shoulder": keypoint[self.get_keypoint.RIGHT_SHOULDER],
            "left_elbow": keypoint[self.get_keypoint.LEFT_ELBOW],
            "right_elbow": keypoint[self.get_keypoint.RIGHT_ELBOW],
            "left_wrist": keypoint[self.get_keypoint.LEFT_WRIST],
            "right_wrist": keypoint[self.get_keypoint.RIGHT_WRIST],
            "left_hip": keypoint[self.get_keypoint.LEFT_HIP],
            "right_hip": keypoint[self.get_keypoint.RIGHT_HIP],
            "left_knee": keypoint[self.get_keypoint.LEFT_KNEE],
            "right_knee": keypoint[self.get_keypoint.RIGHT_KNEE],
            "left_ankle": keypoint[self.get_keypoint.LEFT_ANKLE],
            "right_ankle": keypoint[self.get_keypoint.RIGHT_ANKLE],
        }

    def flatten_keypoints(self, keypoints: dict) -> list:
        return [coord for key in keypoints for coord in keypoints[key]]

    def detect_pose(self, image: np.ndarray):
        # Inferência do YOLO
        device = 0 if torch.cuda.is_available() else "cpu"
        results = self.model(image, verbose=False, device=device)[0]

        # Verifica se detectou alguém
        if results.boxes is None or len(results.boxes) == 0:
            self.tracker.select([])  # notifica o tracker de frame sem detecção
            return "no detections", {}, []

        # Coleta todas as bounding boxes detectadas
        boxes_data: list[tuple] = []
        for box in results.boxes.xyxy:
            x1, y1, x2, y2 = box.cpu().numpy()
            boxes_data.append((float(x1), float(y1), float(x2), float(y2)))

        # RASTREAMENTO POR CENTROIDE
        # tracker decide qual índice continua sendo a pessoa seguida,
        # evitando trocas de identidade entre frames
        selected_idx = self.tracker.select(boxes_data)

        if selected_idx < 0:
            return "no detections", {}, []

        bx1, by1, bx2, by2 = boxes_data[selected_idx]
        best_box = [int(bx1), int(by1), int(bx2), int(by2)]

        result_keypoint = results.keypoints.xyn.cpu().numpy()[selected_idx]

        if result_keypoint.shape[0] == 0:
            return "no detections", {}, []

        keypoints = self.extract_keypoint(result_keypoint)

        # Classificação da Pose
        input_data = np.array(self.flatten_keypoints(keypoints)).reshape(1, -1)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", category=UserWarning)
            prediction_encoded = self.pose_classifier.predict(input_data)

        pose_name = self.label_encoder.inverse_transform(prediction_encoded)[0]

        return pose_name, keypoints, best_box


class PoseRecognitionNode(Node):

    # CAMERA_TOPIC = '/camera/image_raw'        # WEBCAM
    # CAMERA_TOPIC = '/kinect/image_raw'        # KINECT
    CAMERA_TOPIC = "/camera/rgb/image_raw"  # ASUS

    def __init__(self) -> None:
        super().__init__("pose_recognition")

        self.callback_group_camera_subscription = MutuallyExclusiveCallbackGroup()
        self.camera_subscription = self.create_subscription(
            msg_type=Image, topic=self.CAMERA_TOPIC, callback=self.callback_update_current_frame, qos_profile=1, callback_group=self.callback_group_camera_subscription
        )

        self.callback_group_recognize_pose_service = MutuallyExclusiveCallbackGroup()
        self.recognize_pose_service = self.create_service(
            srv_type=RecognizePoseSrv, srv_name="recognize_pose", callback=self.callback_recognize_pose, callback_group=self.callback_group_recognize_pose_service
        )

        self.current_frame = None
        self.frame_lock = Lock()
        self.bridge = CvBridge()

        # ros2 run vision pose_estimation --ros-args -p pose_model:=dataset_mais_poses
        self.declare_parameter("pose_model", "dataset_follow")
        model_dataset = self.get_parameter("pose_model").get_parameter_value().string_value
        self.get_logger().info(f"Parâmetro 'pose_model' = '{model_dataset}'")

        self.pose_detector = PoseDetector(self.get_logger, model_dataset=model_dataset)

        self.get_logger().info("Pose Recognition Node has started")

    def callback_update_current_frame(self, msg):
        frame = None
        try:
            frame = self.bridge.imgmsg_to_cv2(msg, desired_encoding="bgr8")
        except Exception as e:
            self.get_logger().error(f"Error converting image: {e}")

        if frame is not None:
            with self.frame_lock:
                self.current_frame = frame
        else:
            self.get_logger().warn("Frame is None before updating current frame")

    def callback_recognize_pose(self, request, response):
        with self.frame_lock:
            frame_copy = self.current_frame.copy() if self.current_frame is not None else None

        if frame_copy is None:
            self.get_logger().debug("Nenhum frame disponível.")
            response.pose_name = "no detections"
            return response

        frame = frame_copy
        pose_name, keypoints, best_box = self.pose_detector.detect_pose(frame)
        response.pose_name = pose_name

        # Inicializa com valor padrão
        bbox = (-1, -1, -1, -1)
        # Verifica se temos uma caixa válida
        if len(best_box) == 4:
            x1, y1, x2, y2 = best_box

            # Garante limites da imagem
            h, w, _ = frame.shape
            x1 = max(0, min(w, x1))
            y1 = max(0, min(h, y1))
            x2 = max(0, min(w, x2))
            y2 = max(0, min(h, y2))

            bbox = (x1, y1, x2, y2)

            # Desenha no frame para debug visual
            cv2.rectangle(frame, (x1, y1), (x2, y2), (0, 255, 0), 2)

            # Visualiza o centroide rastreado
            cx = (x1 + x2) // 2
            cy = (y1 + y2) // 2
            cv2.circle(frame, (cx, cy), 8, (255, 0, 255), -1)

        # Desenha Keypoints
        if keypoints:
            for name, (x, y) in keypoints.items():
                if x > 0.01 and y > 0.01:
                    px = int(x * frame.shape[1])
                    py = int(y * frame.shape[0])
                    cv2.circle(frame, (px, py), 5, (0, 0, 255), -1)

        response.x1, response.y1, response.x2, response.y2 = bbox

        if pose_name.lower() != "nao_acao":
            self.get_logger().info(f"Enviando pose '{pose_name}' com BBox: {bbox}")

        # Só salva imagem quando uma pose válida é detectada
        if pose_name.lower() not in ["unknown", "n/a", "no detections", "nao_acao"]:
            save_dir = "recognized_poses"
            os.makedirs(save_dir, exist_ok=True)
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            file_path = f"{save_dir}/pose_{ts}.jpg"

            if cv2.imwrite(file_path, frame):
                response.image_path = os.path.abspath(file_path)
            else:
                self.get_logger().error("Falha ao salvar imagem da pose.")
                response.image_path = ""
        else:
            response.image_path = ""

        return response


def main(args=None):
    rclpy.init(args=args)
    node = PoseRecognitionNode()
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    executor.spin()
    rclpy.shutdown()


if __name__ == "__main__":
    main()
