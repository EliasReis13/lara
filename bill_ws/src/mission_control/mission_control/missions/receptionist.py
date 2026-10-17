from enum import Enum, auto
from mission_control.missions.mission import Mission
from mission_control.face import Face
from mission_control.objects import Objects
from mission_control.camera3dconverter.camera_3d_converter import Camera3DConverter

import time
from time import sleep
from math import acos, asin, atan2, cos, pi, sin, sqrt, isnan
import numpy as np 
from mission_control.Math_Ops.Math_Ops import Math_Ops
from mission_control.generate_pdf.save_pdf import SavePDF
from thefuzz import process, fuzz


class Receptionist(Mission):
    class Steps(Enum):
        START = 0
        MOVE_TO_INITIAL_POSE = auto()
        ENTRY_ARENA = auto()
        ASK_FOR_NAME = auto()
        HEAR_NAME = auto()
        CONFIRM_NAME = auto()
        HEAR_NAME_CONFIRMATION = auto()
        FAILED_TO_CONFIRM_NAME = auto()
        CHANGE_CAMERA_ANGLE = auto()
        REGISTER_FACE = auto()
        ALERT_FACE_RECOGNITION = auto()
        RECOGNIZE_FACE = auto()
        REVERT_CAMERA_ANGLE = auto()
        CONFIRM_RECOGNITION = auto()
        ASK_INTEREST = auto()
        HEAR_INTEREST = auto()
        CONFIRM_INTEREST = auto()
        HEAR_INTEREST_CONFIRMATION = auto()
        FAILED_TO_CONFIRM_INTEREST = auto()
        FOLLOW_ME = auto()
        ASK_FOR_DRINK = auto()
        HEAR_DRINK_NAME = auto()
        CONFIRM_DRINK = auto()
        HEAR_DRINK_CONFIRMATION = auto()
        FAILED_TO_CONFIRM_DRINK = auto()
        RECOGNIZE_DRINK = auto()
        GO_TO_DRINKS = auto()
        WAIT_FOR_RETRY = auto()
        CONFIRM_RECOGNITION_DRINK = auto()
        FOLLOW_ME_ROOM = auto()
        RECOGNIZE_EMPTY_PLACE = auto()
        POINT_EMPTY_SEAT = auto()
        APRESENTATION = auto()
        WALK_TO_DOOR = auto()
        END = auto()

    @property
    def required_services(self) -> list[str]:
        return ['hear', 'speak', 'register_face', 'go_to_location', 'recognize_object', 'recognize_empty_seat', 'execute_b26_trajectory']
    
    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)

        self.door_location = 'entrance_door'
        self.drinks_location = 'table'
        self.seats_location = 'living_room'

        self.guests_info = [
            {"name": "John", "interest": "Swimming", "drink": "coffee"}
        ]

        self.pdf_saver = SavePDF(mission_name="receptionist")
        self.name_confirmation_attempts = 0
        self.known_names = [
            "Miguel", "Alice", "Arthur", "Helena", "Heitor", "Laura", "Davi", "Maria Alice",
            "Gabriel", "Maria Eduarda", "Bernardo", "Maria Clara", "Gael", "Valentina",
            "Enzo Gabriel", "Maria Cecília", "Samuel", "Maria Julia", "Theo", "Heloisa"
        ]
        self.known_interests = ["swimming", "studying", "reading", "cooking"]

        self.known_drinks =  ['coffee', 'coke', 'fanta', 'jelly', 'milk', 'nescau', 'pepsi', 'tea', 'tomato-paste']
        # ["coffee", "water", "juice", "coke", "tea"]

        self.person_count = 1
        self.flow_finished = False
        self.reset_flow()
        self.angle_rad = 0

        self.logger = self.skills_manager.logger
        self.get_logger = lambda: self.logger

    def reset_flow(self):
        self.person_name = None
        self.recognized_faces = None
        self.detected_objects = None
        self.drink_confirmation_attempts = 0
        self.drink_name = None
        self.interest = None
        self.recognized_empty_seats = None
        self.tryFoundDrink = 0
        self.current_step = self.Steps.START
        self.wait_start_time = None
        self.name_confirmation_attempts = 0
        self.max_guests = 3
        self.interest_confirmation_attempts = 0 
        self.pointed_empty_seat = False
        self.has_asked_to_sit = False

    def analyze_positions(self, recognized_objects, drink_name):
        if not recognized_objects:
            return "I did not recognize any objects on the table."
        recognized_objects.sort(key=lambda obj: obj.x1)
        total_objects = len(recognized_objects)

        for i, obj in enumerate(recognized_objects):
            if obj.name.lower() != drink_name.lower():
                continue

            center_x = (obj.x1 + obj.x2) / 2
            image_width = 640

            if total_objects == 1:
                return "in the center of the table"

            elif total_objects == 2:
                return "on the left of the table" if i == 0 else "on the right of the table"

            else:
                if center_x < image_width / 3:
                    return "on the left of the table"
                elif center_x < 2 * image_width / 3:
                    return "in the middle of the table"
                else:
                    return "on the right of the table"

        return f"I saw objects on the table, but I did not find the {drink_name}."


    def execute(self):
        match self.current_step:
            case self.Steps.START:
                if self.skills_manager.execute('Speak', text='I will start my receptionist routine. Hello, My name is Bill'):
                    self.current_step = self.Steps.ASK_FOR_NAME
                
            case self.Steps.ASK_FOR_NAME:
                if self.skills_manager.execute('Speak', text='What is your name?'):
                    self.current_step = self.Steps.HEAR_NAME

            case self.Steps.HEAR_NAME:
                if self.skills_manager.execute('Hear', context=self.known_names):
                    heard_text = self.skills_manager.get_skill_object('Hear').get_heard_text()
                    best_match = process.extractOne(
                    heard_text,
                    self.known_names,
                    scorer=fuzz.WRatio
                )

                    if best_match and best_match[1] > 75:
                        self.person_name = best_match[0]
                        self.get_logger().info(f"Heard '{heard_text}', matched to '{self.person_name}' with score {best_match[1]}")
                    else:
                        self.person_name = heard_text
                        self.get_logger().warn(f"Heard '{heard_text}', but best match score was too low: {best_match[1]}")

                    self.current_step = self.Steps.CONFIRM_NAME

            case self.Steps.CONFIRM_NAME:
                if self.skills_manager.execute('Speak', text=f'Is your name {self.person_name}? Please, say only yes or no'):
                    self.current_step = self.Steps.HEAR_NAME_CONFIRMATION

            case self.Steps.HEAR_NAME_CONFIRMATION:
                if self.skills_manager.execute('Hear'):
                    confirmation = self.skills_manager.get_skill_object('Hear').get_heard_text()
                    naive_yes = ['yes', 'yeah', 'yep', 'yes yes']
                    naive_no = ['no', 'nope']

                    if confirmation.lower() in naive_yes:
                        self.name_confirmation_attempts = 0
                        # self.current_step = self.Steps.REGISTER_FACE
                        self.current_step = self.Steps.CHANGE_CAMERA_ANGLE
                    elif confirmation.lower() in naive_no:
                        self.name_confirmation_attempts += 1
                        if self.name_confirmation_attempts >= 2:
                            self.person_name = "Guest"
                            # self.current_step = self.Steps.REGISTER_FACE
                            self.current_step = self.Steps.CHANGE_CAMERA_ANGLE
                        else:
                            self.current_step = self.Steps.ASK_FOR_NAME
                    else:
                        self.current_step = self.Steps.FAILED_TO_CONFIRM_NAME

            case self.Steps.FAILED_TO_CONFIRM_NAME:
                if self.skills_manager.execute('Speak', text='I could not understand, I will ask again '):
                    self.name_confirmation_attempts += 1
                    if self.name_confirmation_attempts >= 2:
                        self.person_name = "Guest"
                        # self.current_step = self.Steps.REGISTER_FACE
                        self.current_step = self.Steps.CHANGE_CAMERA_ANGLE
                    else:
                        self.current_step = self.Steps.ASK_FOR_NAME

            case self.Steps.CHANGE_CAMERA_ANGLE:
                if self.skills_manager.execute('Speak', text=f'Please, adjust the camera angle to better register your face'):
                    self.current_step = self.Steps.REGISTER_FACE

            case self.Steps.REGISTER_FACE:
                if self.skills_manager.execute('RegisterFace', name=self.person_name):
                    self.current_step = self.Steps.REVERT_CAMERA_ANGLE

            case self.Steps.REVERT_CAMERA_ANGLE:
                if self.skills_manager.execute('Speak', text=f'Please, adjust the camera angle to the default position'):
                    self.current_step = self.Steps.ASK_INTEREST

            case self.Steps.ASK_INTEREST:
                if self.skills_manager.execute('Speak', text='What is your interest?'):
                    self.current_step = self.Steps.HEAR_INTEREST

            case self.Steps.HEAR_INTEREST:
                if self.skills_manager.execute('Hear', context=self.known_interests):
                    heard_text = self.skills_manager.get_skill_object('Hear').get_heard_text()
                    best_match = process.extractOne(
                    heard_text,
                    self.known_interests,
                    scorer=fuzz.WRatio
                )
                    if best_match and best_match[1] > 75:
                        self.interest = best_match[0] 
                        self.get_logger().info(f"Heard '{heard_text}', matched to '{self.interest}' with score {best_match[1]}")
                    else:
                        self.interest = heard_text 
                        self.get_logger().warn(f"Heard '{heard_text}', but best match score was too low: {best_match[1]}")

                    self.current_step = self.Steps.CONFIRM_INTEREST

            case self.Steps.CONFIRM_INTEREST:
                if self.skills_manager.execute('Speak', text=f'Your interest is {self.interest}? Please, say only yes or no'):
                    self.current_step = self.Steps.HEAR_INTEREST_CONFIRMATION

            case self.Steps.HEAR_INTEREST_CONFIRMATION:
                if self.skills_manager.execute('Hear'):
                    confirmation = self.skills_manager.get_skill_object('Hear').get_heard_text()
                    naive_yes = ['yes', 'yeah', 'yep']
                    naive_no = ['no', 'nope']

                    if confirmation.lower() in naive_yes:
                        self.interest_confirmation_attempts = 0
                        self.current_step = self.Steps.FOLLOW_ME
                    elif confirmation.lower() in naive_no:
                        self.interest_confirmation_attempts += 1 
                        if self.interest_confirmation_attempts >= 2: 
                            self.interest = "Volleyball"
                            self.current_step = self.Steps.FOLLOW_ME
                        else:
                            self.current_step = self.Steps.ASK_INTEREST

                    else:
                        self.current_step = self.Steps.FAILED_TO_CONFIRM_INTEREST

            case self.Steps.FAILED_TO_CONFIRM_INTEREST:
                if self.skills_manager.execute(
                        'Speak',
                        text='I could not understand. I will ask again.'):
                    self.interest_confirmation_attempts += 1
                    if self.interest_confirmation_attempts >= 2:
                        self.interest = "reading"
                        self.current_step = self.Steps.FOLLOW_ME
                    else:
                        self.current_step = self.Steps.CONFIRM_INTEREST

            case self.Steps.FOLLOW_ME:
                if self.skills_manager.execute('Speak', text='Follow me, please '):
                    self.current_step = self.Steps.GO_TO_DRINKS
                    
            # case self.Steps.GO_TO_DRINKS:
            #     if self.skills_manager.execute('GoToLocation', location_name=self.drinks_location):
            #         self.current_step = self.Steps.ASK_FOR_DRINK

            case self.Steps.GO_TO_DRINKS:
                sleep(18)
                self.current_step = self.Steps.ASK_FOR_DRINK

            case self.Steps.ASK_FOR_DRINK:
                if self.skills_manager.execute('Speak', text='What would you like to drink?'):
                    self.drink_confirmation_attempts = 0
                    self.current_step = self.Steps.HEAR_DRINK_NAME

            # case self.Steps.HEAR_DRINK_NAME:
            #     if self.skills_manager.execute('Hear'):
            #         self.drink_name = self.skills_manager.get_skill_object('Hear').get_heard_text()
            #         self.current_step = self.Steps.CONFIRM_DRINK

            case self.Steps.HEAR_DRINK_NAME:
                if self.skills_manager.execute('Hear', context=self.known_drinks):
                    heard_text = self.skills_manager.get_skill_object('Hear').get_heard_text()
                    best_match = process.extractOne(
                    heard_text,
                    # self.known_names,
                    self.known_drinks,
                    scorer=fuzz.WRatio
                )

                    if best_match and best_match[1] > 75:
                        self.drink_name = best_match[0]
                        self.get_logger().info(f"Heard '{heard_text}', matched to '{self.drink_name}' with score {best_match[1]}")
                    else:
                        self.drink_name = heard_text
                        self.get_logger().warn(f"Heard '{heard_text}', but best match score was too low: {best_match[1]}")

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
                        self.current_step = self.Steps.RECOGNIZE_DRINK
                    elif confirmation.lower() in naive_no:
                        self.drink_confirmation_attempts += 1
                        if self.drink_confirmation_attempts >= 2:
                            self.drink_name = "Water"
                            self.current_step = self.Steps.RECOGNIZE_DRINK
                        else:
                            self.current_step = self.Steps.ASK_FOR_DRINK
                    else:
                        self.current_step = self.Steps.FAILED_TO_CONFIRM_DRINK

            case self.Steps.FAILED_TO_CONFIRM_DRINK:
                if self.skills_manager.execute('Speak', text='I could not understand. I will ask again '):
                    self.drink_confirmation_attempts += 1
                    if self.drink_confirmation_attempts >= 2:
                        self.drink_name = "Water"
                        self.current_step = self.Steps.RECOGNIZE_DRINK
                    else:
                        self.current_step = self.Steps.CONFIRM_DRINK

            case self.Steps.RECOGNIZE_DRINK:
                # self.drink_name = 'fanta'
                has_recognized = self.skills_manager.execute('RecognizeObject') 
                if has_recognized:
                    self.detected_objects = self.skills_manager.get_skill_object('RecognizeObject').get_recognized_objects()
                    self.current_step = self.Steps.CONFIRM_RECOGNITION_DRINK
                else:
                    # self.get_logger.error("Skill 'RecognizeObject' falhou ao executar.")
                    self.current_step = self.Steps.RECOGNIZE_DRINK
                   
            case self.Steps.CONFIRM_RECOGNITION_DRINK:
                self.tryFoundDrink+=1
                found_drink = False
                if self.detected_objects:
                    found_drink = any(obj.name.lower() == self.drink_name.lower() for obj in self.detected_objects)

                if found_drink:
                    position_text = self.analyze_positions(self.detected_objects, self.drink_name)
                    speak_text = f"Great, I found your {self.drink_name}. It is {position_text}."

                    if self.skills_manager.execute('Speak', text=speak_text):
                        self.current_step = self.Steps.FOLLOW_ME_ROOM

                elif self.tryFoundDrink<=2:
                    speak_text = f"I am sorry, I could not find your {self.drink_name}"
                    if self.skills_manager.execute('Speak', text=speak_text):
                        self.current_step = self.Steps.WAIT_FOR_RETRY
                else:
                    speak_text = f"I am sorry, but I could not find your {self.drink_name} after several attempts."
                    if self.skills_manager.execute('Speak', text=speak_text):
                        self.current_step = self.Steps.FOLLOW_ME_ROOM

            case self.Steps.WAIT_FOR_RETRY:
                if self.wait_start_time is None:
                    self.wait_start_time = time.time()
                if time.time() - self.wait_start_time >= 1.0:
                    self.wait_start_time = None
                    self.current_step = self.Steps.RECOGNIZE_DRINK

            case self.Steps.FOLLOW_ME_ROOM:
                has_spoken = self.skills_manager.execute('Speak', text=f'Follow me to the room')
                if has_spoken:
                    # if self.skills_manager.execute('GoToLocation', location_name=self.seats_location):
                        self.current_step = self.Steps.POINT_EMPTY_SEAT

            case self.Steps.FOLLOW_ME_ROOM:
                sleep(18)
                self.current_step = self.Steps.POINT_EMPTY_SEAT

            case self.Steps.RECOGNIZE_EMPTY_PLACE:

                has_recognized = self.skills_manager.execute('RecognizeEmptySeat')

                if has_recognized:
                    self.recognized_empty_seats = self.skills_manager.get_skill_object('RecognizeEmptySeat').get_recognized_object_positions()
                    
                    if self.recognized_empty_seats:
                        self.get_logger().info(f"Detectado {len(self.recognized_empty_seats)} lugares vazios.")
                        
                        for i, seat in enumerate(self.recognized_empty_seats):
                            p = seat['position']
                            self.get_logger().info(f"    Lugar[{i}]: X={p.x:.3f}, Y={p.y:.3f}, Z={p.z:.3f} (Frame: camera_link)")
                        
                        self.current_step = self.Steps.POINT_EMPTY_SEAT
                    else:
                        self.get_logger().warn("Nenhum lugar vazio detectado pela camera.")
                        self.skills_manager.execute('Speak', text="Sorry. Unfortunately, I didn't find an empty seat. Pleasse, keep standing")
                        self.current_step = self.Steps.APRESENTATION


            case self.Steps.POINT_EMPTY_SEAT:
                target_point = None
                sleep(10)
                if self.recognized_empty_seats:
                    target_point = self.recognized_empty_seats[0]['position']
                            
                if target_point:
                    if not self.has_asked_to_sit:
                        if self.skills_manager.execute('Speak', text='Please have a seat where I am pointing'):
                            self.has_asked_to_sit = True    
                            
                    if self.has_asked_to_sit and not self.pointed_empty_seat:
                        if self.skills_manager.execute('Point', target_point=target_point):
                            self.get_logger().info(">>> Apontou com sucesso.")
                            self.pointed_empty_seat = True
                            
                    if self.has_asked_to_sit and self.pointed_empty_seat:
                        sleep(5)
                        
                        home_pose = [0.0, 0.0, 0.0, -2.6207, 0.0, 1.5, 0.0]
                        
                        if self.skills_manager.execute('MoveArm', target_joints=home_pose):
                            self.current_step = self.Steps.APRESENTATION
                    
            case self.Steps.APRESENTATION:
                for guest in self.guests_info:
                    if 'drink' not in guest:
                        guest['drink'] = ''
                    if 'interest' not in guest:
                        guest['interest'] = ''

                shared_interest_guests = [
                    guest for guest in self.guests_info
                    if guest['interest'].lower() == self.interest.lower()
                ]
                shared_drink_guests = [
                    guest for guest in self.guests_info
                    if guest['drink'].lower() == self.drink_name.lower()
                ]

                john = self.guests_info[0]
                intro_text = f"This is {self.person_name}. "
                intro_text += f"Let me introduce you to {john['name']}, "

                if len(self.guests_info) > 1:
                    for previous_guest in self.guests_info[1:]:
                        intro_text += f"Also here is {previous_guest['name']}. "

                if shared_interest_guests:
                    guests_infos_str = ". ".join(
                        [f"{guest['name']} whose interest is {guest['interest']}" for guest in shared_interest_guests]
                    )
                    intro_text += (
                        f"You share a common interest with: {guests_infos_str}. "
                    )
                if shared_drink_guests:
                    drinks_infos_str = ". ".join(
                        [f"{guest['name']} whose favorite drink is {guest['drink']}" for guest in shared_drink_guests]
                    )
                    intro_text += (
                        f"You also share a common drink with: {drinks_infos_str}. "
                    )
                if len(self.guests_info) < 2:
                    intro_text += "Someone is at the door. I'm going to check it."
                    self.current_step = self.Steps.WALK_TO_DOOR

                else:
                    intro_text += "Enjoy the party."
                if self.skills_manager.execute('Speak', text=intro_text):
                    self.guests_info.append({"name": self.person_name, "interest": self.interest, "drink": self.drink_name})
                    self.person_count += 1

                    if self.person_count < self.max_guests:
                        self.reset_flow()
                    else:
                        self.current_step = self.Steps.END

            # case self.Steps.WALK_TO_DOOR:
            #     if self.skills_manager.execute('GoToLocation', location_name=self.door_location):
            #         self.reset_flow()

            case self.Steps.WALK_TO_DOOR:
                sleep(18)
                self.reset_flow()


            case self.Steps.END:
                if not self.flow_finished and len(self.guests_info) == self.max_guests:
                    new_guest = self.guests_info[-1]

                    for previous_guest in self.guests_info[:-1]:
                        self.skills_manager.execute(
                            'Speak',
                            text=f"Task finished"
                        )

                    self.flow_finished = True
            
