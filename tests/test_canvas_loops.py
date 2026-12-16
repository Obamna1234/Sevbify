"""Canvas from music videos: only the official video, a small silent clip, a cache that never grows past its limit."""
import os
import time

from core import canvas_loops as C

RESULTS = [
    {"title": "Monkeys Spinning Monkeys (Lyrics)", "channel": "Lyric Land", "duration": 125, "id": "aaaaaaaaaaa"},
    {"title": "Monkeys Spinning Monkeys - Kevin MacLeod (Live)", "channel": "x", "duration": 125, "id": "bbbbbbbbbbb"},
    {"title": "Kevin MacLeod - Monkeys Spinning Monkeys (Official Music Video)", "channel": "Some Channel",
     "duration": 126, "id": "ccccccccccc"},
]


def test_only_the_official_music_video_is_used():
    url = C.find_music_video(lambda q, n: RESULTS, "Kevin MacLeod", "Monkeys Spinning Monkeys")
    assert url == "https://www.youtube.com/watch?v=ccccccccccc"
    assert C.find_music_video(lambda q, n: RESULTS[:2], "Kevin MacLeod", "Monkeys Spinning Monkeys") == ""
    own = [{"title": "Candlepower", "channel": "Chris Zabriskie", "duration": 200, "id": "ddddddddddd"}]
    assert C.find_music_video(lambda q, n: own, "Chris Zabriskie", "Candlepower")          # the artist's own channel
    bad = [{"title": "Candlepower (Official Video)", "channel": "x", "duration": 200,
            "url": "https://evil.example/watch?v=ddddddddddd"}]
    assert C.find_music_video(lambda q, n: bad, "Chris Zabriskie", "Candlepower") == ""     # YouTube links only


def test_get_caches_and_misses_are_not_searched_again(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "_misses", {})
    searched, cut = [], []

    def search(q, n):
        searched.append(q)
        return RESULTS

    def fake_cut(url, out, dur):
        cut.append(url)
        open(out, "wb").write(b"x" * 20_000)
        return out
    p = C.get(str(tmp_path), "Kevin MacLeod", "Monkeys Spinning Monkeys", search, 126, cut=fake_cut)
    assert p and os.path.isfile(p) and cut == ["https://www.youtube.com/watch?v=ccccccccccc"]
    assert C.get(str(tmp_path), "Kevin MacLeod", "Monkeys Spinning Monkeys", search, cut=fake_cut) == p
    assert len(searched) == 1                                  # second time: from the cache
    assert C.get(str(tmp_path), "Nobody", "Nothing", lambda q, n: [], cut=fake_cut) == ""
    assert C.get(str(tmp_path), "Nobody", "Nothing", search, cut=fake_cut) == ""   # a miss isn't retried today
    assert len(searched) == 1


def test_cache_never_grows_past_its_limit(tmp_path):
    folder = C.cache_dir(str(tmp_path))
    os.makedirs(folder)
    for i in range(5):
        p = os.path.join(folder, f"{i}.mp4")
        open(p, "wb").write(b"x" * 600_000)
        os.utime(p, (time.time() - 100 + i, time.time() - 100 + i))
    assert C.trim(str(tmp_path), 2) == 2                       # 3 MB -> under 2 MB: the two oldest go
    assert sorted(os.listdir(folder)) == ["2.mp4", "3.mp4", "4.mp4"]
    assert C.size_mb(str(tmp_path)) <= 2
    C.clear(str(tmp_path))
    assert C.size_mb(str(tmp_path)) == 0


def test_downloaded_songs_keep_their_clip_and_lose_it_with_the_song(tmp_path):
    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"x" * 20_000)
    song = tmp_path / "music" / "Kevin MacLeod - Monkeys.mp3"
    song.parent.mkdir()
    song.write_bytes(b"x")
    kept = C.keep_with_download(str(clip), str(song))
    assert kept.endswith(os.path.join("music", "canvas", "Kevin MacLeod - Monkeys.mp4")) and os.path.isfile(kept)
    from core.canvas import find_canvas

    class S:
        file_path, artist, title, is_remote = str(song), "Kevin MacLeod", "Monkeys", False
    assert find_canvas(S()) == kept                            # the app's Canvas finder sees it, offline too
    assert C.remove_with_song(str(song)) and not os.path.isfile(kept)


