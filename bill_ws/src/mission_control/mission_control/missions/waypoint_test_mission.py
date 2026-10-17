from enum import Enum, auto
import time
from mission_control.missions.mission import Mission

class WaypointTestMission(Mission):
    class Steps(Enum):
        SET_INITIAL_POSE = auto()
        START_MISSION_SPEAK = auto()
        NAVIGATE_TO_WAYPOINT = auto()
        SPEAK_WAYPOINT_ARRIVED = auto()
        END = auto()

    @property
    def required_services(self) -> list[str]:
        return ['go_to_location', 'speak']

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.current_step = self.Steps.START_MISSION_SPEAK
        self.waypoints = ['waypoint1', 'waypoint2']
        self.current_waypoint_index = 0

    def execute(self):
        match(self.current_step):

            case self.Steps.START_MISSION_SPEAK:
                if self.skills_manager.execute('Speak', text='Starting waypoint navigation test mission.'):
                    self.current_step = self.Steps.NAVIGATE_TO_WAYPOINT
            
            case self.Steps.NAVIGATE_TO_WAYPOINT:                                                                                                                        
                if self.current_waypoint_index < len(self.waypoints):
                    location_name = self.waypoints[self.current_waypoint_index]
                    if self.skills_manager.execute('GoToLocation', location_name=location_name):
                        self.current_step = self.Steps.SPEAK_WAYPOINT_ARRIVED                                                                                                                                                                                                                       
                else:
                    self.current_step = self.Steps.END
            
            case self.Steps.SPEAK_WAYPOINT_ARRIVED:
                location_name = self.waypoints[self.current_waypoint_index]
                if self.skills_manager.execute('Speak', text=f'Arrived at {location_name}.'):
                    time.sleep(15)
                    self.current_waypoint_index += 1
                    self.current_step = self.Steps.NAVIGATE_TO_WAYPOINT

            case self.Steps.END:
                if self.skills_manager.execute('Speak', text='Waypoint mission finished.'):
                    pass