"""Volume levelling (core/loudness.py) and Mono audio on the PC."""
import array
import math
import shutil
import wave

import pytest

from conftest import wait_until
from core import loudness


def _tone(path, amp, seconds=3.0, sr=44100):
    frames = array.array("h")
    for i in range(int(sr * seconds)):
        v = int(math.sin(2 * math.pi * 440 * i / sr) * amp * 32767)
        frames.extend((v, v))
    w = wave.open(str(path), "wb")
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(sr)
    w.writeframes(frames.tobytes())
    w.close()


def test_gain_and_parse():
    assert loudness.gain_db(-14) == 0 and loudness.gain_db(-6) == -8 and loudness.gain_db(-40) == loudness.MAX_BOOST_DB
    assert loudness.gain_db(None) == 0
    assert abs(loudness.volume_factor(0) - 1) < 1e-9 and loudness.volume_factor(-12) < 1 < loudness.volume_factor(3)
    assert loudness.parse("Summary:\n\n  Integrated loudness:\n    I:         -9.3 LUFS\n") == -9.3
    assert loudness.parse("Integrated loudness:\n I: -70.0 LUFS") is None and loudness.parse("") is None
    store = {}
    for i in range(loudness.MAX_REMEMBERED + 5):
        loudness.remember(store, f"k{i}", -10)
    assert len(store) == loudness.MAX_REMEMBERED and "k0" not in store


def test_only_files_and_web_streams_are_measured(tmp_path):
    assert loudness.measure("file:///etc/passwd", "ffmpeg") is None
    assert loudness.measure("", "ffmpeg") is None and loudness.measure("x.wav", "") is None


def test_through_the_relay_only_plain_sound_formats_are_read(monkeypatch):
    """An episode or preview (a link from outside) is measured through Sevbify's own relay, and only as plain sound:
    never as a list of other addresses for ffmpeg to go and fetch."""
    import subprocess
    seen = []

    class Done:
        stderr = b""
    monkeypatch.setattr(subprocess, "run", lambda cmd, **k: seen.append(cmd) or Done())
    loudness.measure("http://127.0.0.1:40123/secret/id/a.mp3", "ffmpeg")
    loudness.measure("https://rr1---sn-x.googlevideo.com/videoplayback?id=1", "ffmpeg")
    relay, found = seen
    assert relay[relay.index("-format_whitelist") + 1] == loudness.PLAIN_SOUND and relay.index("-format_whitelist") < relay.index("-i")
    assert "-format_whitelist" not in found                     # streams the app itself found are measured as before
    for name in ("hls", "dash", "concat", "applehttp", "rtsp", "sdp", "asx", "pls", "m3u", "xspf", "smil", "tedcaptions", "image2"):
        assert name not in loudness.PLAIN_SOUND.split(",")


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_a_list_that_slipped_through_is_still_not_followed_by_ffmpeg(tmp_path):
    """The second lock, tried for real: a "sound" address on this computer answers with an HLS list naming another
    device; ffmpeg must not go there."""
    import http.server
    import threading
    hits = []

    class Site(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            body = (f"#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:5\n#EXTINF:5,\n"
                    f"http://127.0.0.1:{self.server.server_address[1]}/HOME-DEVICE.ts\n#EXT-X-ENDLIST\n").encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/vnd.apple.mpegurl")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *a):
            pass
    site = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Site)
    threading.Thread(target=site.serve_forever, daemon=True).start()
    try:
        got = loudness.measure(f"http://127.0.0.1:{site.server_address[1]}/secret/id/a.m3u8", shutil.which("ffmpeg"), timeout=30)
        assert got is None
        assert hits and all("HOME-DEVICE" not in h for h in hits), hits
    finally:
        site.shutdown()
        site.server_close()


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_loud_and_quiet_songs_end_up_close(tmp_path):
    _tone(tmp_path / "loud.wav", 0.9)
    _tone(tmp_path / "quiet.wav", 0.05)
    loud = loudness.measure(str(tmp_path / "loud.wav"), shutil.which("ffmpeg"))
    quiet = loudness.measure(str(tmp_path / "quiet.wav"), shutil.which("ffmpeg"))
    assert loud > quiet + 20
    after = [l + loudness.gain_db(l) for l in (loud, quiet)]
    assert abs(after[0] - loudness.TARGET_LUFS) < 0.5           # the loud one is turned down to the target


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_window_levels_a_song_and_remembers_it(window, qapp, monkeypatch, tmp_path):
    monkeypatch.setattr("core.sevby_engine.ffmpeg_path", lambda: shutil.which("ffmpeg"))
    window.user_data.normalize = True
    window.user_data.volume = 80
    song = window.songs[0]
    window.current_song = song
    _tone(tmp_path / "loud.wav", 0.95)
    window._start_levelling(str(tmp_path / "loud.wav"))
    assert wait_until(qapp, lambda: song.key in window.user_data.loudness, timeout=20)
    assert window._level_factor < 1 and window._effective_volume() < 80
    window._start_levelling(str(tmp_path / "loud.wav"))              # known now: no second measurement
    assert window._level_factor < 1
    window.apply_settings({"normalize": False})
    assert window._effective_volume() == 80
