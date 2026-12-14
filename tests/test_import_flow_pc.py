"""The PC's import flow: what a link is, a profile import one playlist at a time with reasons, the activity log."""
from core import import_sources as S
from core.online.models import OnlineTrack
from core.online.remote_song import RemoteSong

from test_import import wait_until


def _head(name, link, n=2, kind="playlist"):
    return {"name": name, "cover_url": "", "owner": "", "truncated": False, "kind": kind, "origin": "deezer",
            "source_link": link, "tracks": [OnlineTrack(title=f"{name} {i}", artist="Someone") for i in range(n)]}


def test_a_link_sevbify_cannot_use_is_explained_before_anything_happens(window):
    assert "doesn't know that link" in window.import_problem("https://example.com/x")
    assert "signed in" in window.import_problem("https://music.apple.com/profile/someone")
    assert window.import_problem("") == "Paste a link first."
    for ok in ("https://www.deezer.com/playlist/1", "https://m.soundcloud.com/someone/sets/a-set",
               "https://link.deezer.com/s/abc", "sevbify://playlist/abc",
               "https://open.spotify.com/track/11dFghVXANMlKmJXsNCbNl"):
        assert window.import_problem(ok) == ""


def test_profile_import_goes_one_at_a_time_keeps_reasons_and_logs_them(window, qapp, monkeypatch, tmp_path):
    from core import activity_log
    activity_log.start(str(tmp_path / "log"))
    window.user_data.online_enabled = True
    seen = []

    def one(net, link, jam="", sleep=None, should_stop=lambda: False, note=None):
        seen.append(link)
        if link.endswith("/3"):
            return {"ok": False, "reason": "The site was too busy (it asked Sevbify to slow down) (4 tries)", "tries": 4}
        return {"ok": True, "tries": 1, "playlist": _head("List " + link[-1], link, kind="album" if link.endswith("/2") else "playlist")}
    monkeypatch.setattr(S, "import_one", one)
    monkeypatch.setattr("time.sleep", lambda s: None)
    summaries = []
    monkeypatch.setattr(window, "import_summary_dialog", summaries.append)
    items = [{"link": f"https://www.deezer.com/playlist/{i}", "name": f"Listed {i}", "songs": 2, "kind": "playlist"} for i in (1, 2, 3)]
    was_open = window.open_playlist
    run = window.run_import("Mika", items)
    assert wait_until(qapp, lambda: bool(summaries))
    assert seen == [it["link"] for it in items]                                       # in order, one at a time
    assert [(r["state"], r["note"]) for r in run["rows"]] == [
        ("done", ""), ("done", ""), ("skipped", "The site was too busy (it asked Sevbify to slow down) (4 tries)")]
    made = {p.name: p for p in window.playlists}
    assert made["List 1"].source_link == items[0]["link"] and made["List 1"].kind == ""
    assert made["List 2"].kind == "album"
    assert window.open_playlist is was_open                                           # the page you were on is left alone
    text = activity_log.recent_text()
    assert "finished: 2 of 3 playlists · 1 skipped" in text and "skipped “Listed 3”: The site was too busy" in text
    assert not window._import_run["running"]


def test_a_second_import_waits_for_the_first(window, monkeypatch):
    window.user_data.online_enabled = True
    window._import_run = {"running": True, "rows": []}
    said = []
    window.show_status = lambda text, *a, **k: said.append(text)
    assert window.run_import("x", [{"link": "https://www.deezer.com/playlist/1", "name": "A", "songs": 1}]) is None
    assert said == ["An import is already running."]


def test_storage_remembers_the_link_and_album(window):
    pl = window._add_imported(_head("An Album", "https://www.deezer.com/album/9", kind="album"), show=False)
    window.save_now()
    stored = next(p for p in window.user_data.playlists if p.name == "An Album")
    assert stored.source_link == "https://www.deezer.com/album/9" and stored.kind == "album"
    assert pl.kind == "album"


