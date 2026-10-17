import time
from enum import Enum, auto
from mission_control.missions.mission import Mission
from mission_control.generate_pdf.save_pdf import SavePDF


class TestEmptySeatSkill(Mission):
    class Steps(Enum):
        START = 0
        RECOGNIZE_EMPTY_PLACE = auto()
        END = auto()

    @property
    def required_services(self) -> list[str]:
        return ['recognize_object_position', 'recognize_object']
    
    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)

        self.pdf_saver = SavePDF(mission_name="TestEmptySeatSkill")
        self.flow_finished = False
        self.reset_flow()

        self.logger = self.skills_manager.logger
        self.get_logger = lambda: self.logger

    def reset_flow(self):
        self.recognized_empty_seats = None
        self.current_step = self.Steps.START

    def execute(self):
        match self.current_step:
            case self.Steps.START:
                time.sleep(2.0)  # Aguarda um momento antes de iniciar a execução da skill
                self.current_step = self.Steps.RECOGNIZE_EMPTY_PLACE

            case self.Steps.RECOGNIZE_EMPTY_PLACE:
                has_recognized = self.skills_manager.execute('RecognizeEmptySeat')

                if has_recognized:
                    self.recognized_empty_seats = self.skills_manager.get_skill_object('RecognizeEmptySeat').get_recognized_object_positions()
                    if self.recognized_empty_seats:
                        self.get_logger().info(f"Detectado {len(self.recognized_empty_seats)} lugares vazios.")
                        
                    else:
                        self.get_logger().warn("Nenhum lugar vazio detectado pela camera.")
                        self.skills_manager.execute('Speak', text="Sorry. Unfortunately, I didn't find an empty seat. Please, keep standing")
                    self.current_step = self.Steps.END

            case self.Steps.END:
                self.flow_finished = True

            
