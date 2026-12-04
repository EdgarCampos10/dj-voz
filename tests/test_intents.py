import pytest

from dj_voz.intents import Intent, mentions_wake_word, parse, strip_wake_word, unfinished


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
        ("detente", "stop"),
        ("para la música", "stop"),
        ("quita la música", "stop"),
        ("ya no más", "stop"),
        ("la otra", "version"),
        ("ponme la otra", "version"),
        ("otra versión", "version"),
        ("esa no era", "version"),
        ("otra", "skip"),
        ("modo automático", "auto_on"),
        ("quita el automático", "auto_off"),
        ("limpia la cola", "clear"),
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


@pytest.mark.parametrize(
    "text",
    [
        "la siguiente que sea Rosa Pastel",
        "La siguiente que sea, Rosa Pastel.",
        "que la siguiente sea Rosa Pastel",
        "la próxima canción sea Rosa Pastel",
        "después pon Rosa Pastel",
        "después de esta ponme la canción Rosa Pastel",
        "luego pon Rosa Pastel",
        "pon Rosa Pastel como siguiente",
    ],
)
def test_play_next(text):
    assert parse(text) == Intent("play_next", "Rosa Pastel")


@pytest.mark.parametrize("title", ["Después de ti", "La siguiente", "Luego de ti"])
def test_titles_are_not_taken_as_play_next(title):
    assert parse(f"pon {title}") == Intent("play", title)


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


@pytest.mark.parametrize(
    "text, query",
    [
        # Transcripciones reales: al dudar antes de un nombre largo aparece una coma.
        (
            "DJ, ponme, yochi, de arcángel, de la ghetto, de Jowell y Randy",
            "yochi de arcángel de la ghetto de Jowell y Randy",
        ),
        ("DJ, ponme, si en tu mente estuve de Nesquite", "si en tu mente estuve de Nesquite"),
        ("DJ, pon, siento mente, estuve de Nesquite.", "siento mente estuve de Nesquite"),
        ("DJ. Ponme. Besos en guerra", "Besos en guerra"),
        ("DJ, ponme: 10,000 horas", "10,000 horas"),
    ],
)
def test_pauses_do_not_break_the_order(text, query):
    assert parse(strip_wake_word(text)) == Intent("play", query)


def test_pause_after_the_verb_of_play_next():
    assert parse("la siguiente que sea, Rosa, Pastel") == Intent("play_next", "Rosa Pastel")


@pytest.mark.parametrize(
    "order, prefix", [("", ""), ("me", "ponme"), ("Ponme...", "ponme"), ("pon,", "ponme")]
)
def test_unfinished_orders(order, prefix):
    assert unfinished(order) == prefix


@pytest.mark.parametrize("order", ["pausa", "ponme Rosa Pastel", "se llama"])
def test_finished_orders(order):
    assert unfinished(order) is None


@pytest.mark.parametrize(
    "text, action, query",
    [
        ("no manches, DJ ponme Besos en guerra", "play", "Besos en guerra"),
        ("ahí viene uno. DJ, salta", "skip", ""),
        ("DJ ponme Rosa, no, DJ ponme Besos en guerra", "play", "Besos en guerra"),
        ("corre corre DJ, pausa. Cúbreme", "pause", ""),
        ("DJ, eh, ponme Besos en guerra", "play", "Besos en guerra"),
        ("DJ, a ver, salta", "skip", ""),
        ("DJ, salta. Oye, cúbreme", "skip", ""),
        ("DJ, ¿me puedes poner Besos en guerra?", "play", "Besos en guerra"),
        ("DJ, ponme Got Us Falling in Love de DJ Snake", "play", "Got Us Falling in Love de DJ Snake"),
    ],
)
def test_orders_among_talk(text, action, query):
    assert parse(strip_wake_word(text)) == Intent(action, query)


@pytest.mark.parametrize("text", ["le dije al DJ que no", "mi DJ favorito es Tiesto"])
def test_mentioning_the_dj_is_not_an_order(text):
    assert strip_wake_word(text) is None
    assert mentions_wake_word(text)
