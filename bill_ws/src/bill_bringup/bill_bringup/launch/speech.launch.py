from launch import LaunchDescription
from launch_ros.actions import Node


def generate_launch_description():
    return LaunchDescription(
        [
            Node(
                package="speech",
                executable="speech",
            ),
            Node(
                package="hearing",
                executable="hearing",
                parameters=[{"model_size": "Zoont/faster-whisper-large-v3-turbo-int8-ct2"}],
            ),
            Node(package="mission_control", executable="mission_control", name="mission_control", output="screen", parameters=[{"mission": "SpeechRecognition"}, {"num_threads": 4}]),
        ]
    )
