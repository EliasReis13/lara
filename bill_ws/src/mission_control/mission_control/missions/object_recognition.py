import os
import time
from enum import Enum, auto

from mission_control.camera3dconverter.camera_3d_converter import Camera3DConverter
from mission_control.generate_pdf.save_pdf import SavePDF
from mission_control.missions.mission import Mission
from mission_control.objects import ObjectBoundingBox


class ObjectRecognition(Mission):
    class Steps(Enum):
        START = auto()
        GO_TO_SHELF = auto()
        MOVE_CAMERA = auto()
        RECOGNIZE_DRINK = auto()
        CONFIRM_RECOGNITION_DRINK = auto()
        RECOGNIZE_OBJECT_POSITION = auto()
        POINT_AT_OBJECT = auto()
        END = auto()

    @property
    def required_services(self) -> list[str]:
        return ["speak", "RecognizeObject", "RecognizeObjectPosition", "go_to_location", "set_camera_position"]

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
        self.object_to_point = ObjectBoundingBox()
        self.object_position = None
        self.pdf_saver = SavePDF(mission_name="object_recognition")

        self.drinks = ['milk', 'nescau']
        self.cleaning_supplies = ['sponge', 'toothpaste', 'alcool']
        self.pantry_items = ['coffee', 'tomato-paste']
        self.snacks = ['treloso', 'jelly','lamen', 'torcida']
    def execute(self):
        if self.finished:
            return True

        match self.current_step:

            case self.Steps.START:
                if self.skills_manager.execute("Speak", text="Hello, my name is Bill. I will recognize objects in front of shelf"):
                    self.current_step = self.Steps.GO_TO_SHELF

            case self.Steps.GO_TO_SHELF:
                if self.skills_manager.execute("GoToLocation", location_name="shelf"):
                    self.current_step = self.Steps.MOVE_CAMERA

            case self.Steps.MOVE_CAMERA:
                if self.skills_manager.execute("MoveCamera", target_height="low"):
                    self.current_step = self.Steps.RECOGNIZE_DRINK

            case self.Steps.RECOGNIZE_DRINK:
                time.sleep(6)
                has_recognized = self.skills_manager.execute("RecognizeObject", "preCBR.pt")

                if has_recognized:
                    self.detected_objects = self.skills_manager.get_skill_object("RecognizeObject").get_recognized_objects()
                    for idx, detected_object in enumerate(self.detected_objects):
                        if detected_object.name in self.drinks:
                            detected_object.name = f"Drinks - {detected_object.name}"
                        elif detected_object.name in self.cleaning_supplies:
                            detected_object.name = f"Cleaning supplies - {detected_object.name}"
                        elif detected_object.name in self.fruits:
                            detected_object.name = f"Fruits - {detected_object.name}"
                        elif detected_object.name in self.pantry_items:
                            detected_object.name = f"Pantry items - {detected_object.name}"
                        elif detected_object.name in self.snacks:
                            detected_object.name = f"Snacks - {detected_object.name}"

                    if self.detected_objects:
                        for obj in self.detected_objects:
                            self.pdf_saver.add_object(name=obj.name, image_path=os.path.join("predict_object", "all_objects.jpg"))

                        self.current_step = self.Steps.CONFIRM_RECOGNITION_DRINK

                    else:
                        self.current_step = self.Steps.RECOGNIZE_DRINK

            case self.Steps.CONFIRM_RECOGNITION_DRINK:  # tem que mudar logica pra ele falar um objeto por vez, aquele que ele vai reconhecer
                grouped_objects = {}
                for obj in self.detected_objects:
                    if hasattr(obj, "name") and " - " in obj.name:
                        category, name = obj.name.split(" - ", 1)

                        if category not in grouped_objects:
                            grouped_objects[category] = []

                        if name not in grouped_objects[category]:
                            grouped_objects[category].append(name)
                speak_parts = []
                if grouped_objects:
                    for category, names in grouped_objects.items():
                        names_str = ", ".join(names)
                        speak_parts.append(f"from the class {category}, i've recognized: {names_str}")

                    final_list_str = ". also, ".join(speak_parts)
                    speak_text = f"great, i've found some objects, {final_list_str}."
                else:
                    speak_text = "I can't put the objects in some category"

                if self.skills_manager.execute("Speak", text=speak_text):
                    self.current_step = self.Steps.RECOGNIZE_OBJECT_POSITION

            case self.Steps.RECOGNIZE_OBJECT_POSITION:
                bboxes = []
                for idx, detected_object in enumerate(self.detected_objects):
                    bboxes.append((int(detected_object.x1), int(detected_object.y1), int(detected_object.x2), int(detected_object.y2)))

                has_recognized = self.skills_manager.execute("RecognizeObjectPosition", bboxes=bboxes)

                if has_recognized:
                    self.object_position = self.skills_manager.get_skill_object("RecognizeObjectPosition").get_recognized_object_positions()

                    self.current_step = self.Steps.POINT_AT_OBJECT

            case self.Steps.POINT_AT_OBJECT:
                self.current_step = self.Steps.END

            case self.Steps.END:
                if self.skills_manager.execute("Speak", text="Mission finished."):
                    self.pdf_saver.generate_pdf()
                    self.finished = True
                    return True

        return False
