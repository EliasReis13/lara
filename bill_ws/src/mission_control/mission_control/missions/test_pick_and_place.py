from enum import Enum, auto
from time import sleep
from mission_control.missions.mission import Mission
from geometry_msgs.msg import Pose

class TestPickAndPlace(Mission):
    class Steps(Enum):
        START = auto()
        RECOGNIZE_OBJECT = auto()
        PICK_OBJECT = auto()
        RECOGNIZE_EMPTY_PLACE = auto()
        PLACE_OBJECT = auto()
        FINISH = auto()
        IDLE = auto() 

    @property
    def required_services(self) -> list[str]:
        return [] 
    
    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.START
        self.target_pose = Pose() 

    def execute(self):
        match self.current_step:
            case self.Steps.START:
                self.get_logger().info("=== Iniciando Missão Fake de Pick and Place ===")
                sleep(8)
                self.current_step = self.Steps.RECOGNIZE_OBJECT
                
            case self.Steps.RECOGNIZE_OBJECT:
                sleep(5)
                self.get_logger().info("[Visão Fake] Objeto detectado na Mesa 1!")
                self.target_pose.position.x = -0.4
                self.target_pose.position.y = 0.3
                self.target_pose.position.z = 0.15
                self.target_pose.orientation.w = 1.0
                
                self.current_step = self.Steps.PICK_OBJECT

            case self.Steps.PICK_OBJECT:
                if self.skills_manager.execute('Pick', target_pose=self.target_pose):
                    self.get_logger().info("Braço recuou. Indo para a próxima mesa...")
                    sleep(2)
                    self.current_step = self.Steps.RECOGNIZE_EMPTY_PLACE

            case self.Steps.RECOGNIZE_EMPTY_PLACE:
                self.get_logger().info("[Visão Fake] Espaço vazio detectado na Mesa 2!")
                self.target_pose.position.x = -0.4
                self.target_pose.position.y = -0.3
                self.target_pose.position.z = 0.15
                self.target_pose.orientation.w = 1.0
                
                self.current_step = self.Steps.PLACE_OBJECT

            case self.Steps.PLACE_OBJECT:
                if self.skills_manager.execute('Place', target_pose=self.target_pose):
                    sleep(10)
                    self.current_step = self.Steps.FINISH

            case self.Steps.FINISH:
                self.get_logger().info("=== Prova Concluída com Sucesso! ===")
                self.current_step = self.Steps.IDLE 

            case self.Steps.IDLE:
                pass