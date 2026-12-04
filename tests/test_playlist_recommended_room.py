"""Recommended (under a playlist) never squeezes the playlist's own songs down to a row or two on a short window."""
from PyQt6.QtWidgets import QApplication

from core.online.models import OnlineTrack


def _recs():
    return [OnlineTrack(f"Rec {i}", "Someone") for i in range(10)]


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