def test_settings_have_canvas_storage(window):
    window.open_settings()
    c = window.settings_page.controls
    assert "canvas_auto" in c and "canvas_cache_mb" in c and "canvas_keep_downloads" in c
    window.apply_settings({"canvas_cache_mb": 50})
    assert window.user_data.canvas_cache_mb == 50


def test_health_list_has_a_canvas_check():
    import os
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "tools", "health_check.py"),
               encoding="utf-8").read()
    assert "canvas_from_music_video" in src


def test_phone_source_gives_a_video_link_and_start(monkeypatch):
    monkeypatch.setattr(C, "_misses", {})
    src = C.phone_source("Kevin MacLeod", "Monkeys Spinning Monkeys", lambda q, n: RESULTS, 126,
                         streams=lambda url, h: {"video": "https://rr1.googlevideo.com/v", "audio": "https://a",
                                                 "headers": {"User-Agent": "x"}})
    assert src["url"] == "https://rr1.googlevideo.com/v" and src["start"] >= 10 and src["seconds"] == C.CLIP_SECONDS
    assert not src["has_audio"]
    assert C.phone_source("Kevin MacLeod", "Something Else", lambda q, n: RESULTS) is None


def test_no_canvas_lookup_while_nobody_can_see_it(window, qapp, monkeypatch):
    """Minimised (or playing from the tray), a new song's Canvas isn't fetched: it costs data on a hotspot for a
    loop nobody sees. It's fetched as soon as the window is back."""
    from types import SimpleNamespace
    calls = []
    monkeypatch.setattr(window, "online_call", lambda work, **k: calls.append(work))
    window.user_data.canvas_auto = True
    window.user_data.online_enabled = True
    song = SimpleNamespace(artist="Some Artist", title="Some Song", duration_ms=200000,
                           track=SimpleNamespace(source="deezer"))
    window.show()
    qapp.processEvents()
    window._fetch_canvas(song)
    assert len(calls) == 1                                    # on screen: fetched as before

    window.showMinimized()
    qapp.processEvents()
    window.current_song = song
    window._canvas_now = None
    window._fetch_canvas(song)
    assert len(calls) == 1                                    # minimised: left until later

    window.showNormal()
    for _ in range(20):
        qapp.processEvents()
    assert len(calls) == 2                                    # back on screen: fetched now


# --- a still picture is not a Canvas (beta.53: the cover of "The Turk" by Quakers showed as its Canvas) ---------------

def test_how_much_of_a_clip_stood_still_is_read_from_ffmpeg():
    head = "  Duration: 00:00:08.00, start: 0.000000, bitrate: 30 kb/s\n"
    whole = head + "[freezedetect @ 0x1] lavfi.freezedetect.freeze_start: 0\n"          # still frozen at the end
    assert C.frozen_share(whole) == 1.0
    assert C.frozen_share(head) == 0.0
    part = head + ("[freezedetect @ 0x1] lavfi.freezedetect.freeze_start: 2\n"
                   "[freezedetect @ 0x1] lavfi.freezedetect.freeze_duration: 2\n"
                   "[freezedetect @ 0x1] lavfi.freezedetect.freeze_end: 4\n")
    assert C.frozen_share(part) == 0.25
    twice = part + "[freezedetect @ 0x1] lavfi.freezedetect.freeze_start: 5.5\n"
    assert abs(C.frozen_share(twice) - (2 + 2.5) / 8) < 1e-9
    assert C.frozen_share("freeze_start: 0") == 1.0                                       # no length given: 8 seconds


