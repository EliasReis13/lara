from setuptools import find_packages, setup

package_name = 'vision'

setup(
    name=package_name,
    version='0.0.0',
    packages=find_packages(exclude=['test']),
    data_files=[
        ('share/ament_index/resource_index/packages',
            ['resource/' + package_name]),
        ('share/' + package_name, ['package.xml']),
        (f'share/{package_name}', [f'{package_name}/face_recognition/shape_predictor_68_face_landmarks.dat']),
        (f'share/{package_name}', [f'{package_name}/face_recognition/dlib_face_recognition_resnet_model_v1.dat']),
        (f'share/{package_name}', [f'{package_name}/face_recognition/res10_300x300_ssd_iter_140000.caffemodel']),
        (f'share/{package_name}', [f'{package_name}/face_recognition/deploy.prototxt.txt']),
        (f'share/{package_name}', [f'{package_name}/models/coco.pt']),
        (f'share/{package_name}', [f'{package_name}/models/first_arena.pt']),
        (f'share/{package_name}', [f'{package_name}/models/best-acso.pt']),
        (f'share/{package_name}', [f'{package_name}/models/best-mundial.pt']),
        (f'share/{package_name}', [f'{package_name}/models/yolov8m.pt']),
        (f'share/{package_name}', [f'{package_name}/models/cbr2025.pt']),
        (f'share/{package_name}', [f'{package_name}/models/preCBR.pt']),
        (f'share/{package_name}', [f'{package_name}/models/defData.pt']),
        (f'share/{package_name}', [f'{package_name}/models/yolov8n-seg.pt']),
        (f'share/{package_name}', [f'{package_name}/facial_classification/fairface_alldata_4race_20191111.pt']),
        (f'share/{package_name}', [f'{package_name}/facial_classification/fairface_alldata_20191111.pt']),
        
        (f'share/{package_name}', [f'{package_name}/object_recognition/yolov8n.pt']),
        (f'share/{package_name}', [f'{package_name}/oracle_vision/oracle_world.yaml']),
        (f'share/{package_name}/models/dataset_mais_poses', [f'{package_name}/pose_estimation/models/dataset_mais_poses/label_encoder.joblib']),
        (f'share/{package_name}/models/dataset_mais_poses', [f'{package_name}/pose_estimation/models/dataset_mais_poses/pose_classifier_model.joblib']),
        (f'share/{package_name}/models/dataset_follow', [f'{package_name}/pose_estimation/models/dataset_follow/label_encoder.joblib']),
        (f'share/{package_name}/models/dataset_follow', [f'{package_name}/pose_estimation/models/dataset_follow/pose_classifier_model.joblib']),
        (f'share/{package_name}/models/real_pose', [f'{package_name}/pose_estimation/models/real_pose/label_encoder.joblib']),
        (f'share/{package_name}/models/real_pose', [f'{package_name}/pose_estimation/models/real_pose/pose_classifier_model.joblib']),
        (f'share/{package_name}/models', [f'{package_name}/pose_estimation/yolov8m-pose.pt']),
    ],
    install_requires=['setuptools'],
    zip_safe=True,
    maintainer='acso',
    maintainer_email='acso@gmail.com',
    description='TODO: Package description',
    license='TODO: License declaration',
    # tests_require=['pytest'],
    entry_points={
        'console_scripts': [
            "camera=vision.camera:main",
            "face_recognition = vision.face_recognition.face_recognition:main",
            "object_recognition = vision.object_recognition.object_recognition:main",
            "EmptySeatRecognitionNode = vision.empty_seat_recognition.EmptySeatRecognitionNode:main",
            "KinectRGBCapture = vision.KinectRGBCapture:main",
            "object_position = vision.object_position.object_position:main",
            "pose_estimation = vision.pose_estimation.pose_estimation:main",
            "facial_classification = vision.facial_classification.facial_classification:main",            
            "recognize_relative_position = vision.recognize_relative_position.recognize_relative_position:main",
            "oracle_vision = vision.oracle_vision.oracle_vision:main",

            #Tests
            "register_face_test=vision.test.register_face_test:main",
            "recognize_face_test=vision.test.recognize_faces_test:main",
            "camera_test=vision.test.camera_test:main",
            "recognize_object_test = vision.test.recognize_object_test:main",
            "object_position_test = vision.test.object_position_test:main",
            "recognize_demographics_test = vision.test.recognize_demographics_test:main",
            "pose_estimation_test =  vision.test.pose_estimation_test:main"
        ],
    },
)

