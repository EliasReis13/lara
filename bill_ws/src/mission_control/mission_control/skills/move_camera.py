from mission_control.skills.skill import Skill
from threading import Lock

class MoveCamera(Skill): 

    @property
    def description(self) -> str:
        return "Moves the camera to a specific position based on target height."
    
    def __init__(self, skills_manager):
        super().__init__(skills_manager=skills_manager)
        self.__done = True
        self.__lock_done = Lock()

    def _done_callback(self, future, request) -> None:
        with self.__lock_done:
            self.__done = True

    def execute(self, reset: bool, *args, **kwargs) -> bool:
        if not reset:
            with self.__lock_done:
                return self.__done

        # Target height passed as parameter
        target_height = kwargs.get('target_height')
        
        if target_height == 'very_high':
            position = 4
        elif target_height == 'high':
            position = 3
        elif target_height == 'default':
            position = 2
        elif target_height == 'low':
            position = 1
        elif target_height == 'very_low':
            position = 0
        else:
            self.get_logger().error(f"MoveCamera: Invalid or missing height (target_height={target_height})! Moving to default position (DEFAULT).")
            position = 2

        self.get_logger().info(f">>> SKILL MoveCamera: Sending position (0=VERY_LOW, 1=LOW, 2=DEFAULT, 3=HIGH, 4=VERY_HIGH): {position}")

        try:
            self.node.call_set_camera_position(
                done_callback=self._done_callback, 
                position=position
            )
            
            with self.__lock_done:
                self.__done = False
            return False

        except Exception as e:
            self.get_logger().error(f"Erro ao chamar call_set_camera_position: {e}")
            return True

    def is_ready(self) -> bool:
        with self.__lock_done:
            return self.__done
