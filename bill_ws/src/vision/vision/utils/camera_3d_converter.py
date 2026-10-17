import numpy as np
from enum import Enum, auto

class Camera3DConverter:

    def __init__(self, offset=5):
        self.fx = self.fy = self.cx = self.cy = None
        self.depth_image = None
        self.offset = offset  # deslocamento em pixels para buscar alternativa

    def set_camera_info(self, camera_info_msg):
        self.fx = camera_info_msg.k[0]
        self.fy = camera_info_msg.k[4]
        self.cx = camera_info_msg.k[2]
        self.cy = camera_info_msg.k[5]

    def set_depth_image(self, depth_image_msg, bridge):
        self.depth_image = bridge.imgmsg_to_cv2(depth_image_msg, desired_encoding='passthrough')

    def get_3d_position(self, bbox):
        if self.depth_image is None or None in [self.fx, self.fy, self.cx, self.cy]:
            return None

        x1, y1, x2, y2 = bbox
        u = int((x1 + x2) / 2)
        v = int((y1 + y2) / 2)

        if v >= self.depth_image.shape[0] or u >= self.depth_image.shape[1]:
            return None

        # lista de pontos a verificar
        candidates = [
            (u, v),  # centro
            (u - self.offset, v),  # esquerda
            (u + self.offset, v),  # direita
            (u, v - self.offset),  # cima
            (u, v + self.offset),  # baixo
        ]

        z = None
        for ciu, civ in candidates:
            if 0 <= civ < self.depth_image.shape[0] and 0 <= ciu < self.depth_image.shape[1]:
                depth = self.depth_image[civ, ciu] / 1000.0
                if depth > 0 and not np.isnan(depth):
                    z = depth
                    u, v = ciu, civ
                    break

        if z is None:
            return None

        x = (u - self.cx) * z / self.fx
        y = (v - self.cy) * z / self.fy
        return z, x, y
