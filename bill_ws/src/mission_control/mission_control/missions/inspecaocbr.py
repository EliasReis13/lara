from enum import Enum, auto
import time
from std_msgs.msg import String
from mission_control.missions.mission import Mission

# ros2 topic pub /keyboard_input std_msgs/msg/String "data: 'ESC'"


class Inspecaocbr(Mission):
    class Steps(Enum):
        START_MISSION_SPEAK = auto()
        NAVIGATE_TO_INSPECTION_POINT = auto()
        SPEAK_ARRIVED = auto()
        WAITING_EXIT_COMMAND = auto()
        SPEAK_GOING_TO_EXIT = auto()
        GO_TO_EXIT_DOOR = auto()
        END = auto()

    @property
    def required_services(self) -> list[str]:
        return ['go_to_location', 'speak']

    def __init__(self, logger, node):
        super().__init__(logger=logger, node=node)
        self.node = node
        self.current_step = self.Steps.START_MISSION_SPEAK
        self.inspection_point = 'inspection point'
        self.inspection_point_no_orientation = 'inspection point s/ orientation'
        self.exit_door = 'exit door'

        self.key_pressed = None
        self.node.create_subscription(
            String,
            '/keyboard_input',
            self.keyboard_callback,
            10
        )


    def keyboard_callback(self, msg):
        self.key_pressed = msg.data

    def execute(self):
        match(self.current_step):

            case self.Steps.START_MISSION_SPEAK:
                if self.skills_manager.execute('Speak', text='Heading to inspection area. Please wait.'):
                    time.sleep(5)
                    self.current_step = self.Steps.NAVIGATE_TO_INSPECTION_POINT

            # case self.Steps.NAVIGATE_TO_INSPECTION_POINT:
            #     if self.skills_manager.execute('GoToLocation', location_name=self.inspection_point):
            #         time.sleep(5)
            #         self.current_step = self.Steps.SPEAK_ARRIVED

            case self.Steps.NAVIGATE_TO_INSPECTION_POINT:
                if self.skills_manager.execute('GoToLocation', location_name=self.inspection_point_no_orientation):
                    time.sleep(5)
                    self.current_step = self.Steps.SPEAK_ARRIVED
                    
            case self.Steps.SPEAK_ARRIVED:
                if self.skills_manager.execute('Speak', text=f'I am ready to be inspected. When finished, press the enter key on the computer.'):
                    self.current_step = self.Steps.WAITING_EXIT_COMMAND  

            case self.Steps.WAITING_EXIT_COMMAND:
                if self.key_pressed == 'ESC':
                    self.logger.info("ESC key received. Proceeding with mission.")
                    self.current_step = self.Steps.SPEAK_GOING_TO_EXIT
                    self.key_pressed = None

            case self.Steps.SPEAK_GOING_TO_EXIT:
                if self.skills_manager.execute('Speak', text='Leaving the arena.'):
                    self.current_step = self.Steps.GO_TO_EXIT_DOOR

            case self.Steps.GO_TO_EXIT_DOOR:
                if self.skills_manager.execute('GoToLocation', location_name=self.exit_door):
                    time.sleep(10)

            case self.Steps.END:
                if self.skills_manager.execute('Speak', text='Robot inspection finished.'):
                    pass