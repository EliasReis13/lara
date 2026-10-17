from threading import Lock
from mission_control.pose import Pose 
from mission_control.skills.skill import Skill

from bill_interfaces.srv import RecognizePoseSrv

class RecognizePose(Skill):
    def __init__(self, skills_manager):
        super().__init__(skills_manager=skills_manager)
        self._description = "Calls ROS recognize_pose service and follows its execution"
        self.__done = True
        self.__recognized_pose = None
        self.__recognized_pose_lock: Lock = Lock()

    @property
    def description(self) -> str:
        return self._description

    def _done_callback(self, future, request) -> None:
        try:
            response: RecognizePoseSrv.Response = future.result()
            pose_name = response.pose_name           
            image_path = response.image_path
            
            if pose_name and pose_name.lower() not in ["no detections", "unknown", "n/a", "nao_acao"]:
                self.get_logger().info(f'Skill recebeu -> Name: {pose_name}, BBox: ({response.x1}, {response.y1}, {response.x2}, {response.y2})')
                
            current_pose = Pose(
                name=pose_name, 
                image_path=image_path,
                x1=response.x1,
                y1=response.y1,
                x2=response.x2,
                y2=response.y2
            )

            self.set_recognized_pose(current_pose)
            self.__done = True
            
            if pose_name and pose_name.lower() not in ["no detections", "unknown", "n/a", "nao_acao"]:
                self.get_logger().info(f'Recognized pose -> {pose_name} (image saved at {image_path})')

        except Exception as e:
            self.get_logger().error("Call to recognize pose failed: "+str(e))

    def execute(self, reset: bool) -> bool:
        if reset:
            self.__done = False
            self.__recognized_pose = None
            self.node.call_recognize_pose(done_callback=self._done_callback) 
        return self.__done

    def is_ready(self) -> bool:
        return self.__done
    
    def get_recognized_pose(self):
        with self.__recognized_pose_lock:
            return self.__recognized_pose
        
    def set_recognized_pose(self, recognized_pose):
        with self.__recognized_pose_lock:
            self.__recognized_pose = recognized_pose