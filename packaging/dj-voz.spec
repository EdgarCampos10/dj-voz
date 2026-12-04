# PyInstaller: dos programas que comparten carpeta.
#   "DJ voz.exe"   la ventana (sin consola)
#   dj-voz-bot.exe el bot; la ventana lo abre con la consola oculta
from importlib.util import find_spec
from pathlib import Path

from PyInstaller.utils.hooks import collect_all

ROOT = Path(SPECPATH).parent
datas = [(str(ROOT / "src" / "dj_voz" / "ui"), "dj_voz/ui")]
binaries, hidden = [], []
for package in ("discord", "davey", "faster_whisper", "ctranslate2", "av", "onnxruntime",
                "yt_dlp", "yt_dlp_ejs", "ytmusicapi"):
    d, b, h = collect_all(package)
    datas += d
    binaries += b
    hidden += h

# Librerías de NVIDIA, solo si está instalado el extra "gpu".
nvidia = find_spec("nvidia")
for folder in nvidia.submodule_search_locations if nvidia else []:
    for dll in Path(folder).glob("*/bin/*.dll"):
        binaries.append((str(dll), f"nvidia/{dll.parent.parent.name}/bin"))


def program(entry, name, console):
    analysis = Analysis(
        [str(ROOT / "packaging" / entry)],
        pathex=[str(ROOT / "src")],
        datas=datas,
        binaries=binaries,
        hiddenimports=hidden,
        excludes=["tkinter", "pytest"],
    )
    exe = EXE(
        PYZ(analysis.pure),
        analysis.scripts,
        exclude_binaries=True,
        name=name,
        console=console,
        icon=str(ROOT / "packaging" / "dj-voz.ico"),
        upx=False,
    )
    return exe, analysis.binaries, analysis.datas


COLLECT(*program("app_entry.py", "DJ voz", False), *program("bot_entry.py", "dj-voz-bot", True),
        name="DJ voz", upx=False)
