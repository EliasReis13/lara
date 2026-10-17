#!/usr/bin/env python3

import os
import cv2
import dlib
import numpy as np
import rclpy
from datetime import datetime
import joblib

from rclpy.node import Node
from cv_bridge import CvBridge
from rclpy.executors import MultiThreadedExecutor
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup

from sensor_msgs.msg import Image
from bill_interfaces.srv import RecognizePoseSrv

from threading import Lock
from ultralytics import YOLO
from pydantic import BaseModel

from ament_index_python.packages import get_package_share_directory

class GetKeypoint(BaseModel):
    LEFT_EAR:       int = 3
    RIGHT_EAR:      int = 4
    LEFT_SHOULDER:  int = 5
    RIGHT_SHOULDER: int = 6
    LEFT_ELBOW:     int = 7
    RIGHT_ELBOW:    int = 8
    LEFT_WRIST:     int = 9
    RIGHT_WRIST:    int = 10
    LEFT_HIP:       int = 11
    RIGHT_HIP:      int = 12
    LEFT_KNEE:      int = 13
    RIGHT_KNEE:     int = 14
    LEFT_ANKLE:     int = 15
    RIGHT_ANKLE:    int = 16

class PoseDetector:
    def __init__(self, get_logger, model_dir='../models/'):
        self.get_logger = get_logger
        self.get_keypoint = GetKeypoint()
        
        self.get_logger().info("Carregando modelos de detecção de pose...")
        try:
            package_path = get_package_share_directory('vision')
            self.model = YOLO(os.path.join(package_path, 'yolov8m-pose.pt'))
            self.pose_classifier = joblib.load(os.path.join(package_path, 'pose_classifier_model.joblib'))
            self.label_encoder = joblib.load(os.path.join(package_path, 'label_encoder.joblib'))
            self.get_logger().info("Modelos carregados com sucesso.")
        except Exception as e:
            self.get_logger().error(f"Erro ao carregar os modelos: {e}")


    def extract_keypoint(self, keypoint: np.ndarray) -> dict:
        return {
            'left_ear': keypoint[self.get_keypoint.LEFT_EAR],
            'right_ear': keypoint[self.get_keypoint.RIGHT_EAR],
            'left_shoulder': keypoint[self.get_keypoint.LEFT_SHOULDER],
            'right_shoulder': keypoint[self.get_keypoint.RIGHT_SHOULDER],
            'left_elbow': keypoint[self.get_keypoint.LEFT_ELBOW],
            'right_elbow': keypoint[self.get_keypoint.RIGHT_ELBOW],
            'left_wrist': keypoint[self.get_keypoint.LEFT_WRIST],
            'right_wrist': keypoint[self.get_keypoint.RIGHT_WRIST],
            'left_hip': keypoint[self.get_keypoint.LEFT_HIP],
            'right_hip': keypoint[self.get_keypoint.RIGHT_HIP],
            'left_knee': keypoint[self.get_keypoint.LEFT_KNEE],
            'right_knee': keypoint[self.get_keypoint.RIGHT_KNEE],
            'left_ankle': keypoint[self.get_keypoint.LEFT_ANKLE],
            'right_ankle': keypoint[self.get_keypoint.RIGHT_ANKLE],
        }

    
    def get_xy_keypoint(self, results) -> dict:
        if results.keypoints is None or results.keypoints.xyn.shape[0] == 0:
            print("Nenhum keypoint detectado.")
            return {}

        result_keypoint = results.keypoints.xyn.cpu().numpy()[0] 
        keypoint_data = self.extract_keypoint(result_keypoint)
        return keypoint_data

    def detect_keypoints(self, image: np.ndarray):
        results = self.model(image)[0]
        if results.boxes is None or len(results.boxes) == 0:
            print("Nenhuma bounding box detectada.")
            return None

        areas = []
        for i, box in enumerate(results.boxes.xyxy):  # xyxy formato das bounding boxes
            x1, y1, x2, y2 = box.cpu().numpy()
            area = (x2 - x1) * (y2 - y1)
            areas.append((i, area))
            print(f"Pessoa {i}: Área da bounding box = {area}")

        max_index, max_area = max(areas, key=lambda x: x[1])
        print(f"Maior bounding box escolhida (Pessoa {max_index}): Área = {max_area}")

        result_keypoint = results.keypoints.xyn.cpu().numpy()[max_index]
        keypoint_data = self.extract_keypoint(result_keypoint)
        return keypoint_data


    def detect_pose(self, image: np.ndarray):
        results = self.model(image, verbose=False)[0]
        keypoints = self.get_xy_keypoint(results, image.shape)
        
        pose_name = "no detections"
        
        if keypoints:
            input_data = np.array(self.flatten_keypoints(keypoints)).reshape(1, -1)
            prediction_encoded = self.pose_classifier.predict(input_data)
            pose_name = self.label_encoder.inverse_transform(prediction_encoded)[0]
            
        return pose_name, keypoints

    def flatten_keypoints(self, keypoints: dict) -> list:
        return [coord for key in keypoints for coord in keypoints[key]]

