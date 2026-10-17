from mission_control.skills.skill import Skill
from bill_interfaces.srv import GoToPersonSrv
from geometry_msgs.msg import PoseStamped

class GoToPerson(Skill):
    def __init__(self, skills_manager):
        super().__init__(skills_manager = skills_manager)
        self._description = "Calls ROS service to navigate to a person position"
        self.__done = True

    @property
    def description(self) -> str:
        return self._description
    
    def _done_callback(self, future, request) -> None:
        try:
            response: GoToPersonSrv.Response = future.result()
            was_succesful = response.success
            self.__done = True
            self.get_logger().info(f'Navigation to person position was {"successful" if was_succesful else "unsuccessful"}')
        except Exception as e:
            self.get_logger().error("Call to go_to_person service failed:" + str(e))
    
    def execute(self, reset: bool, target_pose: PoseStamped) -> bool:
        if reset:
            self.__done = False
            self.node.call_go_to_person(done_callback=self._done_callback, target_pose=target_pose)
            return False
        return self.__done
    
    def is_ready(self) -> bool:
        return self.__done