def test_a_clip_that_stands_still_is_a_still(tmp_path):
    clip = tmp_path / "c.mp4"
    clip.write_bytes(b"x" * 400_000)                                                      # big, like a detailed cover

    class Done:
        def __init__(self, text, code=0):
            self.stderr, self.returncode = text.encode(), code
    frozen = "Duration: 00:00:08.00\nlavfi.freezedetect.freeze_start: 0\n"
    assert C.is_still(str(clip), "ffmpeg", run=lambda *a, **k: Done(frozen)) is True
    assert C.is_still(str(clip), "ffmpeg", run=lambda *a, **k: Done("Duration: 00:00:08.00\n")) is False
    # can't tell: the clip is kept
    assert C.is_still(str(clip), "ffmpeg", run=lambda *a, **k: Done("No such filter: 'freezedetect'", 1)) is False
    assert C.is_still(str(clip), "", run=lambda *a, **k: Done(frozen)) in (True, False)   # whatever ffmpeg is here

    def broken(*a, **k):
        raise OSError("no ffmpeg")
    assert C.is_still(str(clip), "ffmpeg", run=broken) is False
    assert C.is_still(str(tmp_path / "missing.mp4"), "ffmpeg", run=lambda *a, **k: Done(frozen)) is False


def test_real_ffmpeg_tells_a_still_from_a_video(tmp_path):
    import shutil
    import subprocess

    import pytest
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        pytest.skip("no ffmpeg on this machine")

    def make(name, source):
        out = str(tmp_path / name)
        subprocess.run([ffmpeg, "-v", "error", "-y", *source, "-t", "8", "-r", "30", "-c:v", "libx264", "-crf", "28",
                        "-pix_fmt", "yuv420p", out], check=True, timeout=120)
        return out
    subprocess.run([ffmpeg, "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=1", "-frames:v", "1",
                    str(tmp_path / "pic.png")], check=True, timeout=60)
    still = make("still.mp4", ["-loop", "1", "-i", str(tmp_path / "pic.png")])
    moving = make("moving.mp4", ["-f", "lavfi", "-i", "testsrc2=s=640x360:r=30:d=9"])
    assert C.is_still(still, ffmpeg) is True
    assert C.is_still(moving, ffmpeg) is False


def test_a_still_cut_before_this_check_is_removed_once(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "_misses", {})
    folder = C.cache_dir(str(tmp_path))
    os.makedirs(folder)
    old_still = os.path.join(folder, C.key("Quakers", "The Turk") + ".mp4")
    old_good = os.path.join(folder, C.key("Kevin MacLeod", "Monkeys Spinning Monkeys") + ".mp4")
    for f in (old_still, old_good):
        with open(f, "wb") as fh:
            fh.write(b"x" * 300_000)
    looked = []

    def still(path):
        looked.append(os.path.basename(path))
        return path == old_still

    def nothing(*a):
        raise AssertionError("a kept clip is not looked up again")
    assert C.get(str(tmp_path), "Quakers", "The Turk", nothing, still=still) == ""        # the cover shows instead
    assert not os.path.exists(old_still)
    assert C.get(str(tmp_path), "Quakers", "The Turk", nothing, still=still) == ""        # and it isn't fetched again today
    assert C.get(str(tmp_path), "Kevin MacLeod", "Monkeys Spinning Monkeys", nothing, still=still) == old_good
    assert C.get(str(tmp_path), "Kevin MacLeod", "Monkeys Spinning Monkeys", nothing, still=still) == old_good
    assert looked == [os.path.basename(old_still), os.path.basename(old_good)]            # each looked at once


def test_a_new_clip_is_not_looked_at_twice(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "_misses", {})

    def cut(url, out, dur):
        with open(out, "wb") as fh:
            fh.write(b"x" * 300_000)

    def still(path):
        raise AssertionError("cut_clip already looked at a clip it has just made")
    for _ in range(2):
        clip = C.get(str(tmp_path), "Kevin MacLeod", "Monkeys Spinning Monkeys", lambda q, n: RESULTS, cut=cut, still=still)
        assert clip and os.path.isfile(clip)


