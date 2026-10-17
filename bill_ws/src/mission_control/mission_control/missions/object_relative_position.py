from enum import Enum, auto
import time

from mission_control.missions.mission import Mission
from mission_control.camera3dconverter.camera_3d_converter import Camera3DConverter
from mission_control.face import BoundingBox 

from mission_control.generate_pdf.save_pdf import SavePDF

class ObjectRelativePosition(Mission):
    class Steps(Enum):
        START = auto()
        ASK_FOR_TASK = auto()
        HEAR_TASK = auto()
        CONFIRM_TASK = auto()
        HEAR_TASK_CONFIRMATION = auto()
        FAILED_TO_CONFIRM_TASK = auto()
        ASK_FOR_DRINK = auto()
        HEAR_DRINK_NAME = auto()
        CONFIRM_DRINK = auto()
        HEAR_DRINK_CONFIRMATION = auto()
        FAILED_TO_CONFIRM_DRINK = auto()
        GO_TO_SHELF = auto()
        RECOGNIZE_DRINK = auto()
        BACK_TO_INIT_POSITION = auto()
        CONFIRM_RECOGNITION_DRINK = auto()
        SPEAK_RECOGNITION_RESULT = auto()
        END = auto()

    @property
    def required_services(self) -> list[str]:
        return ['speak', 'recognize_object',  'recognize_object_position', 'go_to_location', 'hear'] #verificar onde está chamando recognize_object_position

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.START
        self.convert_3d = Camera3DConverter()
        self.finished = False

        self.try_no_objects_found = 0
        self.try_skill_failed = 0

        self.wait_start_time = None
        self.detected_objects = []
        self.objects_positions = []
        self.object_to_point = BoundingBox()
        self.object_position = None
        self.pdf_saver = SavePDF(mission_name="ObjectRelativePosition") # add imagem de objetos reconhecidos

        self.drinks = ['coffee', 'coke', 'fanta', 'milk', 'nescau', 'pepsi', 'tea']
        # ['gatorade', 'guarana', 'nescau', 'peach-juice', 'green-uai', 'red-uai']
        self.cleaning_supplies = ['cloth', 'oil', 'soap', 'sponge', 'steel-wool', 'scrubber']
        self.pantry_items = ['corn', 'couscous', 'jelly', 'olive', 'sauce', 'sazon']
        self.fruits = ['green-apple', 'lemon', 'passion-fruit', 'pear', 'red-apple', 'tangerine']
        self.snacks = ['cookie', 'fini', 'green-torcida', 'peanut', 'potato-chips', 'red-torcida']

    def execute(self):
        if self.finished:
            return True

        match self.current_step:

            case self.Steps.START:
                if self.skills_manager.execute('Speak', text='Hello, my name is Bill'):
                    self.current_step = self.Steps.ASK_FOR_DRINK

            case self.Steps.ASK_FOR_TASK:
                if self.skills_manager.execute('Speak', text='What task would you like?'):
                    self.task_confirmation_attempts = 0
                    self.current_step = self.Steps.HEAR_TASK
            
            case self.Steps.HEAR_TASK:
                if self.skills_manager.execute('Hear'):
                    self.task = self.skills_manager.get_skill_object('Hear').get_heard_text()
                    self.current_step = self.Steps.CONFIRM_TASK

            case self.Steps.CONFIRM_TASK:
                if self.skills_manager.execute('Speak', text=f'The task is {self.task}? Please, say only yes or no'):
                    self.current_step = self.Steps.HEAR_TASK_CONFIRMATION

            case self.Steps.HEAR_TASK_CONFIRMATION:
                if self.skills_manager.execute('Hear'):
                    confirmation = self.skills_manager.get_skill_object('Hear').get_heard_text()
                    naive_yes = ['yes', 'yeah', 'yep']
                    naive_no = ['no', 'nope']

                    if confirmation.lower() in naive_yes:
                        self.task_confirmation_attempts = 0
                        self.current_step = self.Steps.ASK_FOR_DRINK
                    elif confirmation.lower() in naive_no:
                        self.current_step = self.Steps.ASK_FOR_TASK
                    else:
                        self.current_step = self.Steps.FAILED_TO_CONFIRM_TASK

            case self.Steps.FAILED_TO_CONFIRM_TASK:
                if self.skills_manager.execute('Speak', text='I could not understand. I will ask again'):
                    self.task_confirmation_attempts += 1
                    if self.drink_confirmation_attempts >= 2:
                        self.current_step = self.Steps.ASK_FOR_TASK
                    else:
                        self.current_step = self.Steps.ASK_FOR_DRINK

            case self.Steps.ASK_FOR_DRINK:
                if self.skills_manager.execute('Speak', text='What would you like to drink?'):
                    self.drink_confirmation_attempts = 0
                    self.current_step = self.Steps.HEAR_DRINK_NAME

            case self.Steps.HEAR_DRINK_NAME:
                if self.skills_manager.execute('Hear'):
                    self.drink_name = self.skills_manager.get_skill_object('Hear').get_heard_text()
                    self.current_step = self.Steps.CONFIRM_DRINK

            case self.Steps.CONFIRM_DRINK:
                if self.skills_manager.execute('Speak', text=f'Your drink is {self.drink_name}? Please, say only yes or no'):
                    self.current_step = self.Steps.HEAR_DRINK_CONFIRMATION

            case self.Steps.HEAR_DRINK_CONFIRMATION:
                if self.skills_manager.execute('Hear'):
                    confirmation = self.skills_manager.get_skill_object('Hear').get_heard_text()
                    naive_yes = ['yes', 'yeah', 'yep']
                    naive_no = ['no', 'nope']

                    if confirmation.lower() in naive_yes:
                        self.drink_confirmation_attempts = 0
                        if self.skills_manager.execute('Speak', text=f'I will look for your {self.drink_name}'):
                            self.current_step = self.Steps.RECOGNIZE_DRINK
                    elif confirmation.lower() in naive_no:
                        self.drink_confirmation_attempts += 1
                        if self.drink_confirmation_attempts >= 2:
                            self.drink_name = "milk"
                            if self.skills_manager.execute('Speak', text=f'I will look for your {self.drink_name}'):
                                self.current_step = self.Steps.RECOGNIZE_DRINK
                        else:
                            self.current_step = self.Steps.ASK_FOR_DRINK
                    else:
                        self.current_step = self.Steps.RECOGNIZE_DRINK

            case self.Steps.FAILED_TO_CONFIRM_DRINK:
                if self.skills_manager.execute('Speak', text='I could not understand. I will ask again '):
                    self.drink_confirmation_attempts += 1
                    if self.drink_confirmation_attempts >= 2:
                        self.drink_name = "milk"
                        self.current_step = self.Steps.RECOGNIZE_DRINK
                    else:
                        self.current_step = self.Steps.CONFIRM_DRINK

            case self.Steps.GO_TO_SHELF:
                if self.skills_manager.execute('GoToLocation', location_name='shelf'):
                    self.current_step = self.Steps.RECOGNIZE_DRINK

            case self.Steps.RECOGNIZE_DRINK:
                time.sleep(6)
                has_recognized = self.skills_manager.execute('RecognizeObject')

                if has_recognized:
                    self.detected_objects = self.skills_manager.get_skill_object('RecognizeObject').get_recognized_objects()

                    for detected_object in self.detected_objects:
                        original_name = detected_object.name  # ← salva o nome original

                        if detected_object.name in self.drinks:
                            detected_object.name = f"{original_name} from the category: Drinks"
                        elif detected_object.name in self.cleaning_supplies:
                            detected_object.name = f"{original_name} from the category: Cleaning supplies"
                        elif detected_object.name in self.fruits:
                            detected_object.name = f"{original_name} from the category: Fruits"
                        elif detected_object.name in self.pantry_items:
                            detected_object.name = f"{original_name} from the category: Pantry items"
                        elif detected_object.name in self.snacks:
                            detected_object.name = f"{original_name} from the category: Snacks"
                        else:
                            detected_object.name = f"{original_name} from the category: Others"

                    if self.detected_objects:
                        for obj in self.detected_objects:
                            self.pdf_saver.add_object(
                                name=obj.name,
                                image_path=getattr(obj, "image_path", None)
                            )
                        self.current_step = self.Steps.CONFIRM_RECOGNITION_DRINK
                    else:
                        self.current_step = self.Steps.RECOGNIZE_DRINK

            case self.Steps.BACK_TO_INIT_POSITION: #TODO: Colocar a posição inicial para ele voltar e indicar posição do drink
                if self.skills_manager.execute('GoToLocation', location_name='operator'):
                    self.current_step = self.Steps.CONFIRM_RECOGNITION_DRINK

            case self.Steps.CONFIRM_RECOGNITION_DRINK:
                if not self.skills_manager.execute('RecognizeRelativePosition', objects=self.detected_objects, target_name=self.drink_name):
                    return False  # aguarda o skill terminar (False = ainda processando)

                position_text = self.skills_manager.get_skill_object('RecognizeRelativePosition').get_position_text()
                if position_text:
                    self.speak_text = f"Great, I found your {self.drink_name} on the shelf. {position_text}"
                else:
                    self.speak_text = f"I am sorry, I could not find your {self.drink_name}."

                self.current_step = self.Steps.SPEAK_RECOGNITION_RESULT
            
            case self.Steps.SPEAK_RECOGNITION_RESULT:
                if self.skills_manager.execute('Speak', text=self.speak_text):
                    self.current_step = self.Steps.END

            case self.Steps.END:
                if self.skills_manager.execute('Speak', text="Mission finished."):
                    self.pdf_saver.generate_pdf()
                    self.finished = True
                    return True

        return False
