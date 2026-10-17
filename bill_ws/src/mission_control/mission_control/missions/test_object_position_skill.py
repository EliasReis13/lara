from enum import Enum, auto

from mission_control.missions.mission import Mission
from mission_control.face import Face
from mission_control.face import BoundingBox

class ObjectPositionTestMission(Mission):
    class Steps(Enum):
        START = auto()
        RECOGNIZE_PEOPLE = auto()
        CONFIRM_RECOGNITION = auto()
        RECOGNIZE_POSITION = auto()
        END = auto()

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.START
        self.finished = False
        self.person_name = 'Pedro'
        self.recognized_faces: list[Face] = []
        self.known_face = Face()
        self.operator_face = BoundingBox()
        self.detected_object_position: list = []

    def execute(self):
        if self.finished:
            return True

        match self.current_step:
            case self.Steps.START:
                if self.skills_manager.execute('Speak', text='Hello. My name is Bill.'):
                    self.current_step = self.Steps.RECOGNIZE_PEOPLE

            case self.Steps.RECOGNIZE_PEOPLE:
                if self.skills_manager.execute('RecognizeFaces'):
                    self.recognized_faces = self.skills_manager.get_skill_object('RecognizeFaces').get_recognized_faces()
                    self.current_step = self.Steps.CONFIRM_RECOGNITION

            case self.Steps.CONFIRM_RECOGNITION:
                for face in self.recognized_faces:
                    if face.name.casefold() != 'unknown':
                        self.operator_face.name = face.name
                        self.operator_face.x1 = face.x_position
                        self.operator_face.y1 = face.y_position
                        self.operator_face.x2 = face.x_position + face.width
                        self.operator_face.y2 = face.y_position + face.height

                self.current_step = self.Steps.RECOGNIZE_POSITION                    
            
            case self.Steps.RECOGNIZE_POSITION:
                has_recognized = self.skills_manager.execute('RecognizeObjectPosition', bbox=(int(self.operator_face.x1), int(self.operator_face.y1), int(self.operator_face.x2), int(self.operator_face.y2)))
                if has_recognized:
                    self.detected_object_position = (self.skills_manager.get_skill_object('RecognizeObjectPosition').get_recognized_object_positions())
                    self.current_step = self.Steps.END

            case self.Steps.END:
                self.skills_manager.execute('Speak', text="Mission finished.")
                self.finished = True
                return True

        return False
