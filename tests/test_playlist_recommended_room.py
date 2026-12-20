"""Recommended (under a playlist) never squeezes the playlist's own songs: the page scrolls, like Spotify's."""
from PyQt6.QtWidgets import QApplication

from core.online.models import OnlineTrack


def _recs():
    return [OnlineTrack(f"Rec {i}", "Someone", preview_url=f"https://example.org/{i}.mp3") for i in range(10)]


def _settle(window):
    for _ in range(6):
        QApplication.processEvents()


def test_a_short_window_keeps_the_songs_and_hides_recommended(window):
    pl = window.create_playlist("Mix", list(window.songs)[:3])
    window.show()
    window.resize(1280, 640)
    window.show_playlist(pl)
    window._show_recommendations(pl, _recs())
    _settle(window)
    window._fit_recommendations()
    _settle(window)
    row = window.pl_table.verticalHeader().defaultSectionSize()
    assert window.pl_recs.isHidden() or window.pl_table.height() >= 3 * row


def test_a_tall_window_shows_recommended_under_the_songs(window):
    pl = window.create_playlist("Mix", list(window.songs)[:3])
    window.show()
    window.resize(1400, 1400)
    window.show_playlist(pl)
    window._show_recommendations(pl, _recs())
    _settle(window)
    window._fit_recommendations()
    _settle(window)
    row = window.pl_table.verticalHeader().defaultSectionSize()
    assert not window.pl_recs.isHidden()
    assert window.pl_table.height() >= 3 * row
    assert window.pl_recs_table.height() >= int(row * 2.5)


def test_the_whole_playlist_page_scrolls_as_one(window):
    """The songs table has no scroll bar of its own: it's as tall as its rows, and the page scrolls."""
    pl = window.create_playlist("Long", list(window.songs) * 10)
    window.show()
    window.resize(1280, 720)
    window.show_playlist(pl)
    window._show_recommendations(pl, _recs())
    _settle(window)
    window._fit_recommendations()
    _settle(window)
    t = window.pl_table
    assert t.height() >= sum(t.rowHeight(r) for r in range(t.rowCount()))
    bar = window.pl_scroll.verticalScrollBar()
    assert bar.maximum() > 0
    bar.setValue(bar.maximum())
    _settle(window)
    assert window.pl_sticky.isVisible() and window.pl_sticky_name.text() == "Long"


def test_the_right_panel_stops_before_the_middle_gets_squeezed(window):
    """Spotify's right panel can't be dragged so wide that the middle of the window is cut off."""
    window.show()
    window.resize(1280, 800)
    window.set_right_panel("nowplaying")
    _settle(window)
    h = window.right_handle
    assert h.clamp(5000) == max(300, min(720, window._right_panel_room()))
    assert h.clamp(10) == 300
    assert window.width() - h.clamp(5000) - window.library_panel.width() >= window.MIN_MIDDLE


def test_the_cover_in_the_right_panel_grows_with_the_panel(window):
    window.show()
    window.resize(1600, 900)
    window.set_right_panel("nowplaying")
    window.play_song(window.songs[0])
    for width in (300, 520):
        window.right_panel.setFixedWidth(width)
        _settle(window)
        art = window.now_playing_panel.artwork
        assert abs(art.height() - art.width()) <= 1 and art.width() > width - 60


def test_home_shows_playlists_when_every_song_streams(open_window, tmp_path):
    """No music files at all, but playlists of streamed songs: Home shows them (it used to say "No music found
    yet" and list the music folders)."""
    from PyQt6.QtWidgets import QLabel
    from ui.main_window import RemoteSong
    empty = tmp_path / "music"
    empty.mkdir()
    w = open_window(audio_folder=str(empty), data_dir=str(tmp_path / "data"))
    songs = [RemoteSong(t) for t in _recs()[:3]]
    w.create_playlist("Death Metal", songs)
    w.refresh_home()
    _settle(w)
    texts = [l.text() for l in w.home_scroll.widget().findChildren(QLabel)]
    assert "No music found yet" not in texts
    assert any("Death Metal" in t for t in texts) or w._home_quick.count() > 0


