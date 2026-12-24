"""Carrying on after the app was closed: the same cases as SessionLogicTest.kt and SessionLogicTests.swift."""
import json
import os

from core import session as S
from core.online.models import OnlineTrack
from core.online.remote_song import RemoteSong

MIN = 60_000


class Local:
    is_remote = False

    def __init__(self, path):
        self.file_path, self.title = path, os.path.basename(path)


def remote(title):
    return RemoteSong(OnlineTrack(title=title, artist="Sevbify Test Artist", duration_ms=200_000))


def test_a_song_still_being_found_carries_on_when_you_are_back_soon():
    assert S.on_open("finding", 1000, 1000 + 2 * MIN, 5) == "continue"
    assert S.on_open("finding", 1000, 1000 + 15 * MIN, 5) == "continue"
    assert S.on_open("finding", 1000, 1000 + 16 * MIN, 5) == "paused"       # long ago: no surprise music
    assert S.on_open("finding", 5000, 1000, 5) == "paused"                  # the clock went back


def test_what_was_playing_or_paused_comes_back_paused_and_nothing_saved_is_nothing():
    assert S.on_open("playing", 0, 10, 3) == "paused"
    assert S.on_open("paused", 0, 400 * 24 * 60 * MIN, 3) == "paused"
    assert S.on_open("playing", 0, 10, 0) == "none"
    assert S.on_open("", 0, 10, 3) == "none"
    assert S.on_open("something else", 0, 10, 3) == "none"


def test_a_long_queue_keeps_the_songs_around_the_one_playing():
    assert S.window(0, 0) == (-1, -1)
    assert S.window(10, 4) == (0, 9)
    assert S.window(300, 299) == (0, 299)
    assert S.window(1000, 0) == (0, 299)
    assert S.window(1000, 500) == (450, 749)
    assert S.window(1000, 999) == (700, 999)
    assert S.window(1000, 5000) == (700, 999)
    a, b = S.window(2000, 1234)
    assert a <= 1234 <= b and b - a + 1 == 300


def test_a_restored_song_starts_where_it_was_unless_that_is_the_start_or_the_end():
    assert S.start_at(60_000, 200_000) == 60_000
    assert S.start_at(3_000, 200_000) == 0
    assert S.start_at(190_000, 200_000) == 0
    assert S.start_at(60_000, 0) == 60_000


def test_a_session_survives_being_saved_and_read_back(tmp_path):
    songs = [Local("/music/a.mp3"), remote("Online one"), Local("/music/c.mp3")]
    S.save(str(tmp_path), S.pack("playing", "Road Trip", songs, 1, 61_000, now_ms=5))
    by_path = {s.file_path: s for s in songs if not getattr(s, "is_remote", False)}
    got = S.unpack(S.load(str(tmp_path)), by_path.get, lambda d: RemoteSong(OnlineTrack.from_dict(d)))
    state, saved_at, source, back, index, pos = got
    assert (state, saved_at, source, index, pos) == ("playing", 5, "Road Trip", 1, 61_000)
    assert back[0] is songs[0] and back[2] is songs[2] and back[1].title == "Online one" and back[1].is_remote
    if os.name == "posix":
        assert oct(os.stat(tmp_path / S.FILE).st_mode & 0o777) == "0o600"   # only you can read it


def test_songs_that_are_gone_are_left_out_and_the_place_follows_the_song():
    songs = [Local("/m/a.mp3"), Local("/m/b.mp3"), Local("/m/c.mp3")]
    packed = S.pack("paused", "", songs, 2, 0, now_ms=1)
    by_path = {"/m/a.mp3": songs[0], "/m/c.mp3": songs[2]}                   # b was deleted
    got = S.unpack(packed, by_path.get, lambda d: None)
    assert got[3] == [songs[0], songs[2]] and got[4] == 1
    assert S.unpack(packed, {"/m/a.mp3": songs[0]}.get, lambda d: None) is None   # the song itself is gone: no session


def test_a_long_queue_is_cut_and_a_damaged_or_huge_file_is_no_session(tmp_path):
    songs = [Local(f"/m/{i}.mp3") for i in range(1000)]
    packed = S.pack("playing", "x" * 500, songs, 500, 0, now_ms=1)
    assert len(packed["tracks"]) == 300 and packed["tracks"][packed["index"]] == {"path": "/m/500.mp3"}
    assert len(packed["source"]) == 200
    assert S.pack("playing", "", [], 0, 0) is None
    for bad in ("", "not json", "[1, 2]", '{"tracks": 5}', '{"tracks": [{"path": 7}], "index": "x"}',
                '{"tracks": [{"track": {"title": ""}}]}', '{"tracks": [null, 3, "a"], "index": 0}'):
        (tmp_path / S.FILE).write_text(bad, encoding="utf-8")
        raw = S.load(str(tmp_path))
        assert raw is None or S.unpack(raw, lambda p: None, lambda d: None) is None, bad
    (tmp_path / S.FILE).write_text(json.dumps({"tracks": [{"path": "/m/a.mp3"}], "pad": "x" * 4_100_000}), encoding="utf-8")
    assert S.load(str(tmp_path)) is None
    S.forget(str(tmp_path))
    assert S.load(str(tmp_path)) is None
    S.forget(str(tmp_path))                                                  # twice is fine
