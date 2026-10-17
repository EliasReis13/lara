from enum import Enum, auto
from mission_control.missions.mission import Mission

# from mission_control.camera3dconverter.camera_3d_converter import Camera3DConverter
# from mission_control.objects import ObjectBoundingBox 
from mission_control.pose import BoundingBox

from geometry_msgs.msg import PoseStamped, Point

class TestGoToPerson(Mission):
    class Steps(Enum):
        START = 0
        SAY_SEARCHING = auto()
        RECOGNIZE_POSE = auto()
        RECOGNIZE_POSITION = auto()
        SAY_FOUND = auto()
        GO_TO_PERSON = auto()
        SUCCESS = auto()

    @property
    def required_services(self):
        return ['speak', 'recognize_pose', 'recognize_object_position', 'go_to_person']

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.START
        self.target_pose = None
        self.current_operator_bbox = None 
    
    def execute(self):
        match(self.current_step):
            case self.Steps.START:
                has_spoken = self.skills_manager.execute('Speak', text='Starting go to person test.')
                if has_spoken:
                    self.current_step = self.Steps.SAY_SEARCHING

            case self.Steps.SAY_SEARCHING:
                has_spoken = self.skills_manager.execute('Speak', text='Please, wave at me.')
                if has_spoken:
                    self.current_step = self.Steps.RECOGNIZE_POSE

            case self.Steps.RECOGNIZE_POSE:
                has_recognized = self.skills_manager.execute('RecognizePose')
                if has_recognized:
                    # Recupera o nome da pose detectada pela skill
                    pose = self.skills_manager.get_skill_object('RecognizePose').get_recognized_pose()
                    
                    if not pose:
                        return

                    if pose.name == "stop": # TODO: colocar a pose de waving no banco de dados
                        self.get_logger().info("Pose 'waving' detected. Proceeding to recognize position.")

                        if pose.x1 == 0 and pose.y1 == 0 and pose.x2 == 0 and pose.y2 == 0:
                            self.get_logger().info("Invalid bounding box coordinates. Cannot proceed.")
                            return

                        self.current_operator_bbox = BoundingBox(x1= int(pose.x1), y1= int(pose.y1), x2= int(pose.x2), y2= int(pose.y2), name="operator")

                        self.current_step = self.Steps.RECOGNIZE_POSITION
                else:
                    pass  # Aguarda próxima tentativa (pose_estimation já loga a pose detectada)

            case self.Steps.RECOGNIZE_POSITION:
                if not self.skills_manager.execute('RecognizeObjectPosition', bboxes=[self.current_operator_bbox]):
                    return 

                positions = (
                    self.skills_manager
                    .get_skill_object('RecognizeObjectPosition')
                    .get_recognized_object_positions()
                )

                if not positions:
                    self.logger.warn("Lista de posições vazia. Tentando achar a pose novamente.")
                    self.current_step = self.Steps.RECOGNIZE_POSE
                    return

                pos = positions[0]
                
                # Verifica se as coordenadas retornadas são válidas
                if pos.x == 0 and pos.y == 0 and pos.z == 0:
                    self.logger.warn("Posição 3D inválida (0, 0, 0)...")
                    self.current_step = self.Steps.RECOGNIZE_POSE
                    return
                
                self.target_pose = PoseStamped()
                self.target_pose.header.frame_id = 'base_footprint' 
                self.target_pose.header.stamp = self.skills_manager.node.get_clock().now().to_msg()
                
                self.target_pose.pose.position.x = float(pos.x)    # pos.x = z_cam (depth) → robot forward
                self.target_pose.pose.position.y = -float(pos.y)   # pos.y = x_cam (right) → negate → robot left
                self.target_pose.pose.position.z = 0.0              # 2D navigation
                self.target_pose.pose.orientation.w = 1.0

                self.current_step = self.Steps.SAY_FOUND

            case self.Steps.SAY_FOUND:
                has_spoken = self.skills_manager.execute('Speak', text='I see you! I am coming.')
                if has_spoken:
                    self.current_step = self.Steps.GO_TO_PERSON

            case self.Steps.GO_TO_PERSON:
                has_arrived = self.skills_manager.execute('GoToPerson', target_pose=self.target_pose)
                if has_arrived:
                    self.current_step = self.Steps.SUCCESS
            
            case self.Steps.SUCCESS:
                has_spoken = self.skills_manager.execute('Speak', text='I have arrived at your location.')
                if has_spoken:
                    exit(0)