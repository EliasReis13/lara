from mission_control.skills.skill import Skill
from bill_interfaces.srv import GoToLocationSrv

class GoToLocation(Skill):
    def __init__(self, skills_manager):
        super().__init__(skills_manager = skills_manager)
        self._description = "Calls ROS service to navigate to a named location"
        self.__done = True
        self.__success = False

    @property
    def description(self) -> str:
        return self._description
    
    def _done_callback(self, future, request) -> None:
        try:
            response: GoToLocationSrv.Response = future.result()
            was_succesful = response.success
            self.__success = bool(was_succesful)
            self.__done = True
            self.get_logger().info(f'Navigation to location was {"successful" if was_succesful else "unsuccessful"}')
        except Exception as e:
            self.__success = False
            self.__done = True
            self.get_logger().error("Call to go_to_location service failed:" + str(e))
    
    def execute(self, reset: bool, location_name: str) -> bool:
        if reset:
            self.__done = False
            self.__success = False
            self.node.call_go_to_location(done_callback = self._done_callback, location_name = location_name)
            return False
        return self.__done
    
    def is_ready(self) -> bool:
        return self.__done

    def get_last_success(self) -> bool:
        return self.__success