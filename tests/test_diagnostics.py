import logging
from collections import Counter
from types import SimpleNamespace

from dj_voz import diagnostics


def test_report_shows_where_a_voice_is_lost():
    guild = SimpleNamespace(me=SimpleNamespace(id=1))
    channel = SimpleNamespace(guild=guild, voice_states=dict.fromkeys([1, 2, 3]))

    def stats(uid):
        if uid != 2:
            raise ValueError("NoDecryptorForUser")
        return SimpleNamespace(successes=5, failures=0)

    dave = SimpleNamespace(get_user_ids=lambda: ["1", "2"], get_decryption_stats=stats)
    voice = SimpleNamespace(
        channel=channel, _id_to_ssrc={2: 99}, _connection=SimpleNamespace(dave_session=dave)
    )
    lines = diagnostics.report(voice, {2: 4.0}, Counter({2: 2}), Counter({2: 1}))
    assert lines == [
        "Oído 2: audio 4.0 s, frases 2, con DJ 1, canal de audio sí, en cifrado sí, descifrados 5, fallos 0",
        "Oído 3: audio 0.0 s, frases 0, con DJ 0, canal de audio NO, en cifrado NO, sin llave",
    ]


def test_unreadable_packets_are_counted_not_dumped():
    packets = diagnostics.UnreadablePackets()

    def record(message):
        return logging.LogRecord("x", logging.ERROR, "x", 1, message, (), None)

    assert not packets.filter(record("Critical error at AEAD: %s"))
    assert not packets.filter(record("CryptoError while decoding a voice packet"))
    assert packets.filter(record("otra cosa"))
    assert packets.take() == 1
    assert packets.take() == 0
