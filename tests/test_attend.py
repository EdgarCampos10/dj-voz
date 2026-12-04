import asyncio
from types import SimpleNamespace

from dj_voz.bot import DJ, Session
from dj_voz.turns import Job, Turns


def run(phrases):
    """Pasa frases ya transcritas por el bot; devuelve las órdenes cumplidas y lo que dijo."""

    async def scenario():
        done, said = [], []
        session = Session.__new__(Session)
        session.timings, session.called, session.unfinished = [], {1: 0}, {}
        session.orders = asyncio.Lock()
        session.voice = SimpleNamespace(guild=SimpleNamespace(id=10))
        session.player = SimpleNamespace(duck=lambda uid: None, unduck=lambda uid: None)

        async def say(text):
            said.append(text)

        async def execute(_, intent):
            done.append((intent.action, intent.query))

        session.say = say
        texts = iter(text for text, _ in phrases)
        bot = DJ.__new__(DJ)
        bot.sessions, bot.turns, bot._orders = {10: session}, Turns(), set()
        bot.transcriber = lambda pcm: next(texts)
        bot.execute = execute
        for number, (_, created) in enumerate(phrases, 1):
            await bot._attend(Job(10, 1, number, b"", created))
        await asyncio.gather(*bot._orders)
        return done, said

    return asyncio.run(scenario())


def test_order_cut_by_a_pause_is_joined():
    assert run([("DJ, me", 0.0), ("pones Rosa Pastel", 2.0)])[0] == [("play", "Rosa Pastel")]
    assert run([("DJ, ponme", 0.0), ("Rosa Pastel", 2.0)])[0] == [("play", "Rosa Pastel")]
    assert run([("DJ.", 0.0), ("pausa", 2.0)])[0] == [("pause", "")]


def test_noise_does_not_break_the_wait():
    assert run([("DJ, ponme", 0.0), ("", 1.0), ("Rosa Pastel", 2.0)])[0] == [("play", "Rosa Pastel")]


def test_late_talk_is_not_joined():
    assert run([("DJ, ponme", 0.0), ("vamos a la tienda", 20.0)]) == ([], [])


def test_unknown_order_gets_a_hint():
    done, said = run([("DJ, si en tu mente estuve", 0.0)])
    assert done == []
    assert "Di: «DJ, ponme …»" in said[0]
