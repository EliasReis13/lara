from enum import Enum, auto
import time
from mission_control.missions.mission import Mission

class Inspecao(Mission):
    class Steps(Enum):
        START_MISSION_SPEAK = auto()
        NAVIGATE_TO_INSPECTION_POINT = auto()
        SPEAK_ARRIVED = auto()
        HEAR_INSPECTION_DONE = auto()
        SPEAK_GOING_TO_EXIT = auto()
        GO_TO_EXIT_DOOR = auto()
        END = auto()

    @property
    def required_services(self) -> list[str]:
        return ['go_to_location', 'speak', 'hear']

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.START_MISSION_SPEAK
        self.inspection_point = 'waypointB'
        self.exit_door = 'exit door'

    def execute(self):
        match(self.current_step):

            case self.Steps.START_MISSION_SPEAK:
                if self.skills_manager.execute('Speak', text='Starting inspection.'):
                    self.current_step = self.Steps.NAVIGATE_TO_INSPECTION_POINT

            case self.Steps.NAVIGATE_TO_INSPECTION_POINT:
                if self.skills_manager.execute('GoToLocation', 'waypointC'):
                    if self.skills_manager.execute('GoToLocation', location_name=self.inspection_point):
                        time.sleep(10)
                        self.current_step = self.Steps.SPEAK_ARRIVED
                    
            case self.Steps.SPEAK_ARRIVED:
                if self.skills_manager.execute('Speak', text=f'Ready to be inspected. Please proceed with the inspection and say "done" when finished.'):
                    self.current_step = self.Steps.HEAR_INSPECTION_DONE

            case self.Steps.HEAR_INSPECTION_DONE:
                if self.skills_manager.execute('Hear', expected_phrase='done'):
                    self.current_step = self.Steps.SPEAK_GOING_TO_EXIT        

            case self.Steps.SPEAK_GOING_TO_EXIT:
                if self.skills_manager.execute('Speak', text='Leaving the arena.'):
                    self.current_step = self.Steps.GO_TO_EXIT_DOOR

            case self.Steps.GO_TO_EXIT_DOOR:
                if self.skills_manager.execute('GoToLocation', location_name=self.exit_door):
                    time.sleep(10)

            case self.Steps.END:
                if self.skills_manager.execute('Speak', text='Inspection finished.'):
                    pass