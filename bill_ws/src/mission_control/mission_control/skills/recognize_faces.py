from threading import Lock
from mission_control.face import Face
from mission_control.skills.skill import Skill

from bill_interfaces.srv import RecognizeFacesSrv

class RecognizeFaces(Skill):
    def __init__(self, skills_manager):
        super().__init__(skills_manager=skills_manager)
        self._description = "Calls ROS recognize_faces service and follows its execution"
        self.__done = True
        self.__recognized_faces = []
        self.__recognized_faces_lock: Lock = Lock()

    @property
    def description(self) -> str:
        return self._description

    def _done_callback(self, future, request) -> None:
        try:
            response: RecognizeFacesSrv.response = future.result()
            recognized_names = response.recognized_names
            image_paths = response.image_paths

            currently_recognized_faces = []
            for idx, name in enumerate(recognized_names):
                currently_recognized_faces.append(
                    Face(
                        name=name,
                        x_position=response.x_positions[idx],
                        y_position=response.y_positions[idx],
                        width=response.widths[idx],
                        height=response.heights[idx],
                        image_path=image_paths[idx] if image_paths and idx < len(image_paths) else None
                    )
                )

            self.set_recognized_faces(currently_recognized_faces)

            self.__done = True

            self.get_logger().info(f'Recognized faces -> {recognized_names}')

            self.get_logger().info(f'Recognized faces -> {recognized_names}')
            self.get_logger().info(f'Recognized x positions -> {response.x_positions}')
            self.get_logger().info(f'Recognized y positions -> {response.y_positions}')
            self.get_logger().info(f'Recognized widths -> {response.widths}')
            self.get_logger().info(f'Recognized heights -> {response.heights}')
        except Exception as e:
            self.set_recognized_faces([])
            self.__done = True
            self.get_logger().error("Call to recognize faces failed: "+str(e))

    def execute(self, reset: bool) -> bool:
        if reset:
            self.__done = False
            self.__recognized_faces = []
            self.node.call_recognize_faces(done_callback=self._done_callback)
        return self.__done

    def is_ready(self) -> bool:
        return self.__done
    
    def get_recognized_faces(self):
        with self.__recognized_faces_lock:
            return self.__recognized_faces
        
    def set_recognized_faces(self, recognized_faces):
        with self.__recognized_faces_lock:
            self.__recognized_faces = recognized_faces.copy()