"""Entiende órdenes en español, dichas o escritas."""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass


@dataclass(frozen=True)
class Intent:
    action: str
    query: str = ""


# Formas en que Whisper puede escribir "DJ" al principio de la frase.
_WAKE = re.compile(
    r"^\W*(?:(?:oye|ey|hey)\W+)?"
    r"(?:d\W?j\b\.?|di\W?(?:jei|jey|yei|yey)\b|dee\W?jay\b|(?:de|di)yei\b|yei\b)\W*",
    re.IGNORECASE,
)

_PLAY = re.compile(
    r"^(?:pon(?:me|nos|le|ga|game|e|es|er)?|reprodu(?:ce|ceme|zca)|toca(?:me)?|play"
    r"|quiero (?:oir|escuchar)|(?:me )?pones)\s+(.+)$"
)

# Whisper confunde b y v ("Bete") y pega letras ("Bajel volumen").
# La orden debe ser la frase completa: "para" suelto pausa, "pon Para siempre" no.
_COMMANDS = [
    ("skip", r"(?:salta(?:la)?|saltar|siguiente|la siguiente|esa no|otra|skip|next)"),
    ("pause", r"(?:pausa(?:la)?|pausar|detente|para(?:la)?|alto|stop)"),
    ("resume", r"(?:si(?:gue|ge)(?:le|n)?|sigan|continua(?:r)?|reanuda|dale|play)"),
    ("louder", r"(?:su[bv](?:ele|ale|el|al|e|a)(?: (?:(?:el|al) )?volumen)?|mas (?:alto|fuerte|volumen))"),
    ("quieter", r"(?:[bv]aj(?:ale|ele|al|el|a|e)(?: (?:(?:el|al) )?volumen)?|mas (?:bajo|suave|quedito))"),
    ("queue", r"(?:cola|la cola|ver (?:la )?cola|que sigue|que viene)"),
    ("clear", r"(?:limpia(?:r)? (?:la )?cola|quita todo|borra (?:la )?cola)"),
    ("leave", r"(?:[bv]ete|sal(?:te)?|adios|chao|bye|desconectate)"),
    ("join", r"(?:entra|ven|conectate)"),
    ("help", r"(?:ayuda|help|comandos)"),
]
_COMMAND_PATTERNS = [(name, re.compile(rf"^{pattern}(?: por favor)?$")) for name, pattern in _COMMANDS]


def _plain(text: str) -> str:
    """Minúsculas y sin tildes, conservando la longitud del texto."""
    return "".join(unicodedata.normalize("NFD", char)[0] for char in text).lower()


def strip_wake_word(text: str) -> str | None:
    """Devuelve lo que sigue a "DJ", o None si la frase no empieza así."""
    text = unicodedata.normalize("NFC", text.strip())
    match = _WAKE.match(_plain(text))
    return text[match.end() :] if match else None


def parse(text: str) -> Intent | None:
    """Interpreta una orden que ya no lleva la palabra clave."""
    text = unicodedata.normalize("NFC", text).strip(" \t\n.,;:!¡?¿\"'")
    if not text:
        return None
    plain = _plain(text)
    simple = " ".join(re.sub(r"[^\w\s]", " ", plain).split())
    for name, pattern in _COMMAND_PATTERNS:
        if pattern.match(simple):
            return Intent(name)
    match = _PLAY.match(plain)
    if match:
        query = text[match.start(1) :]
        query = re.sub(
            r"^(?:la (?:canci[oó]n|rola)(?: de)?|una de|algo de)\s+", "", query, flags=re.IGNORECASE
        )
        return Intent("play", query.strip())
    return None
