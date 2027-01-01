"""Owner's beta.55 report: a song downloaded on the phone had no artwork. The phone saved the sound with nothing
written inside it. No internet here: the files and the picture are made by the test."""
import importlib.util
import json
import os
import subprocess

import pytest

from core import downloader, streamer, tagging

COVER = b"\xff\xd8\xff\xe0" + b"\x00" * 2000
BRIDGE = os.path.join(os.path.dirname(__file__), "..", "android", "app", "src", "main", "python", "sevbify_bridge.py")


class _Net:
    def __init__(self, tmp_path, data=COVER):
        self.asked, self.path = [], str(tmp_path / "cover.img")
        with open(self.path, "wb") as f:
            f.write(data)

    def get_image(self, url):
        self.asked.append(url)
        return self.path


def _sound(tmp_path, ext, codec):
    ffmpeg = pytest.importorskip("imageio_ffmpeg").get_ffmpeg_exe()
    path = str(tmp_path / f"Man Is Five - Cold View.{ext}")
    subprocess.run([ffmpeg, "-loglevel", "error", "-f", "lavfi", "-i", "anullsrc=r=48000:cl=stereo", "-t", "1",
                    "-c:a", codec, path], check=True)
    return path


@pytest.mark.parametrize("ext,codec", [("m4a", "aac"), ("mp3", "libmp3lame"), ("opus", "libopus"),
                                       ("ogg", "libvorbis")])
def test_a_phone_download_keeps_its_artwork_and_name(tmp_path, ext, codec):
    from mutagen import File
    path = _sound(tmp_path, ext, codec)
    net = _Net(tmp_path)
    assert tagging.tag_song(net, path, "man is five", "Cold View", "Cold View EP", "https://img.example.com/c.jpg")
    easy = File(path, easy=True)
    assert (easy["title"], easy["artist"], easy["album"]) == (["Cold View"], ["man is five"], ["Cold View EP"])
    full = File(path)
    if ext == "m4a":
        assert bytes(full["covr"][0]) == COVER
    elif ext == "mp3":
        assert full.tags.getall("APIC")[0].data == COVER
    else:
        assert full["metadata_block_picture"]
    assert not [n for n in os.listdir(tmp_path) if ".tagging" in n]


def test_a_song_that_cannot_be_tagged_is_left_alone(tmp_path):
    path = str(tmp_path / "song.m4a")
    with open(path, "wb") as f:
        f.write(b"not really sound")
    assert not tagging.tag_song(_Net(tmp_path), path, "A", "B", cover_url="https://img.example.com/c.jpg")
    assert open(path, "rb").read() == b"not really sound"
    assert not [n for n in os.listdir(tmp_path) if ".tagging" in n]


def test_only_a_real_picture_from_the_web_becomes_the_cover(tmp_path):
    net = _Net(tmp_path, data=b"<html>not a picture</html>")
    assert tagging.fetch_cover(net, "https://img.example.com/c.jpg") == (None, "")
    assert tagging.fetch_cover(net, "file:///etc/passwd") == (None, "")
    assert net.asked == ["https://img.example.com/c.jpg"]          # only the https one was even asked for


def test_the_phones_download_writes_the_tags(monkeypatch, tmp_path):
    from mutagen import File
    spec = importlib.util.spec_from_file_location("sevbify_bridge", BRIDGE)
    bridge = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bridge)
    monkeypatch.setitem(bridge._state, "net", _Net(tmp_path))
    monkeypatch.setitem(bridge._state, "source", downloader.SOURCE_BOTH)
    made = _sound(tmp_path, "m4a", "aac")
    monkeypatch.setattr(streamer, "download_full_song", lambda *a, **k: (made, "YouTube"))
    out = json.loads(bridge.download_song("man is five", "Cold View", 0, str(tmp_path / "out"), "best", "",
                                          "Cold View EP", "https://img.example.com/c.jpg"))
    assert out["ok"], out
    assert bytes(File(out["value"]["path"])["covr"][0]) == COVER


def test_a_typed_song_with_no_cover_yet_has_one_looked_up(monkeypatch, tmp_path):
    from mutagen import File
    spec = importlib.util.spec_from_file_location("sevbify_bridge", BRIDGE)
    bridge = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(bridge)

    class Music:
        def enrich(self, track):
            track.cover_url, track.album = "https://img.example.com/found.jpg", "Found Album"
            return track

    monkeypatch.setitem(bridge._state, "net", _Net(tmp_path))
    monkeypatch.setitem(bridge._state, "music", Music())
    made = _sound(tmp_path, "m4a", "aac")
    monkeypatch.setattr(streamer, "download_full_song", lambda *a, **k: (made, "YouTube"))
    out = json.loads(bridge.download_song("man is five", "Cold View", 0, str(tmp_path / "out")))
    assert out["ok"], out
    song = File(out["value"]["path"])
    assert bytes(song["covr"][0]) == COVER and song["\xa9alb"] == ["Found Album"]


@pytest.mark.parametrize("ext,codec", [("m4a", "aac"), ("opus", "libopus"), ("ogg", "libvorbis")])
def test_the_iphone_reads_the_cover_back(tmp_path, ext, codec):
    entry = os.path.join(os.path.dirname(__file__), "..", "ios", "python", "ios_entry.py")
    spec = importlib.util.spec_from_file_location("ios_entry_art", entry)
    ios = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(ios)
    path = _sound(tmp_path, ext, codec)
    assert tagging.tag_song(_Net(tmp_path), path, "A", "B", cover_url="https://img.example.com/c.jpg")
    art = ios.cover_art(path, str(tmp_path / "art" / "a.jpg"))
    assert art and open(art, "rb").read() == COVER


def test_both_phones_send_the_album_and_cover():
    root = os.path.join(os.path.dirname(__file__), "..")
    for name in ("android/app/src/main/java/com/sevbify/app/Downloads.kt", "ios/Sevbify/Downloads.swift"):
        with open(os.path.join(root, name), encoding="utf-8") as f:
            assert "t.album, t.coverUrl]" in f.read().replace("t.album, t.coverUrl)", "t.album, t.coverUrl]"), name