def test_two_copies_of_a_song_in_one_playlist_only_the_one_playing_is_lit(window, qapp):
    """The owner's phone showed both rows green: the same title by the same artist from two albums. Same rule on the PC."""
    from PyQt6.QtGui import QBrush
    from ui import track_table
    head = {"name": "Twice", "cover_url": "", "owner": "", "truncated": False, "kind": "playlist", "origin": "spotify",
            "source_link": "", "tracks": [OnlineTrack(title="Same Song", artist="Someone", album="First"),
                                          OnlineTrack(title="Other", artist="Someone"),
                                          OnlineTrack(title="Same Song", artist="Someone", album="Second")]}
    pl = window._add_imported(head)
    table = window.pl_table
    assert [table.song_at(r).title for r in range(table.rowCount())] == ["Same Song", "Other", "Same Song"]
    table.set_current(pl.songs[2])
    green = QBrush(track_table.GREEN).color()
    lit = [table.item(r, 1).foreground().color() == green for r in range(table.rowCount())]
    assert lit == [False, False, True]
    table.set_current(OnlineTrack(title="Same Song", artist="Someone") and type(pl.songs[0])(OnlineTrack(title="Same Song", artist="Someone")))
    lit = [table.item(r, 1).foreground().color() == green for r in range(table.rowCount())]
    assert lit == [True, False, True]                    # playing from somewhere else: the matching songs are lit


def test_checking_for_new_songs_keeps_same_named_songs_as_separate_rows(window):
    """Found by review before beta.54: refreshing a playlist from its link turned two songs that count as the same
    (the song listed twice, or "Song" and "Song - Remastered 2011") into one row shown twice; the other was lost."""
    link = "https://www.deezer.com/playlist/77"
    first = {"name": "Twins", "origin": "deezer", "kind": "playlist", "cover_url": "", "source_link": link,
             "tracks": [OnlineTrack(title="Song", artist="Someone", album="First"),
                        OnlineTrack(title="Other", artist="Someone")]}
    pl = window._add_imported(first, show=False)
    kept = pl.songs[0]
    again = dict(first, tracks=[OnlineTrack(title="Song", artist="Someone", album="First"),
                                OnlineTrack(title="Song - Remastered 2011", artist="Someone", album="Second"),
                                OnlineTrack(title="Other", artist="Someone"),
                                OnlineTrack(title="Song", artist="Someone", album="First")])
    same = window._add_imported(again, show=False)
    assert same is pl and len(pl.songs) == 4
    assert pl.songs[0] is kept                                          # the entry you had stays where it was
    assert len({id(s) for s in pl.songs}) == 4                          # four rows, four different entries
    assert [s.title for s in pl.songs] == ["Song", "Song - Remastered 2011", "Other", "Song"]


def test_checking_for_new_songs_never_drops_what_you_had(window):
    """The same cases as the phones' PlaylistLogic tests: songs the link no longer has, songs you added yourself and
    extra copies all stay (after the link's songs); checking twice changes nothing."""
    link = "https://www.deezer.com/playlist/78"
    head = {"name": "Keeper", "origin": "deezer", "kind": "playlist", "cover_url": "", "source_link": link,
            "tracks": [OnlineTrack(title="A", artist="Someone"), OnlineTrack(title="Gone Later", artist="Someone"),
                       OnlineTrack(title="A", artist="Someone")]}
    pl = window._add_imported(head, show=False)
    first_a, gone, second_a = pl.songs
    own = RemoteSong(OnlineTrack(title="My Own", artist="Me"))
    pl.songs.insert(0, own)
    again = dict(head, tracks=[OnlineTrack(title="A", artist="Someone"), OnlineTrack(title="New", artist="Someone")])
    window._add_imported(again, show=False)
    assert [s.title for s in pl.songs] == ["A", "New", "My Own", "Gone Later", "A"]
    assert pl.songs[0] is first_a and pl.songs[2] is own and pl.songs[3] is gone and pl.songs[4] is second_a
    before = list(pl.songs)
    window._add_imported(again, show=False)
    assert len(pl.songs) == 5 and all(a is b for a, b in zip(before, pl.songs))


