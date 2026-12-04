"""Informe periódico de lo que se oye de cada persona. Solo cifras, nunca lo dicho."""

from __future__ import annotations

import logging
from collections import Counter


class UnreadablePackets(logging.Filter):
    """Cuenta los paquetes que Pycord no puede descifrar, sin escribir una traza por cada uno."""

    _MESSAGES = ("Critical error at AEAD", "CryptoError while decoding")

    def __init__(self) -> None:
        super().__init__()
        self.count = 0

    def filter(self, record: logging.LogRecord) -> bool:
        message = str(record.msg)
        if not message.startswith(self._MESSAGES):
            return True
        if message.startswith(self._MESSAGES[1]):
            self.count += 1
        return False

    def take(self) -> int:
        count, self.count = self.count, 0
        return count


unreadable = UnreadablePackets()


def watch_pycord() -> None:
    logging.getLogger("discord.voice.receive.reader").addFilter(unreadable)


def report(voice, received: dict[int, float], phrases: Counter, called: Counter) -> list[str]:
    """Una línea por persona del canal, para saber en qué paso se pierde su voz."""
    channel = voice.channel
    if channel is None:
        return []
    session = voice._connection.dave_session
    group = set(session.get_user_ids()) if session else set()
    lines = []
    for uid in channel.voice_states:
        if uid == channel.guild.me.id:
            continue
        line = f"Oído {uid}: audio {received.get(uid, 0):.1f} s, frases {phrases[uid]}, con DJ {called[uid]}"
        line += f", canal de audio {'sí' if uid in voice._id_to_ssrc else 'NO'}"
        if session:
            line += f", en cifrado {'sí' if str(uid) in group else 'NO'}"
            try:
                stats = session.get_decryption_stats(uid)
            except ValueError:  # davey: no hay descifrador para esa persona
                stats = None
                line += ", sin llave"
            if stats:
                line += f", descifrados {stats.successes}, fallos {stats.failures}"
        lines.append(line)
    return lines