def test_the_copy_next_to_a_downloaded_song_goes_with_a_still_but_your_own_video_never_does(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "_misses", {})
    data, music = tmp_path / "data", tmp_path / "music"
    os.makedirs(C.cache_dir(str(data)))
    (music / "canvas").mkdir(parents=True)
    clip = os.path.join(C.cache_dir(str(data)), C.key("Quakers", "The Turk") + ".mp4")
    with open(clip, "wb") as fh:
        fh.write(b"still" * 60_000)
    song = music / "Quakers - The Turk.mp3"
    song.write_bytes(b"x")
    kept = C.keep_with_download(clip, str(song))                      # the same clip, kept for offline
    assert C.same_clip(kept, clip) and not C.looked_at(str(data), "Quakers", "The Turk")
    assert C.checked(str(data), "Quakers", "The Turk", str(song), still=lambda p: True) == ""
    assert not os.path.exists(clip) and not os.path.exists(kept)

    # a Canvas video you put there yourself is a different file: it stays, whatever it shows
    with open(clip, "wb") as fh:
        fh.write(b"still" * 60_000)
    own = music / "canvas" / "Quakers - The Turk.mp4"
    own.write_bytes(b"my own video" * 1000)
    assert not C.same_clip(str(own), clip)
    assert C.checked(str(data), "Quakers", "The Turk", str(song), still=lambda p: True) == ""
    assert own.exists() and not os.path.exists(clip)


def test_a_moving_clip_is_looked_at_once_and_kept(tmp_path, monkeypatch):
    monkeypatch.setattr(C, "_misses", {})
    data = str(tmp_path)
    os.makedirs(C.cache_dir(data))
    clip = os.path.join(C.cache_dir(data), C.key("A", "B") + ".mp4")
    with open(clip, "wb") as fh:
        fh.write(b"x" * 300_000)
    looks = []
    assert C.checked(data, "A", "B", still=lambda p: looks.append(p) or False) == clip
    assert C.looked_at(data, "A", "B")
    assert C.checked(data, "A", "B", still=lambda p: looks.append(p) or False) == clip and len(looks) == 1
    assert C.checked(data, "No", "Clip", still=lambda p: True) == ""


def test_the_computer_looks_at_an_old_loop_before_showing_it(window, qapp, tmp_path, monkeypatch):
    """Found by review before beta.54: the app showed a cached loop straight away and only asked canvas_loops.get()
    when there was none, so a still cut by beta.53 would have kept showing."""
    from conftest import wait_until
    monkeypatch.setattr(C, "_misses", {})
    song = window.songs[0]
    song.artist, song.title = "Quakers", "The Turk"
    window.user_data.canvas_enabled = True
    folder = C.cache_dir(window.storage.data_dir)
    os.makedirs(folder, exist_ok=True)
    clip = os.path.join(folder, C.key(song.artist, song.title) + ".mp4")
    with open(clip, "wb") as fh:
        fh.write(b"x" * 300_000)
    monkeypatch.setattr(C, "is_still", lambda path, *a, **k: True)
    monkeypatch.setattr(C.checked, "__defaults__", ("", C.is_still))
    shown = []
    monkeypatch.setattr(window.now_playing_panel, "set_canvas", lambda path, **k: shown.append(path))
    window.current_song = song
    window._update_now_playing(song)
    assert window._canvas_now is None                                  # not shown before it has been looked at
    assert wait_until(qapp, lambda: not os.path.exists(clip))          # a still: removed, the cover stays
    assert wait_until(qapp, lambda: not window._canvas_looking)        # the look has reported back
    assert shown == [] and window._canvas_now is None

    # a loop that moves is shown once it has been looked at, and straight away the next time
    with open(clip, "wb") as fh:
        fh.write(b"y" * 300_000)
    monkeypatch.setattr(C, "_misses", {})
    monkeypatch.setattr(C.checked, "__defaults__", ("", lambda path: False))
    window._update_now_playing(song)
    assert window._canvas_now is None
    assert wait_until(qapp, lambda: shown == [clip]) and window._canvas_now == clip
    window._update_now_playing(song)
    assert window._canvas_now == clip

