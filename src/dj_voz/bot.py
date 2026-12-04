"""Arranque del bot y conexión entre voz, órdenes y música."""

from __future__ import annotations

import argparse
import asyncio
import logging
import os
import sys
import threading
import time
from collections import Counter

import discord
from dotenv import load_dotenv

from . import config, diagnostics, instance, intents, music
from .listener import PhraseSink, Transcriber
from .player import Player
from .turns import Job, Turns

log = logging.getLogger("dj_voz")

HELP = (
    "Háblame en el canal de voz empezando por «DJ», o escríbeme mencionándome.\n"
    "`pon <canción o link de YouTube>`, `la siguiente que sea <canción>`, `la otra`, `salta`, `pausa`, `sigue`, `para la música`, "
    "`sube el volumen`, `baja el volumen`, `cola`, `limpia la cola`, `activa automático`, "
    "`quita el automático`, `entra`, `vete`\n"
    "Cuando se acaba lo pedido, sigo con canciones parecidas hasta que digas `para la música`."
)
# Tiempo para completar una orden que quedó a medias ("DJ… ponme…").
FINISH_WITHIN = 6.0
REPORT_EVERY = 30.0  # segundos entre informes de lo que se oye


def has_listeners(channel) -> bool:
    """¿Queda alguna persona? No pide el intent privilegiado de miembros."""
    for uid in channel.voice_states:
        if uid == channel.guild.me.id:
            continue
        member = channel.guild.get_member(uid)
        if member is None or not member.bot:
            return True
    return False


class Session:
    """Estado del bot en un servidor mientras está en un canal de voz."""

    def __init__(self, voice: discord.VoiceClient, channel, settings: config.Settings) -> None:
        self.voice = voice
        self.channel = channel
        self.sink = PhraseSink()
        self.player = Player(voice, self.say)
        self.player.volume = settings.volume / 100
        self.player.autoplay = settings.autoplay
        voice.start_recording(self.sink)
        self.alone_since: float | None = None
        self.phrases: Counter = Counter()  # frases oídas por persona desde el último informe
        self.called: Counter = Counter()  # de ellas, las que empezaban con "DJ"
        self.timings: list[float] = []  # lo que tardó cada transcripción
        self.orders = asyncio.Lock()  # las órdenes se cumplen en el orden en que se dijeron
        # Órdenes a medias por persona: (lo que anteponer, número de frase, plazo).
        self.unfinished: dict[int, tuple[str, int, float]] = {}
        self.next_report = time.monotonic() + REPORT_EVERY

    def abandoned(self, now: float, limit: float) -> bool:
        """True si lleva `limit` segundos sin ninguna persona en el canal."""
        channel = self.voice.channel
        if channel is None or has_listeners(channel):
            self.alone_since = None
            return False
        if self.alone_since is None:
            self.alone_since = now
        return now - self.alone_since >= limit

    def report(self, now: float, turns: Turns) -> None:
        if now < self.next_report:
            return
        self.next_report = now + REPORT_EVERY
        try:
            lines = diagnostics.report(self.voice, self.sink.take_received(), self.phrases, self.called)
            for line in lines:
                log.info(line)
            if self.timings:
                log.info(
                    "Transcripción: %d veces, media %.2f s, máxima %.2f s; en espera %d",
                    len(self.timings),
                    sum(self.timings) / len(self.timings),
                    max(self.timings),
                    len(turns),
                )
            if dropped := turns.take_dropped():
                log.warning("Frases sin transcribir por atraso: %d", dropped)
            if unreadable := diagnostics.unreadable.take():
                log.warning("Paquetes de voz ilegibles: %d", unreadable)
        except Exception:
            log.exception("No pude hacer el informe de voz")
        self.phrases.clear()
        self.called.clear()
        self.timings.clear()

    async def say(self, text: str) -> None:
        try:
            await self.channel.send(text, allowed_mentions=discord.AllowedMentions.none())
        except discord.HTTPException:
            log.exception("No pude escribir en el canal")

    def close(self) -> None:
        self.player.close()
        if self.voice.is_recording():
            self.voice.stop_recording()


