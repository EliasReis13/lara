from mission_control.skills.skill import Skill
from rclpy.action import ActionClient
from arm_mtc.action import MtcTask
from geometry_msgs.msg import Pose

class Pick(Skill):
    def __init__(self, skills_manager):
        super().__init__(skills_manager=skills_manager)
        self._description = "Executa a ação de pegar um objeto na pose especificada"
        self.__done = True
        
        # Cliente da Action
        self.action_client = ActionClient(self.node, MtcTask, '/do_pick')

    @property
    def description(self) -> str:
        return self._description
    
    def execute(self, reset: bool, target_pose: Pose) -> bool:
        if reset:
            self.__done = False
            
            if not self.action_client.wait_for_server(timeout_sec=2.0):
                self.get_logger().error("Action Server /do_pick offline!")
                self.__done = True
                return True
                
            goal_msg = MtcTask.Goal()
            goal_msg.target_pose = target_pose
            
            future = self.action_client.send_goal_async(goal_msg)
            future.add_done_callback(self._goal_response_callback)
            return False
            
        return self.__done

    def _goal_response_callback(self, future):
        goal_handle = future.result()
        if not goal_handle.accepted:
            self.get_logger().error("O C++ recusou o Pick!")
            self.__done = True
            return
            
        self.get_logger().info("Pick aceito! O braço está se movendo...")
        result_future = goal_handle.get_result_async()
        result_future.add_done_callback(self._get_result_callback)

    def _get_result_callback(self, future):
        result = future.result().result
        if result.success:
            self.get_logger().info("Pick concluído com sucesso!")
        else:
            self.get_logger().error(f"Falha no Pick: {result.message}")
        self.__done = True
    
    def is_ready(self) -> bool:
        return self.__done