"""The computer's playlist page: "Recently added" in the sort box, and the times survive a save and a rescan."""
from PyQt6.QtWidgets import QApplication


def _settle(window):
    for _ in range(6):
        QApplication.processEvents()


def test_recently_added_shows_the_newest_song_first_and_is_remembered(window):
    songs = list(window.songs)[:4]
    pl = window.create_playlist("Order", songs[:3])
    window.save_now()                                        # the three get their time now
    for key in list(pl.added):
        pl.added[key] = 1000                                 # ...some time ago
    pl.add_song(songs[3])
    window.show_playlist(pl)
    _settle(window)
    names = [window.pl_sort.itemText(i) for i in range(window.pl_sort.count())]
    assert names[:2] == ["Custom order", "Recently added"] and {"Title", "Artist", "Album", "Duration"} <= set(names)
    window.pl_sort.setCurrentText("Recently added")
    _settle(window)
    assert window._pl_view_songs[0] is songs[3]              # the one just added leads
    assert window._pl_view_songs[1:] == [songs[2], songs[1], songs[0]]     # same moment: the later one first
    assert not window.pl_table.reorder_enabled               # dragging only in your own order
    assert list(pl.songs) == songs                           # the playlist's own order is untouched
    window.save_now()
    stored = next(p for p in window.user_data.playlists if p.name == "Order")
    assert len(stored.added) == 4 and stored.added[:3] == [1000, 1000, 1000] and stored.added[3] > 1000
    # a rescan rebuilds the playlists from what was saved: the times come back with them
    window._build_playlists_from_storage({})
    again = next(p for p in window.playlists if p.name == "Order")
    assert again.added_known and sorted(again.added.values())[:3] == [1000, 1000, 1000]
    window.pl_sort.setCurrentText("Custom order")
