"""Busca canciones y obtiene su audio. Las funciones son bloqueantes."""

from __future__ import annotations

import re
import time
from dataclasses import dataclass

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

    def __str__(self) -> str:
        return f"*{self.title}*" + (f", {self.artists}" if self.artists else "")


@dataclass
class Stream:
    url: str
    headers: dict[str, str]


def find(query: str) -> Track:
    link = _YOUTUBE_URL.search(query)
    if link:
        url = link.group(0).rstrip(">")
        with yt_dlp.YoutubeDL(_YDL_OPTIONS) as ydl:
            info = ydl.extract_info(url, download=False, process=False)
        return Track(url, info.get("title") or url, info.get("uploader") or "")
    if "://" in query:
        raise NotFound("Por ahora solo acepto links de YouTube.")
    for result in YTMusic().search(query, filter="songs", limit=5):
        if result.get("videoId"):
            artists = ", ".join(a["name"] for a in result.get("artists") or [])
            url = f"https://www.youtube.com/watch?v={result['videoId']}"
            return Track(url, result["title"], artists)
    raise NotFound(f"No encontré «{query}».")


def open_stream(track: Track) -> Stream:
    """La dirección del audio caduca: pedirla justo antes de reproducir."""
    with yt_dlp.YoutubeDL(_YDL_OPTIONS) as ydl:
        info = ydl.extract_info(track.url, download=False)
    # YouTube responde 403 si el audio se pide antes de la hora que indica.
    wait = (info.get("available_at") or 0) - time.time()
    if wait > 0:
        time.sleep(min(wait + 0.5, 30))
    return Stream(info["url"], info.get("http_headers") or {})
