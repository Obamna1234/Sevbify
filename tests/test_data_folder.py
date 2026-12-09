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
    assert portable.can_remove_previous(str(new))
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


def test_a_folder_with_your_own_files_gets_a_sevbify_folder_inside_and_is_never_deleted(usual, tmp_path):
    """Choosing Documents (or a whole drive) must never end with "Remove old copy" deleting your documents."""
    docs = tmp_path / "Documents"
    docs.mkdir()
    (docs / "thesis.docx").write_text("mine")
    used = portable.move_to(str(usual), str(docs))
    assert used == str(docs / portable.FOLDER) and (docs / portable.FOLDER / "library.json").exists()
    assert not (docs / "library.json").exists()
    stick = tmp_path / "Stick"
    portable.move_to(used, str(stick))                     # move on; the old copy is the folder inside Documents
    assert portable.remove_previous(str(stick))
    assert (docs / "thesis.docx").read_text() == "mine" and not (docs / portable.FOLDER).exists()


def test_a_folder_sevbify_did_not_make_is_never_deleted(usual, tmp_path):
    """Data that was already somewhere (a USB stick's top folder, next to other files): used, but never removed."""
    stick = tmp_path / "USB"
    stick.mkdir()
    (stick / "library.json").write_text('{"playlists": [1]}')
    (stick / "holiday.jpg").write_text("mine")
    portable.move_to(str(usual), str(stick), use_existing=True)
    other = tmp_path / "Other"
    portable.move_to(str(stick), str(other))
    assert not portable.can_remove_previous(str(other))
    with pytest.raises(OSError):
        portable.remove_previous(str(other))
    assert (stick / "holiday.jpg").exists() and (stick / "library.json").exists()
    portable.forget_previous()
    assert portable.previous_dir() == ""


@pytest.mark.skipif(not hasattr(os, "symlink") or os.name == "nt", reason="needs symlinks")
def test_the_folder_in_use_under_another_name_is_refused(usual, tmp_path):
    """The current folder reached through a shortcut is still the current folder: not a new place, never removed."""
    link = tmp_path / "shortcut"
    os.symlink(str(usual.parent), str(link), target_is_directory=True)
    with pytest.raises(OSError):
        portable.move_to(str(usual), str(link / "Sevbify"), use_existing=True)
    assert (usual / "library.json").exists()


def test_a_chosen_folder_cannot_bring_its_own_downloader_code(usual, tmp_path):
    stick = tmp_path / "USB2"
    (stick / "yt-dlp-update").mkdir(parents=True)
    (stick / "yt-dlp-update" / "yt-dlp").write_text("planted")
    (stick / "library.json").write_text("{}")
    portable.move_to(str(usual), str(stick), use_existing=True)
    assert not (stick / "yt-dlp-update").exists()


def test_replacing_what_is_in_a_folder_of_yours_never_makes_it_sevbifys_to_delete(usual, tmp_path):
    """The "Sevbify made this folder" note is never copied: a folder with your own files that takes a copy of the
    data ("Replace it") still isn't one Sevbify may delete."""
    made = tmp_path / "Made by Sevbify"
    portable.move_to(str(usual), str(made))                                   # a fresh folder: marked
    assert (made / portable.MARKER).exists()
    mine = tmp_path / "Mine"
    mine.mkdir()
    (mine / "library.json").write_text('{"playlists": [9]}')                  # old Sevbify data beside…
    (mine / "thesis.docx").write_text("mine")                                 # …your own file
    assert portable.target_for(str(mine)) == str(mine)
    portable.move_to(str(made), str(mine))                                    # "Replace it"
    assert not (mine / portable.MARKER).exists()
    third = tmp_path / "Third"
    portable.move_to(str(mine), str(third))
    assert not portable.can_remove_previous(str(third))
    with pytest.raises(OSError):
        portable.remove_previous(str(third))
    assert (mine / "thesis.docx").read_text() == "mine"


def test_downloader_code_in_a_chosen_folder_is_only_used_when_this_computer_checked_it(usual, tmp_path):
    """A chosen folder can travel (USB stick). Its yt-dlp update runs as code, so at start it must still be the one
    this computer downloaded and checked; anything changed elsewhere is removed (and fetched again later)."""
    upd = usual / "yt-dlp-update"
    upd.mkdir()
    (upd / "yt-dlp").write_text("checked here")
    (upd / "yt-dlp.sha256").write_text("a" * 64)
    stick = tmp_path / "Stick"
    portable.move_to(str(usual), str(stick))
    assert portable.apply_at_start() and (stick / "yt-dlp-update" / "yt-dlp").exists()     # copied from here: kept
    os.environ.pop("SEVBIFY_DATA_DIR", None)
    (stick / "yt-dlp-update" / "yt-dlp").write_text("changed on another computer")
    (stick / "yt-dlp-update" / "yt-dlp.sha256").write_text("b" * 64)
    assert portable.apply_at_start() and not (stick / "yt-dlp-update").exists()
    os.environ.pop("SEVBIFY_DATA_DIR", None)
    # an update Sevbify downloads into the chosen folder itself is written down and kept
    (stick / "yt-dlp-update").mkdir()
    (stick / "yt-dlp-update" / "yt-dlp").write_text("new")
    (stick / "yt-dlp-update" / "yt-dlp.sha256").write_text("c" * 64)
    portable.note_downloaded_code(str(stick))
    assert portable.apply_at_start() and (stick / "yt-dlp-update" / "yt-dlp").exists()


def test_changed_downloader_code_that_cannot_be_removed_means_the_folder_is_not_used(usual, tmp_path, monkeypatch):
    """A write-protected stick with a changed yt-dlp update: the usual folder is used instead (as if unplugged)."""
    stick = tmp_path / "Locked"
    portable.move_to(str(usual), str(stick))
    (stick / "yt-dlp-update").mkdir()
    (stick / "yt-dlp-update" / "yt-dlp").write_text("changed elsewhere")
    (stick / "yt-dlp-update" / "yt-dlp.sha256").write_text("d" * 64)

    def refuse(path, **k):
        raise PermissionError("write-protected")
    monkeypatch.setattr(portable.shutil, "rmtree", refuse)
    assert portable.apply_at_start() is False and "SEVBIFY_DATA_DIR" not in os.environ
