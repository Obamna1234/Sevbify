"""Settings → Data folder: copy everything to a folder you choose, use it from the next start, keep the old copy
until "Remove old copy". Nothing is ever moved or deleted without that click."""
import os

import pytest

from core import portable


@pytest.fixture
def usual(tmp_path, monkeypatch):
    u = tmp_path / "AppData" / "Sevbify"
    u.mkdir(parents=True)
    (u / "library.json").write_text('{"playlists": []}')
    (u / "covers").mkdir()
    (u / "covers" / "a.jpg").write_bytes(b"x" * 1000)
    monkeypatch.setattr(portable, "_usual_dir", lambda: str(u))
    monkeypatch.delenv("SEVBIFY_DATA_DIR", raising=False)
    monkeypatch.setattr(portable, "portable_dir", lambda: str(tmp_path / "nope"))
    yield u
    os.environ.pop("SEVBIFY_DATA_DIR", None)       # apply_at_start() may have set it: never leak into other tests


def test_copy_switch_and_keep_the_old_copy(usual, tmp_path, monkeypatch):
    new = tmp_path / "D" / "Music data"
    portable.move_to(str(usual), str(new))
    assert (new / "library.json").read_text() == '{"playlists": []}'
    assert (new / "covers" / "a.jpg").stat().st_size == 1000
    assert (usual / "library.json").exists()                  # the old copy is untouched
    assert portable.chosen_dir() == str(new)
    assert portable.previous_dir() == str(usual)
    assert portable.apply_at_start() and os.environ["SEVBIFY_DATA_DIR"] == str(new)


def test_use_what_is_already_in_the_folder(usual, tmp_path):
    stick = tmp_path / "USB"
    stick.mkdir()
    (stick / "library.json").write_text('{"playlists": [1]}')
    portable.move_to(str(usual), str(stick), use_existing=True)
    assert (stick / "library.json").read_text() == '{"playlists": [1]}'      # not overwritten
    assert portable.chosen_dir() == str(stick)


def test_remove_old_copy_keeps_the_note_and_the_data_in_use(usual, tmp_path):
    new = tmp_path / "Elsewhere"
    portable.move_to(str(usual), str(new))
    assert portable.remove_previous(str(new))
    assert not (usual / "library.json").exists() and (usual / portable.POINTER).exists()
    assert (new / "library.json").exists() and portable.chosen_dir() == str(new) and not portable.previous_dir()


def test_a_missing_usb_stick_falls_back_to_the_usual_folder(usual, tmp_path, monkeypatch):
    new = tmp_path / "Stick"
    portable.move_to(str(usual), str(new))
    import shutil
    shutil.rmtree(new)
    monkeypatch.delenv("SEVBIFY_DATA_DIR", raising=False)
    assert portable.chosen_dir() == "" and not portable.apply_at_start()


def test_never_inside_the_current_folder(usual):
    with pytest.raises(OSError):
        portable.move_to(str(usual), str(usual / "inner"))
