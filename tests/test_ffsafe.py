"""ffmpeg may only open what Sevbify gave it: a file on this computer never reaches the network or another file."""
from core import ffsafe


def test_a_local_file_cannot_reach_the_network():
    allowed = ffsafe.only("/music/song.mp3")
    assert allowed[0] == "-protocol_whitelist" and set(allowed[1].split(",")) == {"file", "pipe"}
    web = set(ffsafe.only("https://example.com/a.m3u8")[1].split(","))
    assert {"https", "tls", "tcp"} <= web and "file" not in web and "concat" not in web


def test_the_list_goes_before_every_input():
    out = ffsafe.before_inputs(["-y", "-i", "a.mp3", "-i", "cover.jpg", "-map", "0", "out.mp3"])
    assert out == ["-y", *ffsafe.only("a.mp3"), "-i", "a.mp3", *ffsafe.only("cover.jpg"), "-i", "cover.jpg", "-map", "0", "out.mp3"]
    assert ffsafe.before_inputs(out) == out                       # not added twice
    assert ffsafe.before_inputs(["-version"]) == ["-version"] and ffsafe.before_inputs(["-i"]) == ["-i"]


def test_the_engines_ffmpeg_calls_get_it(monkeypatch):
    import types
    from core import downloader
    seen = []
    e = types.SimpleNamespace(_run_ff=lambda args: seen.append(args) or "ran")
    downloader._only_given_files(e)
    downloader._only_given_files(e)                               # twice is the same as once
    assert e._run_ff(["-i", "song.mp3"]) == "ran"
    assert seen == [[*ffsafe.only("song.mp3"), "-i", "song.mp3"]]


def test_the_real_engine_is_wrapped():
    from core import downloader
    assert getattr(downloader.engine()._run_ff, "_sevbify_safe", False)
