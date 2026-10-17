#!/usr/bin/env python3
import os
import re
import tempfile
import time
import wave

import numpy as np
import rclpy
import sounddevice as sd
import torch
import webrtcvad
from bill_interfaces.srv import HearSrv
from faster_whisper import WhisperModel
from pydub.generators import Sine
from pydub.playback import play
from rclpy.node import Node


class HearingNode(Node):

    def __init__(self):

        super().__init__("hearing")

        # Declaração de parâmetros
        self.declare_parameters(
            namespace="",
            parameters=[
                ("model_size", "small.en"),  # útil para transcrever respostas curtas,
                ("sample_rate", 16000),
                ("device", "cuda" if torch.cuda.is_available() else "cpu"),
                ("vad_aggressiveness", 3),
                ("silence_timeout", 1.0),
                ("max_recording_time", 10.0),
            ],
        )

        model_size = self.get_parameter("model_size").value
        sample_rate = self.get_parameter("sample_rate").value
        device = self.get_parameter("device").value
        vad_aggressiveness = self.get_parameter("vad_aggressiveness").value
        silence_timeout = self.get_parameter("silence_timeout").value
        max_recording_time = self.get_parameter("max_recording_time").value

        self.hearing = Hearing(
            model_size=model_size,
            device=device,
            sample_rate=sample_rate,
            vad_aggressiveness=vad_aggressiveness,
            silence_timeout=silence_timeout,
            max_recording_time=max_recording_time,
            logger=self.get_logger(),
        )

        self.hear_service = self.create_service(
            srv_type=HearSrv,
            srv_name="hear",
            callback=self.callback_hear_service,
        )

        self.get_logger().info("Hear Node has started")

    def callback_hear_service(self, request, response):
        context_list = request.context
        heard_text, db_max, db_mean = self.hearing.hear(context=context_list)
        response.heard_text = heard_text
        response.db_max = float(db_max)
        response.db_mean = float(db_mean)
        return response


