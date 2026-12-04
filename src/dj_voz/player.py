"""Cola y reproducción de un servidor."""

from __future__ import annotations

import asyncio
import logging
from collections import deque
from collections.abc import Awaitable, Callable
from dataclasses import replace

import discord

from . import music

log = logging.getLogger(__name__)

Say = Callable[[str], Awaitable[object]]

DUCKED = 0.25  # parte del volumen mientras alguien habla con el bot
MAX_FAILURES = 3


class Player:
    """Reproduce lo que se pide y, cuando se acaba, sigue con canciones parecidas."""

    def __init__(self, voice: discord.VoiceClient, say: Say) -> None:
        self.voice = voice
        self.say = say
        self.queue: deque[music.Track] = deque()  # lo pedido
        self.radio: deque[music.Track] = deque()  # lo que sigue en automático
        self.current: music.Track | None = None
        self.autoplay = True
        self._seed = ""  # canción de la que parte la radio; vacía = no continuar
        self._played: set[str] = set()
        self._generation = 0  # cambia cuando una orden deja obsoleta la radio
        self._failures = 0
        self._streams: dict[int, asyncio.Task[music.Stream]] = {}
        self.volume = 0.5
        self._ducks: dict[int, asyncio.TimerHandle] = {}
        self._wake = asyncio.Event()
        self._skip = False
        self._task = asyncio.create_task(self._run())

    # --- Órdenes ---

    @property
    def free(self) -> bool:
        """Lo siguiente que se pida sonará ya."""
        return not self.queue and (self.current is None or self.current.auto)

    def add(self, track: music.Track, *, next_up: bool = False) -> None:
        """next_up la pone primera en la cola sin cortar lo que suena."""
        interrupt = not next_up and self.free and self.current is not None
        self._reseed(track.video_id)
        self._prepare(track)
        if next_up:
            self.queue.appendleft(track)
        else:
            self.queue.append(track)
        if interrupt:
            self.skip()
        self._wake.set()

    def other_version(self) -> music.Track | None:
        """Cambia lo que suena por el siguiente resultado de la misma búsqueda."""
        if self.current is None or not self.current.others:
            return None
        first, *rest = self.current.others
        track = replace(first, others=tuple(rest))
        self._reseed(track.video_id)
        self._prepare(track)
        self.queue.appendleft(track)
        self.skip()
        return track

    def skip(self) -> bool:
        if self.current is None:
            return False
        self._skip = True
        self._halt()
        return True

    def stop(self) -> bool:
        """Calla y no sigue hasta que se pida otra canción."""
        was_busy = self.current is not None or bool(self.queue)
        self.clear()
        self._reseed("")
        self.skip()
        return was_busy

    def clear(self) -> None:
        for track in self.queue:
            self._discard(track)
        self.queue.clear()

    def set_autoplay(self, enabled: bool) -> None:
        self.autoplay = enabled
        if enabled and self.current and self.current.video_id:
            self._reseed(self.current.video_id)
        else:
            self._reseed(self._seed)
        self._wake.set()

    def pause(self) -> None:
        if self.voice.is_playing():
            self.voice.pause()

    def resume(self) -> None:
        if self.voice.is_paused():
            self.voice.resume()

    def change_volume(self, delta: float) -> int:
        self.volume = min(1.0, max(0.05, self.volume + delta))
        self._apply_volume()
        return round(self.volume * 100)

    def duck(self, key: int, timeout: float = 8.0) -> None:
        """Baja la música mientras alguien le habla al bot."""
        self.unduck(key)
        self._ducks[key] = asyncio.get_running_loop().call_later(timeout, self.unduck, key)
        self._apply_volume()

    def unduck(self, key: int) -> None:
        timer = self._ducks.pop(key, None)
        if timer:
            timer.cancel()
            self._apply_volume()

    def close(self) -> None:
        self.clear()
        self._reseed("")
        for key in list(self._ducks):
            self.unduck(key)
        self._task.cancel()
        self._halt()

    # --- Interno ---

    def _heard_volume(self) -> float:
        return self.volume * DUCKED if self._ducks else self.volume

    def _apply_volume(self) -> None:
        if isinstance(self.voice.source, discord.PCMVolumeTransformer):
            self.voice.source.volume = self._heard_volume()

    def _halt(self) -> None:
        """Detiene solo la música. VoiceClient.stop() también apagaría la escucha."""
        if self.voice._player:
            self.voice._player.stop()

    def _prepare(self, track: music.Track) -> None:
        # Se prepara el audio por adelantado para no esperar entre canciones.
        if id(track) not in self._streams:
            self._streams[id(track)] = asyncio.create_task(asyncio.to_thread(music.open_stream, track))

    def _discard(self, track: music.Track) -> None:
        task = self._streams.pop(id(track), None)
        if task:
            task.cancel()

    def _reseed(self, video_id: str) -> None:
        for track in self.radio:
            self._discard(track)
        self.radio.clear()
        self._seed = video_id
        self._generation += 1

    async def _fill_radio(self) -> None:
        if self.radio or not (self.autoplay and self._seed):
            return
        generation = self._generation
        try:
            tracks = await asyncio.to_thread(music.related, self._seed, set(self._played))
        except Exception:
            log.exception("No pude buscar canciones parecidas")
            return
        if generation == self._generation and not self.radio and tracks:
            self.radio.extend(tracks)
            self._seed = tracks[-1].video_id  # la siguiente tanda parte de aquí

    async def _next(self) -> music.Track | None:
        if self.queue:
            return self.queue.popleft()
        await self._fill_radio()
        if self.queue:  # pidieron algo mientras se buscaba
            return self.queue.popleft()
        if self.autoplay and self.radio:
            return self.radio.popleft()
        return None

    async def _run(self) -> None:
        while True:
            self._wake.clear()
            track = await self._next()
            if track is None:
                await self._wake.wait()
                continue
            self.current, self._skip = track, False
            self._played.add(track.video_id)
            try:
                await self._play(track)
                self._failures = 0
            except Exception:
                log.exception("No se pudo reproducir %s", track.url)
                await self.say(f"No pude reproducir {track}.")
                self._failures += 1
                if self._failures >= MAX_FAILURES:
                    self._failures = 0
                    self.stop()
                    await self.say("Fallaron varias seguidas. Paro la música.")
            finally:
                self.current = None

    async def _prepare_next(self) -> None:
        if not self.queue:
            await self._fill_radio()
            if self.radio and not self.queue:
                self._prepare(self.radio[0])

    async def _play(self, track: music.Track) -> None:
        self._prepare(track)
        task = self._streams.pop(id(track))
        stream = await task
        if self._skip:
            return
        headers = "".join(f"{k}: {v}\r\n" for k, v in stream.headers.items())
        before = "-nostdin -reconnect 1 -reconnect_streamed 1 -reconnect_delay_max 5"
        if headers:
            before += f' -headers "{headers}"'
        source = discord.PCMVolumeTransformer(
            discord.FFmpegPCMAudio(stream.url, before_options=before, options="-vn"),
            volume=self._heard_volume(),
        )
        loop = asyncio.get_running_loop()
        done: asyncio.Future[Exception | None] = loop.create_future()

        def finished(error: Exception | None) -> None:
            # Se llama desde el hilo de audio.
            loop.call_soon_threadsafe(lambda: done.done() or done.set_result(error))

        self.voice.play(source, after=finished)
        if track.auto:
            await self.say(f"Sigo con {track}")
        await self._prepare_next()
        error = await done
        if error:
            raise error
