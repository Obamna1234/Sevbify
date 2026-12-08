"""Bandcamp's "client challenge": asked once per song, then skipped for a while (songs come from YouTube at once)."""
import time

from core import streamer


class _Engine:
    class yt_dlp:
        class YoutubeDL:
            calls = []

            def __init__(self, opts):
                self.opts = opts

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def extract_info(self, page, download=False):
                _Engine.yt_dlp.YoutubeDL.calls.append((page, str(self.opts.get("extractor_args"))))
                raise RuntimeError("ERROR: [Bandcamp] x: Got client challenge webpage response")

    SONG_EXTRACTORS = []

    class _QuietLogger:
        pass


def test_bandcamp_is_asked_once_not_once_per_youtube_client(monkeypatch):
    monkeypatch.setattr(streamer, "_attempts", lambda e: [{"youtube": {"player_client": [c]}} for c in
                                                         ("default", "tv", "web_safari", "mweb", "android_vr")])
    monkeypatch.setattr(streamer, "_bandcamp_paused_until", 0.0)
    monkeypatch.setattr("core.bandcamp.stream", lambda page: (_ for _ in ()).throw(RuntimeError("page changed")))
    _Engine.yt_dlp.YoutubeDL.calls.clear()
    try:
        streamer._extract(_Engine(), "https://artist.bandcamp.com/track/song")
    except Exception:
        pass
    assert len(_Engine.yt_dlp.YoutubeDL.calls) == 1
    assert streamer.bandcamp_paused()


def test_a_refused_bandcamp_is_skipped_for_half_an_hour_then_asked_again(monkeypatch):
    monkeypatch.setattr(streamer, "_bandcamp_paused_until", 0.0)
    assert streamer.bandcamp_refused("Bandcamp asked this connection to prove it's a browser (a Client Challenge)")
    assert streamer.bandcamp_paused()
    assert not streamer.bandcamp_refused("this track isn't streamable")
    monkeypatch.setattr(streamer, "_bandcamp_paused_until", time.time() - 1)
    assert not streamer.bandcamp_paused()