def test_find_more_under_a_playlist_adds_songs_with_one_click(window):
    """Spotify's "Find more": a search under the playlist's songs, each result with an Add button."""
    from PyQt6.QtWidgets import QPushButton
    pl = window.create_playlist("Mix", [window.songs[0]])
    window.show()
    window.show_playlist(pl)
    window._show_find_more(True)
    assert window.pl_find_more.isVisible() and not window.pl_find_more_link.isVisible()
    target = window.songs[1]
    window.pl_find_input.setText(target.title)
    window._run_find_more()
    _settle(window)
    adds = [b for b in window.pl_find_more.findChildren(QPushButton) if b.text() == "Add"]
    assert adds
    adds[0].click()
    _settle(window)
    assert len(pl.songs) == 2 and adds[0].text() == "Added"
    window._show_find_more(False)
    assert not window.pl_find_more.isVisible() and window.pl_find_input.text() == ""


def test_search_shows_albums_and_playlists_that_open(window, monkeypatch):
    """Spotify's search: Albums and Playlists rows under the songs, and clicking one opens it (not just for show)."""
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    from PyQt6.QtWidgets import QLabel
    opened = []
    monkeypatch.setattr(window, "open_web_playlist", lambda p: opened.append(("playlist", p["id"])))
    monkeypatch.setattr(window, "open_web_album", lambda a: opened.append(("album", a["id"])), raising=False)
    window.show()
    window.search_chip = "all"
    window._extra_query = "night"
    window._extra_results = {
        "albums": [{"id": 11, "title": "Night Garden", "artist": {"name": "Mira Sol"}, "cover_xl": ""}],
        "playlists": [{"id": 22, "title": "Late Night Drive", "nb_tracks": 40, "picture_xl": ""}]}
    window._render_search_more()
    _settle(window)
    holder = window.search_more.parentWidget()
    texts = [l.text() for l in holder.findChildren(QLabel)]
    assert "Albums" in texts and "Playlists" in texts
    assert any("Night Garden" in t for t in texts) and any("Late Night Drive" in t for t in texts)
    card = next(l for l in holder.findChildren(QLabel) if "Late Night Drive" in l.text()).parentWidget()
    QTest.mouseClick(card, Qt.MouseButton.LeftButton)
    _settle(window)
    assert ("playlist", 22) in opened


def test_a_refresh_that_fails_or_finds_nothing_keeps_recommended_and_its_button(window):
    """Owner, 17 Dec 2026 (Android; iPhone emptied the list first, PC hid it on failure): pressing Refresh made the
    Recommended section, Refresh button included, disappear. A Refresh that fails or finds nothing new keeps both."""
    pl = window.create_playlist("Mix", list(window.songs)[:3])
    window.show()
    window.resize(1400, 1400)
    window.show_playlist(pl)
    window._show_recommendations(pl, _recs())
    _settle(window)
    assert not window.pl_recs.isHidden()

    from types import SimpleNamespace
    # songs with artists, so Refresh really asks (a playlist with no artists has nothing to ask with)
    asked = SimpleNamespace(songs=[SimpleNamespace(artist="Someone", title=f"Song {i}") for i in range(3)])
    real = type(window).online_enabled
    try:
        type(window).online_enabled = property(lambda self: True)
        window.online_call = lambda fn, *a, on_done=None, on_error=None, **k: on_error(RuntimeError("offline"))
        window._load_recommendations(asked, fresh=True)          # the Refresh button, with no connection
        _settle(window)
        assert not window.pl_recs.isHidden()
        window.online_call = lambda fn, *a, on_done=None, on_error=None, **k: on_done([])
        window._load_recommendations(asked, fresh=True)          # the Refresh button, nothing new
        _settle(window)
        assert not window.pl_recs.isHidden()
    finally:
        type(window).online_enabled = real
