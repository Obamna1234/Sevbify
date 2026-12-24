"""PC: Sevbify remembers what you were on when it closes and shows it again, paused, when it opens; a song that was
still being found a moment ago is found and played; nothing is remembered in a Private Session."""
import json
import os

from core import session as S
from core.online.models import OnlineTrack
from core.online.remote_song import RemoteSong


def _songs(n=3):
    return [RemoteSong(OnlineTrack(title=f"Song {i}", artist="Sevbify Test Artist", duration_ms=200_000)) for i in range(n)]


def _forget_what_plays(window):
    window.pq.items, window.pq.original, window.pq.index = [], [], 0
    window.current_song = None


def _saved(window):
    with open(os.path.join(window.storage.data_dir, S.FILE), encoding="utf-8") as f:
        return json.load(f)


def test_what_you_were_on_comes_back_paused_with_its_queue_and_place(window, monkeypatch):
    started = []
    monkeypatch.setattr(window, "_start_current", lambda: started.append(1))
    songs = _songs()
    window.pq.items, window.pq.original, window.pq.index, window.pq.source_name = list(songs), list(songs), 1, "Road Trip"
    window._reached_playing, window.is_playing = True, True
    monkeypatch.setattr(window.player, "get_time", lambda: 61_000)
    window._remember_session()
    raw = _saved(window)
    assert raw["state"] == "playing" and raw["index"] == 1 and raw["position_ms"] == 61_000 and len(raw["tracks"]) == 3
    _forget_what_plays(window)
    window._restore_session({})
    assert [s.title for s in window.pq.items] == ["Song 0", "Song 1", "Song 2"] and window.pq.index == 1
    assert window.current_song.title == "Song 1" and window.pq.source_name == "Road Trip"
    assert not started                                          # shown, not played
    assert window._restore_seek == (window.current_song.key, 61_000)


def test_a_song_still_being_found_a_moment_ago_is_found_and_played(window, monkeypatch):
    started = []
    monkeypatch.setattr(window, "_start_current", lambda: started.append(window.pq.current.title))
    songs = _songs()
    S.save(window.storage.data_dir, S.pack("finding", "Search", songs, 2, 0))
    _forget_what_plays(window)
    window._restore_session({})
    assert started == ["Song 2"]
    # long ago: shown paused instead
    started.clear()
    S.save(window.storage.data_dir, S.pack("finding", "Search", songs, 2, 0, now_ms=1))
    _forget_what_plays(window)
    window._restore_session({})
    assert not started and window.current_song.title == "Song 2"


def test_nothing_is_remembered_in_a_private_session_and_nothing_replaces_what_already_plays(window, monkeypatch):
    monkeypatch.setattr(window, "_start_current", lambda: None)
    S.forget(window.storage.data_dir)
    songs = _songs()
    window.pq.items, window.pq.original, window.pq.index = list(songs), list(songs), 0
    window.private_session = True
    window._remember_session("playing")
    assert not os.path.exists(os.path.join(window.storage.data_dir, S.FILE))
    window.private_session = False
    window._remember_session("playing")
    assert os.path.exists(os.path.join(window.storage.data_dir, S.FILE))
    window._restore_session({})                                 # something is in the queue already: left alone
    assert window.pq.items == songs and getattr(window, "_restore_seek", None) is None
    # a damaged file is no session, and no error
    with open(os.path.join(window.storage.data_dir, S.FILE), "w", encoding="utf-8") as f:
        f.write("{not json")
    _forget_what_plays(window)
    window._restore_session({})
    assert window.pq.items == [] and window.current_song is None


def test_a_song_in_a_folder_that_is_scanned_later_still_comes_back(window, monkeypatch):
    monkeypatch.setattr(window, "_start_current", lambda: None)

    class Mine:
        is_remote, file_path, title, artist, duration = False, "/later/folder/my song.wav", "My song", "Me", 100_000
        from core.paths import PLACEHOLDER_IMAGE as album_cover_path
        key = "/later/folder/my song.wav"
    song = Mine()
    S.save(window.storage.data_dir, S.pack("paused", "Your Songs", [song], 0, 0))
    _forget_what_plays(window)
    window._session_settled = False
    window._restore_session({})                                 # first scan: the folder isn't in yet
    assert window.current_song is None and not window._session_settled
    from core.paths import normalise_path
    window._restore_session({normalise_path(song.file_path): song})
    assert window.current_song is song and window._session_settled
