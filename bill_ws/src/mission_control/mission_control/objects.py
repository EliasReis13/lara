class Objects():
    def __init__(self, name:str='unknown', x1:float=0, y1:float=0, x2:float=0, y2:float=0):
        self.name = name
        self.x1 = x1
        self.y1 = y1
        self.x2 = x2
        self.y2 = y2
        
class ObjectBoundingBox:
    def __init__(self, name=None, x1=0, y1=0, x2=0, y2=0, image_path=None):
        self.name = name
        self.x1 = x1
        self.y1 = y1
        self.x2 = x2
        self.y2 = y2
        self.image_path = image_path

