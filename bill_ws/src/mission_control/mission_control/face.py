class Face():
    def __init__(self, name:str='unknown', x_position:float=0, y_position:float=0, width:float=0, height:float=0, image_path:str=None):
        self.name = name
        self.x_position = x_position
        self.y_position = y_position
        self.width = width
        self.height = height
        self.image_path = image_path
        
class BoundingBox():
    def __init__(self, name:str='unknown', x1:float=0, y1:float=0, x2:float=0, y2:float=0):
        self.name = name
        self.x1 = x1
        self.y1 = y1
        self.x2 = x2
        self.y2 = y2