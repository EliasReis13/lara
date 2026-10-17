import re
import threading
from functools import partial
from importlib import import_module

import rclpy
from action_msgs.srv import CancelGoal
from bill_interfaces.srv import (
    ExecuteSpinSrv,
    ExecuteTrajectorySrv,
    FollowPersonSrv,
    GoToLocationSrv,
    GoToPersonSrv,
    HearSrv,
    ObjectPositionSrv,
    RecognizeDemographicsSrv,
    RecognizeFacesSrv,
    RecognizeObjectSrv,
    RecognizePoseSrv,
    RegisterFaceSrv,
    SetMotorPositionSrv,
    SpeakSrv,
    RecognizeRelativePositionSrv,
)
from bill_interfaces.msg import BoundingBox
from geometry_msgs.msg import Twist
from geometry_msgs.msg._pose_stamped import PoseStamped
from rclpy.callback_groups import MutuallyExclusiveCallbackGroup, ReentrantCallbackGroup
from rclpy.executors import MultiThreadedExecutor
from rclpy.node import Node

from std_msgs.msg import String

from mission_control.missions.lara_support import LARA_STATUS_TOPIC
from mission_control.missions.mission import Mission

from bill_interfaces.srv import (
    HearSrv, RegisterFaceSrv, RecognizeFacesSrv, SpeakSrv, 
    RecognizeObjectSrv, ExecuteSpinSrv, 
    ObjectPositionSrv, ExecuteTrajectorySrv, GoToLocationSrv, RecognizeDemographicsSrv,
    RecognizePoseSrv, FollowPersonSrv, GoToPersonSrv, SetMotorPositionSrv,
)