class PoseRecognitionNode(Node): 
    
    # CAMERA_TOPIC = '/camera/image_raw'        # WEBCAM
    # CAMERA_TOPIC = '/kinect/image_raw'        # KINECT
    CAMERA_TOPIC = '/camera/rgb/image_raw'      # ASUS

    def __init__(self) -> None:
        super().__init__("pose_recognition") 

        self.callback_group_camera_subscription = MutuallyExclusiveCallbackGroup()
        self.camera_subscription = self.create_subscription(
            msg_type=Image, 
            topic=self.CAMERA_TOPIC, 
            callback=self.callback_update_current_frame, 
            qos_profile=1, 
            callback_group=self.callback_group_camera_subscription
        )

        self.callback_group_recognize_pose_service = MutuallyExclusiveCallbackGroup()
        self.recognize_pose_service=self.create_service(
            srv_type=RecognizePoseSrv,
            srv_name="recognize_pose",
            callback=self.callback_recognize_pose,
            callback_group=self.callback_group_recognize_pose_service
        ) 

        self.current_frame = None
        self.frame_lock = Lock()
        self.bridge = CvBridge()
        self.pose_detector = PoseDetector(self.get_logger)

        self.get_logger().info("Pose Recognition Node has started")
   
    def callback_update_current_frame(self, msg):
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

    def callback_recognize_pose(self, request, response):
        with self.frame_lock:
            frame_copy = self.current_frame.copy() if self.current_frame is not None else None

        if frame_copy is None:
            self.get_logger().warn("Nenhum frame disponível.")
            response.pose_name = "no detections"
            return response

        pose_name, keypoints = self.pose_detector.detect_pose(frame_copy)
        response.pose_name = pose_name

        if keypoints:
            cv2.putText(frame_copy, f"POSE: {pose_name.upper()}", (10, 30), 
                        cv2.FONT_HERSHEY_SIMPLEX, 1, (0, 255, 0), 2, cv2.LINE_AA)

            for key, (x,y) in keypoints.items():
                 if x is not None and y is not None:
                    x_int, y_int = int(x * frame_copy.shape[1]), int(y * frame_copy.shape[0])
                    cv2.circle(frame_copy, (x_int, y_int), 5, (0, 0, 255), -1)
            
            trunk_keys = ['left_shoulder', 'right_shoulder', 'left_hip', 'right_hip']
            trunk_points = []
            for key in trunk_keys:
                if key in keypoints:
                    x, y = keypoints[key]
                    if x is not None and y is not None:
                        x_int = int(x * frame_copy.shape[1])
                        y_int = int(y * frame_copy.shape[0])
                        trunk_points.append((x_int, y_int))

            if trunk_points:
                x_coords, y_coords = zip(*trunk_points)
                x_min, x_max = min(x_coords), max(x_coords)
                y_min, y_max = min(y_coords), max(y_coords)
        
                margin_x = int((x_max - x_min) * 0.2)
                margin_y = int((y_max - y_min) * 0.3)
        
                x_min = max(0, x_min - margin_x)
                y_min = max(0, y_min - margin_y)
                x_max = min(frame_copy.shape[1], x_max + margin_x)
                y_max = min(frame_copy.shape[0], y_max + margin_y)
        
                cv2.rectangle(frame_copy, (x_min, y_min), (x_max, y_max), (0, 255, 0), 2)

        save_dir = 'recognized_poses'
        os.makedirs(save_dir, exist_ok=True)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_name = os.path.join(save_dir, f"pose_{timestamp}.jpg")
        
        try:
            cv2.imwrite(file_name, frame_copy)
            self.get_logger().info(f"Saved image with pose to {file_name}")
            response.image_path = os.path.abspath(file_name)
        except Exception as e:
            self.get_logger().error(f"Failed to save image: {e}")

        return response

