import pytest

from dj_voz.intents import Intent, parse, strip_wake_word


@pytest.mark.parametrize(
    "text",
    [
        "DJ, ponme Besos en guerra de Morat",
        "DJ, pone besos en guerra de Morat",
        "Dj ponme besos en guerra de morat.",
        "D.J. Ponme Besos en Guerra de Morat",
        "Di jei, ponme Besos en guerra de Morat",
        "Oye DJ, pon Besos en guerra de Morat",
    ],
)
def test_spoken_play(text):
    intent = parse(strip_wake_word(text))
    assert intent.action == "play"
    assert intent.query.lower() == "besos en guerra de morat"


@pytest.mark.parametrize(
    "text, action",
    [
        ("salta", "skip"),
        ("¡Salta!", "skip"),
        ("esa no", "skip"),
        ("pausa", "pause"),
        ("para", "pause"),
        ("sigue", "resume"),
        ("baja el volumen", "quieter"),
        ("súbele", "louder"),
        ("qué sigue", "queue"),
        ("vete, por favor", "leave"),
        ("entra", "join"),
        # Transcripciones reales de la fase 0.
        ("Salta", "skip"),
        ("Pausa", "pause"),
        ("Bajel Volumen", "quieter"),
        ("Bete", "leave"),
        ("siguen", "resume"),
        ("siguiente", "skip"),
    ],
)
def test_commands(text, action):
    assert parse(text) == Intent(action)


def test_song_title_that_looks_like_a_command():
    assert parse("pon Para siempre") == Intent("play", "Para siempre")


def test_link_is_kept_intact():
    url = "https://youtu.be/dQw4w9WgXcQ"
    assert parse(f"pon {url}") == Intent("play", url)


@pytest.mark.parametrize("text", ["ayer fui al cine", "la dj del bar", "yo pongo la mesa"])
def test_talk_without_wake_word_is_ignored(text):
    assert strip_wake_word(text) is None


def test_unknown_order():
    assert parse("qué hora es") is None