def _file_song(window, folder, name):
    """A song file of yours with no tags, the way the app holds it."""
    from conftest import make_wav
    from core.models import Song
    path = folder / name
    make_wav(path, 0.3, 440)
    song = Song(str(path))
    window.songs.append(song)
    return song


def test_checking_for_new_songs_knows_your_own_files(window, audio_dir):
    """Found by review before beta.54: a playlist whose song had been swapped for your own file got that song
    added again at every check when the file is only known by its name ("Artist - Title", no tags) or as the file
    Sevbify saved for it. The playlist grew by one each time."""
    link = "https://www.deezer.com/playlist/79"
    song, other, third = (OnlineTrack(title="Song", artist="Someone"), OnlineTrack(title="Other", artist="Someone"),
                          OnlineTrack(title="Third", artist="Someone"))
    head = {"name": "Mine too", "origin": "deezer", "kind": "playlist", "cover_url": "", "source_link": link,
            "tracks": [song, other, third]}
    pl = window._add_imported(head, show=False)
    by_name = _file_song(window, audio_dir, "Someone - Song.wav")          # no tags: known by its file name
    saved = _file_song(window, audio_dir, "zz download 0042.wav")          # known as the file saved for "Other"
    window._downloaded_paths[other.key] = saved.key
    pl.songs[0], pl.songs[1] = by_name, saved
    for _ in range(3):
        window._add_imported(dict(head, tracks=[OnlineTrack(title="Song", artist="Someone"),
                                                OnlineTrack(title="Other", artist="Someone"),
                                                OnlineTrack(title="Third", artist="Someone")]), show=False)
        assert len(pl.songs) == 3
        assert pl.songs[0] is by_name and pl.songs[1] is saved


def test_checking_for_new_songs_keeps_both_copies_of_one_file(window, audio_dir):
    """Found by review before beta.54: the same file in a playlist twice came back once."""
    link = "https://www.deezer.com/playlist/80"
    head = {"name": "Twice", "origin": "deezer", "kind": "playlist", "cover_url": "", "source_link": link,
            "tracks": [OnlineTrack(title="Song", artist="Someone"), OnlineTrack(title="Other", artist="Someone")]}
    pl = window._add_imported(head, show=False)
    mine = _file_song(window, audio_dir, "Someone - Song.wav")
    other = pl.songs[1]
    pl.songs = [mine, other, mine]
    window._add_imported(dict(head, tracks=list(head["tracks"])), show=False)
    assert pl.songs[0] is mine and pl.songs[1] is other and pl.songs[2] is mine and len(pl.songs) == 3
    twice = dict(head, tracks=[OnlineTrack(title="Song", artist="Someone"), OnlineTrack(title="Song", artist="Someone"),
                               OnlineTrack(title="Other", artist="Someone")])
    window._add_imported(twice, show=False)                              # the link lists it twice: both are yours
    assert [s is mine for s in pl.songs] == [True, True, False] and len(pl.songs) == 3


def test_an_artists_albums_are_called_albums(window, qapp, monkeypatch, tmp_path):
    from core import activity_log
    activity_log.start(str(tmp_path / "log"))
    window.user_data.online_enabled = True
    monkeypatch.setattr(S, "import_one", lambda net, link, *a, **k: {"ok": True, "tries": 1,
                                                                 "playlist": _head("Record", link, kind="album")})
    monkeypatch.setattr("time.sleep", lambda s: None)
    said = []
    monkeypatch.setattr(window, "show_status", lambda text, *a, **k: said.append(text))
    run = window.run_import("A band", [{"link": "https://www.deezer.com/album/5", "name": "Record", "songs": 2,
                                        "kind": "album"}])
    assert wait_until(qapp, lambda: not run["running"] and any("Imported" in t for t in said))
    assert "Imported the album." in said
    assert "finished: 1 of 1 album" in activity_log.recent_text() and "albums" not in activity_log.recent_text()

