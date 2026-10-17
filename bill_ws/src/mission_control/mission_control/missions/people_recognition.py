import time
from enum import Enum, auto
from time import sleep
import math

# Adicione esta importação no início do arquivo
from thefuzz import fuzz, process
from geometry_msgs.msg import Point

from mission_control.camera3dconverter.camera_3d_converter import Camera3DConverter
from mission_control.face import BoundingBox, Face
from mission_control.generate_pdf.save_pdf import SavePDF
from mission_control.missions.mission import Mission


class PeopleRecognition(Mission):
    class Steps(Enum):
        START = auto()
        ASK_FOR_NAME = auto()
        HEAR_NAME = auto()
        CONFIRM_NAME = auto()
        HEAR_NAME_CONFIRMATION = auto()
        FAILED_TO_CONFIRM_NAME = auto()
        REGISTER_FACE = auto()
        WAIT_A_MINUTE = auto()
        SPIN = auto()
        SEARCH = auto()
        RECOGNIZE_PEOPLE = auto()
        GET_OPERATOR_FACE_POSITION = auto()
        POINT_TO_OPERATOR = auto()
        ALERT_FACE_RECOGNITION = auto()
        RECOGNIZE_FACE = auto()
        CONFIRM_RECOGNITION = auto()
        SHOW_RECOGNITION = auto()
        END = auto()

    @property
    def required_services(self) -> list[str]:
        return ["hear", "speak", "register_face", "recognize_faces", "spin", "RecognizeObjectPosition", "execute_b26_trajectory"]
        # return ['hear', 'speak', 'register_face', 'recognize_faces', 'RecognizeObjectPosition', 'execute_b26_trajectory']

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.START
        self.convert_3d = Camera3DConverter()
        self.person_name = None
        self.recognized_faces: list[Face] = []
        self.operator_position = None
        self.operator_face = BoundingBox()
        self.object_position = None
        self.finished = False
        self.pdf_saver = SavePDF(mission_name="people_recognition")
        self.name_confirmation_attempts = 0
        self.has_spoken_found = False
        self.pointed_operator = False
        self.has_spoken_confirmation = False
        self.known_names = [
            "Miguel",
            "Alice",
            "Arthur",
            "Helena",
            "Heitor",
            "Laura",
            "Davi",
            "Maria Alice",
            "Gabriel",
            "Maria Eduarda",
            "Bernardo",
            "Maria Clara",
            "Gael",
            "Valentina",
            "Enzo Gabriel",
            "Maria Cecília",
            "Samuel",
            "Maria Julia",
            "Theo",
            "Heloisa",
        ]

    def execute(self):
        if self.finished:
            return True

        match self.current_step:
            case self.Steps.START:
                if self.skills_manager.execute("Speak", text="Hello My name is Bill"):
                    self.current_step = self.Steps.ASK_FOR_NAME

            case self.Steps.ASK_FOR_NAME:
                if self.skills_manager.execute("Speak", text="What is your name?"):
                    self.current_step = self.Steps.HEAR_NAME

            case self.Steps.HEAR_NAME:
                if self.skills_manager.execute("Hear", context=self.known_names):
                    heard_text = self.skills_manager.get_skill_object("Hear").get_heard_text()

                    best_match = process.extractOne(heard_text, self.known_names, scorer=fuzz.WRatio)

                    if best_match and best_match[1] > 75:
                        self.person_name = best_match[0]
                        self.get_logger().info(f"Heard '{heard_text}', matched to '{self.person_name}' with score {best_match[1]}")
                    else:
                        self.person_name = heard_text
                        self.get_logger().warn(f"Heard '{heard_text}', but best match score was too low: {best_match[1]}")

                    self.current_step = self.Steps.CONFIRM_NAME

            case self.Steps.CONFIRM_NAME:
                if self.skills_manager.execute("Speak", text=f"Is your name {self.person_name}? Please say only yes or no"):
                    self.current_step = self.Steps.HEAR_NAME_CONFIRMATION

            case self.Steps.HEAR_NAME_CONFIRMATION:
                has_heard = self.skills_manager.execute("Hear", context=["yes", "no"])
                if has_heard:
                    confirmation = self.skills_manager.get_skill_object("Hear").get_heard_text().lower()

                    naive_yes_strings = ["yes", "yeah"]
                    naive_no_strings = ["no", "nope"]

                    best_yes_match = process.extractOne(confirmation, naive_yes_strings, scorer=fuzz.ratio)
                    best_no_match = process.extractOne(confirmation, naive_no_strings, scorer=fuzz.ratio)

                    if best_yes_match and best_yes_match[1] > 80:
                        self.name_confirmation_attempts = 0  # Zera o contador no sucesso
                        self.current_step = self.Steps.REGISTER_FACE
                    elif best_no_match and best_no_match[1] > 80:
                        self.name_confirmation_attempts += 1  # Incrementa o contador
                        self.get_logger().info(f"Confirmation failed. Attempt {self.name_confirmation_attempts} of 3.")
                        if self.name_confirmation_attempts >= 3:  # Verifica o limite
                            self.current_step = self.Steps.REGISTER_FACE
                        else:
                            self.current_step = self.Steps.ASK_FOR_NAME  # Tenta perguntar o nome de novo
                    else:
                        self.current_step = self.Steps.FAILED_TO_CONFIRM_NAME

            case self.Steps.FAILED_TO_CONFIRM_NAME:
                if self.skills_manager.execute("Speak", text="I could not understand your confirmation I will ask again..."):
                    self.current_step = self.Steps.CONFIRM_NAME

            case self.Steps.REGISTER_FACE:
                # self.person_name = 'gabi'
                if self.skills_manager.execute("RegisterFace", name=self.person_name):
                    self.current_step = self.Steps.WAIT_A_MINUTE

            case self.Steps.WAIT_A_MINUTE:
                if self.skills_manager.execute("Speak", text="I will wait 10 seconds and then I will spin to recognize you"):
                    time.sleep(10)
                    self.current_step = self.Steps.SPIN

            case self.Steps.SPIN:
                if self.skills_manager.execute("Spin", degrees=150.0):
                    time.sleep(5)
                    self.current_step = self.Steps.SEARCH

            case self.Steps.SEARCH:
                if self.skills_manager.execute("Speak", text="I am looking for you, please wait until I found you"):
                    self.current_step = self.Steps.RECOGNIZE_PEOPLE

            case self.Steps.RECOGNIZE_PEOPLE:
                time.sleep(3)
                if self.skills_manager.execute("RecognizeFaces"):
                    self.recognized_faces = self.skills_manager.get_skill_object("RecognizeFaces").get_recognized_faces()

                # guarda os valores do rosto do operador em operator_face
                for idx, recognized_person in enumerate(self.recognized_faces):
                    if recognized_person.name.lower() not in ("unknown", "Unknown"):
                        self.operator_face = BoundingBox(
                            name=recognized_person.name,
                            x1=recognized_person.x_position,
                            y1=recognized_person.y_position,
                            x2=recognized_person.x_position + recognized_person.width,
                            y2=recognized_person.y_position + recognized_person.height,
                        )
                        self.current_step = self.Steps.GET_OPERATOR_FACE_POSITION

            case self.Steps.GET_OPERATOR_FACE_POSITION:
                bboxes = [(int(self.operator_face.x1), int(self.operator_face.y1), int(self.operator_face.x2), int(self.operator_face.y2))]
                has_recognized = self.skills_manager.execute("RecognizeObjectPosition", bboxes=bboxes)
                if has_recognized:
                    self.object_position = self.skills_manager.get_skill_object("RecognizeObjectPosition").get_recognized_object_positions()

                    self.current_step = self.Steps.POINT_TO_OPERATOR

            # case self.Steps.GET_OPERATOR_FACE_POSITION:
            #     # Posição falsa: pessoa a ~1.5m de distância, 0.3m à esquerda, altura do tórax
            #     # target_yaw = -atan2(0.3, 1.5) ≈ -0.197 rad → shoulder_pan_joint gira levemente à esquerda
            #     dummy_point = Point()
            #     dummy_point.x = 1.5
            #     dummy_point.y = 0.0  # y=0 → aponta direto para frente → target_yaw=0 → motor base em 100° (centro)
            #     dummy_point.z = 1.0
            #     self.object_position = [dummy_point]
            #     self.current_step = self.Steps.POINT_TO_OPERATOR

            case self.Steps.POINT_TO_OPERATOR:
                target_point = None

                if self.object_position and len(self.object_position) > 0:
                    raw = self.object_position[0]
                    real_x = raw.x          # Profundidade (x câmera = z base_link, mas usamos como forward)
                    real_y = -raw.y         # Lateral: câmera y+ = direita; base_link y+ = esquerda → negação

                    distance = math.sqrt(0**2 + real_y**2)

                    # Escala para um alcance seguro do braço (só afeta a magnitude, não a direção)
                    safe_reach = 0.25
                    scale = (safe_reach / distance) if distance > safe_reach else 1.0

                    # Cria ponto ajustado sem modificar o objeto original
                    target_point = Point()
                    target_point.x = real_x * scale
                    target_point.y = real_y * scale
                    target_point.z = 0.15  # Altura fixa para não entortar o pulso

                if target_point:
                    if not self.has_spoken_found:
                        if self.skills_manager.execute("Speak", text=f"I found you, {self.person_name}!"):
                            self.has_spoken_found = True

                    if self.has_spoken_found and not self.pointed_operator:
                        if self.skills_manager.execute("Point", target_point=target_point):
                            self.get_logger().info(">>> Apontou com sucesso para o operador.")
                            self.pointed_operator = True

                    if self.has_spoken_found and self.pointed_operator:
                        self.current_step = self.Steps.CONFIRM_RECOGNITION
                else:
                    self.current_step = self.Steps.CONFIRM_RECOGNITION

            case self.Steps.CONFIRM_RECOGNITION:
                known_faces = [face for face in self.recognized_faces if face.name.casefold() != "unknown"]
                unknown_faces = [face for face in self.recognized_faces if face.name.casefold() == "unknown"]
                num_known_faces = len(known_faces)
                num_unknown_faces = len(unknown_faces)
                total_faces = num_known_faces + num_unknown_faces

                for face in known_faces:
                    self.pdf_saver.add_face(face.name, image_path=face.image_path)

                known_face_names = [face.name for face in known_faces]
                if known_face_names:
                    names_str = ", ".join(known_face_names)
                    text = f"I recognized you {names_str}... nice to see you There are {total_faces} faces in front of me"
                else:
                    text = f"Failed to recognize any known faces There are {total_faces} faces in front of me"

                if not self.has_spoken_confirmation:
                    if self.skills_manager.execute("Speak", text=text):
                        self.has_spoken_confirmation = True

                if self.has_spoken_confirmation:
                    home_pose = [0.0, 1.5707, 0.0, -2.6207, 0.0, 1.5, 0.0]
                    if self.skills_manager.execute("MoveArm", target_joints=home_pose):
                        self.current_step = self.Steps.END

            case self.Steps.END:
                if self.skills_manager.execute("Speak", text="Mission finished"):
                    self.pdf_saver.generate_pdf()
                    self.finished = True
                    return True

        return False
