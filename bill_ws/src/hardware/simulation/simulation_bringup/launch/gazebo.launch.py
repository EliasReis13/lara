import os

from ament_index_python.packages import get_package_share_directory
from launch import LaunchDescription
from launch.actions import (
    DeclareLaunchArgument,
    IncludeLaunchDescription,
    SetEnvironmentVariable,
)
from launch.launch_description_sources import PythonLaunchDescriptionSource
from launch.substitutions import (
    LaunchConfiguration,
    PathJoinSubstitution,
    PythonExpression,
)
from launch_ros.actions import Node, SetParameter


def generate_launch_description():

    sim_pkg_description = get_package_share_directory("simulation_description")

    world_arg = DeclareLaunchArgument(
        "world",
        default_value="arena_env.world",
        description="Ficheiro em simulation_description/worlds "
        "(arena_env.world, empty.world, house.world, smart_house.world)",
    )
    headless_arg = DeclareLaunchArgument(
        "headless",
        default_value="false",
        description="true = só o gz server, sem GUI (economiza ~2.5 GB RAM e ~50% CPU)",
    )
    world_file = PathJoinSubstitution(
        [sim_pkg_description, "worlds", LaunchConfiguration("world")]
    )
    # Sem --headless-rendering: o EGL disputa a GPU com o X do host e congela a máquina.
    gz_flags = PythonExpression(
        [
            "'-r -s ' if '",
            LaunchConfiguration("headless"),
            "'.lower() == 'true' else '-r '",
        ]
    )

    ament_prefix_path = os.environ.get("AMENT_PREFIX_PATH", "")
    gz_paths = [os.path.join(p, "share") for p in ament_prefix_path.split(":") if p]
    gz_resource_path = ":".join(gz_paths)

    gazebo = IncludeLaunchDescription(
        PythonLaunchDescriptionSource(
            [
                os.path.join(
                    get_package_share_directory("ros_gz_sim"),
                    "launch",
                    "gz_sim.launch.py",
                )
            ]
        ),
        launch_arguments={"gz_args": [gz_flags, world_file]}.items(),
    )

    bridge = Node(
        package="ros_gz_bridge",
        executable="parameter_bridge",
        arguments=[
            "/scan@sensor_msgs/msg/LaserScan[gz.msgs.LaserScan",
            "/odom@nav_msgs/msg/Odometry[gz.msgs.Odometry",
            # '/tf@tf2_msgs/msg/TFMessage[gz.msgs.Pose_V',
            "/clock@rosgraph_msgs/msg/Clock[gz.msgs.Clock",
            "/cmd_vel@geometry_msgs/msg/Twist]gz.msgs.Twist",
            # camera
            "/camera/image@sensor_msgs/msg/Image[gz.msgs.Image",
            "/camera/depth_image@sensor_msgs/msg/Image[gz.msgs.Image",
            "/camera/points@sensor_msgs/msg/PointCloud2[gz.msgs.PointCloudPacked",
            "/camera/camera_info@sensor_msgs/msg/CameraInfo[gz.msgs.CameraInfo",
        ],
        remappings=[
            # remappings to fix incompatibility between sim and real
            ("/camera/image", "/camera/rgb/image"),
            ("/camera/depth_image", "/camera/depth/image_raw"),
            ("/camera/camera_info", "/camera/depth/camera_info"),
            ("/camera/points", "/camera/depth_registered/points"),
        ],
        parameters=[{"use_sim_time": True}],
        output="screen",
    )

    return LaunchDescription(
        [
            world_arg,
            headless_arg,
            SetEnvironmentVariable("GZ_SIM_RESOURCE_PATH", gz_resource_path),
            SetParameter(name="use_sim_time", value=True),
            gazebo,
            bridge,
        ]
    )
