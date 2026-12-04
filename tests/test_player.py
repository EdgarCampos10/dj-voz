import asyncio

import pytest

from dj_voz import music
from dj_voz.player import Player


def result(video_id, title, artist):
    return {"videoId": video_id, "title": title, "artists": [{"name": artist}]}


def test_pick_keeps_only_versions_of_the_same_song():
    track = music.pick(
        [
            result("a", "Rosa Pastel", "Belanova"),
            result("b", "Rosa pastel", "Any Cemar"),
            result("c", "Cada Que...", "Belanova"),
            result("d", "Rosa Pastel (Extended Mix)", "Mark Stereo"),
        ]
    )
    assert track.video_id == "a"
    assert [t.video_id for t in track.others] == ["b", "d"]


class FakeVoice:
    """Cada canción "suena" hasta que la detienen o el test la termina."""

    source = None

    def __init__(self):
        self.after = None
        self._player = self

    def play(self, source, after):
        self.after = after

    def stop(self):
        after, self.after = self.after, None
        if after:
            after(None)

    def is_playing(self):
        return self.after is not None

    def is_paused(self):
        return False


@pytest.fixture
def fake_audio(monkeypatch):
    monkeypatch.setattr(music, "open_stream", lambda track: music.Stream("x", {}))
    monkeypatch.setattr(
        music,
        "related",
        lambda seed, exclude: [
            music.Track("u", n, video_id=n, auto=True) for n in ("r1", "r2", "r3") if n not in exclude
        ],
    )
    monkeypatch.setattr("discord.FFmpegPCMAudio", lambda *a, **k: None)
    monkeypatch.setattr("discord.PCMVolumeTransformer", lambda source, volume: type("S", (), {})())
    # isinstance() necesita un tipo real después de sustituir la clase.
    monkeypatch.setattr(Player, "_apply_volume", lambda self: None)


async def playing(player, title):
    for _ in range(200):
        if player.current and player.current.title == title and player.voice.is_playing():
            return
        await asyncio.sleep(0.01)
    raise AssertionError(f"esperaba {title}, suena {player.current}")


def run(scenario):
    async def main():
        said = []

        async def say(text):
            said.append(text)

        player = Player(FakeVoice(), say)
        try:
            await scenario(player)
        finally:
            player.close()

    asyncio.run(main())


def song(name, **kwargs):
    return music.Track("u", name, video_id=name, **kwargs)


def test_continues_on_its_own_until_told_to_stop(fake_audio):
    async def scenario(player):
        player.add(song("pedida"))
        await playing(player, "pedida")
        player.voice.stop()  # termina sola
        await playing(player, "r1")
        player.skip()
        await playing(player, "r2")
        player.stop()
        await asyncio.sleep(0.1)
        assert player.current is None and not player.voice.is_playing()

    run(scenario)


def test_request_interrupts_automatic_song_but_waits_for_requested(fake_audio):
    async def scenario(player):
        player.add(song("una"))
        await playing(player, "una")
        player.add(song("dos"))
        assert player.current.title == "una"
        player.voice.stop()
        await playing(player, "dos")
        player.voice.stop()
        await playing(player, "r1")
        player.add(song("tres"))
        await playing(player, "tres")

    run(scenario)


def test_play_next_goes_first_without_cutting(fake_audio):
    async def scenario(player):
        player.add(song("una"))
        await playing(player, "una")
        player.voice.stop()
        await playing(player, "r1")
        player.add(song("luego"), next_up=True)
        player.add(song("despues"))  # no debe cortar la automática: hay algo antes
        assert player.current.title == "r1"
        player.voice.stop()
        await playing(player, "luego")
        player.add(song("final"))
        player.add(song("antes"), next_up=True)
        assert [t.title for t in player.queue] == ["antes", "despues", "final"]

    run(scenario)


def test_other_version_replaces_current_song(fake_audio):
    async def scenario(player):
        player.add(song("original", others=(song("version"),)))
        await playing(player, "original")
        assert player.other_version().title == "version"
        await playing(player, "version")
        assert player.other_version() is None

    run(scenario)


def test_without_autoplay_it_ends(fake_audio):
    async def scenario(player):
        player.set_autoplay(False)
        player.add(song("sola"))
        await playing(player, "sola")
        player.voice.stop()
        await asyncio.sleep(0.1)
        assert player.current is None

    run(scenario)
