#!/usr/bin/env python3

import rclpy
from rclpy.node import Node
from rclpy.executors import MultiThreadedExecutor

from bill_interfaces.srv import RecognizeRelativePositionSrv
from bill_interfaces.msg import BoundingBox


class RecognizeRelativePositionNode(Node):
    """
    ROS 2 Service Node to calculate and return the relative horizontal position
    of detected objects or people (e.g. left, middle, right, or ordinal order from left to right).
    """

    IMAGE_WIDTH = 640

    def __init__(self):
        super().__init__('recognize_relative_position_node')

        self.srv = self.create_service(
            RecognizeRelativePositionSrv,
            'recognize_relative_position',
            self.handle_relative_position
        )

        self.get_logger().info("Recognize Relative Position Service server is ready.")

    def handle_relative_position(self, request, response):
        objects = request.objects
        target_name = request.target_name.strip() if request.target_name else ""

        self.get_logger().info(
            f"Received request with {len(objects)} object(s) and target_name='{target_name}'"
        )

        if not objects:
            response.success = False
            response.position_text = "No objects or people were detected to analyze."
            self.get_logger().warn(response.position_text)
            return response

        # Sort objects horizontally from left to right based on bounding box center
        sorted_objects = sorted(objects, key=lambda obj: (obj.x1 + obj.x2) / 2.0)
        total_objects = len(sorted_objects)

        if target_name and target_name.lower() != "all":
            found_idx = None
            target_obj = None

            for i, obj in enumerate(sorted_objects):
                if target_name.lower() in obj.name.lower() or obj.name.lower() in target_name.lower():
                    found_idx = i
                    target_obj = obj
                    break

            if found_idx is not None:
                center_x = (target_obj.x1 + target_obj.x2) / 2.0

                if total_objects == 1:
                    if center_x < self.IMAGE_WIDTH / 3.0:
                        pos_desc = "to my left"
                    elif center_x < 2.0 * self.IMAGE_WIDTH / 3.0:
                        pos_desc = "in front of me"
                    else:
                        pos_desc = "to my right"

                    response.position_text = f"{target_name} is {pos_desc}"

                elif total_objects == 2:
                    side = "to my left" if found_idx == 0 else "to my right"
                    response.position_text = f"{target_name} is {side}"

                else:
                    pos = found_idx + 1
                    response.position_text = f"{target_name} is number {pos} from my left to my right"

                response.success = True
                self.get_logger().info(f"Target found: {response.position_text}")

            else:
                response.success = False
                response.position_text = (
                    f"I can see detections, but I could not find {target_name} among them."
                )
                self.get_logger().warn(response.position_text)

        else:
            # Describe all detected objects / people from robot's left to right
            if total_objects == 1:
                obj = sorted_objects[0]
                center_x = (obj.x1 + obj.x2) / 2.0
                if center_x < self.IMAGE_WIDTH / 3.0:
                    pos_desc = "to my left"
                elif center_x < 2.0 * self.IMAGE_WIDTH / 3.0:
                    pos_desc = "in front of me"
                else:
                    pos_desc = "to my right"

                response.position_text = f"{obj.name} is {pos_desc}"

            elif total_objects == 2:
                response.position_text = (
                    f"To my left is {sorted_objects[0].name}, and to my right is {sorted_objects[1].name}"
                )

            else:
                descriptions = [
                    f"{obj.name} is number {i + 1}"
                    for i, obj in enumerate(sorted_objects)
                ]
                response.position_text = "From my left to my right: " + ", ".join(descriptions)

            response.success = True
            self.get_logger().info(f"All positions described: {response.position_text}")

        return response


def main(args=None):
    rclpy.init(args=args)
    node = RecognizeRelativePositionNode()
    executor = MultiThreadedExecutor()
    executor.add_node(node)
    try:
        executor.spin()
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == '__main__':
    main()
