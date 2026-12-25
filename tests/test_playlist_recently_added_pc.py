"""The computer's playlist page: "Recently added" in the sort box, and the times survive a save and a rescan."""
from PyQt6.QtWidgets import QApplication


def _settle(window):
    for _ in range(6):
        QApplication.processEvents()


def test_recently_added_shows_the_newest_song_first_and_is_remembered(window):
    songs = list(window.songs)[:4]
    assert len(songs) >= 3
    old, new = songs[:-1], songs[-1]
    pl = window.create_playlist("Order", old)
    window.save_now()                                        # the three get their time now
    for key in list(pl.added):
        pl.added[key] = 1000                                 # ...some time ago
    pl.add_song(new)
    window.show_playlist(pl)
    _settle(window)
    names = [window.pl_sort.itemText(i) for i in range(window.pl_sort.count())]
    assert names[:2] == ["Custom order", "Recently added"] and {"Title", "Artist", "Album", "Duration"} <= set(names)
    window.pl_sort.setCurrentText("Recently added")
    _settle(window)
    assert window._pl_view_songs[0] is new                   # the one just added leads
    assert window._pl_view_songs[1:] == old[::-1]            # same moment: the later one first
    assert not window.pl_table.reorder_enabled               # dragging only in your own order
    assert list(pl.songs) == songs                           # the playlist's own order is untouched
    window.save_now()
    stored = next(p for p in window.user_data.playlists if p.name == "Order")
    assert len(stored.added) == len(songs) and stored.added[:-1] == [1000] * len(old) and stored.added[-1] > 1000
    # a rescan rebuilds the playlists from what was saved: the times come back with them
    window.user_data.is_new = False                          # (a first run has no playlists to rebuild)
    window._build_playlists_from_storage({s.file_path and __import__('core.paths', fromlist=['x']).normalise_path(s.file_path): s for s in songs})
    again = next(p for p in window.playlists if p.name == "Order")
    assert again.added_known and sorted(again.added.values())[:len(old)] == [1000] * len(old)
    window.pl_sort.setCurrentText("Custom order")
