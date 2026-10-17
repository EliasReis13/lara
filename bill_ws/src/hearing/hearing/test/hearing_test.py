#!/usr/bin/env python3
import wave
from functools import partial

import pyaudio
import rclpy
from bill_interfaces.srv import HearSrv
from rclpy.node import Node


class HearingTest(Node):
    def __init__(self):
        super().__init__("hearing_test")
        self.client = self.create_client(HearSrv, "hear")

        while not self.client.wait_for_service(timeout_sec=1.0):
            self.get_logger().info("Waiting hear service to be available...")

        self.audio_stream = None
        self.frames = []
        self.create_audio_stream()
        self.call_hear()

    def create_audio_stream(self):
        self.p = pyaudio.PyAudio()
        self.audio_stream = self.p.open(format=pyaudio.paInt16, channels=1, rate=16000, input=True, frames_per_buffer=1024)
        self.get_logger().info("Audio stream opened successfully.")

    def record_audio(self, duration=5):
        self.get_logger().info(f"Recording for {duration} seconds")
        self.frames = []
        for i in range(0, int(16000 / 1024 * duration)):
            data = self.audio_stream.read(1024)
            self.frames.append(data)
        self.save_audio()

    def save_audio(self, filename="output.wav"):
        self.get_logger().info(f"Saving audio to {filename}")
        with wave.open(filename, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(self.p.get_sample_size(pyaudio.paInt16))
            wf.setframerate(16000)
            wf.writeframes(b"".join(self.frames))
        self.get_logger().info(f"Audio saved as {filename}.")

    def call_hear(self):
        request = HearSrv.Request()
        self.get_logger().info("Calling hear...")
        future = self.client.call_async(request)
        future.add_done_callback(partial(self.hear_service_done_callback, request=request))
        self.record_audio(duration=5)

    def hear_service_done_callback(self, future, request):
        try:
            response = future.result()
            heard_text = response.heard_text
            self.get_logger().info("Hearing: " + heard_text)
        except Exception as e:
            self.get_logger().error("Call to hear service failed: " + str(e))


def main(args=None):
    rclpy.init(args=args)
    node = HearingTest()
    rclpy.spin(node)
    node.destroy_node()
    rclpy.shutdown()
