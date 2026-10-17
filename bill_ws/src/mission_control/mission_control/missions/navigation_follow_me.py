from enum import Enum, auto
import time
from mission_control.missions.mission import Mission

from mission_control.camera3dconverter.camera_3d_converter import Camera3DConverter
from mission_control.objects import ObjectBoundingBox 
from mission_control.pose import BoundingBox

from geometry_msgs.msg import PoseStamped

import threading
from mission_control.generate_pdf.save_pdf import SavePDF

class NavigationFollowMe(Mission):
    class Steps(Enum):
        READY_TO_START_TASK = auto()
        ENTERING_THE_ARENA = auto()
        GOING_TO_FIRST_WAYPOINT = auto()
        GOING_TO_SECOND_WAYPOINT = auto()
        WAIT_FOR_OPERATOR = auto()
        TRAINING_OPERATOR = auto()
        REGISTER_FACE = auto()
        REGISTER_FINISHED = auto()
        RECOGNIZE_PERSON = auto()
        RECOGNIZE_PERSON_POSITION = auto()
        CALL_OPERATOR = auto()  
        FOLLOW_OPERATOR = auto()
        FOLLOW_OPERATOR_RECOGNIZE_POSITION = auto()
        FOLLOW_OPERATOR_NAVIGATE = auto()
        GOING_BACK = auto()
        LEAVING_THE_ARENA = auto()
        END = auto()

    @property
    def required_services(self) -> list[str]:
        return ['speak', 'go_to_location', 'recognize_object_position', 'recognize_faces', 'register_face', 'recognize_pose', 'follow_person']

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.READY_TO_START_TASK
        self.mission_completed = False
        self.convert_3d = Camera3DConverter()

        self.count = 0
        self.ponto = None

        self.wait_start_time = None
        self.detected_objects = []
        self.objects_positions = []
        self.object_to_point = ObjectBoundingBox()
        self.object_position = None
        self.current_operator_bbox = None
        self.current_target_pose = None
        self.pdf_saver = SavePDF(mission_name="navigation_follow_me")

    def execute(self):
        if self.mission_completed:
            return

        match(self.current_step):
            case self.Steps.READY_TO_START_TASK:
                if self.skills_manager.execute('Speak', text='Please, open the door for me.'):
                    self.current_step = self.Steps.WAIT_FOR_OPERATOR

            case self.Steps.ENTERING_THE_ARENA:
                if self.skills_manager.execute('GoToLocation', location_name='front_door'):
                    self.current_step = self.Steps.GOING_TO_FIRST_WAYPOINT

            case self.Steps.GOING_TO_FIRST_WAYPOINT:
                if self.skills_manager.execute('Speak', text='I just enter the arena, now i am going to the first waypoint.'):
                    if self.skills_manager.execute('GoToLocation', location_name='waypoint1'):
                        self.skills_manager.execute('Speak', text='Arrived at the first waypoint')
                        self.current_step = self.Steps.GOING_TO_SECOND_WAYPOINT
            
            case self.Steps.GOING_TO_SECOND_WAYPOINT:
                if self.skills_manager.execute('Speak', text='I am going to the second waypoint.'):
                    if self.skills_manager.execute('GoToLocation', location_name='waypoint2'):
                        self.skills_manager.execute('Speak', text='Arrived at the second waypoint')
                        self.current_step = self.Steps.WAIT_FOR_OPERATOR
            
            case self.Steps.WAIT_FOR_OPERATOR:
                if self.skills_manager.execute('Speak', text='I am wait for the operator to step in front of me.'):
                    self.current_step = self.Steps.REGISTER_FINISHED

            case self.Steps.RECOGNIZE_PERSON:
                if self.skills_manager.execute('RecognizeFaces'):
                    self.recognized_faces = self.skills_manager.get_skill_object('RecognizeFaces').get_recognized_faces()

                    # guarda os valores do rosto do operador em operator_face (somente se houver faces)
                    if getattr(self, 'recognized_faces', None):
                        for idx, recognized_person in enumerate(self.recognized_faces):
                            # comparar corretamente usando lower()
                            if recognized_person.name and recognized_person.name.lower() == 'unknown':
                                self.operator_face = BoundingBox(
                                    name=recognized_person.name,
                                    x1=recognized_person.x_position,
                                    y1=recognized_person.y_position,
                                    x2=recognized_person.x_position + recognized_person.width,
                                    y2=recognized_person.y_position + recognized_person.height
                                )
                                self.current_step = self.Steps.FOLLOW_OPERATOR

            case self.Steps.TRAINING_OPERATOR:
                if self.skills_manager.execute('Speak', text='Please stand still while I learn to recognize you.'):
                    self.current_step = self.Steps.REGISTER_FACE

            case self.Steps.REGISTER_FACE:
                if self.skills_manager.execute('RegisterFace', name='operator'):
                    self.current_step = self.Steps.REGISTER_FINISHED
            
            case self.Steps.REGISTER_FINISHED:
                if self.skills_manager.execute('Speak', text='I will start to follow you.'):
                    # time.sleep(2)
                    self.current_step = self.Steps.FOLLOW_OPERATOR

            case self.Steps.CALL_OPERATOR:
                if self.skills_manager.execute('Speak', text='I can not see you, please look at me'):
                    self.current_step = self.Steps.FOLLOW_OPERATOR

            case self.Steps.FOLLOW_OPERATOR:
                if not self.skills_manager.execute('RecognizePose'):
                    return

                pose = (self.skills_manager.get_skill_object('RecognizePose').get_recognized_pose())

                if not pose: return

                if pose.name == "stop":
                    self.current_step = self.Steps.GOING_BACK
                    return

                if pose.name in ["unknown"]:
                    self.logger.info(f"[MISSION] Pessoa detectada, mas identidade desconhecida: {pose.name}")
                    # decidir se deve seguir mesmo assim ou esperar, se estiver vazio aborta o ciclo  

                if pose.name == "no detections":
                    self.logger.info("[MISSION] Nenhuma pessoa detectada.")
                    self.current_step = self.Steps.CALL_OPERATOR # tenta encontrar o operador para seguir
                    return                   

                # if pose.x1 < 0 or (pose.x1 == 0 and pose.x2 == 0):
                #     self.logger.warn("[MISSION] Pose sem bbox válida. Tentando próximo frame...")
                #     return

                # Check for zeroed bbox

                if pose.x1 == 0 and pose.y1 == 0 and pose.x2 == 0 and pose.y2 == 0:
                    self.logger.warn("[MISSION] Recebido BBOX zerado (0,0,0,0) — ignorando frame.")
                    return  
                
                self.current_operator_bbox = BoundingBox(
                    x1=int(pose.x1),
                    y1=int(pose.y1),
                    x2=int(pose.x2),
                    y2=int(pose.y2),
                    name="operator"
                )

                self.current_step = self.Steps.FOLLOW_OPERATOR_RECOGNIZE_POSITION

            case self.Steps.FOLLOW_OPERATOR_RECOGNIZE_POSITION:
                if not self.skills_manager.execute('RecognizeObjectPosition', bboxes=[self.current_operator_bbox]):
                    return 

                positions = (
                    self.skills_manager
                    .get_skill_object('RecognizeObjectPosition')
                    .get_recognized_object_positions()
                )

                if not positions:
                    self.logger.warn("[MISSION] Lista de posições vazia.")
                    self.current_step = self.Steps.FOLLOW_OPERATOR
                    return

                pos = positions[0]
                
                # Verifica se as coordenadas são válidas
                if pos.x == 0 and pos.y == 0 and pos.z == 0:
                    self.logger.warn("Posição 3D inválida (0, 0, 0)...")
                    # Decidir próximos passos
                    self.current_step = self.Steps.FOLLOW_OPERATOR
                    return
                
                pos = positions[0]

                self.current_target_pose = PoseStamped()
                self.current_target_pose.header.frame_id = 'base_footprint' 
                self.current_target_pose.header.stamp = self.skills_manager.node.get_clock().now().to_msg()
                # testar assim no bill
                # self.current_target_pose.pose.position.x = float(pos.y)
                # self.current_target_pose.pose.position.y = float(pos.z)
                # self.current_target_pose.pose.position.z = float(pos.x) 
                self.current_target_pose.pose.position.x = float(pos.x)
                self.current_target_pose.pose.position.y = -float(pos.y)
                self.current_target_pose.pose.position.z = 0.0
                self.current_target_pose.pose.orientation.w = 1.0

                self.current_step = self.Steps.FOLLOW_OPERATOR_NAVIGATE

            case self.Steps.FOLLOW_OPERATOR_NAVIGATE:
                if self.skills_manager.execute('FollowPerson', target_pose=self.current_target_pose):
                    self.current_step = self.Steps.FOLLOW_OPERATOR

            case self.Steps.GOING_BACK:
                if self.skills_manager.execute('Speak', text='I am going back to the second waypoint.'):
                    if self.skills_manager.execute('GoToLocation', location_name='waypoint2'):
                        self.skills_manager.execute('Speak', text='Arrived at the second waypoint')
                        self.current_step = self.Steps.LEAVING_THE_ARENA

            case self.Steps.LEAVING_THE_ARENA:
                if self.skills_manager.execute('Speak', text='I am now leaving the arena.'):
                    if self.skills_manager.execute('GoToLocation', location_name='back_door'):
                        self.current_step = self.Steps.END
            
            case self.Steps.END:
                self.skills_manager.execute('Speak', text='Follow me mission finished.')
                self.mission_completed = True
