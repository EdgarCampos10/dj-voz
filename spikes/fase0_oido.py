"""Fase 0: comprobar que el bot oye y transcribe en un canal de voz cifrado (DAVE).

Es una prueba desechable. A diferencia del bot final, guarda el audio en
logs/fase0/ (ignorado por git) para poder escucharlo si la transcripción falla.

Uso, escribiendo en un canal de texto del servidor:
    @DJ entra        entra a tu canal de voz
    @DJ prueba       graba 10 segundos y los transcribe
    @DJ largo 30     escucha 30 minutos e informa cada minuto
    @DJ sal          sale del canal
"""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import threading
import time
import wave
from pathlib import Path

import discord
from discord.sinks import Sink
from dotenv import load_dotenv
from faster_whisper import WhisperModel

ROOT = Path(__file__).resolve().parent.parent
OUTPUT_DIR = ROOT / "logs" / "fase0"

# Formato del PCM que entrega Pycord.
RATE = 48_000
CHANNELS = 2
SAMPLE_WIDTH = 2
BYTES_PER_SECOND = RATE * CHANNELS * SAMPLE_WIDTH
FRAME_BYTES = CHANNELS * SAMPLE_WIDTH

# Discord no envía paquetes en silencio: se rellenan las pausas, con un tope.
MIN_GAP = 0.1
MAX_GAP = 1.0

log = logging.getLogger("fase0")


class ProbeSink(Sink):
    """Cuenta el audio recibido por usuario y, si se pide, lo acumula."""

    def __init__(self, *, keep_audio: bool) -> None:
        super().__init__()
        self.keep_audio = keep_audio
        self._lock = threading.Lock()
        self._audio: dict[int, bytearray] = {}
        self._bytes: dict[int, int] = {}
        self._last: dict[int, float] = {}
        self.unknown_packets = 0

    def write(self, data, user) -> None:  # se llama desde un hilo de Pycord
        now = time.monotonic()
        with self._lock:
            if user is None:
                self.unknown_packets += 1
                return
            uid = user.id
            self._bytes[uid] = self._bytes.get(uid, 0) + len(data.pcm)
            if not self.keep_audio:
                return
            buffer = self._audio.setdefault(uid, bytearray())
            if uid in self._last:
                gap = now - self._last[uid] - len(data.pcm) / BYTES_PER_SECOND
                if gap > MIN_GAP:
                    frames = int(min(gap, MAX_GAP) * RATE)
                    buffer.extend(bytes(frames * FRAME_BYTES))
            self._last[uid] = now
            buffer.extend(data.pcm)

    def take_seconds(self) -> dict[int, float]:
        """Segundos de audio recibidos por usuario desde la última llamada."""
        with self._lock:
            counts, self._bytes = self._bytes, {}
        return {uid: n / BYTES_PER_SECOND for uid, n in counts.items()}

    def audio(self) -> dict[int, bytes]:
        with self._lock:
            return {uid: bytes(buf) for uid, buf in self._audio.items()}

    def cleanup(self) -> None:
        self.finished = True


def save_wav(path: Path, pcm: bytes) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as file:
        file.setnchannels(CHANNELS)
        file.setsampwidth(SAMPLE_WIDTH)
        file.setframerate(RATE)
        file.writeframes(pcm)


def transcribe(model: WhisperModel, path: Path) -> str:
    segments, _ = model.transcribe(
        str(path),
        language="es",
        vad_filter=True,
        hotwords="DJ, Morat, Shakira",
        condition_on_previous_text=False,
    )
    return " ".join(segment.text.strip() for segment in segments)


def describe(guild: discord.Guild, uid: int) -> str:
    member = guild.get_member(uid)
    return member.display_name if member else f"usuario {uid}"


