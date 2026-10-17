from threading import Lock
from mission_control.skills.skill import Skill
from bill_interfaces.srv import RecognizeRelativePositionSrv

class RecognizeRelativePosition(Skill):
    def __init__(self, skills_manager):
        super().__init__(skills_manager=skills_manager)
        self._description = "Calls ROS recognize_relative_position service and follows its execution"
        self.__done = True
        self.__lock_done = Lock()
        self.__position_text = ""
        self.__success = False
        self.__lock_data = Lock()

    @property
    def description(self) -> str:
        return self._description

    def _done_callback(self, future, request) -> None:
        try:
            response: RecognizeRelativePositionSrv.Response = future.result()
            with self.__lock_data:
                self.__position_text = response.position_text
                self.__success = response.success

            with self.__lock_done:
                self.__done = True

            self.get_logger().info(
                f"Recognize relative position result -> success: {response.success}, text: '{response.position_text}'"
            )
        except Exception as e:
            self.get_logger().error(f"Call to recognize relative position failed: {e}")
            with self.__lock_data:
                self.__position_text = "Failed to call recognize relative position service."
                self.__success = False
            with self.__lock_done:
                self.__done = True

    def execute(self, reset: bool, objects: list = None, target_name: str = "") -> bool:
        if reset:
            self.__done = False
            with self.__lock_data:
                self.__position_text = ""
                self.__success = False
            if objects is None:
                objects = []
            self.node.call_recognize_relative_position(
                done_callback=self._done_callback,
                objects=objects,
                target_name=target_name
            )

        with self.__lock_done:
            return self.__done

    def is_ready(self, *args) -> bool:
        with self.__lock_done:
            return self.__done

    def get_position_text(self) -> str:
        with self.__lock_data:
            return self.__position_text

    def is_successful(self) -> bool:
        with self.__lock_data:
            return self.__success