def main(args=None):
    rclpy.init(args=args)
    node = PoseRecognitionNode()
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    executor.spin()
    rclpy.shutdown()

if __name__ == '__main__':
    main()

# import os
# import csv
# import sys
# import cv2
# import numpy as np
# from pydantic import BaseModel
# from ultralytics import YOLO

# class GetKeypoint(BaseModel):
#     NOSE:           int = 0
#     LEFT_EYE:       int = 1
#     RIGHT_EYE:      int = 2
#     LEFT_EAR:       int = 3
#     RIGHT_EAR:      int = 4
#     LEFT_SHOULDER:  int = 5
#     RIGHT_SHOULDER: int = 6
#     LEFT_ELBOW:     int = 7
#     RIGHT_ELBOW:    int = 8
#     LEFT_WRIST:     int = 9
#     RIGHT_WRIST:    int = 10
#     LEFT_HIP:       int = 11
#     RIGHT_HIP:      int = 12
#     LEFT_KNEE:      int = 13
#     RIGHT_KNEE:     int = 14
#     LEFT_ANKLE:     int = 15
#     RIGHT_ANKLE:    int = 16

# class DetectKeypoint:
#     def __init__(self, yolov8_model='yolov8m-pose.pt'):
#         self.yolov8_model = yolov8_model
#         self.get_keypoint = GetKeypoint()
#         self.__load_model()

#     def __load_model(self):
#         if not self.yolov8_model.split('-')[-1] == 'pose.pt':
#             sys.exit('Model not YOLOv8 pose. Please provide a pose model.')
#         self.model = YOLO(self.yolov8_model)

#     def extract_keypoint(self, keypoint: np.ndarray) -> dict:
#         def valid_point(kp):
#             return kp if np.any(kp) else (np.nan, np.nan)

#         keypoints = {
#             'nose': valid_point(keypoint[self.get_keypoint.NOSE]),
#             'left_eye': valid_point(keypoint[self.get_keypoint.LEFT_EYE]),
#             'right_eye': valid_point(keypoint[self.get_keypoint.RIGHT_EYE]),
#             'left_ear': valid_point(keypoint[self.get_keypoint.LEFT_EAR]),
#             'right_ear': valid_point(keypoint[self.get_keypoint.RIGHT_EAR]),
#             'left_shoulder': valid_point(keypoint[self.get_keypoint.LEFT_SHOULDER]),
#             'right_shoulder': valid_point(keypoint[self.get_keypoint.RIGHT_SHOULDER]),
#             'left_elbow': valid_point(keypoint[self.get_keypoint.LEFT_ELBOW]),
#             'right_elbow': valid_point(keypoint[self.get_keypoint.RIGHT_ELBOW]),
#             'left_wrist': valid_point(keypoint[self.get_keypoint.LEFT_WRIST]),
#             'right_wrist': valid_point(keypoint[self.get_keypoint.RIGHT_WRIST]),
#             'left_hip': valid_point(keypoint[self.get_keypoint.LEFT_HIP]),
#             'right_hip': valid_point(keypoint[self.get_keypoint.RIGHT_HIP]),
#             'left_knee': valid_point(keypoint[self.get_keypoint.LEFT_KNEE]),
#             'right_knee': valid_point(keypoint[self.get_keypoint.RIGHT_KNEE]),
#             'left_ankle': valid_point(keypoint[self.get_keypoint.LEFT_ANKLE]),
#             'right_ankle': valid_point(keypoint[self.get_keypoint.RIGHT_ANKLE]),
#         }
#         return keypoints

#     def get_xy_keypoint(self, results) -> dict:
#         if results.keypoints is None or results.keypoints.xyn.shape[0] == 0:
#             print("Nenhum keypoint detectado.")
#             return {}

#         result_keypoint = results.keypoints.xyn.cpu().numpy()[0] 
#         keypoint_data = self.extract_keypoint(result_keypoint)
#         return keypoint_data

#     def detect_keypoints(self, image: np.ndarray):
#         results = self.model(image)[0]
#         if results.boxes is None or len(results.boxes) == 0:
#             print("Nenhuma bounding box detectada.")
#             return None

