"""Playlist order rules: the same cases as OrderLogicTest.kt and OrderLogicTests.swift."""
from core import playlist_order as O

KEYS = ["k0", "k1", "k2", "k3"]
TITLES = ["banana", "Apple", "cherry", "apple"]
ARTISTS = ["Zed", "amy", "Amy", "Bob"]
ALBUMS = ["B side", "a side", "C side", ""]


def order(by, added=None):
    return O.order(by, KEYS, TITLES, ARTISTS, ALBUMS, added or {})


def test_songs_get_the_time_they_were_added_and_old_ones_count_in_their_order():
    assert O.stamp(["a", "b"], {}, 500, tracked=False) == {"a": 0, "b": 0}
    assert O.stamp(["a", "b", "c"], {"a": 0, "b": 0}, 900, tracked=True) == {"a": 0, "b": 0, "c": 900}
    assert O.stamp(["c", "c"], {"a": 5, "c": 900}, 1000, tracked=True) == {"c": 900}
    assert O.stamp(["a"], {"a": -7}, 1000, tracked=True) == {"a": 0}
    assert O.stamp([], {"a": 5}, 1, tracked=True) == {}
    assert O.stamp(["a", "b"], {"a": "soon", "b": True}, 7, tracked=True) == {"a": 7, "b": 7}    # a damaged time is no time


def test_sort_by_orders():
    assert order("custom") == [0, 1, 2, 3]
    assert order("something else") == [0, 1, 2, 3]
    assert order("title") == [1, 3, 0, 2]
    assert order("artist") == [1, 2, 3, 0]
    assert order("album") == [3, 1, 0, 2]
    assert order("added") == [3, 2, 1, 0]
    assert order("added", {"k1": 900, "k3": 500}) == [1, 3, 2, 0]
    assert order("added", {"k1": 900, "k2": 900}) == [2, 1, 3, 0]
    assert O.order("title", [], [], [], [], {}) == []
    assert O.sort_or_custom("drop table") == "custom"
    assert set(O.SORTS) == set(O.SORT_NAMES)


def test_editing_moves_removes_and_can_be_undone_and_redone():
    e = O.EditList(5)
    assert not (e.changed or e.can_undo or e.can_redo)
    e.move(0, 2);  assert e.items == [1, 2, 0, 3, 4]
    e.remove(1);   assert e.items == [1, 0, 3, 4]
    e.move(3, 0);  assert e.items == [4, 1, 0, 3]
    assert e.changed and e.can_undo and not e.can_redo
    e.undo();      assert e.items == [1, 0, 3, 4]
    e.undo();      assert e.items == [1, 2, 0, 3, 4]
    assert e.can_redo
    e.redo();      assert e.items == [1, 0, 3, 4]
    e.remove(0);   assert e.items == [0, 3, 4]
    assert not e.can_redo
    e.undo(); e.undo(); e.undo()
    assert e.items == [0, 1, 2, 3, 4] and not (e.changed or e.can_undo)
    e.undo();      assert e.items == [0, 1, 2, 3, 4]
    e.move(9, 0); e.remove(9); e.move(2, 2)
    assert not (e.changed or e.can_undo)
    e.move(0, 99); assert e.items == [1, 2, 3, 4, 0]


def test_ticked_songs_move_and_go_together():
    e = O.EditList(6)
    e.move_many({1, 4}, 0);   assert e.items == [1, 4, 0, 2, 3, 5]
    e.move_many({0, 1}, 99);  assert e.items == [0, 2, 3, 5, 1, 4]
    e.move_many({4, 5}, 2);   assert e.items == [0, 2, 1, 4, 3, 5]
    e.remove_many({0, 5});    assert e.items == [2, 1, 4, 3]
    e.move_many(set(), 0);    assert e.items == [2, 1, 4, 3]
    e.undo();                 assert e.items == [0, 2, 1, 4, 3, 5]
    assert O.EditList(-3).items == []


# --- the computer app: times saved with the playlist, and "Recently added" --------------------------------------
class _Song:
    def __init__(self, artist, title):
        self.artist, self.title = artist, title


class _List:
    def __init__(self, songs, added=None, known=True):
        self.songs, self.added, self.added_known = songs, added or {}, known


def test_pc_times_follow_the_songs_and_new_ones_get_now():
    from core import playlist_order as po
    a, b, c = _Song("Aya Field", "Static Bloom"), _Song("Marlo Venn", "Low Tide"), _Song("aya field", "STATIC BLOOM")
    pl = _List([a, b], known=False)                       # a save from before times were kept
    assert po.stamp_playlist(pl, now=500) == [0, 0] and pl.added_known
    pl.songs.append(_Song("Paper Kites Club", "Glass River"))
    assert po.stamp_playlist(pl, now=900) == [0, 0, 900]  # only the new one gets a time
    pl.songs.remove(b)
    assert po.stamp_playlist(pl, now=950) == [0, 900] and len(pl.added) == 2
    assert po.song_key(a) == po.song_key(c)               # capitals don't matter (a waiting song and its file)


def test_pc_recently_added_is_newest_first_and_old_songs_keep_the_later_one_first():
    from core import playlist_order as po
    s = [_Song("A", str(i)) for i in range(4)]
    pl = _List(list(s), known=False)
    assert po.recently_added(pl, list(s), now=100) == [s[3], s[2], s[1], s[0]]
    new = _Song("B", "new")
    pl.songs.insert(1, new)                               # wherever it stands, the newest comes first
    assert po.recently_added(pl, list(pl.songs), now=200) == [new, s[3], s[2], s[1], s[0]]
    assert po.recently_added(pl, [s[0], new], now=300) == [new, s[0]]      # a filtered view (search in playlist)


def test_pc_times_are_saved_and_read_back(tmp_path):
    import json
    from core.storage import Storage, StoredPlaylist, UserData
    store = Storage(str(tmp_path / "data"))
    data = store.load()
    pending = lambda t: {"pending": {"title": t, "artist": "Sevbify Test Artist"}}       # noqa: E731
    data.playlists = [StoredPlaylist("Timed", [pending("One"), pending("Two")], added=[0, 1766650000]),
                      StoredPlaylist("Old", [pending("One")])]
    store.save(data)
    raw = json.load(open(store.path, encoding="utf-8"))
    assert raw["playlists"][0]["added"] == [0, 1766650000] and "added" not in raw["playlists"][1]
    back = store.load().playlists
    assert back[0].added == [0, 1766650000] and back[1].added is None
    # anything odd in the file means "no times", never a crash or a wrong match
    for bad in ([1], [1, 2, 3], ["a", "b"], [True, False], [-5, 1], [1e12, 1], "x", {"a": 1}, [float("nan"), 1]):
        raw["playlists"][0]["added"] = bad
        json.dump(raw, open(store.path, "w", encoding="utf-8"), allow_nan=True)
        assert store.load().playlists[0].added is None, bad
    assert isinstance(UserData(), UserData)
