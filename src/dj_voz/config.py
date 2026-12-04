"""Ajustes que se cambian desde el panel. El token sigue solo en .env."""

from __future__ import annotations

import json
import logging
import os
import sys
from dataclasses import asdict, dataclass
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))  # empaquetado como .exe
ROOT = Path(__file__).resolve().parents[2]
# Instalada, la aplicación guarda sus datos en la carpeta del usuario; si no, en el proyecto.
DATA = Path(os.environ["LOCALAPPDATA"], "dj-voz") if FROZEN else ROOT
PATH = DATA / "config.json"
ENV = DATA / ".env"
LOG = DATA / "logs" / "dj.log"
DEVICES = ("auto", "cpu", "cuda")
MODELS = ("tiny", "base", "small", "medium")

log = logging.getLogger(__name__)


@dataclass
class Settings:
    device: str = "auto"
    model: str = "small"
    volume: int = 50
    autoplay: bool = True
    leave_minutes: int = 5  # salir si el canal queda vacío; 0 = nunca


def load(path: Path = PATH) -> Settings:
    """Valores por defecto, luego las variables de entorno y luego config.json."""
    data = {"device": os.getenv("WHISPER_DEVICE"), "model": os.getenv("WHISPER_MODEL")}
    try:
        data.update(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        pass
    except (OSError, ValueError, TypeError):
        log.warning("No pude leer %s; uso los valores por defecto", path.name)
    settings = Settings()
    if data.get("device") in DEVICES:
        settings.device = data["device"]
    if data.get("model"):
        settings.model = str(data["model"])
    if isinstance(data.get("volume"), int):
        settings.volume = min(100, max(5, data["volume"]))
    if isinstance(data.get("autoplay"), bool):
        settings.autoplay = data["autoplay"]
    if isinstance(data.get("leave_minutes"), int):
        settings.leave_minutes = min(120, max(0, data["leave_minutes"]))
    return settings


def has_token(path: Path = ENV) -> bool:
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return False
    return any(line.startswith("DISCORD_TOKEN=") and line.partition("=")[2].strip() for line in lines)


def save_token(token: str, path: Path = ENV) -> None:
    """Escribe el token en .env conservando las demás líneas."""
    token = token.strip()
    if not token or any(c.isspace() for c in token):
        raise ValueError("Ese texto no parece un token.")
    try:
        lines = path.read_text(encoding="utf-8-sig").splitlines()
    except FileNotFoundError:
        lines = []
    lines = [line for line in lines if not line.startswith("DISCORD_TOKEN=")]
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join([f"DISCORD_TOKEN={token}", *lines]) + "\n", encoding="utf-8")


def save(settings: Settings, path: Path = PATH) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(asdict(settings), indent=2) + "\n", encoding="utf-8")