class DJ(discord.Client):
    def __init__(self, transcriber: Transcriber, settings: config.Settings) -> None:
        super().__init__(intents=discord.Intents.default())
        self.transcriber = transcriber
        self.settings = settings
        self.sessions: dict[int, Session] = {}
        self.turns = Turns()
        self._pending = asyncio.Event()
        self._workers: list[asyncio.Task] = []
        self._joining = asyncio.Lock()
        self._orders: set[asyncio.Task] = set()

    async def on_ready(self) -> None:
        if not self._workers:
            self._workers = [
                asyncio.create_task(self._collect()),
                asyncio.create_task(self._understand()),
            ]
        log.info("Conectado como %s", self.user)

    async def on_voice_state_update(self, member, before, after) -> None:
        session = self.sessions.get(member.guild.id)
        if session is None or before.channel == after.channel:
            return
        channel = session.voice.channel
        if after.channel == channel:
            log.info("Entró %s al canal", member.id)
        elif before.channel == channel:
            log.info("Salió %s del canal", member.id)

    # --- Voz ---

    async def _collect(self) -> None:
        while True:
            await asyncio.sleep(0.2)
            for guild_id, session in list(self.sessions.items()):
                limit = self.settings.leave_minutes * 60
                if limit and session.abandoned(time.monotonic(), limit):
                    await self._leave_empty(guild_id, session)
                    continue
                now = time.monotonic()
                # Solo con GPU: en CPU reconocer el inicio tarda más que la frase.
                if self.transcriber.on_gpu:
                    for uid, number, pcm in session.sink.pop_openings():
                        self._enqueue(Job(guild_id, uid, number, pcm, now, opening=True))
                for uid, number, pcm in session.sink.pop_phrases():
                    session.phrases[uid] += 1
                    self._enqueue(Job(guild_id, uid, number, pcm, now))
                session.report(now, self.turns)
                if session.voice.is_connected() and not session.voice.is_recording():
                    log.warning("La escucha se detuvo; la reinicio")
                    try:
                        session.sink = PhraseSink()
                        session.voice.start_recording(session.sink)
                    except Exception:
                        log.exception("No pude volver a escuchar")

    async def _leave_empty(self, guild_id: int, session: Session) -> None:
        log.info("Canal vacío; salgo")
        try:
            await session.say("No queda nadie en el canal. Me salgo.")
            await self.leave(guild_id)
        except Exception:
            log.exception("No pude salir del canal vacío")

    async def leave_all(self) -> None:
        """Sale de todos los canales de voz antes de apagar."""
        for guild_id in list(self.sessions):
            try:
                await self.leave(guild_id)
            except Exception:
                log.exception("No pude salir de un canal al apagar")

    def _enqueue(self, job: Job) -> None:
        self.turns.add(job)
        self._pending.set()

    async def _understand(self) -> None:
        while True:
            job = self.turns.pop(time.monotonic())
            if job is None:
                self._pending.clear()
                await self._pending.wait()
                continue
            try:
                await self._attend(job)
            except Exception:
                log.exception("Falló al atender una frase")

    async def _attend(self, job: Job) -> None:
        session = self.sessions.get(job.guild_id)
        if session is None:
            return
        started = time.monotonic()
        text = await asyncio.to_thread(self.transcriber, job.pcm)
        session.timings.append(time.monotonic() - started)
        if job.opening:
            # Basta el principio para bajar la música y dar prioridad a la frase.
            called = intents.mentions_wake_word(text)
            self.turns.verdict(job, called)
            if called:
                session.player.duck(job.uid)
            return
        order = intents.strip_wake_word(text)

        pending = session.unfinished.get(job.uid)
        if pending and job.number > pending[1] and text:
            del session.unfinished[job.uid]
            if order is None and job.created <= pending[2]:
                # Continuación de lo que quedó a medias; si ya es una orden entera, va sola.
                order = text if intents.parse(text) else f"{pending[0]} {text}".strip()
                text = f"DJ, {order}"
        if order is None:
            session.player.unduck(job.uid)
            return

        session.called[job.uid] += 1
        # Solo se registra el texto dirigido al bot.
        log.info("Orden de voz de %s: %r", job.uid, text)
        prefix = intents.unfinished(order)
        if prefix is not None:
            until = job.created + FINISH_WITHIN
            session.unfinished[job.uid] = (prefix, job.number, until)
            self.turns.expect(job, until)
            session.player.duck(job.uid)
            return
        # Aparte, para seguir escuchando mientras se busca la canción.
        task = asyncio.create_task(self._obey(session, job.uid, text, intents.parse(order)))
        self._orders.add(task)
        task.add_done_callback(self._orders.discard)

    async def _obey(self, session: Session, uid: int, text: str, intent: intents.Intent | None) -> None:
        async with session.orders:
            try:
                if self.sessions.get(session.voice.guild.id) is not session:
                    return  # ya salió del canal
                if intent is None:
                    await session.say(f"No entendí: «{text}». Di: «DJ, ponme …»")
                else:
                    await self.execute(session, intent)
            except Exception:
                log.exception("Falló una orden de voz")
            finally:
                session.player.unduck(uid)

    # --- Texto ---

    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or not message.guild:
            return
        if self.user not in message.mentions:
            if any(role in message.guild.me.roles for role in message.role_mentions):
                # Discord no entrega el texto de un mensaje que solo menciona un rol.
                await message.channel.send(
                    f"Mencionaste el rol y así no puedo leer el mensaje. Menciona al usuario: {self.user.mention}"
                )
            return
        text = " ".join(w for w in message.content.split() if not w.startswith("<@"))
        spoken = intents.strip_wake_word(text)
        intent = intents.parse(text if spoken is None else spoken)
        log.info("Orden de texto: %r -> %s", text, intent)
        try:
            await self._from_text(message, intent)
        except Exception as exc:
            log.exception("Falló la orden de texto %r", text)
            await message.channel.send(f"Error: {type(exc).__name__}")

    async def _from_text(self, message: discord.Message, intent: intents.Intent | None) -> None:
        if intent is None or intent.action == "help":
            await message.channel.send(HELP)
            return
        session = self.sessions.get(message.guild.id)
        target = message.author.voice.channel if message.author.voice else None
        if intent.action in ("play", "play_next", "join"):
            if target is None:
                await message.channel.send("Primero entra a un canal de voz.")
                return
            session = await self.join(target, message.channel)
            if intent.action == "join":
                await session.say(
                    "Te escucho. Di «DJ, ponme…». Aviso: transcribo la voz de este canal; no guardo audio."
                )
                return
        elif session is None:
            await message.channel.send("No estoy en un canal de voz.")
            return
        elif target != session.voice.channel:
            await message.channel.send("Entra a mi canal de voz para mandarme.")
            return
        session.channel = message.channel
        await self.execute(session, intent)

    # --- Órdenes ---

    async def join(self, target, channel) -> Session:
        async with self._joining:
            session = self.sessions.get(target.guild.id)
            if session and session.voice.is_connected():
                if session.voice.channel != target:
                    await session.voice.move_to(target)
                return session
            if session:
                session.close()
            if target.guild.voice_client:
                await target.guild.voice_client.disconnect(force=True)
            voice = await target.connect()
            await asyncio.sleep(1)
            session = self.sessions[target.guild.id] = Session(voice, channel, self.settings)
            return session

    async def leave(self, guild_id: int) -> None:
        session = self.sessions.pop(guild_id, None)
        if session:
            session.close()
            await session.voice.disconnect(force=True)

    async def execute(self, session: Session, intent: intents.Intent) -> None:
        player = session.player
        match intent.action:
            case "play" | "play_next":
                try:
                    track = await asyncio.to_thread(music.find, intent.query)
                except music.NotFound as exc:
                    await session.say(str(exc))
                    return
                next_up = intent.action == "play_next"
                if next_up and player.current:
                    reply = "La siguiente será"
                else:
                    reply = "Pongo" if player.free else "En la cola:"
                await session.say(f"{reply} {track}")
                player.add(track, next_up=next_up)
            case "version":
                track = player.other_version()
                await session.say(f"Pongo la otra: {track}" if track else "No tengo otra versión de esa.")
            case "stop":
                await session.say("Paro la música." if player.stop() else "No hay nada sonando.")
            case "auto_on" | "auto_off":
                player.set_autoplay(intent.action == "auto_on")
                await session.say(f"Automático {'activado' if player.autoplay else 'desactivado'}.")
            case "skip":
                await session.say("Salto." if player.skip() else "No hay nada sonando.")
            case "pause":
                player.pause()
                await session.say("Pausa.")
            case "resume":
                player.resume()
                await session.say("Sigo.")
            case "louder" | "quieter":
                delta = 0.15 if intent.action == "louder" else -0.15
                await session.say(f"Volumen {player.change_volume(delta)}%.")
            case "queue":
                lines = [f"Suena {player.current}"] if player.current else []
                lines += [f"{n}. {t}" for n, t in enumerate(list(player.queue)[:10], 1)]
                if player.autoplay and player.radio and not player.queue:
                    lines.append(f"Luego, en automático: {player.radio[0]}")
                await session.say("\n".join(lines) or "La cola está vacía.")
            case "clear":
                player.clear()
                await session.say("Cola vacía.")
            case "leave":
                await session.say("Me voy.")
                await self.leave(session.voice.guild.id)
            case "help":
                await session.say(HELP)


