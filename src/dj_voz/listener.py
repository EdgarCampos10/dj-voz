"""Recibe el audio de cada persona, lo corta en frases y lo transcribe.

El audio solo vive en memoria.
"""

from __future__ import annotations

import threading
import time

import numpy as np
from discord.sinks import Sink
from faster_whisper import WhisperModel

# Pycord entrega PCM de 48 kHz, estéreo, 16 bits.
BYTES_PER_SECOND = 48_000 * 2 * 2
SILENCE = 0.7  # pausa que cierra una frase
MIN_LENGTH = 0.4
MAX_LENGTH = 10.0


class PhraseSink(Sink):
    def __init__(self) -> None:
        super().__init__()
        self._lock = threading.Lock()
        self._buffers: dict[int, bytearray] = {}
        self._last: dict[int, float] = {}

    def write(self, data, user) -> None:  # se llama desde un hilo de Pycord
        if user is None or getattr(user, "bot", False):
            return
        with self._lock:
            self._buffers.setdefault(user.id, bytearray()).extend(data.pcm)
            self._last[user.id] = time.monotonic()

    def pop_phrases(self, now: float | None = None) -> list[tuple[int, bytes]]:
        now = time.monotonic() if now is None else now
        phrases = []
        with self._lock:
            for uid in list(self._buffers):
                length = len(self._buffers[uid]) / BYTES_PER_SECOND
                if now - self._last[uid] < SILENCE and length < MAX_LENGTH:
                    continue
                pcm = bytes(self._buffers.pop(uid))
                if length >= MIN_LENGTH:
                    phrases.append((uid, pcm))
        return phrases

    def cleanup(self) -> None:
        self.finished = True
        with self._lock:
            self._buffers.clear()


def to_whisper(pcm: bytes) -> np.ndarray:
    """Convierte a mono de 16 kHz en coma flotante."""
    samples = np.frombuffer(pcm, dtype=np.int16).astype(np.float32) / 32768.0
    mono = samples[: len(samples) // 2 * 2].reshape(-1, 2).mean(axis=1)
    return mono[: len(mono) // 3 * 3].reshape(-1, 3).mean(axis=1)


class Transcriber:
    def __init__(self, size: str = "small") -> None:
        self.model = WhisperModel(size, device="cpu", compute_type="int8", cpu_threads=4)

    def __call__(self, pcm: bytes) -> str:
        segments, _ = self.model.transcribe(
            to_whisper(pcm),
            language="es",
            vad_filter=True,
            hotwords="DJ, ponme, salta, pausa, sigue, sube el volumen, baja el volumen, vete",
            condition_on_previous_text=False,
            without_timestamps=True,
        )
        return " ".join(segment.text.strip() for segment in segments).strip()
