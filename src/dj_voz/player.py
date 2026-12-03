"""Cola y reproducción de un servidor."""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import Awaitable, Callable

import discord

from . import music

log = logging.getLogger(__name__)

Say = Callable[[str], Awaitable[object]]


class Player:
    def __init__(self, voice: discord.VoiceClient, say: Say) -> None:
        self.voice = voice
        self.say = say
        self.queue: deque[music.Track] = deque()
        self.current: music.Track | None = None
        self._streams: dict[int, asyncio.Task[music.Stream]] = {}
        self.volume = 0.5
        self._wake = asyncio.Event()
        self._skip = False
        self._task = asyncio.create_task(self._run())

    def add(self, track: music.Track) -> None:
        # Se prepara el audio al encolar para no esperar entre canciones.
        self._streams[id(track)] = asyncio.create_task(asyncio.to_thread(music.open_stream, track))
        self.queue.append(track)
        self._wake.set()

    @property
    def idle(self) -> bool:
        return self.current is None and not self.queue

    def skip(self) -> bool:
        if self.current is None:
            return False
        self._skip = True
        self._halt()
        return True

    def pause(self) -> None:
        if self.voice.is_playing():
            self.voice.pause()

    def resume(self) -> None:
        if self.voice.is_paused():
            self.voice.resume()

    def change_volume(self, delta: float) -> int:
        self.volume = min(1.0, max(0.05, self.volume + delta))
        if isinstance(self.voice.source, discord.PCMVolumeTransformer):
            self.voice.source.volume = self.volume
        return round(self.volume * 100)

    def close(self) -> None:
        self.queue.clear()
        self._task.cancel()
        self._halt()

    def _halt(self) -> None:
        """Detiene solo la música. VoiceClient.stop() también apagaría la escucha."""
        if self.voice._player:
            self.voice._player.stop()

    async def _run(self) -> None:
        while True:
            if not self.queue:
                self._wake.clear()
                await self._wake.wait()
                continue
            self.current, self._skip = self.queue.popleft(), False
            try:
                await self._play(self.current)
            except Exception:
                log.exception("No se pudo reproducir %s", self.current.url)
                await self.say(f"No pude reproducir {self.current}.")
            finally:
                self.current = None

    async def _play(self, track: music.Track) -> None:
        stream = await self._streams.pop(id(track))
        if self._skip:
            return
        headers = "".join(f"{k}: {v}\r\n" for k, v in stream.headers.items())
        before = "-nostdin -reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5"
        if headers:
            before += f' -headers "{headers}"'
        source = discord.PCMVolumeTransformer(
            discord.FFmpegPCMAudio(stream.url, before_options=before, options="-vn"),
            volume=self.volume,
        )
        loop = asyncio.get_running_loop()
        done: asyncio.Future[Exception | None] = loop.create_future()

        def finished(error: Exception | None) -> None:
            # Se llama desde el hilo de audio.
            loop.call_soon_threadsafe(lambda: done.done() or done.set_result(error))

        self.voice.play(source, after=finished)
        error = await done
        if error:
            raise error
