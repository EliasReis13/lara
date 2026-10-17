from mission_control.skills.skill import Skill
from bill_interfaces.srv import ObjectPositionSrv

from threading import Lock
from geometry_msgs.msg import Point
from functools import partial


class RecognizeObjectPosition(Skill):
    def __init__(self, skills_manager):
        super().__init__(skills_manager=skills_manager)
        self._description = "Calls ROS object position service for bounding boxes and retrieves 3D positions"
        self.__done = True
        self.__lock_done = Lock()
        self.__recognized_object_positions: list[Point] = []
        self.__recognized_object_positions_lock: Lock = Lock()

    @property
    def description(self) -> str:
        return self._description

    def _done_callback(self, future, request) -> None:
        try:
            response: ObjectPositionSrv.Response = future.result()
            points: list[Point] = []

            if len(response.x) > 0:
                # Converte todas as coordenadas recebidas em Points
                for x, y, z in zip(response.x, response.y, response.z):
                    points.append(Point(x=x, y=y, z=z))
            else:
                self.get_logger().warn("Object position service returned no points")

            # Armazena a lista de pontos
            self.set_recognized_object_positions(points)

            with self.__lock_done:
                self.__done = True

        except Exception as e:
            self.get_logger().error("Call to object position service failed: " + str(e))

    def execute(self, reset: bool, bboxes: list[tuple[int, int, int, int]] = None) -> bool:
        if reset:
            self.__done = False
            self.__recognized_object_positions = []

            if not bboxes:
                bboxes = [(0, 0, 0, 0)]

            # Chama o serviço para múltiplos bounding boxes
            self.node.call_recognize_object_position(
                done_callback=self._done_callback,
                bboxes=bboxes
            )

        with self.__lock_done:
            return self.__done
         
    def is_ready(self) -> bool:
        return self.__done

    def get_recognized_object_positions(self) -> list[Point]:
        with self.__recognized_object_positions_lock:
            # Retorna uma cópia para evitar problemas de concorrência
            return list(self.__recognized_object_positions)

    def set_recognized_object_positions(self, recognized_object_positions: list[Point]):
        with self.__recognized_object_positions_lock:
            self.__recognized_object_positions = recognized_object_positions

            
