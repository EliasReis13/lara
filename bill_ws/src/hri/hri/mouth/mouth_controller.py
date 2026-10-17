import asyncio
import threading
import rclpy
from rclpy.node import Node
from bleak import BleakClient, BleakScanner
import numpy as np
import soundfile as sf
import time
from std_msgs.msg import ColorRGBA


class LEDController:
    DEFAULT_ADDRESS = "BE:67:00:85:00:BB"
    DEFAULT_UUID = "0000fff3-0000-1000-8000-00805f9b34fb"
    COMMAND_PREFIX = bytearray([0x7E, 0x07, 0x05, 0x03])
    COMMAND_SUFFIX = bytearray([0x00, 0xEF])

    def __init__(self, address=DEFAULT_ADDRESS, char_uuid=DEFAULT_UUID):
        self.address = address
        self.char_uuid = char_uuid
        self.client = None

    @property
    def is_connected(self):
        return self.client is not None and self.client.is_connected

    async def connect(self) -> bool:
        device = await BleakScanner.find_device_by_address(self.address, timeout=10.0)
        if not device:
            return False
        self.client = BleakClient(device, disconnected_callback=self._on_disconnect)
        await self.client.connect()
        return self.is_connected

    def _on_disconnect(self, client):
        """Callback chamado automaticamente quando o BLE desconecta."""
        self.client = None

    async def set_color(self, r: int, g: int, b: int):
        if not self.is_connected:
            return
        comando = self.COMMAND_PREFIX + bytearray([r, g, b]) + self.COMMAND_SUFFIX
        await self.client.write_gatt_char(self.char_uuid, comando, response=False)

    async def disconnect(self):
        if self.is_connected:
            await self.client.disconnect()


class LedControl(Node):
    RECONNECT_INTERVAL = 5.0  # segundos

    def __init__(self):
        super().__init__("led_control")
        self.led = LEDController()

        # Loop asyncio em thread dedicada
        self.loop = asyncio.new_event_loop()
        self.thread = threading.Thread(target=self.loop.run_forever, daemon=True)
        self.thread.start()

        # Subscriber para receber comandos de cor
        self.subscription = self.create_subscription(
            ColorRGBA,
            "led/color",
            self.color_callback,
            10,
        )

        # Timer para verificar/reconectar BLE periodicamente
        self.reconnect_timer = self.create_timer(
            self.RECONNECT_INTERVAL, self.check_connection
        )

        self._connecting = False
        self._try_connect()
        self.get_logger().info("led_control node started — aguardando conexão BLE...")

    def _try_connect(self):
        if self._connecting:
            return
        self._connecting = True
        future = asyncio.run_coroutine_threadsafe(self.led.connect(), self.loop)
        future.add_done_callback(self._on_connect_done)

    def _on_connect_done(self, future):
        self._connecting = False
        try:
            success = future.result()
            if success:
                self.get_logger().info("BLE conectado com sucesso!")
            else:
                self.get_logger().warn("Dispositivo BLE não encontrado. Tentando novamente...")
        except Exception as e:
            self.get_logger().error(f"Erro ao conectar BLE: {e}")

    def check_connection(self):
        """Timer callback — reconecta se necessário."""
        if not self.led.is_connected:
            self.get_logger().info("BLE desconectado. Tentando reconectar...")
            self._try_connect()

    def color_callback(self, msg: ColorRGBA):
        """Recebe mensagem ROS2 e envia cor ao LED."""
        if not self.led.is_connected:
            self.get_logger().warn("BLE não conectado, ignorando comando de cor.")
            return

        r, g, b = int(msg.r * 255), int(msg.g * 255), int(msg.b * 255)
        asyncio.run_coroutine_threadsafe(self.led.set_color(r, g, b), self.loop)

    def destroy_node(self):
        asyncio.run_coroutine_threadsafe(self.led.disconnect(), self.loop).result(timeout=5)
        self.loop.call_soon_threadsafe(self.loop.stop)
        self.thread.join(timeout=3)
        super().destroy_node()


def run_led_sync(wav_path: str, set_led_func, chunk_ms: int = 30):
    audio, fs = sf.read(wav_path, dtype='float32')

    if audio.ndim > 1:
        audio = audio.mean(axis=1)

    chunk_samples = int(fs * chunk_ms / 1000)
    n_chunks = len(audio) // chunk_samples

    rms_values = []
    for i in range(n_chunks):
        chunk = audio[i * chunk_samples:(i + 1) * chunk_samples]
        rms = float(np.sqrt(np.mean(chunk ** 2)))
        rms_values.append(rms)

    max_rms = max(rms_values) if rms_values else 1e-9
    chunk_duration = chunk_ms / 1000.0

    for rms in rms_values:
        normalized = rms / max_rms
        intensity = int((normalized ** 0.6) * 255) / 255.0
        intensity = max(10/255, intensity)

        r = int(13  * intensity)
        g = int(224 * intensity)
        b = int(207 * intensity)
        set_led_func(r, g, b)

        time.sleep(chunk_duration)

    set_led_func(0, 0, 0)


def main(args=None):
    rclpy.init(args=args)
    node = LedControl()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        rclpy.shutdown()