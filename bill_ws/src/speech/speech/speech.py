#!/usr/bin/env python3
import asyncio
import os
import subprocess
import tempfile
import threading
import uuid

import numpy as np
import rclpy

# import torch # gpu não está sendo usada
from ament_index_python.packages import get_package_share_directory
from bill_interfaces.srv import SpeakSrv
from dotenv import load_dotenv
from hri.mouth.mouth_controller import LEDController, run_led_sync
from rclpy.node import Node
from scipy.signal import butter, filtfilt, istft, stft

try:
    import simpleaudio  # noqa: F401

    USE_SIMPLEAUDIO = True
except ImportError:
    USE_SIMPLEAUDIO = False


class LocalTTS_Piper:
    def __init__(self, model_path: str):
        """
        model_path: caminho para o .onnx do Piper
        Exemplo: ~/.local/share/piper/en_US-ryan-high.onnx
        """
        self.model_path = model_path

        # self.out_path = None
        if not os.path.isfile(self.model_path):
            raise FileNotFoundError(f"Modelo Piper não encontrado em: {self.model_path}\n" f"Baixe um .onnx e ajuste o caminho.")

    def tts_to_wav_bytes(self, text: str) -> bytes:
        """Gera WAV em memória usando Piper"""
        proc = subprocess.run(["piper", "-m", self.model_path, "-f", "-"], input=text.encode("utf-8"), stdout=subprocess.PIPE, stderr=subprocess.PIPE, check=True)
        return proc.stdout


