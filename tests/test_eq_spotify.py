"""Spotify's equaliser: six dots and its presets, spread over VLC's ten bands."""
from core import audio_settings as a


def test_spotify_presets_are_all_there_and_flat_is_flat():
    names = list(a.SPOTIFY_PRESETS)
    for n in ("Flat", "Acoustic", "Bass booster", "Bass reducer", "Classical", "Dance", "Deep", "Electronic",
              "HipHop", "Jazz", "Latin", "Loudness", "Lounge", "Piano", "Pop", "RnB", "Rock", "Small speakers",
              "Spoken word", "Treble booster", "Treble reducer", "Vocal booster"):
        assert n in names
    assert a.spotify_presets()["Flat"] == [0.0] * 10
    assert all(len(v) == 10 and all(-12 <= x <= 12 for x in v) for v in a.spotify_presets().values())


def test_the_six_dots_are_saved_as_shown(tmp_path):
    """VLC's ten bands can't hold every dot exactly, so the six dots are saved too: they don't move after a restart."""
    from core.storage import Storage, UserData
    st = Storage(str(tmp_path))
    u = UserData()
    u.eq_points = [4.5, 3.5, -1.5, -1.5, 0.0, 3.5]
    u.eq_bands = a.ten_from_six(u.eq_points)
    st.save(u)
    assert st.load().eq_points == [4.5, 3.5, -1.5, -1.5, 0.0, 3.5]


def test_an_older_ten_band_setting_still_shows_as_six_dots():
    assert a.six_from_ten([3.0] * 10) == [3.0] * 6


def test_a_genre_row_keeps_every_card_and_scrolls_sideways(qapp):
    """Spotify's genre rows: all the playlists are there (not just the ones that fit), and the row scrolls."""
    from PyQt6.QtWidgets import QLabel
    from ui.shows_page import Shelf
    cards = []
    for i in range(25):
        c = QLabel(f"Playlist {i}")
        c.setFixedSize(180, 220)
        cards.append(c)
    shelf = Shelf(cards)
    shelf.resize(800, 240)
    shelf.show()
    qapp.processEvents()
    bar = shelf.area.horizontalScrollBar()
    assert all(c.parentWidget() is not None for c in cards) and bar.maximum() > 0
    shelf.scroll_by(+1)
    shelf._anim.setCurrentTime(shelf._anim.duration())
    assert bar.value() > 0
    shelf.close()