class Hearing:
    def __init__(self, model_size, device, sample_rate, vad_aggressiveness, silence_timeout, max_recording_time, logger):
        self.logger = logger
        self.model_size = model_size
        self.sample_rate = sample_rate
        self.vad = webrtcvad.Vad(vad_aggressiveness)
        self.silence_timeout = silence_timeout
        self.max_recording_time = max_recording_time

        # Parâmetros de gravação
        self.chunk_size = 30  # ms
        self.frame_duration = 30  # ms por frame para o VAD
        self.chunk_samples = int(self.sample_rate * self.chunk_size / 1000)

        self.logger.info(f"Carregando modelo Faster-Whisper {model_size} (int8)...")
        # CTranslate2 com int8: máxima velocidade, mínima VRAM, sem perda relevante de precisão
        self.ct2_device = "cuda" if device == "cuda" else "cpu"
        self.whisper_model = WhisperModel(model_size, device=self.ct2_device, compute_type="int8")
        self.logger.info("Modelo carregado!")

    def hear(self, context: list[str] = None):
        try:
            self.logger.info("Aguardando fala...")

            tone = Sine(1500).to_audio_segment(duration=500).apply_gain(-10).fade_in(50).fade_out(50)
            play(tone)

            audio_buffer, db_max, db_mean = self.record_adaptive()

            if len(audio_buffer) == 0:
                return "", 0.0, 0.0

            text = self.transcribe(audio_buffer, context=context)
            return text, db_max, db_mean

        except Exception as e:
            self.logger.error(f"Erro: {str(e)}")
            return "", 0.0, 0.0

    def record_adaptive(self):
        audio_buffer = []
        recording = False
        max_samples = int(self.max_recording_time * self.sample_rate)

        last_speech_time = None
        start_time = time.time()

        with sd.InputStream(samplerate=self.sample_rate, channels=1, dtype="int16", blocksize=self.chunk_samples) as stream:

            total_samples = 0

            while True:
                chunk, _ = stream.read(self.chunk_samples)
                if chunk.size == 0:
                    continue

                total_samples += len(chunk)

                # Detecção de voz com VAD
                chunk_for_vad = np.clip(chunk.astype(np.float32) * 1.0, -32768, 32767).astype(np.int16)
                is_speech = self.vad.is_speech(chunk_for_vad.tobytes(), self.sample_rate)

                if is_speech:
                    last_speech_time = time.time()
                    if not recording:
                        self.logger.info("Início da fala detectado")
                        recording = True
                        audio_buffer = []

                if recording:
                    audio_buffer.append(chunk)

                    if total_samples >= max_samples:
                        self.logger.info("Tempo máximo atingido")
                        break

                    if last_speech_time and (time.time() - last_speech_time > self.silence_timeout):
                        self.logger.info("Fim da fala detectado")
                        break

                elif (time.time() - start_time) > self.max_recording_time:
                    break

        if recording and audio_buffer:
            full_audio = np.concatenate(audio_buffer)  # normaliza
            audio_float = full_audio.astype(np.float32) / 32768.0
            amplitudes = np.abs(audio_float)
            # evita log(0) com um mínimo absoluto
            min_amplitude = 1e-6
            max_amplitude = float(np.max(amplitudes))
            mean_amplitude = float(np.mean(amplitudes))
            db_max = 20.0 * np.log10(max(max_amplitude, min_amplitude))
            db_mean = 20.0 * np.log10(max(mean_amplitude, min_amplitude))
            self.logger.info(f"Nível de ruído máximo: {db_max:.1f} dBFS | Médio: {db_mean:.1f} dBFS")
            return full_audio, float(db_max), float(db_mean)

        return np.array([], dtype=np.int16), 0.0, 0.0

    def transcribe(self, audio_buffer, context: list[str] = None):
        prompt = None
        if context:
            prompt = ", ".join(context)
            self.logger.info(f"Using initial prompt: {prompt}")

        with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tmp:
            tmp_path = tmp.name

        try:
            # Salva no arquivo temporário sem ganho artificial (gain=1.0) para evitar clipping
            self.save_wav(tmp_path, audio_buffer, gain=1.0)

            if "small.en" in self.model_size:
                beam_size = 1
            else:
                beam_size = 5

            segments, info = self.whisper_model.transcribe(
                tmp_path,
                language="en",
                initial_prompt=prompt,
                beam_size=beam_size,
                best_of=1,
                temperature=0.0,
                condition_on_previous_text=False,
                no_speech_threshold=0.5,
                log_prob_threshold=-1.0,
                vad_filter=True,
                vad_parameters=dict(min_silence_duration_ms=250),
            )

            raw_text = " ".join(seg.text for seg in segments).strip()
            cleaned_text = self.clean_transcription(raw_text)

            self.logger.info(f"Transcrição bruta : {raw_text}")
            self.logger.info(f"Transcrição limpa : {cleaned_text}")
            self.logger.info(f"Idioma detectado : {info.language} ({info.language_probability:.0%})")

            return cleaned_text
        finally:
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)

    def save_wav(self, filename, audio, gain=1.0):
        """Salva o buffer de áudio em formato WAV aplicando um Ganho Fixo"""
        if gain != 1.0:
            # Multiplica pelo fator de ganho e clampa nos limites do int16 (-32768 a 32767)
            audio_float = audio.astype(np.float32) * gain
            audio_normalized = np.clip(audio_float, -32768, 32767).astype(np.int16)
        else:
            audio_normalized = audio

        with wave.open(filename, "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(self.sample_rate)
            wf.writeframes(audio_normalized.tobytes())

    @staticmethod
    def clean_transcription(text):
        """
        Limpa a transcrição:
        - Remove aspas, vírgulas, pontos, interrogações, exclamações, travessões, parênteses, colchetes, etc.
        - Remove espaços extras
        - Normaliza para lowercase
        """
        # Converte para minúsculas e remove espaços extras iniciais/finais
        text = text.lower().strip()

        # Remove pontuações e símbolos comuns, mantendo letras acentuadas
        text = re.sub(r"[\"'.,!?;:()\[\]{}<>@#$%^&*_+=~`\\|/—–\-]", "", text)

        # Remove múltiplos espaços e mantém apenas 1
        text = re.sub(r"\s+", " ", text)

        return text.strip()


def main(args=None):
    rclpy.init(args=args)
    node = HearingNode()
    rclpy.spin(node)
    rclpy.shutdown()