def _watch_for_stop(event: int, parent: int | None, current: list[DJ]) -> None:
    """En otro hilo: apaga el bot cuando lo pidan o cuando se cierre la aplicación."""
    instance.wait_stop(event, parent)
    log.info("Apagando")
    if current and current[0].is_ready():
        bot = current[0]
        try:
            asyncio.run_coroutine_threadsafe(bot.leave_all(), bot.loop).result(timeout=8)
            # Sin esperar el resultado: al cerrar, el bucle cancela lo que quede.
            asyncio.run_coroutine_threadsafe(bot.close(), bot.loop)
            time.sleep(2)
        except Exception:
            log.exception("No pude apagar con orden")
    logging.shutdown()
    os._exit(0)  # también si aún está cargando el modelo


def _setup_logging(to_file: bool) -> None:
    handlers = None
    if to_file:
        config.LOG.parent.mkdir(parents=True, exist_ok=True)
        handlers = [logging.FileHandler(config.LOG, mode="w", encoding="utf-8")]
    logging.basicConfig(
        level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s", handlers=handlers
    )
    # En INFO, Pycord y los clientes HTTP escriben datos de sesión y mucho ruido.
    for noisy in ("discord", "httpx", "httpx2", "faster_whisper"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    diagnostics.watch_pycord()


def _run(parent: int | None) -> None:
    load_dotenv(config.ENV, encoding="utf-8-sig")
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        sys.exit("Falta el token del bot (DISCORD_TOKEN en .env)")
    current: list[DJ] = []
    event = instance.stop_event()
    if event:
        threading.Thread(target=_watch_for_stop, args=(event, parent, current), daemon=True).start()
    settings = config.load()
    log.info("Cargando Whisper %s...", settings.model)
    transcriber = Transcriber(settings.model, settings.device)
    log.info("Whisper listo en %s", "GPU" if transcriber.on_gpu else "CPU")
    current.append(DJ(transcriber, settings))
    try:
        current[0].run(token)
    except Exception:
        # Al apagar, Pycord puede intentar reconectar con la sesión ya cerrada.
        if not current[0].is_closed():
            raise


def check() -> None:
    """Prueba sin Discord que voz, búsqueda y audio funcionan en esta instalación."""
    _setup_logging(to_file=True)
    try:
        settings = config.load()
        transcriber = Transcriber(settings.model, settings.device)
        transcriber(bytes(192_000))
        log.info("Whisper listo en %s", "GPU" if transcriber.on_gpu else "CPU")
        track = music.find("besos en guerra morat")
        log.info("Búsqueda: %s; parecidas: %d", track, len(music.related(track.video_id, set())))
        source = discord.FFmpegPCMAudio(music.open_stream(track).url, options="-vn")
        encoder = discord.opus.Encoder()
        packet = encoder.encode(source.read(), encoder.SAMPLES_PER_FRAME)
        source.cleanup()
        import davey

        log.info("Audio: %d bytes Opus; DAVE %s. Todo bien.", len(packet), davey.__name__)
    except Exception:
        log.exception("La comprobación falló")
        sys.exit(1)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="dj-voz")
    parser.add_argument("--parent", type=int, help="proceso de la aplicación que lo enciende")
    parser.add_argument("--check", action="store_true", help="comprueba la instalación y termina")
    args = parser.parse_args(argv)
    if args.check:
        return check()
    if not instance.acquire():
        sys.exit("El bot ya está encendido.")
    _setup_logging(to_file=args.parent is not None)
    try:
        _run(args.parent)
    except SystemExit as exit_:
        if exit_.code:
            log.error("%s", exit_.code)
        raise
    except BaseException:
        log.exception("El bot se detuvo por un error")
        raise


if __name__ == "__main__":
    main()
