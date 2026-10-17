from bill_ws.src.vision.vision.face_recognition.face_recognition_dlib import FaceRecognition
import cv2
import os

import logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s — %(levelname)s — %(message)s"
)

# pasta com imagens
images_dir = 'images'

# extensões que vamos carregar
exts = ('.jpg', '.jpeg', '.png', '.bmp', '.tiff')

# carrega todas as imagens na lista
images = [
    cv2.imread(os.path.join(images_dir, f))
    for f in os.listdir(images_dir)
    if f.lower().endswith(exts)
]

print(f'{len(images)} imagens carregadas.')

name = 'André Joazeiro' 

face_recognition = FaceRecognition(get_logger=lambda: logging)

face_recognition.generate_and_store_embeddings(frames=images, name_to_register=name)