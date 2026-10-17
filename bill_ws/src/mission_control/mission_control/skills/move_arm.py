from mission_control.skills.skill import Skill
from threading import Lock
from bill_interfaces.srv import ExecuteTrajectorySrv 

class MoveArm(Skill): 

    @property
    def description(self) -> str:
        return "Move o braço B26 para posições de juntas pré-definidas."
    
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

        target_joints = kwargs.get('target_joints')
        
        if target_joints is None:
            self.get_logger().error("MoveArm: Nenhuma posição (target_joints) fornecida!")
            return True 

        self.get_logger().info(f">>> SKILL MoveArm: Enviando posições: {target_joints}")

        try:
            self.node.call_b26_trajectory(
                done_callback=self._done_callback, 
                joint_positions=target_joints
            )
            
            with self.__lock_done:
                self.__done = False
            return False

        except Exception as e:
            self.get_logger().error(f"Erro ao chamar call_b26_trajectory: {e}")
            return True

    def is_ready(self) -> bool:
        with self.__lock_done:
            return self.__done