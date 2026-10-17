#!/usr/bin/env python3
"""Relay mecanum odom TF onto /tf (QoS-aware).

The official ros2_controllers mecanum_drive_controller publishes
odom→base_footprint on ~/tf_odometry (TRANSIENT_LOCAL). SLAM Toolbox,
Nav2 and RViz subscribe to /tf (VOLATILE). Without this relay (or an
equivalent remapping), message_filters drop laser scans with
"queue is full" because map/odom→laser_link never resolves.
"""
from __future__ import annotations

import rclpy
from rclpy.node import Node
from rclpy.qos import (
    DurabilityPolicy,
    HistoryPolicy,
    QoSProfile,
    ReliabilityPolicy,
)
from tf2_msgs.msg import TFMessage


def main() -> None:
    rclpy.init()
    node = Node("tf_odometry_relay")

    qos_in = QoSProfile(
        reliability=ReliabilityPolicy.RELIABLE,
        durability=DurabilityPolicy.TRANSIENT_LOCAL,
        history=HistoryPolicy.KEEP_LAST,
        depth=10,
    )
    qos_out = QoSProfile(
        reliability=ReliabilityPolicy.RELIABLE,
        durability=DurabilityPolicy.VOLATILE,
        history=HistoryPolicy.KEEP_LAST,
        depth=100,
    )

    pub = node.create_publisher(TFMessage, "/tf", qos_out)

    def _cb(msg: TFMessage) -> None:
        pub.publish(msg)

    node.create_subscription(
        TFMessage,
        "/mecanum_drive_controller/tf_odometry",
        _cb,
        qos_in,
    )
    node.get_logger().info(
        "Relaying /mecanum_drive_controller/tf_odometry -> /tf"
    )
    try:
        rclpy.spin(node)
    finally:
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
