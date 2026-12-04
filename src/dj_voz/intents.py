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
_NAME = r"(?:d\W?j\b\.?|di\W?(?:jei|jey|yei|yey)\b|dee\W?jay\b|(?:de|di)yei\b|yei\b)"
_WAKE = re.compile(r"^\W*(?:(?:oye|ey|hey)\W+)?" + _NAME + r"\W*", re.IGNORECASE)
_WAKE_ANYWHERE = re.compile(r"\b" + _NAME + r"\W*", re.IGNORECASE)
# Titubeos entre "DJ" y la orden.
_FILLERS = re.compile(
    r"^(?:(?:eh+|em+|mm+|este|a ver|oye|por favor|porfa|(?:me )?(?:puedes|podes|podrias))\b[\s,.]*)+"
)

# Lo que separa el verbo de la canción: al dudar, Whisper escribe "ponme, yochi".
_GAP = r"[\s,;:.]+"

_PLAY = re.compile(
    r"^(?:pon(?:me|nos|le|ga|game|e|es|er|erme)?|reprodu(?:ce|ceme|zca)|toca(?:me)?|play"
    r"|quiero (?:oir|escuchar)|(?:me )?pones)" + _GAP + r"(.+)$"
)

_STOP = (
    r"(?:(?:para|deten|quita|apaga)(?:le|la)? (?:ya )?(?:(?:la )?musica|todo)"
    r"|(?:ya )?no mas(?: musica)?|detente|callate|silencio|stop)"
)

# "La siguiente que sea…": va primero en la cola sin cortar lo que suena.
_PLAY_NEXT = re.compile(
    r"^(?:(?:que )?(?:la )?(?:siguiente|proxima)(?: (?:cancion|rola))?(?: que)? sea"
    r"|(?:luego|despues(?: de (?:esta|esa))?)[,]? (?:pon(?:me|ga|gas)?|toca(?:me)?|que suene)"
    r"|(?:de|como) siguiente[,]? pon(?:me)?)" + _GAP + r"(.+)$"
)
# "pon X como siguiente"
_PLAY_AS_NEXT = re.compile(r"^pon(?:me)?" + _GAP + r"(.+?)[,]? (?:como|de) (?:la )?siguiente$")

# Órdenes que quedaron a medias por una pausa: lo que falta viene en la frase siguiente.
_UNFINISHED = {"": "", "me": "ponme", "pon": "ponme", "ponme": "ponme", "pone": "ponme", "ponga": "ponme"}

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
    """Devuelve la orden dirigida al bot, o None si la frase no es para él.

    Al principio de la frase basta con "DJ". En medio de otra charla solo cuenta
    si lo que sigue es una orden, para no reaccionar a "la DJ del bar".
    """
    text = unicodedata.normalize("NFC", text.strip())
    plain = _plain(text)
    # La última mención seguida de una orden gana: suele ser la corrección.
    for later in reversed(list(_WAKE_ANYWHERE.finditer(plain))):
        order = text[later.end() :]
        if parse(order):
            return order
    match = _WAKE.match(plain)
    return text[match.end() :] if match else None


def mentions_wake_word(text: str) -> bool:
    """¿Se nombra al bot en algún punto? Sirve para el principio de una frase a medias."""
    return bool(_WAKE_ANYWHERE.search(_plain(unicodedata.normalize("NFC", text))))


def _simple(plain: str) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", plain).split())


def unfinished(order: str) -> str | None:
    """Si la orden quedó a medias, lo que hay que anteponer a la frase siguiente."""
    return _UNFINISHED.get(_simple(_plain(unicodedata.normalize("NFC", order))))


def parse(text: str) -> Intent | None:
    """Interpreta una orden que ya no lleva la palabra clave."""
    edges = " \t\n.,;:!¡?¿\"'"
    text = unicodedata.normalize("NFC", text).strip(edges)
    if filler := _FILLERS.match(_plain(text)):
        text = text[filler.end() :].strip(edges)
    if not text:
        return None
    plain = _plain(text)
    if command := _command(plain):
        return command
    for action, pattern in (("play_next", _PLAY_NEXT), ("play_next", _PLAY_AS_NEXT), ("play", _PLAY)):
        match = pattern.match(plain)
        if match:
            return Intent(action, _clean_query(text[match.start(1) : match.end(1)]))
    # "Salta. Oye, cúbreme": la orden es la primera frase; lo demás es charla.
    return _command(re.split(r"[.!?]", plain, maxsplit=1)[0])


def _command(plain: str) -> Intent | None:
    simple = _simple(plain)
    for name, pattern in _COMMAND_PATTERNS:
        if pattern.match(simple):
            return Intent(name)
    return None


def _clean_query(query: str) -> str:
    query = " ".join(re.sub(r"[,;]+(?=\s|$)", " ", query).split())
    return re.sub(
        r"^(?:la (?:canci[oó]n|rola)(?: de)?|una de|algo de)\s+", "", query, flags=re.IGNORECASE
    ).strip()
