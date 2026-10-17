from geometry_msgs.msg._pose_stamped import PoseStamped
from mission_control.skills.skill import Skill
from bill_interfaces.srv import FollowPersonSrv

class FollowPerson(Skill):
    def __init__(self, skills_manager):
        super().__init__(skills_manager = skills_manager)
        self._description = "Calls ROS service to follow the operator"
        self.__done = True

    @property
    def description(self) -> str:
        return self._description
    
    def _done_callback(self, future, request) -> None:
        try:
            response: FollowPersonSrv.Response = future.result()
            was_succesful = response.success
            self.__done = True
            self.get_logger().info(f'Following operator was {"successful" if was_succesful else "unsuccesful"}')
        except Exception as e:
            self.get_logger().error("Call to follow_person service failed" + str(e))

    def execute(self, reset: bool, target_pose: PoseStamped) -> bool:
        if reset:
            self.__done = False
            self.node.call_follow_person(done_callback = self._done_callback, target_pose = target_pose)
            return False
        return self.__done
    
    def is_ready(self) -> bool:
        return self.__done