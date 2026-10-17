from enum import Enum, auto
import time
import os
from mission_control.missions.mission import Mission

class SpinTestMission(Mission):
    class Steps(Enum):
        START = auto()
        SPIN = auto()
        END = auto()
    
    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.START
    
    def execute(self):
        match(self.current_step):
            case self.Steps.START:
                if self.skills_manager.execute('Speak', text='Starting spin test mission.'):
                    self.current_step = self.Steps.SPIN
            
            case self.Steps.SPIN:
                time.sleep(5)
                if self.skills_manager.execute('Spin', degrees=180.0):
                    self.current_step = self.Steps.END
                    
            case self.Steps.END:
                if self.skills_manager.execute('Speak', text='Spin mission finished.'):
                    pass