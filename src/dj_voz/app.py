"""Aplicación de escritorio: una ventana para encender, apagar y configurar el bot.

Cerrar la ventana apaga el bot.
"""

from __future__ import annotations

import ctypes
import os
import re
import shutil
import subprocess
import sys
import threading
import time
from dataclasses import asdict
from pathlib import Path

from . import config, instance

UI = Path(__file__).with_name("ui") / "index.html"
_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
STOP_TIMEOUT = 12.0


def bot_command() -> list[str]:
    """El bot corre aparte, con consola oculta, para que sus programas no abran ventanas."""
    if config.FROZEN:
        command = [str(Path(sys.executable).with_name("dj-voz-bot.exe"))]
    else:
        command = [str(Path(sys.executable).with_name("python.exe")), "-m", "dj_voz.bot"]
    return [*command, "--parent", str(os.getpid())]


def read_log(path: Path = config.LOG, lines: int = 500) -> list[str]:
    try:
        return path.read_text(encoding="utf-8", errors="replace").splitlines()[-lines:]
    except OSError:
        return []


def status(running: bool, log_lines: list[str]) -> tuple[str, str]:
    """Estado ("off", "starting" u "on") y procesador en uso."""
    if not running:
        return "off", ""
    text = "\n".join(log_lines)
    device = re.findall(r"Whisper listo en (\w+)", text)
    return ("on" if "Conectado como" in text else "starting"), (device[-1] if device else "")


class Api:
    """Lo que la ventana puede pedir. Los métodos sin guion bajo se llaman desde JavaScript."""

    def __init__(self) -> None:
        self._process: subprocess.Popen | None = None
        self._lock = threading.Lock()
        self._error = ""
        self._stopping = False

    def state(self) -> dict:
        running = instance.running()
        lines = read_log()
        process = self._process
        starting = process is not None and process.poll() is None
        if process is not None and process.poll() is not None:
            if process.returncode and not self._stopping:
                self._error = "El bot se cerró. Revisa el registro."
            self._process = None
        state, device = status(running, lines)
        if state == "off" and starting:
            state = "starting"
        return {
            "state": state,
            "device": device,
            "error": self._error,
            "log": lines[-60:],
            "settings": asdict(config.load()),
            "token": config.has_token(),
            "missing": [name for name in ("ffmpeg", "deno") if shutil.which(name) is None],
        }

    def start(self, settings: dict) -> str:
        with self._lock:
            self._save(settings)
            if not config.has_token():
                return "Falta el token del bot. Pégalo en «Token del bot»."
            if instance.running() or (self._process and self._process.poll() is None):
                return ""
            self._error, self._stopping = "", False
            config.LOG.parent.mkdir(parents=True, exist_ok=True)
            config.LOG.write_text("", encoding="utf-8")
            self._process = subprocess.Popen(
                bot_command(),
                cwd=config.DATA,
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                creationflags=_NO_WINDOW,
            )
            return ""

    def stop(self) -> str:
        with self._lock:
            self._error, self._stopping = "", True
            process = self._process
            instance.request_stop()
            limit = time.monotonic() + STOP_TIMEOUT
            while time.monotonic() < limit:
                if not instance.running() and (process is None or process.poll() is not None):
                    break
                instance.request_stop()  # puede que aún no hubiera creado el evento
                time.sleep(0.2)
            else:
                if process and process.poll() is None:
                    subprocess.run(
                        ["taskkill", "/PID", str(process.pid), "/T", "/F"],
                        capture_output=True,
                        creationflags=_NO_WINDOW,
                        check=False,
                    )
            self._process = None
            return "" if not instance.running() else "No pude apagar el bot."

    def save(self, settings: dict) -> str:
        """Guarda y, si el bot está encendido, lo reinicia para aplicar los cambios."""
        if not instance.running():
            with self._lock:
                self._save(settings)
            return ""
        return self.stop() or self.start(settings)

    def set_token(self, token: str) -> str:
        try:
            config.save_token(token)
        except (ValueError, OSError) as error:
            return str(error)
        return ""

    def open_log(self) -> None:
        if config.LOG.exists():
            os.startfile(config.LOG)

    @staticmethod
    def _save(settings: dict) -> None:
        current = asdict(config.load())
        current.update({k: v for k, v in settings.items() if k in current})
        config.save(config.Settings(**current))


def main() -> None:
    import webview

    if not instance.acquire(instance.APP):
        ctypes.windll.user32.MessageBoxW(None, "DJ voz ya está abierto.", "DJ voz", 0x40)
        return
    config.DATA.mkdir(parents=True, exist_ok=True)
    api = Api()
    webview.create_window(
        "DJ voz", str(UI), js_api=api, width=520, height=820, min_size=(440, 600), background_color="#0e0f14"
    )
    try:
        webview.start()
    finally:
        api.stop()  # cerrar la ventana apaga el bot


if __name__ == "__main__":
    main()
