from enum import Enum, auto
from time import sleep
from geometry_msgs.msg import Point
from mission_control.missions.mission import Mission

class TestPointEmptySeat(Mission):
    class Steps(Enum):
        START = 0
        RECOGNIZE_EMPTY_PLACE = auto()
        POINT_EMPTY_SEAT = auto()
        APRESENTATION = auto()
        END = auto()

    @property
    def required_services(self) -> list[str]:
        # return ['recognize_empty_seat', 'MoveArm', 'Point']
        return ['MoveArm', 'Point']

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.START
        self.recognized_empty_seats = None
        self.pointed_empty_seat = False

    def execute(self):
        match self.current_step:
            case self.Steps.START:
                self.current_step = self.Steps.RECOGNIZE_EMPTY_PLACE

            # case self.Steps.RECOGNIZE_EMPTY_PLACE:

            #     has_recognized = self.skills_manager.execute('RecognizeEmptySeat')

            #     if has_recognized:
            #         self.recognized_empty_seats = self.skills_manager.get_skill_object('RecognizeEmptySeat').get_recognized_empty_seats()
                    
            #         if self.recognized_empty_seats:
            #             self.get_logger().info(f"Detectado {len(self.recognized_empty_seats)} lugares vazios.")
                        
            #             for i, seat in enumerate(self.recognized_empty_seats):
            #                 p = seat['position']
            #                 self.get_logger().info(f"    Lugar[{i}]: X={p.x:.3f}, Y={p.y:.3f}, Z={p.z:.3f} (Frame: camera_link)")
                        
            #             self.current_step = self.Steps.POINT_EMPTY_SEAT
            #         else:
            #             self.get_logger().warn(">>>  Nenhum lugar vazio detetado pela câmara.")
            #             self.current_step = self.Steps.APRESENTATION


            # COORDENADAS FICTÍCIAS 
            case self.Steps.RECOGNIZE_EMPTY_PLACE:
                self.get_logger().info(">>> Usando coordenadas fictícias (Teste Isolado do Braço).")
                
                fake_point = Point()
                fake_point.x = 0.0  # Distância para a frente do robô
                fake_point.z = 0.0  # Altura do braço
                fake_point.y = 0.5  # esquerda

                self.recognized_empty_seats = [{'position': fake_point}]
                
                self.get_logger().info(f"Alvo Fictício gerado: X={fake_point.x}, Y={fake_point.y}, Z={fake_point.z}")
                sleep(15)
                self.current_step = self.Steps.POINT_EMPTY_SEAT


            case self.Steps.POINT_EMPTY_SEAT:
                target_point = None
                if self.recognized_empty_seats:
                    target_point = self.recognized_empty_seats[0]['position']
                            
                if target_point:
            
                    if not self.pointed_empty_seat:
                        if self.skills_manager.execute('Point', target_point=target_point):
                            self.get_logger().info(">>> Apontou com sucesso.")
                            self.pointed_empty_seat = True
                                
                    else:
                        sleep(20)
                                    
                        home_pose = [0.0, 0.0, 0.0, -2.6207, 0.0, 1.5, 0.0]
                                    
                        if self.skills_manager.execute('MoveArm', target_joints=home_pose):
                            self.current_step = self.Steps.APRESENTATION
                        else:
                            self.current_step = self.Steps.APRESENTATION

            case self.Steps.APRESENTATION:
                self.get_logger().info(">>> Teste de Apontar Concluído! O braço voltou à base.")
                self.current_step = self.Steps.END

            case self.Steps.END:
                pass