class Pose():
    def __init__(self, name:str='unknown', keypoints:dict=None, image_path:str=None, x1:float=0, y1:float=0, x2:float=0, y2:float=0):
        self.name = name
        self.keypoints = keypoints if keypoints is not None else {}
        self.image_path = image_path
        self.x1 = x1
        self.y1 = y1
        self.x2 = x2
        self.y2 = y2

class BoundingBox():
    def __init__(self, name:str='unknown', x1:float=0, y1:float=0, x2:float=0, y2:float=0):
        self.name = name
        self.x1 = x1
        self.y1 = y1
        self.x2 = x2
        self.y2 = y2
