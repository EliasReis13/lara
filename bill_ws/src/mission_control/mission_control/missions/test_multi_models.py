import os
import time
from enum import Enum, auto

from mission_control.camera3dconverter.camera_3d_converter import Camera3DConverter
from mission_control.generate_pdf.save_pdf import SavePDF
from mission_control.missions.mission import Mission
from mission_control.objects import ObjectBoundingBox


class TestMultiModels(Mission):
    class Steps(Enum):
        START = auto()
        RECOGNIZE_OBJECTS_ACSO = auto()
        RECOGNIZE_OBJECTS_COCO = auto()
        END = auto()

    @property
    def required_services(self) -> list[str]:
        return ["speak", "RecognizeObject"]

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.START
        self.finished = False

        self.detected_objects = []
        self.pdf_saver = SavePDF(mission_name="object_recognition")

    def execute(self):
        if self.finished:
            return True

        match self.current_step:

            case self.Steps.START:
                if self.skills_manager.execute("Speak", text="Hello, my name is Bill. I will recognize objects using diferent models in the same mission"):
                    self.current_step = self.Steps.RECOGNIZE_OBJECTS_ACSO

            case self.Steps.RECOGNIZE_OBJECTS_ACSO:
                time.sleep(6)
                has_recognized = self.skills_manager.execute("RecognizeObject", "preCBR.pt")

                if has_recognized:
                    self.detected_objects = self.skills_manager.get_skill_object("RecognizeObject").get_recognized_objects()

                    if self.detected_objects:
                        for obj in self.detected_objects:
                            self.pdf_saver.add_object(name=obj.name, image_path=os.path.join("predict_object", "all_objects.jpg"))

                        self.current_step = self.Steps.RECOGNIZE_OBJECTS_COCO

                    else:
                        self.current_step = self.Steps.RECOGNIZE_OBJECTS_ACSO

            case self.Steps.RECOGNIZE_OBJECTS_COCO:
                has_recognized = self.skills_manager.execute("RecognizeObject", "coco.pt")

                if has_recognized:
                    self.detected_objects = self.skills_manager.get_skill_object("RecognizeObject").get_recognized_objects()

                    if self.detected_objects:
                        for obj in self.detected_objects:
                            self.pdf_saver.add_object(name=obj.name, image_path=os.path.join("predict_object", "all_objects.jpg"))

                        self.current_step = self.Steps.END

                    else:
                        self.current_step = self.Steps.RECOGNIZE_OBJECTS_COCO

            case self.Steps.END:
                if self.skills_manager.execute("Speak", text="Mission finished."):
                    self.pdf_saver.generate_pdf()
                    self.finished = True
                    return True

        return False
