from mission_control.skills.skill import Skill
from bill_interfaces.srv import RecognizeObjectSrv
from mission_control.face import BoundingBox 
from mission_control.objects import ObjectBoundingBox 
from threading import Lock

class RecognizeObject(Skill):
    def __init__(self, skills_manager):
        super().__init__(skills_manager=skills_manager)
        self._description = "Calls ROS recognize object service and follows its execution"
        self.__done = True
        self.__lock_done = Lock()
        self.__recognized_objects = []
        self.__recognized_objects_lock: Lock = Lock()

    @property
    def description(self) -> str:
        return self._description

    def _done_callback(self, future, request) -> None:
        try:
            response: RecognizeObjectSrv.response = future.result()
            recognized_objects = response.recognized_objects
            image_paths = response.image_paths

            currently_recognized_objects = []
            for idx, name in enumerate(recognized_objects):
                currently_recognized_objects.append(
                    ObjectBoundingBox(
                        name=name,
                        x1=response.x1[idx],
                        y1=response.y1[idx],
                        x2=response.x2[idx],
                        y2=response.y2[idx],
                        image_path=image_paths[idx] if image_paths and idx < len(image_paths) else None
                    )
                )

            self.set_recognized_objects(currently_recognized_objects)

            with self.__lock_done:
                self.__done = True

            self.get_logger().info(f'Recognized objects -> {recognized_objects}')
            self.get_logger().info(f'Recognized x1 -> {response.x1}')
            self.get_logger().info(f'Recognized y1 -> {response.y1}')
            self.get_logger().info(f'Recognized x2 -> {response.x2}')
            self.get_logger().info(f'Recognized y2 -> {response.y2}')
        except Exception as e:
            self.set_recognized_objects([])
            with self.__lock_done:
                self.__done = True
            self.get_logger().error("Call to recognize objects failed: "+str(e))


    def execute(self, reset: bool, model_name: str) -> bool:
        if reset:
            self.__done = False
            self.__recognized_objects = []
            self.node.call_recognize_objects(done_callback=self._done_callback, model_name=model_name)

        with self.__lock_done:
            return self.__done
    
    def is_ready(self) -> bool:
        return self.__done

    def get_recognized_objects(self):
        with self.__recognized_objects_lock:
            return self.__recognized_objects
    
    def set_recognized_objects(self, recognized_objects):
        with self.__recognized_objects_lock:
            self.__recognized_objects = recognized_objects.copy()
