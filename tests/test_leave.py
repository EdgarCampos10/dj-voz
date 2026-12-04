from types import SimpleNamespace

from dj_voz.bot import Session, has_listeners


def channel(*uids, bots=()):
    guild = SimpleNamespace(
        me=SimpleNamespace(id=1),
        get_member=lambda uid: SimpleNamespace(bot=uid in bots) if uid != 99 else None,
    )
    return SimpleNamespace(guild=guild, voice_states=dict.fromkeys(uids))


def test_listeners_ignore_bots():
    assert not has_listeners(channel(1))
    assert not has_listeners(channel(1, 2, bots={2}))
    assert has_listeners(channel(1, 3))
    assert has_listeners(channel(1, 99))  # desconocido: se cuenta como persona


def test_leaves_only_after_the_whole_wait():
    session = Session.__new__(Session)
    session.voice, session.alone_since = SimpleNamespace(channel=channel(1)), None
    assert not session.abandoned(100, 300)
    assert not session.abandoned(399, 300)
    assert session.abandoned(400, 300)
    session.voice.channel = channel(1, 3)
    assert not session.abandoned(500, 300)
    session.voice.channel = channel(1)
    assert not session.abandoned(501, 300)  # vuelve a contar desde cero
