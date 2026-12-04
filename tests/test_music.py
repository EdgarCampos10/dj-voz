from dj_voz.music import pick


def result(video_id, title, *artists):
    return {"videoId": video_id, "title": title, "artists": [{"name": a} for a in artists]}


RESULTS = [
    result("a", "Cuando Nadie Ve", "Morat"),
    result("b", "Besos En Guerra", "Morat", "Juanes"),
    result("c", "Besos en Guerra", "Karen Méndez"),
]


def test_talk_after_the_song_does_not_change_it():
    track = pick(RESULTS, "besos en guerra de Morat. Ahí viene uno, dale")
    assert track.video_id == "b"
    assert [t.video_id for t in track.others] == ["c"]


def test_the_search_order_is_kept_when_nothing_fits_better():
    assert pick(RESULTS, "cuando nadie ve de Morat").video_id == "a"
    assert pick(RESULTS, "la de los besos").video_id == "a"
    assert pick(RESULTS, "besos en guerra").video_id == "a"  # sin artista no hay certeza
    assert pick(RESULTS).video_id == "a"
    assert pick([], "algo") is None
