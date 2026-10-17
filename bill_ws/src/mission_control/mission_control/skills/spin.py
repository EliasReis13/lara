from mission_control.skills.skill import Skill
from bill_interfaces.srv import ExecuteSpinSrv

class Spin(Skill):
    def __init__(self, skills_manager):
        super().__init__(skills_manager = skills_manager)
        self._description = "Calls ROS spin service to rotate the robot"
        self.__done = True

    @property
    def description(self) -> str:
        return self._description
    
    def _done_callback(self, future, request) -> None:
        try:
            response: ExecuteSpinSrv.Response = future.result()
            was_succesful = response.success
            self.__done = True
            self.get_logger().info(f'Spin action was {"succesful" if was_succesful else "unsuccesful"}')
        except Exception as e:
            self.get_logger().error(f"Call to spinn service failed: {e}")
    
    def execute(self, reset: bool, degrees: float) -> bool:
        if reset:
            self.__done = False
            self.node.call_spin(done_callback = self._done_callback, degrees = degrees)
            return False
        return self.__done

    def is_ready(self) -> bool:
        return self.__done