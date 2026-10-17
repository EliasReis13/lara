from enum import Enum, auto
from mission_control.missions.mission import Mission
from mission_control.face import Face

class TestMission(Mission):
    class Steps(Enum):
        START = 0
        ASK_FOR_NAME = auto()
        HEAR_NAME = auto()
        CONFIRM_NAME = auto()
        HEAR_NAME_CONFIRMATION = auto()
        FAILED_TO_CONFIRM_NAME = auto()
        REGISTER_FACE = auto()
        SPIN = auto()
        ALERT_FACE_RECOGNITION = auto()
        RECOGNIZE_FACE = auto()
        CONFIRM_RECOGNITION = auto()
        SHOW_RECOGNITION = auto()

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.START

        self.person_name = None
        self.recognized_faces: list[Face] = None
    
    def execute(self):
        match(self.current_step):
            case self.Steps.START:
                has_spoken = self.skills_manager.execute('Speak', text='Hello. My name is Bill.')
                if has_spoken:
                    self.current_step = self.Steps.ASK_FOR_NAME

            case self.Steps.ASK_FOR_NAME:
                has_spoken = self.skills_manager.execute('Speak', text='What is your name?')
                if has_spoken:
                    self.current_step = self.Steps.HEAR_NAME

            case self.Steps.HEAR_NAME:
                has_heard = self.skills_manager.execute('Hear')
                if has_heard:
                    self.person_name = self.skills_manager.get_skill_object('Hear').get_heard_text()
                    self.current_step = self.Steps.CONFIRM_NAME

            case self.Steps.CONFIRM_NAME:
                has_spoken = self.skills_manager.execute('Speak', text=f'Is your name {self.person_name}? Please, say only yes or no.')
                if has_spoken:
                    self.current_step = self.Steps.HEAR_NAME_CONFIRMATION

            case self.Steps.HEAR_NAME_CONFIRMATION:
                has_heard = self.skills_manager.execute('Hear')
                if has_heard:
                    confirmation = self.skills_manager.get_skill_object('Hear').get_heard_text()

                    naive_yes_strings = ['Yes.', 'Yes!', 'Yes...', 'Yes', 'Yeah.', 'Yeah!', 'Yeah...', 'Yeah']

                    naive_no_strings = ['No.', 'No!', 'No...', 'No', 'Nope.', 'Nope!', 'Nope...', 'Nope']

                    if confirmation in naive_yes_strings:
                        self.current_step = self.Steps.REGISTER_FACE
                    elif confirmation in naive_no_strings:
                        self.current_step = self.Steps.ASK_FOR_NAME
                    else:
                        self.current_step = self.Steps.FAILED_TO_CONFIRM_NAME
            
            case self.Steps.FAILED_TO_CONFIRM_NAME:
                has_spoken = self.skills_manager.execute('Speak', text=f'I could not understand your confirmation. I will ask again...')
                if has_spoken:
                    self.current_step = self.Steps.CONFIRM_NAME

            case self.Steps.REGISTER_FACE:
                has_registered = self.skills_manager.execute('RegisterFace', name=self.person_name)
                if has_registered:
                    self.current_step = self.Steps.SPIN

            case self.Steps.SPIN:
                has_spoken = self.skills_manager.execute('Speak', text=f'Spinning...')
                if has_spoken:
                    self.current_step = self.Steps.ALERT_FACE_RECOGNITION

                ''' TODO: chamar o spin da navegação aqui '''
            case self.Steps.ALERT_FACE_RECOGNITION:
                has_spoken = self.skills_manager.execute('Speak', text=f'Look at the camera, i will try to recognize you...')
                if has_spoken:
                    self.current_step = self.Steps.RECOGNIZE_FACE

            case self.Steps.RECOGNIZE_FACE:
                has_recognized = self.skills_manager.execute('RecognizeFaces')
                if has_recognized:
                    self.recognized_faces = self.skills_manager.get_skill_object('RecognizeFaces').get_recognized_faces()
                    self.current_step = self.Steps.CONFIRM_RECOGNITION

            case self.Steps.CONFIRM_RECOGNITION:
                if len(self.recognized_faces) > 0:
                    has_spoken = self.skills_manager.execute('Speak', text=f'I recognized you, {self.recognized_faces[0].name}')
                else:
                    has_spoken = self.skills_manager.execute('Speak', text=f'Failed to recognize any faces')
                    
                if has_spoken:
                    exit(0)

