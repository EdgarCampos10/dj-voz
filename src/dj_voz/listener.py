"""Recibe el audio de cada persona, lo corta en frases y lo transcribe.

El audio solo vive en memoria.
"""

from __future__ import annotations

import itertools
import logging
import os
import sys
import threading
import time
from pathlib import Path

import numpy as np
from discord.sinks import Sink
from faster_whisper import WhisperModel
from faster_whisper.vad import VadOptions, get_speech_timestamps

# Pycord entrega PCM de 48 kHz, estéreo, 16 bits.
BYTES_PER_SECOND = 48_000 * 2 * 2
SILENCE = 0.7  # pausa que cierra una frase
MIN_LENGTH = 0.4
MAX_LENGTH = 10.0
OPENING = 1.1  # inicio de frase que basta para reconocer "DJ"
MIN_SPEECH = 0.2  # con menos voz que esto no se llama a Whisper
_VAD = VadOptions(min_silence_duration_ms=300, speech_pad_ms=0)
_numbers = itertools.count(1)  # identifica cada frase, también entre escuchas distintas

log = logging.getLogger(__name__)


class PhraseSink(Sink):
    def __init__(self) -> None:
        super().__init__()
        self._lock = threading.Lock()
        self._buffers: dict[int, bytearray] = {}
        self._last: dict[int, float] = {}
        self._received: dict[int, int] = {}  # bytes por persona, para el diagnóstico
        self._opened: set[int] = set()  # frases cuyo inicio ya se entregó
        self._number: dict[int, int] = {}  # número de la frase en curso de cada persona

    def write(self, data, user) -> None:  # se llama desde un hilo de Pycord
        if user is None or getattr(user, "bot", False):
            return
        with self._lock:
            if user.id not in self._buffers:
                self._number[user.id] = next(_numbers)
            self._buffers.setdefault(user.id, bytearray()).extend(data.pcm)
            self._last[user.id] = time.monotonic()
            self._received[user.id] = self._received.get(user.id, 0) + len(data.pcm)

    def pop_phrases(self, now: float | None = None) -> list[tuple[int, int, bytes]]:
        """Frases terminadas: (persona, número de frase, audio)."""
        now = time.monotonic() if now is None else now
        phrases = []
        with self._lock:
            for uid in list(self._buffers):
                length = len(self._buffers[uid]) / BYTES_PER_SECOND
                if now - self._last[uid] < SILENCE and length < MAX_LENGTH:
                    continue
                pcm = bytes(self._buffers.pop(uid))
                self._opened.discard(uid)
                if length >= MIN_LENGTH:
                    phrases.append((uid, self._number[uid], pcm))
        return phrases

    def take_received(self) -> dict[int, float]:
        """Segundos de audio recibidos por persona desde la última llamada."""
        with self._lock:
            received, self._received = self._received, {}
        return {uid: size / BYTES_PER_SECOND for uid, size in received.items()}

    def pop_openings(self) -> list[tuple[int, int, bytes]]:
        """Inicio de las frases que aún se están diciendo, una sola vez por frase."""
        size = int(OPENING * BYTES_PER_SECOND)
        with self._lock:
            ready = [u for u, b in self._buffers.items() if len(b) >= size and u not in self._opened]
            self._opened.update(ready)
            return [(uid, self._number[uid], bytes(self._buffers[uid][:size])) for uid in ready]

    def cleanup(self) -> None:
        self.finished = True
        with self._lock:
            self._buffers.clear()
            self._opened.clear()


def to_whisper(pcm: bytes) -> np.ndarray:
    """Convierte a mono de 16 kHz en coma flotante."""
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    mono = samples[: len(samples) // 2 * 2].reshape(-1, 2).mean(axis=1)
    return mono[: len(mono) // 3 * 3].reshape(-1, 3).mean(axis=1)


def has_speech(audio: np.ndarray) -> bool:
    """Descarta ruido y silencio sin gastar tiempo de Whisper."""
    speech = get_speech_timestamps(audio, _VAD)
    return sum(part["end"] - part["start"] for part in speech) >= MIN_SPEECH * 16_000


def _add_cuda_libraries() -> None:
    """En Windows, las DLL de NVIDIA instaladas con el extra "gpu" no están en el PATH."""
    if sys.platform != "win32":
        return
    for path in sys.path:
        for folder in Path(path, "nvidia").glob("*/bin"):
            os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"


class Transcriber:
    def __init__(self, size: str = "small", device: str = "auto") -> None:
        """device: "auto" usa la GPU si funciona; "cpu" o "cuda" la fuerzan."""
        self._lock = threading.Lock()
        self.on_gpu = False
        if device != "cpu":
            try:
                _add_cuda_libraries()
                self.model = WhisperModel(size, device="cuda", compute_type="int8_float16")
                # Si faltan librerías, falla al transcribir y no al cargar.
                list(self.model.transcribe(np.zeros(16_000, dtype=np.float32), language="es")[0])
                self.on_gpu = True
                return
            except Exception as exc:
                if device == "cuda":
                    raise
                log.warning("No puedo usar la GPU (%s); uso la CPU", exc)
        self.model = WhisperModel(size, device="cpu", compute_type="int8", cpu_threads=4)

    def __call__(self, pcm: bytes) -> str:
        audio = to_whisper(pcm)
        if not has_speech(audio):
            return ""
        with self._lock:
            segments, _ = self.model.transcribe(
                audio,
                language="es",
                temperature=0.0,  # sin reintentos: con ruido multiplicaban la espera
                vad_filter=True,
                hotwords="DJ, ponme, salta, pausa, sigue, la otra, para la música, sube el volumen, vete",
                condition_on_previous_text=False,
                without_timestamps=True,
            )
            return " ".join(segment.text.strip() for segment in segments).strip()
