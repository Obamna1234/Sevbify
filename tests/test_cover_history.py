"""Cover picture…: the last 3 covers are kept to go back to; a dropped picture's copy is deleted."""
import os

from PIL import Image


def _pic(path, colour):
    Image.new("RGB", (40, 40), colour).save(path)
    return str(path)


def test_previous_covers_are_kept_and_can_be_put_back(window, tmp_path):
    from core.models import Playlist
    pl = Playlist("Metal")
    window.playlists.append(pl)
    pics = [_pic(tmp_path / f"p{i}.png", (i * 40, 0, 0)) for i in range(5)]
    for p in pics:
        assert window.set_playlist_cover(pl, p)
    covers_dir = os.path.join(window.storage.data_dir, "covers")
    assert os.path.dirname(pl.custom_cover) == covers_dir          # copied into Sevbify's folder
    assert len(pl.cover_history) == 3
    back = pl.cover_history[0]
    assert window.set_playlist_cover(pl, back)                     # put the previous one back (no copy made)
    assert pl.custom_cover == back
    assert window.set_playlist_cover(pl, "")                       # song covers
    assert pl.custom_cover == "" and back in pl.cover_history
    kept = {pl.custom_cover, *pl.cover_history} - {""}
    on_disk = {os.path.join(covers_dir, f) for f in os.listdir(covers_dir)}
    assert kept <= on_disk and len(on_disk) <= 4                   # dropped copies were deleted


def test_cover_history_is_saved(tmp_path):
    from core.storage import Storage, StoredPlaylist, UserData
    st = Storage(str(tmp_path))
    data = UserData(playlists=[StoredPlaylist("A", [], cover=str(tmp_path / "c.png"),
                                              cover_history=["", str(tmp_path / "b.png")])])
    st.save(data)
    again = st.load()
    assert again.playlists[0].cover_history == ["", str(tmp_path / "b.png")]


def test_cover_dialog_opens(window, tmp_path):
    from core.models import Playlist
    from ui.cover_dialog import CoverDialog
    pl = Playlist("Mix")
    window.playlists.append(pl)
    window.set_playlist_cover(pl, _pic(tmp_path / "a.png", (0, 200, 0)))
    d = CoverDialog(window, pl)
    assert "Cover picture" in [w.text() for w in d.findChildren(type(d.findChildren(__import__("PyQt6.QtWidgets", fromlist=["QLabel"]).QLabel)[0]))]
    d.reject()