class MissionControlNode(Node):

    NODE_HZ = 1000

    def __init__(self):
        super().__init__("mission_control")

        self.declare_parameter("mission", "PeopleRecognition")
        self.declare_parameter("num_threads", 4)
        mission_name = self.get_parameter("mission").get_parameter_value().string_value
        self.get_logger().info(f"Attempting to load mission: {mission_name}")

        # Publisher de telemetria LARA (usado pelo LaraMixin das missões GPSR).
        self._lara_status_pub = self.create_publisher(String, LARA_STATUS_TOPIC, 10)

        try:
            mission_file_name = re.sub(r"(?<!^)(?=[A-Z])", "_", mission_name).lower()
            mission_module = import_module(f"mission_control.missions.{mission_file_name}")
            mission_class = getattr(mission_module, mission_name)
            self.__mission: Mission = mission_class(logger=self.get_logger(), node=self)
        except (ImportError, AttributeError, ModuleNotFoundError) as e:
            self.get_logger().error(f"Failed to load mission '{mission_name}'. Make sure the class name and file name are correct.")
            self.get_logger().error(f"Error details: {e}")
            self.destroy_node()
            rclpy.shutdown()
            return

        self._service_cb_group = ReentrantCallbackGroup()
        self._timer_cb_group = MutuallyExclusiveCallbackGroup()
        self._audio_cb_group = MutuallyExclusiveCallbackGroup()

        self.all_clients = {
            "register_face": self.create_client(RegisterFaceSrv, "register_face", callback_group=self._service_cb_group),
            "recognize_faces": self.create_client(RecognizeFacesSrv, "recognize_faces", callback_group=self._service_cb_group),
            "hear": self.create_client(HearSrv, "hear", callback_group=self._audio_cb_group),
            "speak": self.create_client(SpeakSrv, "speak", callback_group=self._audio_cb_group),
            "recognize_object": self.create_client(RecognizeObjectSrv, "recognize_object", callback_group=self._service_cb_group),
            "recognize_object_position": self.create_client(ObjectPositionSrv, "recognize_object_position", callback_group=self._service_cb_group),
            "execute_trajectory": self.create_client(ExecuteTrajectorySrv, "execute_trajectory", callback_group=self._service_cb_group),
            "spin": self.create_client(ExecuteSpinSrv, "spin", callback_group=self._service_cb_group),
            "go_to_location": self.create_client(GoToLocationSrv, "go_to_location", callback_group=self._service_cb_group),
            "recognize_pose": self.create_client(RecognizePoseSrv, "recognize_pose", callback_group=self._service_cb_group),
            "follow_person": self.create_client(FollowPersonSrv, "follow_person", callback_group=self._service_cb_group),
            "go_to_person": self.create_client(GoToPersonSrv, "go_to_person", callback_group=self._service_cb_group),
            "facial_classification": self.create_client(RecognizeDemographicsSrv, "recognize_demographics", callback_group=self._service_cb_group),
            "execute_b26_trajectory": self.create_client(ExecuteTrajectorySrv, "execute_b26_trajectory", callback_group=self._service_cb_group),
            "set_camera_position": self.create_client(SetMotorPositionSrv, "set_camera_position", callback_group=self._service_cb_group),
            "recognize_relative_position": self.create_client(RecognizeRelativePositionSrv, "recognize_relative_position", callback_group=self._service_cb_group),
        }

        threading.Thread(target=self._async_startup, daemon=True).start()

        self.get_logger().info(f"Mission Control Node has started with mission: '{mission_name}'")

    def _async_startup(self):
        self._wait_for_required_services()

        self.create_timer(timer_period_sec=1.0 / self.NODE_HZ, callback=self.__mission.execute, callback_group=self._timer_cb_group)

        self.cmd_vel_pub = self.create_publisher(Twist, "/cmd_vel", 10)
        self.cancel_nav_client = self.create_client(CancelGoal, "/navigate_to_pose/_action/cancel_goal")

        self.get_logger().info("Serviços encontrados! O loop da missão foi iniciado.")

    def _wait_for_required_services(self):
        required_services = self.__mission.required_services
        self.get_logger().info(f"Mission '{self.__mission.__class__.__name__}' requires services: {required_services}")

        for service_name in required_services:
            client = self.all_clients.get(service_name)
            if client is None:
                self.get_logger().warn(f"Service '{service_name}' is required by the mission but not defined in MissionControlNode.")
                continue

            while not client.wait_for_service(timeout_sec=1.0):
                self.get_logger().info(f'Waiting for required service "{service_name}" to be available...')

        self.get_logger().info("All required services for this mission are available.")

    @property
    def _client_register(self):
        return self.all_clients["register_face"]

    @property
    def _client_recognize(self):
        return self.all_clients["recognize_faces"]

    @property
    def _client_hear(self):
        return self.all_clients["hear"]

    @property
    def _client_speak(self):
        return self.all_clients["speak"]

    @property
    def _client_recognize_object(self):
        return self.all_clients["recognize_object"]

    @property
    def _client_recognize_empty_seat(self):
        return self.all_clients["recognize_empty_seat"]

    @property
    def _client_recognize_object_position(self):
        return self.all_clients["recognize_object_position"]

    @property
    def _client_point(self):
        return self.all_clients["execute_trajectory"]

    @property
    def _client_spin(self):
        return self.all_clients["spin"]

    @property
    def _client_go_to_location(self):
        return self.all_clients["go_to_location"]

    @property
    def _client_init_pose(self):
        return self.all_clients["init_pose"]

    @property
    def _client_recognize_pose(self):
        return self.all_clients["recognize_pose"]

    @property
    def _client_recognize_relative_position(self):
        return self.all_clients["recognize_relative_position"]

    @property
    def _client_person_follow(self):
        return self.all_clients["follow_person"]

    @property
    def _client_go_to_person(self):
        return self.all_clients["go_to_person"]

    @property
    def _client_facial_classification(self):
        return self.all_clients["facial_classification"]

    def call_register_face(self, done_callback, name_to_register: str):
        request = RegisterFaceSrv.Request()
        request.name = name_to_register
        self.get_logger().info(f'Calling name_to_register: "{name_to_register}"')
        future = self._client_register.call_async(request)
        future.add_done_callback(partial(done_callback, request=request))

    def call_recognize_faces(self, done_callback):
        request = RecognizeFacesSrv.Request()
        self.get_logger().info("Calling recognize faces")
        future = self._client_recognize.call_async(request)
        future.add_done_callback(partial(done_callback, request=request))

    def call_hear(self, done_callback, request):
        if not self._client_hear.service_is_ready():
            self.get_logger().warn("Hear service not yet available, request may fail")
        future = self._client_hear.call_async(request)
        future.add_done_callback(lambda future: done_callback(future, request))

    def call_speak(self, done_callback, text_to_speak: str):
        request = SpeakSrv.Request()
        request.text_to_speak = text_to_speak
        self.get_logger().info(f'Calling speak: "{text_to_speak}"')
        future = self._client_speak.call_async(request)
        future.add_done_callback(partial(done_callback, request=request))

    def call_recognize_objects(self, done_callback, model_name: str):
        request = RecognizeObjectSrv.Request()
        request.model_name = model_name
        self.get_logger().info("Calling recognize object")
        future = self._client_recognize_object.call_async(request)
        future.add_done_callback(partial(done_callback, request=request))

    def call_spin(self, done_callback, degrees: float):
        request = ExecuteSpinSrv.Request()
        request.degrees = degrees
        self.get_logger().info(f"Calling spin with {degrees} degrees")
        future = self._client_spin.call_async(request)
        future.add_done_callback(partial(done_callback, request=request))

    def call_recognize_object_position(self, done_callback, bboxes: list):
        request = ObjectPositionSrv.Request()
        request.x1 = []
        request.y1 = []
        request.x2 = []
        request.y2 = []

        for item in bboxes:
            if hasattr(item, "x1"):
                request.x1.append(int(item.x1))
                request.y1.append(int(item.y1))
                request.x2.append(int(item.x2))
                request.y2.append(int(item.y2))

            elif isinstance(item, (list, tuple)):
                request.x1.append(int(item[0]))
                request.y1.append(int(item[1]))
                request.x2.append(int(item[2]))
                request.y2.append(int(item[3]))

        self.get_logger().info(f"Calling object position with {len(bboxes)} items")
        future = self._client_recognize_object_position.call_async(request)
        future.add_done_callback(partial(done_callback, request=request))

    def call_manipulation_trajectory(self, done_callback, joint_positions: list[float]):
        request = ExecuteTrajectorySrv.Request()
        request.joint_positions = joint_positions
        self.get_logger().info(f"Calling manipulation to execute trajectory: {joint_positions}")
        future = self._client_point.call_async(request)
        future.add_done_callback(partial(done_callback, request=request))

    def call_b26_trajectory(self, done_callback, joint_positions):
        client = self.all_clients["execute_b26_trajectory"]
        if not client.service_is_ready():
            self.get_logger().warn("B26 trajectory service not yet available, request may fail")

        request = ExecuteTrajectorySrv.Request()
        request.joint_positions = joint_positions

        future = client.call_async(request)
        future.add_done_callback(lambda future: done_callback(future, request))

    def call_go_to_location(self, done_callback, location_name: str):
        request = GoToLocationSrv.Request()
        request.location_name = location_name
        self.get_logger().info(f'Calling go to location: "{location_name}"')
        future = self._client_go_to_location.call_async(request)
        future.add_done_callback(partial(done_callback, request=request))

    def call_register_pose(self, done_callback):
        request = RecognizePoseSrv.Request()
        self.get_logger().debug("calling recognize pose")
        future = self._client_recognize_pose.call_async(request)
        future.add_done_callback(partial(done_callback, request=request))

    def call_recognize_pose(self, done_callback):
        request = RecognizePoseSrv.Request()
        self.get_logger().debug("Calling recognize pose")
        future = self._client_recognize_pose.call_async(request)
        future.add_done_callback(partial(done_callback, request=request))

    def call_follow_person(self, done_callback, target_pose: PoseStamped):
        request = FollowPersonSrv.Request()
        request.target_pose = target_pose  # está pegando dentro da interface do serviço
        self.get_logger().info(f"Calling follow person to pose {target_pose}")
        future = self._client_person_follow.call_async(request)
        future.add_done_callback(partial(done_callback, request=request))

    def call_go_to_person(self, done_callback, target_pose: PoseStamped):
        request = GoToPersonSrv.Request()
        request.target_pose = target_pose
        self.get_logger().info(f"Calling go to person to pose {target_pose}")
        future = self._client_go_to_person.call_async(request)
        future.add_done_callback(partial(done_callback, request=request))

    def call_facial_classification(self, done_callback):
        """
        Chama o serviço de classificação demográfica (Raça, Gênero, Idade).
        Baseado no script predict_bbox.py integrado ao ROS.
        """
        request = RecognizeDemographicsSrv.Request()
        self.get_logger().info("Calling facial classification (FairFace)...")

        # Verifica de forma não-bloqueante se o serviço está disponível
        if not self._client_facial_classification.service_is_ready():
            self.get_logger().warn("Serviço de classificação facial não disponível ainda, request pode falhar")

        future = self._client_facial_classification.call_async(request)
        future.add_done_callback(partial(done_callback, request=request))

    def call_recognize_relative_position(self, done_callback, objects: list, target_name: str = ""):
        request = RecognizeRelativePositionSrv.Request()
        request.target_name = target_name
        request.objects = []

        for item in objects:
            bbox = BoundingBox()
            if hasattr(item, "name") and item.name is not None:
                bbox.name = str(item.name)
            else:
                bbox.name = "unknown"

            # Check for Face object (x_position, y_position, width, height)
            if hasattr(item, "x_position") and hasattr(item, "width"):
                bbox.x1 = int(item.x_position)
                bbox.y1 = int(item.y_position)
                bbox.x2 = int(item.x_position + item.width)
                bbox.y2 = int(item.y_position + item.height)
            # Check for ObjectBoundingBox / BoundingBox (x1, y1, x2, y2)
            elif hasattr(item, "x1"):
                bbox.x1 = int(item.x1)
                bbox.y1 = int(item.y1)
                bbox.x2 = int(item.x2)
                bbox.y2 = int(item.y2)
            elif isinstance(item, (list, tuple)) and len(item) >= 4:
                bbox.x1 = int(item[0])
                bbox.y1 = int(item[1])
                bbox.x2 = int(item[2])
                bbox.y2 = int(item[3])

            if hasattr(item, "image_path") and item.image_path:
                bbox.image_path = str(item.image_path)
            else:
                bbox.image_path = ""

            request.objects.append(bbox)

        self.get_logger().info(f"Calling recognize_relative_position with {len(objects)} objects for target '{target_name}'")
        future = self._client_recognize_relative_position.call_async(request)
        future.add_done_callback(partial(done_callback, request=request))

    def stop_robot(self):
        self.get_logger().warn("Publishing STOP command to /cmd_vel!")
        twist = Twist()
        twist.linear.x = 0.0
        twist.linear.y = 0.0
        twist.linear.z = 0.0
        twist.angular.x = 0.0
        twist.angular.y = 0.0
        twist.angular.z = 0.0
        self.cmd_vel_pub.publish(twist)

        self.get_logger().warn("Canceling Nav2 goals!")
        if self.cancel_nav_client.wait_for_service(timeout_sec=0.1):
            req = CancelGoal.Request()
            self.cancel_nav_client.call_async(req)
        else:
            self.get_logger().warn("Nav2 CancelGoal service not available.")


    def call_set_camera_position(self, done_callback, position: int):
        request = SetMotorPositionSrv.Request()
        request.position = position
        self.get_logger().info(f'Calling set camera position: {position}')
        client = self.all_clients['set_camera_position']
        
        if not client.wait_for_service(timeout_sec=1.0):
            self.get_logger().error('Service set_camera_position not available')
            return
            
        future = client.call_async(request)
        future.add_done_callback(partial(done_callback, request=request))


def main(args=None):
    rclpy.init(args=args)
    node = MissionControlNode()
    if rclpy.ok():
        num_threads = node.get_parameter("num_threads").get_parameter_value().integer_value
        executor = MultiThreadedExecutor(num_threads=num_threads)
        executor.add_node(node)
        try:
            executor.spin()
        finally:
            executor.shutdown()
            node.destroy_node()
            rclpy.shutdown()


if __name__ == "__main__":
    main()
