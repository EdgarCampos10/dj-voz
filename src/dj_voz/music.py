"""Busca canciones y obtiene su audio. Las funciones son bloqueantes."""

from __future__ import annotations

import re
import time
import unicodedata
from dataclasses import dataclass, replace

import yt_dlp
from ytmusicapi import YTMusic

_YOUTUBE_URL = re.compile(r"https?://(?:www\.|m\.|music\.)?(?:youtube\.com|youtu\.be)/\S+")
_YDL_OPTIONS = {"format": "bestaudio/best", "quiet": True, "noplaylist": True}


class NotFound(Exception):
    pass


@dataclass
class Track:
    url: str
    title: str
    artists: str = ""
    video_id: str = ""
    # Otros resultados con el mismo título, para pedir "la otra".
    others: tuple[Track, ...] = ()
    auto: bool = False  # la eligió la reproducción automática

    def __str__(self) -> str:
        return f"*{self.title}*" + (f", {self.artists}" if self.artists else "")


@dataclass
class Stream:
    url: str
    headers: dict[str, str]


def _from_result(result: dict) -> Track:
    video_id = result["videoId"]
    artists = ", ".join(a["name"] for a in result.get("artists") or [])
    url = f"https://www.youtube.com/watch?v={video_id}"
    return Track(url, result["title"], artists, video_id)


def _title_key(title: str) -> str:
    """Título comparable: sin tildes, signos ni lo que va entre paréntesis."""
    plain = unicodedata.normalize("NFD", re.sub(r"[(\[].*?[)\]]", " ", title))
    return " ".join(re.findall(r"[a-z0-9]+", plain.lower()))


def _words(text: str) -> set[str]:
    return set(_title_key(text).split())


def _best(tracks: list[Track], query: str) -> Track:
    """El primer resultado, salvo que otro encaje claramente mejor con lo dicho.

    Si en la petición se cuela charla, el buscador puede poner delante otra canción.
    Solo se cambia por una cuyo título completo y artista aparezcan en la petición.
    """
    said = _words(query)

    def titled(track: Track) -> bool:
        words = _words(track.title)
        return bool(words) and words <= said

    def by_artist(track: Track) -> bool:
        return any(len(w) > 3 and w in said for w in _title_key(track.artists).split())

    if titled(tracks[0]):
        return tracks[0]
    matches = [t for t in tracks[1:] if titled(t) and by_artist(t)]
    # A igualdad, max conserva el orden del buscador.
    return max(matches, key=lambda t: len(_words(t.title)), default=tracks[0])


def pick(results: list[dict], query: str = "") -> Track | None:
    """El mejor resultado, con las demás versiones de la misma canción."""
    tracks = [_from_result(r) for r in results if r.get("videoId")]
    if not tracks:
        return None
    best = _best(tracks, query)
    key = _title_key(best.title)
    others = tuple(t for t in tracks if t is not best and _title_key(t.title) == key)
    return replace(best, others=others)


def find(query: str) -> Track:
    link = _YOUTUBE_URL.search(query)
    if link:
        url = link.group(0).rstrip(">")
        with yt_dlp.YoutubeDL(_YDL_OPTIONS) as ydl:
            info = ydl.extract_info(url, download=False, process=False)
        return Track(url, info.get("title") or url, info.get("uploader") or "", info.get("id") or "")
    if "://" in query:
        raise NotFound("Por ahora solo acepto links de YouTube.")
    track = pick(YTMusic().search(query, filter="songs", limit=10), query)
    if track is None:
        raise NotFound(f"No encontré «{query}».")
    return track


def related(video_id: str, exclude: set[str]) -> list[Track]:
    """Canciones parecidas, según la radio de YouTube Music."""
    playlist = YTMusic().get_watch_playlist(videoId=video_id, radio=True, limit=25)
    tracks = []
    for result in playlist.get("tracks") or []:
        if result.get("videoId") and result["videoId"] not in exclude and result.get("title"):
            tracks.append(replace(_from_result(result), auto=True))
    return tracks


def open_stream(track: Track) -> Stream:
    """La dirección del audio caduca: pedirla justo antes de reproducir."""
    with yt_dlp.YoutubeDL(_YDL_OPTIONS) as ydl:
        info = ydl.extract_info(track.url, download=False)
    # YouTube responde 403 si el audio se pide antes de la hora que indica.
    wait = (info.get("available_at") or 0) - time.time()
    if wait > 0:
        time.sleep(min(wait + 0.5, 30))
    return Stream(info["url"], info.get("http_headers") or {})
