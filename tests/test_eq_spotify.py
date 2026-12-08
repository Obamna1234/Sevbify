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


def test_six_dots_survive_the_trip_through_vlcs_ten_bands():
    for pts in a.SPOTIFY_PRESETS.values():
        back = a.six_from_ten(a.ten_from_six(pts))
        assert all(abs(x - y) <= 0.3 for x, y in zip(back, pts)), (pts, back)


def test_an_older_ten_band_setting_still_shows_as_six_dots():
    assert a.six_from_ten([3.0] * 10) == [3.0] * 6