class Probe(discord.Client):
    def __init__(self, model: WhisperModel) -> None:
        # Sin intents privilegiados: Discord entrega el texto de los mensajes
        # que mencionan al bot.
        super().__init__(intents=discord.Intents.default())
        self.model = model
        self.busy: set[int] = set()

    async def on_ready(self) -> None:
        log.info("Conectado como %s. Escribe '@%s entra'.", self.user, self.user.name)

    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or not message.guild:
            return
        if self.user not in message.mentions:
            # Discord crea un rol con el nombre del bot y es fácil elegirlo por
            # error. En ese caso no entrega el texto, así que solo se puede avisar.
            if any(role in message.guild.me.roles for role in message.role_mentions):
                log.info("Mencionaron el rol del bot, no al usuario")
                await message.channel.send(f"Mencionaste el rol. Menciona al usuario: {self.user.mention}")
            return
        words = [w for w in message.content.lower().split() if not w.startswith("<@")]
        log.info("Orden recibida en #%s: %s", message.channel, words)
        if not words:
            return
        try:
            await self.handle(message, words)
        except Exception as exc:
            log.exception("Falló la orden %s", words)
            await message.channel.send(f"Error: {type(exc).__name__}: {exc}")

    async def handle(self, message: discord.Message, words: list[str]) -> None:
        order, channel = words[0], message.channel
        voice: discord.VoiceClient | None = message.guild.voice_client

        if order == "entra":
            if not message.author.voice:
                await channel.send("Primero entra tú a un canal de voz.")
                return
            if voice:
                await voice.disconnect(force=True)
            voice = await message.author.voice.channel.connect()
            await asyncio.sleep(2)
            code = voice.privacy_code
            await channel.send(f"Dentro. Cifrado DAVE: {'activo' if code else 'sin confirmar'}.")
        elif order == "sal":
            if voice:
                await voice.disconnect(force=True)
            await channel.send("Fuera.")
        elif order in ("prueba", "largo"):
            if not voice or not voice.is_connected():
                await channel.send("Primero usa `entra`.")
            elif message.guild.id in self.busy:
                await channel.send("Ya hay una prueba en marcha.")
            else:
                self.busy.add(message.guild.id)
                try:
                    if order == "prueba":
                        await self.short_test(channel, voice)
                    else:
                        minutes = int(words[1]) if len(words) > 1 else 30
                        await self.long_test(channel, voice, minutes)
                finally:
                    self.busy.discard(message.guild.id)
        else:
            await channel.send("Órdenes: `entra`, `prueba`, `largo 30`, `sal`.")

    async def short_test(self, channel, voice: discord.VoiceClient) -> None:
        sink = ProbeSink(keep_audio=True)
        voice.start_recording(sink)
        try:
            await channel.send("Escuchando 10 segundos. Habla.")
            await asyncio.sleep(10)
        finally:
            if voice.is_recording():
                voice.stop_recording()

        recordings = sink.audio()
        if not recordings:
            await channel.send(f"No recibí audio. Paquetes sin usuario: {sink.unknown_packets}.")
            return
        stamp = time.strftime("%Y%m%d-%H%M%S")
        for uid, pcm in recordings.items():
            path = OUTPUT_DIR / f"{stamp}-{uid}.wav"
            save_wav(path, pcm)
            start = time.monotonic()
            text = await asyncio.to_thread(transcribe, self.model, path)
            elapsed = time.monotonic() - start
            await channel.send(
                f"**{describe(channel.guild, uid)}** "
                f"({len(pcm) / BYTES_PER_SECOND:.1f} s, transcrito en {elapsed:.1f} s): "
                f"{text or '(nada reconocible)'}"
            )

    async def long_test(self, channel, voice, minutes: int) -> None:
        sink = ProbeSink(keep_audio=False)
        voice.start_recording(sink)
        await channel.send(f"Escuchando {minutes} min. Habla un poco cada minuto.")
        try:
            for minute in range(1, minutes + 1):
                await asyncio.sleep(60)
                if not voice.is_recording():
                    await channel.send(f"La grabación se detuvo en el minuto {minute}.")
                    return
                heard = sink.take_seconds()
                summary = ", ".join(f"{describe(channel.guild, uid)} {s:.1f} s" for uid, s in heard.items())
                line = f"Minuto {minute}/{minutes}: {summary or 'sin audio'}"
                log.info(line)
                await channel.send(line)
            await channel.send("Prueba larga terminada.")
        finally:
            if voice.is_recording():
                voice.stop_recording()


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # En INFO, Pycord escribe identificadores y claves temporales de sesión.
    logging.getLogger("discord").setLevel(logging.WARNING)
    load_dotenv(ROOT / ".env")
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        sys.exit("Falta DISCORD_TOKEN en el archivo .env")
    log.info("Cargando Whisper 'small' (la primera vez se descarga)...")
    model = WhisperModel("small", device="cpu", compute_type="int8")
    Probe(model).run(token)


if __name__ == "__main__":
    main()