#         areas = []
#         for i, box in enumerate(results.boxes.xyxy):  # xyxy formato das bounding boxes
#             x1, y1, x2, y2 = box.cpu().numpy()
#             area = (x2 - x1) * (y2 - y1)
#             areas.append((i, area))
#             print(f"Pessoa {i}: Área da bounding box = {area}")

#         max_index, max_area = max(areas, key=lambda x: x[1])
#         print(f"Maior bounding box escolhida (Pessoa {max_index}): Área = {max_area}")

#         result_keypoint = results.keypoints.xyn.cpu().numpy()[max_index]
#         keypoint_data = self.extract_keypoint(result_keypoint)
#         return keypoint_data

# def process_directories(directories, output_csv):
#     detector = DetectKeypoint('yolov8m-pose.pt')
#     with open(output_csv, mode='w', newline='') as file:
#         writer = csv.writer(file)
#         writer.writerow([
#             'filename', 'pose_category',
#             'nose_x', 'nose_y',
#             'left_eye_x', 'left_eye_y',
#             'right_eye_x', 'right_eye_y',
#             'left_ear_x', 'left_ear_y',
#             'right_ear_x', 'right_ear_y',
#             'left_shoulder_x', 'left_shoulder_y',
#             'right_shoulder_x', 'right_shoulder_y',
#             'left_elbow_x', 'left_elbow_y',
#             'right_elbow_x', 'right_elbow_y',
#             'left_wrist_x', 'left_wrist_y',
#             'right_wrist_x', 'right_wrist_y',
#             'left_hip_x', 'left_hip_y',
#             'right_hip_x', 'right_hip_y',
#             'left_knee_x', 'left_knee_y',
#             'right_knee_x', 'right_knee_y',
#             'left_ankle_x', 'left_ankle_y',
#             'right_ankle_x', 'right_ankle_y'
#         ])
        
#         for directory, pose_category in directories:
#             for filename in os.listdir(directory):
#                 if filename.endswith('.jpg') or filename.endswith('.png'):
#                     img_path = os.path.join(directory, filename)
#                     img = cv2.imread(img_path)
#                     keypoints = detector.detect_keypoints(img)  # Use o método detect_keypoints
#                     if keypoints:
#                         row = [filename, pose_category] + \
#                               [keypoints['nose'][0], keypoints['nose'][1]] + \
#                               [keypoints['left_eye'][0], keypoints['left_eye'][1]] + \
#                               [keypoints['right_eye'][0], keypoints['right_eye'][1]] + \
#                               [keypoints['left_ear'][0], keypoints['left_ear'][1]] + \
#                               [keypoints['right_ear'][0], keypoints['right_ear'][1]] + \
#                               [keypoints['left_shoulder'][0], keypoints['left_shoulder'][1]] + \
#                               [keypoints['right_shoulder'][0], keypoints['right_shoulder'][1]] + \
#                               [keypoints['left_elbow'][0], keypoints['left_elbow'][1]] + \
#                               [keypoints['right_elbow'][0], keypoints['right_elbow'][1]] + \
#                               [keypoints['left_wrist'][0], keypoints['left_wrist'][1]] + \
#                               [keypoints['right_wrist'][0], keypoints['right_wrist'][1]] + \
#                               [keypoints['left_hip'][0], keypoints['left_hip'][1]] + \
#                               [keypoints['right_hip'][0], keypoints['right_hip'][1]] + \
#                               [keypoints['left_knee'][0], keypoints['left_knee'][1]] + \
#                               [keypoints['right_knee'][0], keypoints['right_knee'][1]] + \
#                               [keypoints['left_ankle'][0], keypoints['left_ankle'][1]] + \
#                               [keypoints['right_ankle'][0], keypoints['right_ankle'][1]]
#                         writer.writerow(row)

# if __name__ == "__main__":
#     directories = [
#         ('defdataset/takeoff', 'takeoff'),
#         ('defdataset/land', 'land'),
#         ('defdataset/go_up', 'go_up'),
#         ('defdataset/go_down', 'go_down'),
#         ('defdataset/go_left', 'go_left'),
#         ('defdataset/go_right', 'go_right'),
#         ('defdataset/go_forward', 'go_forward'),
#         ('defdataset/go_back', 'go_back'),
#         ('defdataset/follow_me', 'follow_me'),
#         ('defdataset/nao_acao', 'nao_acao'),
        
#     ]
#     process_directories(directories, 'keypointextraction.csv')
