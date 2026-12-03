"""Arranque del bot y conexión entre voz, órdenes y música."""

from __future__ import annotations

import asyncio
import logging
import os
import sys
import time

import discord
from dotenv import load_dotenv

from . import intents, music
from .listener import PhraseSink, Transcriber
from .player import Player

log = logging.getLogger("dj_voz")

HELP = (
    "Háblame en el canal de voz empezando por «DJ», o escríbeme mencionándome.\n"
    "`pon <canción o link de YouTube>`, `salta`, `pausa`, `sigue`, `sube`, `baja`, "
    "`cola`, `limpia la cola`, `entra`, `vete`"
)
# Con más espera que esta, una frase ya no se atiende.
STALE_AFTER = 20.0


class Session:
    """Estado del bot en un servidor mientras está en un canal de voz."""

    def __init__(self, voice: discord.VoiceClient, channel) -> None:
        self.voice = voice
        self.channel = channel
        self.sink = PhraseSink()
        self.player = Player(voice, self.say)
        voice.start_recording(self.sink)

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
    def __init__(self, transcriber: Transcriber) -> None:
        super().__init__(intents=discord.Intents.default())
        self.transcriber = transcriber
        self.sessions: dict[int, Session] = {}
        self.phrases: asyncio.Queue = asyncio.Queue()
        self._workers: list[asyncio.Task] = []
        self._joining = asyncio.Lock()

    async def on_ready(self) -> None:
        if not self._workers:
            self._workers = [
                asyncio.create_task(self._collect()),
                asyncio.create_task(self._understand()),
            ]
        log.info("Conectado como %s", self.user)

    # --- Voz ---

    async def _collect(self) -> None:
        while True:
            await asyncio.sleep(0.2)
            for guild_id, session in list(self.sessions.items()):
                for uid, pcm in session.sink.pop_phrases():
                    self.phrases.put_nowait((time.monotonic(), guild_id, uid, pcm))
                if session.voice.is_connected() and not session.voice.is_recording():
                    log.warning("La escucha se detuvo; la reinicio")
                    try:
                        session.sink = PhraseSink()
                        session.voice.start_recording(session.sink)
                    except Exception:
                        log.exception("No pude volver a escuchar")

    async def _understand(self) -> None:
        while True:
            created, guild_id, uid, pcm = await self.phrases.get()
            if time.monotonic() - created > STALE_AFTER:
                log.warning("Frase descartada por antigua")
                continue
            try:
                text = await asyncio.to_thread(self.transcriber, pcm)
                order = intents.strip_wake_word(text)
                session = self.sessions.get(guild_id)
                if order is None or session is None:
                    continue
                # Solo se registra el texto dirigido al bot.
                log.info("Orden de voz de %s: %r", uid, text)
                intent = intents.parse(order)
                if intent is None:
                    await session.say(f"No entendí: «{text}»")
                else:
                    await self.execute(session, intent)
            except Exception:
                log.exception("Falló una orden de voz")

    # --- Texto ---

    async def on_message(self, message: discord.Message) -> None:
        if message.author.bot or not message.guild:
            return
        if self.user not in message.mentions:
            if any(role in message.guild.me.roles for role in message.role_mentions):
                await message.channel.send(f"Mencionaste el rol. Menciona al usuario: {self.user.mention}")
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
        if intent.action in ("play", "join"):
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
            session = self.sessions[target.guild.id] = Session(voice, channel)
            return session

    async def leave(self, guild_id: int) -> None:
        session = self.sessions.pop(guild_id, None)
        if session:
            session.close()
            await session.voice.disconnect(force=True)

    async def execute(self, session: Session, intent: intents.Intent) -> None:
        player = session.player
        match intent.action:
            case "play":
                try:
                    track = await asyncio.to_thread(music.find, intent.query)
                except music.NotFound as exc:
                    await session.say(str(exc))
                    return
                await session.say(f"{'Pongo' if player.idle else 'En la cola:'} {track}")
                player.add(track)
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
                await session.say("\n".join(lines) or "La cola está vacía.")
            case "clear":
                player.queue.clear()
                await session.say("Cola vacía.")
            case "leave":
                await session.say("Me voy.")
                await self.leave(session.voice.guild.id)
            case "help":
                await session.say(HELP)


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    # En INFO, Pycord y los clientes HTTP escriben datos de sesión y mucho ruido.
    for noisy in ("discord", "httpx", "httpx2", "faster_whisper"):
        logging.getLogger(noisy).setLevel(logging.WARNING)
    load_dotenv()
    token = os.getenv("DISCORD_TOKEN")
    if not token:
        sys.exit("Falta DISCORD_TOKEN en el archivo .env")
    log.info("Cargando Whisper...")
    DJ(Transcriber(os.getenv("WHISPER_MODEL", "small"))).run(token)


if __name__ == "__main__":
    main()