class Speech:
    def __init__(self, get_logger, piper_model_path=None):
        # Prioridade: argumento > env var > erro
        package_path = get_package_share_directory("speech")
        model_path = piper_model_path or os.getenv("PIPER_MODEL_PATH") or os.path.join(package_path, "models", "en_US-ryan-high.onnx")
        if not model_path:
            raise RuntimeError("Piper model path not configured. " "Set PIPER_MODEL_PATH env var or pass piper_model_path explicitly.")

        self.get_logger = get_logger
        self.tts = LocalTTS_Piper(model_path=model_path)
        self.model_path = model_path

        self.temp_dir = tempfile.gettempdir()

        self.output_dir = "/bill/bill_ws/src/speech/speech/audios"
        os.makedirs(self.output_dir, exist_ok=True)

        # Inicia conexão BLE em background
        self.led = LEDController()
        self._loop = asyncio.new_event_loop()
        self._ble_thread = threading.Thread(target=self._loop.run_forever, daemon=True)
        self._ble_thread.start()
        self._connect_ble()

    # filtros
    def _highpass(self, x, fs, fc=80.0, order=4):
        b, a = butter(order, fc / (fs / 2), btype="highpass")
        return filtfilt(b, a, x)

    def _soft_limiter(self, x, drive=1.0, out_gain=0.98):
        y = np.tanh(drive * x)
        return y * out_gain

    def _deesser(self, x, fs, band=(4000, 10000), reduction_db=4.0):
        nperseg = 1024
        hop = nperseg // 4
        f, t, Z = stft(x, fs=fs, nperseg=nperseg, noverlap=nperseg - hop)
        mag = np.abs(Z)
        f_lo, f_hi = band
        band_bins = np.where((f >= f_lo) & (f <= f_hi))[0]
        if len(band_bins) > 0:
            band_energy = mag[band_bins, :].mean(axis=0)
            global_energy = mag.mean(axis=0) + 1e-8
            mask = band_energy > (global_energy * 1.2)
            reduce = 10 ** (-reduction_db / 20.0)
            Z[band_bins[:, None], mask] *= reduce
        _, y = istft(Z, fs=fs, nperseg=nperseg, noverlap=nperseg - hop)
        return y[: len(x)]

    def _spectral_gate(self, x, fs, floor_db=-40.0):
        nperseg = 512
        hop = nperseg // 4
        _, _, Z = stft(x, fs=fs, nperseg=nperseg, noverlap=nperseg - hop)
        mag = np.abs(Z) + 1e-9
        ref = np.percentile(mag, 80)
        thresh = ref * (10 ** (floor_db / 20.0))
        Z_filtered = np.where(mag >= thresh, Z, 0.0)
        _, y = istft(Z_filtered, fs=fs, nperseg=nperseg, noverlap=nperseg - hop)
        return y[: len(x)]

    def _post_chain(self, y, fs):
        y = y - np.mean(y)
        y = self._highpass(y, fs, fc=80.0, order=2)
        y = self._deesser(y, fs, band=(4500, 9500), reduction_db=3.5)
        y = self._spectral_gate(y, fs, floor_db=-42.0)
        peak = np.max(np.abs(y)) + 1e-9
        y = y / peak
        y = self._soft_limiter(y, drive=1.05, out_gain=0.98)
        return np.clip(y, -1.0, 1.0)

    def speak(self, text):
        out_path = ""
        was_successful = False

        try:
            out_path = os.path.join(self.temp_dir, f"{uuid.uuid4()}.wav")
            command = ["piper", "-m", self.model_path, "-f", out_path]

            process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
            stdout, stderr = process.communicate(input=text)

            if process.returncode != 0:
                self.get_logger().error(f"Piper falhou: {stderr}")
            else:
                if out_path and os.path.exists(out_path):

                    # Thread da LED — roda em paralelo com aplay
                    led_thread = threading.Thread(target=run_led_sync, args=(out_path, self._set_led), daemon=True)

                    led_thread.start()
                    subprocess.run(["aplay", out_path], check=True)  # toca o áudio
                    led_thread.join()  # aguarda LED terminar

                    was_successful = True

        except Exception as e:
            self.get_logger().error(f"Erro: {e}")
            was_successful = False
        finally:
            if out_path and os.path.exists(out_path):
                try:
                    os.remove(out_path)
                except Exception:
                    pass

        return was_successful

    def _connect_ble(self):
        future = asyncio.run_coroutine_threadsafe(self.led.connect(), self._loop)
        future.add_done_callback(self._on_connect_done)

    def _on_connect_done(self, future):
        try:
            success = future.result()
            if success:
                self.get_logger().info("LED BLE conectado!")
            else:
                self.get_logger().warn("LED BLE não encontrado.")
        except Exception as e:
            self.get_logger().error(f"Erro ao conectar LED: {e}")

    def _set_led(self, r, g, b):
        if not self._loop.is_running():
            return

        async def _safe():
            try:
                await self.led.set_color(r, g, b)
            except Exception as e:
                self.get_logger().error(f"Erro ao setar cor LED: {e}")

        asyncio.run_coroutine_threadsafe(_safe(), self._loop)

    def disconnect_led(self):
        if self.led.is_connected:
            asyncio.run_coroutine_threadsafe(self.led.disconnect(), self._loop).result(timeout=5)
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._ble_thread.join(timeout=3)


class SpeechNode(Node):
    def __init__(self):
        super().__init__("speech")
        load_dotenv()

        # usa env var ou .env
        self.speech = Speech(self.get_logger)
        self.speak_service = self.create_service(
            srv_type=SpeakSrv,
            srv_name="speak",
            callback=self.callback_speak_service,
        )

        self.get_logger().info(f"Speech Node (Piper) has started with model: {self.speech.model_path}")

    def callback_speak_service(self, request, response):
        text_to_speak = request.text_to_speak
        response.was_successful = self.speech.speak(text_to_speak)
        return response

    def destroy_node(self):
        """Garante desconexão limpa do BLE ao encerrar o node."""
        try:
            self.speech.disconnect_led()
        except Exception as e:
            self.get_logger().error(f"Erro ao desconectar BLE no shutdown: {e}")
        super().destroy_node()


def main(args=None):
    rclpy.init(args=args)
    node = SpeechNode()
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:  # encerramento do bluetooth e do ros
        try:
            node.speech.disconnect_led()
        except Exception:
            pass
        node.destroy_node()
        rclpy.shutdown()


if __name__ == "__main__":
    main()
