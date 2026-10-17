#!/usr/bin/env python3
from functools import partial
import rclpy
from rclpy.node import Node
from bill_interfaces.srv import RegisterFaceSrv

class RegisterFaceTestNode(Node):
    def __init__(self):
        super().__init__('register_face_test')
        self.client = self.create_client(RegisterFaceSrv, 'register_face')

        while not self.client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info('Waiting register_face service to be available...')

        self.call_register_face("gabrielle")
        

    def call_register_face(self, name_to_register):
        request = RegisterFaceSrv.Request()
        request.name = name_to_register
        self.get_logger().info(f'Calling name_to_register: "{name_to_register}"')
        future = self.client.call_async(request)
        future.add_done_callback(partial(self.register_face_service_done_callback,request=request))


    def register_face_service_done_callback(self, future, request):
        try:
            response=future.result()
            was_successful = response.success
            self.get_logger().info(f'registration was sucessful' if was_successful else f'registration failed')
        except Exception as e:
            self.get_logger().error("Call to register_face service failed:"+str(e))


def main(args=None):
    rclpy.init(args=args)
    node = RegisterFaceTestNode()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()
