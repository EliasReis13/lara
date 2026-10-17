from enum import Enum, auto
from mission_control.skills.skill import Skill

from bill_interfaces.srv import RegisterFaceSrv

class RegisterFace(Skill):
    def __init__(self, skills_manager):
        super().__init__(skills_manager=skills_manager)
        self._description = "Calls ROS register_face service and follows its execution"
        self.__done = False
        self.step = 0

    class Steps(Enum):
        VOICE_FEEDBACK_STARTING_REGISTRATION = auto()
        CALL_REGISTRATION = auto()
        WAIT_REGISTRATION = auto()
        VOICE_FEEDBACK_FINISHED_REGISTRATION = auto()

    @property
    def description(self) -> str:
        return self._description

    def _done_callback(self, future, request) -> None:
        try:
            response: RegisterFaceSrv.response = future.result()
            was_successful = response.success
            self.__done = True
            self.get_logger().info(f'registration was sucessful' if was_successful else f'registration failed')
        except Exception as e:
            self.get_logger().error("Call to register_face service failed:"+str(e))

    def execute(self, reset: bool, name: str, voice_feedback: bool = True) -> bool:
        is_done = False
        
        if reset:
            self.__done = False
            self.step = self.Steps.VOICE_FEEDBACK_STARTING_REGISTRATION if voice_feedback else self.Steps.CALL_REGISTRATION
            self.should_reset_speak = True
        
        match(self.step):
            case self.Steps.VOICE_FEEDBACK_STARTING_REGISTRATION:
                has_spoken = self.skills_manager.execute_sub_skill('Speak', reset=self.should_reset_speak, text=f'I will register your face. Please, look at the camera.')
                self.should_reset_speak = False
                if has_spoken:
                    self.should_reset_speak = True
                    self.step = self.Steps.CALL_REGISTRATION
            
            case self.Steps.CALL_REGISTRATION:
                self.node.call_register_face(done_callback=self._done_callback, name_to_register=name)
                self.step = self.Steps.WAIT_REGISTRATION

            case self.Steps.WAIT_REGISTRATION:
                if self.__done:
                    if voice_feedback:
                        self.step = self.Steps.VOICE_FEEDBACK_FINISHED_REGISTRATION
                    else:
                        is_done = True

            #TODO: deal with failed face registration

            case self.Steps.VOICE_FEEDBACK_FINISHED_REGISTRATION:
                has_spoken = self.skills_manager.execute_sub_skill('Speak', reset=self.should_reset_speak, text=f'Face registration finished.')
                self.should_reset_speak = False
                if has_spoken:
                    is_done = True

        return is_done

    def is_ready(self) -> bool:
        return self.__done