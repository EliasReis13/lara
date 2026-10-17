from mission_control.objects import ObjectBoundingBox
from mission_control.skills.skill import Skill
from mission_control.skills.utils.empty_seat_recognition import EmptySeatRecognition
from bill_interfaces.srv import RecognizeObjectSrv
from bill_interfaces.srv import ObjectPositionSrv

from threading import Lock
from geometry_msgs.msg import Point

class RecognizeEmptySeat(Skill):

    def __init__(self, skills_manager):
        super().__init__(skills_manager=skills_manager)
        self._description = "Calls ROS recognize seat service and follows its execution"
        self.__done = True
        self.__lock_done = Lock()
        self.__recognized_empty_seats = []
        self.__recognized_empty_seats_lock: Lock = Lock()
        self.__recognized_objects_list = []
        self.__recognized_objects_list_lock: Lock = Lock()
        self.__recognized_positions_list = []
        self.__recognized_positions_list_lock: Lock = Lock()
        self.recognizer = EmptySeatRecognition()
        self.pending_seat_metadata = []

    @property
    def description(self) -> str:
        return self._description

    def check_empty_seats(self):
        recognized_objects = self.get_recognized_objects()
        seats_info = self.recognizer.check_available_seats(recognized_objects)
        return seats_info

    def _done_callback_recognize_object(self, future, request) -> None:
        try:
            response: RecognizeObjectSrv.Response = future.result()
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
            empty_seats_info = self.check_empty_seats()
            for seat_type, _, subdivisions_info in empty_seats_info:
                for _, label, is_available in subdivisions_info:
                    self.get_logger().info(f"Assento: {seat_type} | Rótulo: {label} | Livre: {is_available}")
            available_bboxes = []
            self.pending_seat_metadata = []
            for seat_type, seat_box, subdivisions_info in empty_seats_info:
                for bbox, label, is_available in subdivisions_info:
                    if is_available:
                        int_bbox = (int(bbox[0]), int(bbox[1]), int(bbox[2]), int(bbox[3]))
                        available_bboxes.append(int_bbox)
                        self.pending_seat_metadata.append({
                            'type': seat_type,
                            'label': label,
                            'bbox': int_bbox
                        })

            if not available_bboxes:
                self.get_logger().warn("Nenhum assento livre encontrado nos objetos reconhecidos.")
                self.set_recognized_empty_seats([])
                self.set_recognized_object_positions([])
                with self.__lock_done:
                    self.__done = True
                return

            self.node.call_recognize_object_position(
                done_callback=self._done_callback_recognize_object_position,
                bboxes=available_bboxes
            )
        except Exception as e:
            self.get_logger().error("Call to recognize objects failed: " + str(e))
            with self.__lock_done:
                self.__done = True

    def _done_callback_recognize_object_position(self, future, request) -> None:
        try:
            response: ObjectPositionSrv.Response = future.result()
            seats_result: list[dict] = []

            if len(response.x) > 0:
                for idx, (x, y, z) in enumerate(zip(response.x, response.y, response.z)):
                    meta = self.pending_seat_metadata[idx] if idx < len(self.pending_seat_metadata) else {}
                    point = Point(x=float(x), y=float(y), z=float(z))
                    seats_result.append({
                        'position': point,
                        'type': meta.get('type', 'chair'),
                        'label': meta.get('label', ''),
                        'bbox': meta.get('bbox', None)
                    })
                    self.__recognized_positions_list.append(point)
            else:
                self.get_logger().warn("Object position service returned no points")

            self.set_recognized_object_positions(self.__recognized_positions_list)

            with self.__lock_done:
                self.__done = True

        except Exception as e:
            self.get_logger().error("Call to object position service failed: " + str(e))
            with self.__lock_done:
                self.__done = True

    def execute(self, reset: bool) -> bool:
        if reset:
            with self.__lock_done:
                self.__done = False
            self.set_recognized_empty_seats([])
            self.set_recognized_objects([])
            self.set_recognized_object_positions([])
            self.pending_seat_metadata = []

            self.node.call_recognize_objects(done_callback=self._done_callback_recognize_object, model_name="coco.pt")

        with self.__lock_done:
            return self.__done

    def is_ready(self) -> bool:
        return self.__done

    def get_recognized_empty_seats(self):
        with self.__recognized_empty_seats_lock:
            return list(self.__recognized_empty_seats)

    def get_recognized_objects(self):
        with self.__recognized_objects_list_lock:
            return list(self.__recognized_objects_list)

    def get_recognized_object_positions(self):
        with self.__recognized_positions_list_lock:
            return list(self.__recognized_positions_list)

    def set_recognized_empty_seats(self, recognized_empty_seats):
        with self.__recognized_empty_seats_lock:
            self.__recognized_empty_seats = list(recognized_empty_seats)

    def set_recognized_objects(self, recognized_objects_list):
        with self.__recognized_objects_list_lock:
            self.__recognized_objects_list = list(recognized_objects_list)

    def set_recognized_object_positions(self, recognized_object_positions):
        with self.__recognized_positions_list_lock:
            self.__recognized_positions_list = list(recognized_object_positions)