import threading
import uuid

import pytest

from dj_voz import config, instance
from dj_voz.app import Api, status


def test_settings_survive_a_round_trip(tmp_path, monkeypatch):
    monkeypatch.delenv("WHISPER_DEVICE", raising=False)
    monkeypatch.delenv("WHISPER_MODEL", raising=False)
    path = tmp_path / "config.json"
    assert config.load(path) == config.Settings()
    chosen = config.Settings(device="cpu", model="base", volume=30, autoplay=False)
    config.save(chosen, path)
    assert config.load(path) == chosen


def test_bad_settings_fall_back(tmp_path, monkeypatch):
    monkeypatch.setenv("WHISPER_DEVICE", "cpu")
    path = tmp_path / "config.json"
    path.write_text('{"device": "tostadora", "volume": 900}', encoding="utf-8")
    loaded = config.load(path)
    assert (loaded.device, loaded.volume) == ("auto", 100)
    path.write_text("roto", encoding="utf-8")
    assert config.load(path).device == "cpu"


def test_status():
    assert status(False, ["Conectado como DJ"]) == ("off", "")
    assert status(True, ["Cargando Whisper small..."]) == ("starting", "")
    assert status(True, ["Whisper listo en GPU", "Conectado como DJ"]) == ("on", "GPU")


def test_token_is_saved_without_losing_other_lines(tmp_path):
    path = tmp_path / ".env"
    assert not config.has_token(path)
    path.write_text("DISCORD_TOKEN=\nWHISPER_DEVICE=cpu\n", encoding="utf-8")
    assert not config.has_token(path)
    config.save_token("  abc.def  ", path)
    assert config.has_token(path)
    assert path.read_text(encoding="utf-8") == "DISCORD_TOKEN=abc.def\nWHISPER_DEVICE=cpu\n"
    with pytest.raises(ValueError):
        config.save_token("dos palabras", path)


def test_window_only_changes_known_settings(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "PATH", tmp_path / "config.json")
    monkeypatch.setattr(config.load, "__defaults__", (config.PATH,))
    monkeypatch.setattr(config.save, "__defaults__", (config.PATH,))
    Api._save({"volume": 20, "otra_cosa": 1})
    assert config.load().volume == 20


def test_marks_and_stop_signal():
    name = f"Local\\dj-voz-test-{uuid.uuid4().hex}"
    assert not instance.running(name)
    assert instance.acquire(name)
    assert instance.running(name)
    assert not instance.acquire(name)
    assert not instance.request_stop(name)
    event = instance.stop_event(name)
    waiter = threading.Thread(target=instance.wait_stop, args=(event,), daemon=True)
    waiter.start()
    assert instance.request_stop(name)
    waiter.join(timeout=2)
    assert not waiter.is_alive()
