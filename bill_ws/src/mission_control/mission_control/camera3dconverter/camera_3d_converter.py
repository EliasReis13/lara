# This code is used to calculate and inform the relative position of the informed bounding-box to the kinect. It returns it's 3d coodinates.
# This code requires numpy.

import numpy as np

class Camera3DConverter:
    def __init__(self):
        self.fx = self.fy = self.cx = self.cy = None
        self.depth_image = None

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

        z = self.depth_image[v, u] / 1000.0  # depth em milímetros → metros

        if z == 0 or np.isnan(z):
            return None

        x = (u - self.cx) * z / self.fx
        y = (v - self.cy) * z / self.fy
        return z, x, y
