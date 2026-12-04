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

_STOP = (
    r"(?:(?:para|deten|quita|apaga)(?:le|la)? (?:ya )?(?:(?:la )?musica|todo)"
    r"|(?:ya )?no mas(?: musica)?|detente|callate|silencio|stop)"
)

# "La siguiente que sea…": va primero en la cola sin cortar lo que suena.
_PLAY_NEXT = re.compile(
    r"^(?:(?:que )?(?:la )?(?:siguiente|proxima)(?: (?:cancion|rola))?(?: que)? sea"
    r"|(?:luego|despues(?: de (?:esta|esa))?)[,]? (?:pon(?:me|ga|gas)?|toca(?:me)?|que suene)"
    r"|(?:de|como) siguiente[,]? pon(?:me)?)[,:]? +(.+)$"
)
# "pon X como siguiente"
_PLAY_AS_NEXT = re.compile(r"^pon(?:me)? +(.+?)[,]? (?:como|de) (?:la )?siguiente$")

# Whisper confunde b y v ("Bete") y pega letras ("Bajel volumen").
# La orden debe ser la frase completa: "para" suelto pausa, "pon Para siempre" no.
_COMMANDS = [
    ("skip", r"(?:salta(?:la)?|saltar|siguiente|la siguiente|esa no|otra|skip|next)"),
    ("pause", r"(?:pausa(?:la)?|pausar|para(?:la)?|alto)"),
    ("stop", _STOP),
    ("version", r"(?:(?:pon(?:me)? )?(?:la )?otra version|(?:pon(?:me)? )?la otra|(?:esa )?no era(?: esa)?)"),
    ("auto_on", r"(?:(?:activa|pon) (?:el )?(?:modo )?automatico|modo automatico|(?:activa )?autoplay)"),
    ("auto_off", r"(?:(?:quita|desactiva|apaga) (?:el )?(?:modo )?(?:automatico|autoplay)|sin automatico)"),
    ("resume", r"(?:si(?:gue|ge)(?:le|n)?|sigan|continua(?:r)?|reanuda|dale|play)"),
    ("louder", r"(?:su[bv](?:ele|ale|el|al|e|a)(?: (?:(?:el|al) )?volumen)?|mas (?:alto|fuerte|volumen))"),
    ("quieter", r"(?:[bv]aj(?:ale|ele|al|el|a|e)(?: (?:(?:el|al) )?volumen)?|mas (?:bajo|suave|quedito))"),
    ("queue", r"(?:cola|la cola|ver (?:la )?cola|que sigue|que viene)"),
    ("clear", r"(?:limpia(?:r)? (?:la )?cola|borra (?:la )?cola)"),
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
    for action, pattern in (("play_next", _PLAY_NEXT), ("play_next", _PLAY_AS_NEXT), ("play", _PLAY)):
        match = pattern.match(plain)
        if match:
            return Intent(action, _clean_query(text[match.start(1) : match.end(1)]))
    return None


def _clean_query(query: str) -> str:
    return re.sub(
        r"^(?:la (?:canci[oó]n|rola)(?: de)?|una de|algo de)\s+", "", query, flags=re.IGNORECASE
    ).strip()
