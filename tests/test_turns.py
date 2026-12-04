from dj_voz.turns import Job, Turns


def job(number, uid=1, created=0.0, opening=False):
    return Job(10, uid, number, b"", created, opening)


def test_called_phrase_goes_first():
    turns = Turns()
    turns.add(job(1, uid=1))
    opening = job(2, uid=2, created=0.1, opening=True)
    turns.add(opening)
    assert turns.pop(0.2).number == 1  # a igual prioridad, por llegada
    assert turns.pop(0.2) == opening
    turns.add(job(3, uid=3, created=0.2))
    turns.verdict(opening, True)
    turns.add(job(2, uid=2, created=0.5))
    assert turns.pop(0.6).number == 2


def test_chatter_waits_and_expires():
    turns = Turns()
    opening = job(1, opening=True)
    turns.add(opening)
    turns.pop(0.0)
    turns.verdict(opening, False)
    turns.add(job(1))
    turns.add(job(2, uid=2, created=1.0))
    assert turns.pop(1.0).number == 2
    assert turns.pop(5.5) is None
    assert turns.take_dropped() == 1


def test_whole_phrase_replaces_its_opening():
    turns = Turns()
    turns.add(job(1, opening=True))
    turns.add(job(1))
    assert not turns.pop(0.0).opening
    assert turns.pop(0.0) is None
    assert turns.take_dropped() == 0


def test_only_the_latest_phrase_of_each_person_waits():
    turns = Turns()
    turns.add(job(1))
    turns.add(job(2, created=1.0))
    assert turns.pop(1.0).number == 2
    assert turns.pop(1.0) is None
    assert turns.take_dropped() == 1


def test_a_called_phrase_is_not_replaced_by_later_talk():
    turns = Turns()
    opening = job(1, opening=True)
    turns.add(opening)
    turns.pop(0.0)
    turns.verdict(opening, True)
    turns.add(job(1))
    turns.add(job(2, created=1.0))
    assert [turns.pop(1.0).number, turns.pop(1.0).number] == [1, 2]


def test_what_follows_an_unfinished_order_is_called():
    turns = Turns()
    turns.expect(job(1), until=6.0)
    turns.add(job(2, uid=2, created=1.0))
    turns.add(job(3, created=2.0))
    assert [turns.pop(2.0).number, turns.pop(2.0).number] == [3, 2]
    turns.add(job(4, uid=2, created=6.5))
    turns.add(job(5, created=7.0))  # fuera de plazo: espera su turno
    assert turns.pop(7.0).number == 4
