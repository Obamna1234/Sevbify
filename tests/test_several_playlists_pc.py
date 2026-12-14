"""Choosing several playlists in Your Library (Ctrl-click / Shift-click), then acting on all of them."""
from PyQt6.QtWidgets import QMenu


def _three(window):
    songs = list(window.songs)[:3]
    assert len(songs) >= 3
    a = window.create_playlist("Pick A", songs[:2])
    b = window.create_playlist("Pick B", songs[1:3])
    c = window.create_playlist("Pick C", [songs[0]])
    return songs, a, b, c


def test_ctrl_and_shift_click_choose_playlists_and_a_plain_click_ends_it(window):
    _songs, a, b, c = _three(window)
    panel = window.library_panel
    panel._pick(a, "ctrl")
    panel._pick(c, "ctrl")
    assert {p.name for p in panel.picked_playlists()} == {"Pick A", "Pick C"}
    panel._pick(a, "ctrl")                                             # Ctrl-click again takes it out
    assert [p.name for p in panel.picked_playlists()] == ["Pick C"]
    shown = [e["obj"] for e in panel.entries() if e["kind"] == "playlist" and panel.can_pick(e["obj"])]
    first, last = shown[0], shown[-1]
    panel.clear_picked()
    panel._pick(first, "ctrl")
    panel._pick(last, "shift")                                         # everything from the first to the last
    assert len(panel.picked_playlists()) == len(shown)
    panel._open_or_unpick(b)
    assert panel.picked_playlists() == []
    liked = next((p for p in window.playlists if getattr(p, "origin", "") == "liked"), None)
    if liked is not None:
        panel._pick(liked, "ctrl")
        assert panel.picked_playlists() == []                          # Liked Songs can't be chosen


def test_merge_keeps_every_song_once_and_leaves_the_playlists(window):
    songs, a, b, c = _three(window)
    made = window.merge_playlists([a, b, c], name="Pick A")            # the name is taken: it becomes "Pick A (2)"
    assert made.name == "Pick A (2)"
    assert [s.key for s in made.songs] == [s.key for s in songs]       # in order, each once
    assert all(p in window.playlists for p in (a, b, c))
    assert window.merge_playlists([a]) is None                         # one playlist is nothing to merge


def test_delete_several_only_removes_those_and_never_liked_songs(window, monkeypatch):
    _songs, a, b, c = _three(window)
    before = len(window.playlists)
    from ui import dialogs
    monkeypatch.setattr(dialogs, "confirm", lambda *args, **kw: False)
    assert window.delete_playlists([a, b]) == 0 and len(window.playlists) == before     # Cancel deletes nothing
    monkeypatch.setattr(dialogs, "confirm", lambda *args, **kw: True)
    liked = [p for p in window.playlists if getattr(p, "origin", "") == "liked"]
    assert window.delete_playlists([a, b] + liked) == 2
    assert a not in window.playlists and b not in window.playlists and c in window.playlists
    assert all(p in window.playlists for p in liked)
    assert window.delete_playlists([a, b]) == 0                        # already gone: nothing happens, no error


def test_remove_repeated_songs_and_folders_and_menu(window):
    songs, a, b, c = _three(window)
    a.songs.extend([songs[0], songs[1]])
    assert window.remove_repeated_songs([a, b], ask=False) == 2
    assert [s.key for s in a.songs] == [songs[0].key, songs[1].key]
    folder = window.create_folder("Picked")
    window.move_playlists_to_folder([a, c], folder)
    assert a.folder == folder and c.folder == folder and b.folder == ""
    window.move_playlists_to_folder([a, c], "")
    assert a.folder == "" and c.folder == ""
    menu = window.build_playlists_menu([a, b, c])
    assert isinstance(menu, QMenu)
    texts = [x.text() for x in menu.actions()]
    assert texts[0] == "3 playlists" and any("Merge" in t for t in texts) and any("Delete" in t for t in texts)
    menu.deleteLater()


def test_remove_repeated_songs_asks_first_and_hidden_playlists_lose_their_tick(window, monkeypatch):
    songs, a, b, c = _three(window)
    a.songs.append(songs[0])
    from ui import dialogs
    asked = []
    monkeypatch.setattr(dialogs, "confirm", lambda parent, title, text, **kw: asked.append(title) or False)
    assert window.remove_repeated_songs([a]) == 0 and len(a.songs) == 3            # Cancel: nothing is taken out
    assert asked == ["Remove 1 repeated song?"]
    monkeypatch.setattr(dialogs, "confirm", lambda *args, **kw: True)
    assert window.remove_repeated_songs([a]) == 1 and len(a.songs) == 2
    panel = window.library_panel
    panel._pick(a, "ctrl")
    panel._pick(b, "ctrl")
    window.delete_playlist(b)                                                      # gone from the list: its tick goes too
    assert [p.name for p in panel.picked_playlists()] == ["Pick A"]
    menu = window.build_playlists_menu([a, c])
    other = next(x.menu() for x in menu.actions() if "Add to another playlist" in x.text())
    liked = [p.name for p in window.playlists if getattr(p, "origin", "") == "liked"]
    assert not set(liked) & {x.text() for x in other.actions()}                    # Liked Songs is never a target here
    menu.deleteLater()


def test_ctrl_or_shift_on_a_row_that_cannot_be_chosen_is_a_plain_click(window, qapp):
    """Found by review before beta.54: with Ctrl or Shift held, a click on Liked Songs or on a row that isn't a
    playlist did nothing at all."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from ui.library_panel import LibraryRow
    _songs, a, _b, _c = _three(window)
    panel = window.library_panel
    opened, clicks = [], []
    panel.open_playlist.connect(opened.append)
    liked = next((p for p in window.playlists if getattr(p, "origin", "") == "liked"), None)
    if liked is not None:
        panel._pick(a, "ctrl")
        panel._pick(liked, "ctrl")
        assert opened == [liked] and panel.picked_playlists() == []
    window.create_folder("Pick Folder")                                # a folder's row: nothing to choose there
    qapp.processEvents()
    rows = [r for r in panel.findChildren(LibraryRow) if r.receivers(r.modifier_clicked) == 0]
    assert rows
    for key in (Qt.KeyboardModifier.ControlModifier, Qt.KeyboardModifier.ShiftModifier):
        row = next(r for r in panel.findChildren(LibraryRow) if _alive(r)
                   and r.receivers(r.modifier_clicked) == 0)
        row.clicked.connect(lambda: clicks.append("row"))
        QTest.mouseClick(row, Qt.MouseButton.LeftButton, key)
        qapp.processEvents()
    assert clicks == ["row", "row"]


def _alive(widget):
    try:
        widget.isVisible()
        return True
    except RuntimeError:
        return False

