from enum import Enum, auto
import time
from mission_control.missions.mission import Mission

class PickPlace(Mission):
    class Steps(Enum):
        START = auto()
        # mesa
        SPEAK_GOING_TO_TABLE = auto()
        GO_TO_TABLE = auto()
        SPEAK_PICKING_TABLE = auto()
        PICK_OBJECT_TABLE = auto()
        # armário
        SPEAK_GOING_TO_CABINET = auto()
        GO_TO_CABINET = auto()
        SPEAK_PICKING_CABINET = auto()
        PICK_OBJECT_CABINET = auto()
        # voltando para mesa
        SPEAK_RETURNING_TO_TABLE = auto()
        RETURN_TO_TABLE = auto()
        SPEAK_PLACING_TABLE = auto()
        PLACE_FINAL_OBJECT = auto()
        
        END = auto()

    @property
    def required_services(self) -> list[str]:
        return ['go_to_location', 'speak']

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.START
        
        # TODO adicionar posiçoes
        self.table_location = 'mesa_nav'
        self.cabinet_location = 'mesa_redonda'

    def execute(self):
        match(self.current_step):

            case self.Steps.START:
                if self.skills_manager.execute('Speak', text='Starting Pick and Place mission.'):
                    self.current_step = self.Steps.SPEAK_PICKING_TABLE

            case self.Steps.SPEAK_GOING_TO_TABLE:
                if self.skills_manager.execute('Speak', text='I am going to the computers table now.'):
                    self.current_step = self.Steps.GO_TO_TABLE

            case self.Steps.GO_TO_TABLE:
                self.logger.info(f"Navigating to {self.table_location}")
                if self.skills_manager.execute('GoToLocation', location_name=self.table_location):
                    time.sleep(1)
                    self.current_step = self.Steps.SPEAK_PICKING_TABLE

            case self.Steps.SPEAK_PICKING_TABLE:
                if self.skills_manager.execute('Speak', text='I will pick up the first object.'): # I arrived at the computers table.
                    self.current_step = self.Steps.PICK_OBJECT_TABLE

            case self.Steps.PICK_OBJECT_TABLE:
                # TODO: add subscriber do topico
                self.logger.info("TODO: Ação de pegar objeto na mesa")
                time.sleep(40) # simulando tempo
                self.current_step = self.Steps.SPEAK_GOING_TO_CABINET

            case self.Steps.SPEAK_GOING_TO_CABINET:
                if self.skills_manager.execute('Speak', text='Now I am moving to the computers table.'):
                    self.current_step = self.Steps.GO_TO_CABINET

            case self.Steps.GO_TO_CABINET:
                self.logger.info(f"Navigating to {self.mesa_nav}")
                if self.skills_manager.execute('GoToLocation', location_name=self.mesa_nav):
                    time.sleep(1)
                    self.current_step = self.Steps.SPEAK_PICKING_CABINET

            case self.Steps.SPEAK_PICKING_CABINET:
                if self.skills_manager.execute('Speak', text='I am at the computers table. Placing the object.'):
                    self.current_step = self.Steps.PICK_OBJECT_CABINET

            case self.Steps.PICK_OBJECT_CABINET:
                # TODO: add subscriber do topico
                self.logger.info("TODO: Ação de pegar objeto no armário")
                time.sleep(90)
                self.current_step = self.Steps.END

            case self.Steps.SPEAK_RETURNING_TO_TABLE:
                if self.skills_manager.execute('Speak', text='I have the objects. Returning to the computers table.'):
                    self.current_step = self.Steps.RETURN_TO_TABLE

            case self.Steps.RETURN_TO_TABLE:
                self.logger.info(f"Returning to {self.table_location}")
                if self.skills_manager.execute('GoToLocation', location_name=self.table_location):
                    time.sleep(1)
                    self.current_step = self.Steps.SPEAK_PLACING_TABLE

            case self.Steps.SPEAK_PLACING_TABLE:
                if self.skills_manager.execute('Speak', text='I am back. Placing the object on the computers table.'):
                    self.current_step = self.Steps.PLACE_FINAL_OBJECT

            case self.Steps.PLACE_FINAL_OBJECT:
                # TODO: add subscriber do topico
                self.logger.info("TODO: Ação de colocar objeto na mesa")
                time.sleep(30)
                self.current_step = self.Steps.END

            case self.Steps.END:
                if self.skills_manager.execute('Speak', text='Mission accomplished.'):
                    return True

        return False