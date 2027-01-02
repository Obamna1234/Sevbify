"""Only real files are kept: a download that isn't sound, a "picture" that isn't one, an oversized update."""
import importlib.util
import io
import json
import os

import pytest

from core import streamer, updates
from core.online import net

BRIDGE = os.path.join(os.path.dirname(__file__), "..", "android", "app", "src", "main", "python", "sevbify_bridge.py")
PROGRAM = b"MZ\x90\x00" + b"\x00" * 4000           # the start of a Windows program: harmless, just those bytes


def test_a_program_named_as_a_song_is_thrown_away(monkeypatch, tmp_path):
    spec = importlib.util.spec_from_file_location("sevbify_bridge", BRIDGE)
    bridge = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bridge)
    fake = tmp_path / "Artist - Song.m4a"
    fake.write_bytes(PROGRAM)
    monkeypatch.setattr(streamer, "download_full_song", lambda *a, **k: (str(fake), "YouTube"))
    out = json.loads(bridge.download_song("Artist", "Song", 0, str(tmp_path / "out")))
    assert not out["ok"] and "sound file" in out["error"]
    assert not fake.exists()


@pytest.mark.parametrize("data,ok", [(b"\xff\xd8\xff\xe0x", True), (b"\x89PNG\r\n\x1a\nx", True),
                                     (b"RIFF0000WEBPx", True), (b"GIF89ax", True), (PROGRAM, False),
                                     (b"<html></html>", False), (b"", False)])
def test_only_pictures_count_as_pictures(data, ok):
    assert net.looks_like_picture(data) is ok


def test_an_endless_yt_dlp_download_is_stopped(monkeypatch):
    import urllib.request
    monkeypatch.setattr(updates, "MAX_YTDLP_BYTES", 10)
    monkeypatch.setattr(urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b"x" * 100))
    with pytest.raises(ValueError):
        updates._get("https://example.com/yt-dlp")


def test_an_update_zip_cannot_write_outside_its_folder(tmp_path):
    import zipfile
    from core import app_update
    bad = tmp_path / "bad.zip"
    with zipfile.ZipFile(bad, "w") as z:
        z.writestr("../outside.txt", "x")
    with pytest.raises(app_update.UpdateError):
        app_update.unpack(str(bad), str(tmp_path / "out"))
    assert not (tmp_path / "outside.txt").exists()


@pytest.mark.parametrize("data", [b"\xff\xd8\xff" + b"x" * 100, PROGRAM])
def test_an_oversized_or_wrong_picture_is_not_kept(monkeypatch, tmp_path, data):
    monkeypatch.setattr(net, "MAX_RESPONSE_BYTES", 50)
    monkeypatch.setattr(net, "check_public_url", lambda url: None)        # no name lookup: tests stay offline
    client = net.NetClient(str(tmp_path), enabled=lambda: True)
    monkeypatch.setattr(client._web, "open", lambda *a, **k: io.BytesIO(data))
    with pytest.raises((net.OfflineError, net.ServiceError)):
        client.get_image("https://example.com/a.jpg")
    assert not list(tmp_path.rglob("*.img"))


def test_a_program_saved_as_a_song_on_the_computer_is_thrown_away(tmp_path):
    from core import downloader

    def process(song, out_dir, *a):
        path = os.path.join(out_dir, "Artist - Song.mp3")
        with open(path, "wb") as f:
            f.write(PROGRAM)
        return {"status": "ok", "path": path}

    res = downloader.run_download(["Artist - Song"], str(tmp_path / "music"), process=process)
    assert res["ok"] == 0 and res["fail"] == 1 and not res["paths"]
    assert not (tmp_path / "music" / "Artist - Song.mp3").exists()
