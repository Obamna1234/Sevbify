"""Fuzz tests: junk thrown at every function that reads text a person (or a pasted link, a file, another app) gives
Sevbify. None of them may crash with an unexpected error, hang, or let junk through as if it were good.

The junk is made from a fixed seed, so a failure is the same every run (rerun with SEVBIFY_FUZZ_SEED to explore more).
"""
import json
import os
import random
import time

import pytest

SEED = int(os.environ.get("SEVBIFY_FUZZ_SEED", "20261204"))
ROUNDS = int(os.environ.get("SEVBIFY_FUZZ_ROUNDS", "300"))

PIECES = ["", " ", "\x00", "\n", "\r\n", "\t", "\u202e", "\ufeff", "💿", "é", "日本語", "ʕ•ᴥ•ʔ", "%00", "%2e%2e/", "../", "..\\",
          "\\\\server\\share", "C:\\Windows", "/etc/passwd", "file:///etc/passwd", "javascript:alert(1)", "<script>", "]]>",
          "&amp;", "&#0;", "{", "}", "[", "]", '"', "'", "\\", "null", "NaN", "-1", "1e999", "9" * 40, "0x41",
          "https://open.spotify.com/playlist/", "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M",
          "spotify:album:", "https://www.deezer.com/en/playlist/", "https://www.deezer.com/playlist/1234567",
          "https://music.apple.com/", "https://soundcloud.com/a/sets/", "https://soundcloud.com/x/sets/y?si=1",
          "https://m.soundcloud.com/a/sets/b", "https://www.jamendo.com/playlist/", "sevbify://playlist#v1.", "sevbify://taste#v1.",
          "http://127.0.0.1:80/", "http://[::1]/", "http://169.254.169.254/latest", "https://localhost/", "data:text/html,x",
          "Artist - Title", "Artist – Title", " - ", "—", ",", ";", "|", "#EXTM3U", "#EXTINF:-1,", "\"a\",\"b\"\n"]


def junk(rng, depth=0):
    """A string of random pieces, random characters and sometimes something very long."""
    roll = rng.random()
    if roll < 0.05:
        return rng.choice(PIECES) * rng.randint(200, 3000)                  # very long
    if roll < 0.15:
        return "".join(chr(rng.randint(0, 0x2FFF)) for _ in range(rng.randint(1, 60)))
    return "".join(rng.choice(PIECES) for _ in range(rng.randint(0, 8)))


def junk_json(rng, depth=0):
    """Random JSON values: sometimes the right shape with wrong insides, sometimes nothing like it."""
    roll = rng.random()
    if depth > 3 or roll < 0.3:
        return rng.choice([None, True, False, 0, -1, 1.5, 10 ** 30, "", junk(rng), [], {}])
    if roll < 0.65:
        return [junk_json(rng, depth + 1) for _ in range(rng.randint(0, 6))]
    keys = ["title", "artist", "album", "duration_ms", "durationMs", "source", "page_url", "cover_url", "key", "id",
            "name", "songs", "tracks", "type", "feed_url", "kind", "energy", "bpm", "deezer_id", "prior", "url", "path"]
    return {rng.choice(keys) if rng.random() < 0.8 else junk(rng): junk_json(rng, depth + 1) for _ in range(rng.randint(0, 6))}


def texts(n=ROUNDS, seed=SEED):
    rng = random.Random(seed)
    for _ in range(n):
        yield junk(rng) if rng.random() < 0.6 else json.dumps(junk_json(rng))


def quick(fn, *args, limit=2.0, allowed=()):
    """fn(*args) must finish quickly and fail only with the errors it's meant to give a person."""
    t = time.monotonic()
    try:
        out = fn(*args)
    except allowed:
        out = None
    took = time.monotonic() - t
    assert took < limit, f"{getattr(fn, '__name__', fn)} took {took:.1f}s on {args!r:.200}"
    return out


# --- pasted links and playlist text --------------------------------------------------------------------------------
def test_links_and_song_lines_never_break_on_junk():
    from core import importers
    for text in texts():
        found = quick(importers.parse_link, text)
        assert found is None or (isinstance(found, tuple) and found[0] in ("spotify", "deezer", "jamendo", "apple", "soundcloud"))
        if found and found[0] == "soundcloud":
            assert found[1].startswith("https://soundcloud.com/") and "/sets/" in found[1] and "?" not in found[1]
        assert quick(importers.origin_of, text) in ("spotify", "deezer", "jamendo", "apple", "soundcloud")
        ids = quick(importers.parse_track_links, text)
        assert isinstance(ids, list) and all(len(i) == 22 for i in ids)
        for line in text.splitlines()[:20] or [text]:
            t = quick(importers.track_from_line, line)
            assert t is None or (t.title and len(t.title) < 10_000)
        quick(importers.decode_text, text.encode("utf-8", "surrogatepass"))


def test_playlist_files_of_junk_are_read_safely(tmp_path):
    from core import importers
    for i, text in enumerate(texts(80)):
        for ext in (".txt", ".csv", ".m3u", ".m3u8"):
            p = tmp_path / f"f{i}{ext}"
            p.write_bytes(text.encode("utf-8", "surrogatepass"))
            quick(importers.read_playlist_file, str(p), allowed=(importers.ImportError_, ValueError))


# --- shared playlists / tastes, profiles, podcasts ----------------------------------------------------------------
def test_shared_links_and_profile_files_refuse_junk_cleanly():
    from core import share_playlist as SP
    from core import profile
    for text in texts():
        got = quick(SP.read, text, allowed=(SP.ShareError,))
        assert got is None or got.get("type") in ("playlist", "taste")
        quick(profile.unpack, text.encode("utf-8", "surrogatepass"), allowed=(profile.ProfileError, ValueError))
        quick(profile.unpack_b64, text, allowed=(profile.ProfileError, ValueError))
    # well-formed links holding junk inside
    rng = random.Random(SEED)
    for _ in range(150):
        payload = SP._pack(junk_json(rng)) if hasattr(SP, "_pack") else ""
        for kind in ("playlist", "taste"):
            got = quick(SP.read, f"sevbify://{kind}#{payload}", allowed=(SP.ShareError,))
            if got:
                assert all(isinstance(s.get("title"), str) and isinstance(s.get("artist"), str) for s in got.get("songs", []))


def test_podcast_feeds_of_junk_are_read_safely():
    from core import podcasts
    for text in texts(150):
        for xml in (text, f"<rss><channel><title>{text}</title><item><title>{text}</title>"
                          f"<enclosure url=\"{text}\" type=\"audio/mpeg\"/></item></channel></rss>"):
            quick(podcasts.parse_feed, xml, "https://feeds.example.org/x.xml", allowed=(ValueError, podcasts.FeedError)
                  if hasattr(podcasts, "FeedError") else (ValueError,))
        quick(podcasts.parse_duration, text)
        quick(podcasts.parse_date, text)


# --- the new parts of this release --------------------------------------------------------------------------------
def test_wrapped_story_from_junk_listening_history():
    from core import wrapped
    rng = random.Random(SEED)
    for _ in range(ROUNDS):
        listens = junk_json(rng)
        if not isinstance(listens, list):
            listens = [listens]
        listens += [[junk(rng), junk(rng), rng.choice([0, -5, time.time(), 1e12, float("nan"), "x", None])]
                    for _ in range(rng.randint(0, 20))]
        for period in ("4 weeks", "6 months", "This year", "All time", junk(rng)):
            st = quick(wrapped.stats, listens, period)
            cards = quick(wrapped.story, st)
            assert cards and all(c["bg"].startswith("#") and isinstance(c["big"], str) for c in cards)


def test_soundcloud_import_from_junk_answers(monkeypatch):
    from core import importers, streamer
    rng = random.Random(SEED)
    for _ in range(ROUNDS):
        answer = junk_json(rng)
        if rng.random() < 0.4:
            answer = {"title": junk(rng), "user": junk_json(rng), "tracks": [junk_json(rng) for _ in range(rng.randint(0, 8))]}
        monkeypatch.setattr(streamer, "_sc_api", lambda path, query, ident="x", a=answer: a)
        got = quick(importers.fetch_from_link, None, "https://soundcloud.com/dj/sets/mix", allowed=(importers.ImportError_,))
        if got:
            assert all(t.page_url.startswith("https://soundcloud.com/") and t.source == "soundcloud" for t in got["tracks"])


def test_energy_measuring_from_junk_audio():
    from core import audio_energy
    rng = random.Random(SEED)
    for _ in range(60):
        n = rng.choice([0, 1, 3, 100, 22050, 22050 * 15])
        pcm = bytes(rng.getrandbits(8) for _ in range(min(n, 5000))) * (n // 5000 + 1)
        out = quick(audio_energy.analyse, pcm[:n], audio_energy.RATE, limit=5.0)
        assert out is None or all(0.0 <= v <= 1.0 for v in out.values() if isinstance(v, float))


# --- the phones' bridge: every function that takes text from the app ----------------------------------------------
TEXT_FUNCTIONS = ["profile_pack", "profile_unpack", "recommend", "album_tracks", "enrich", "import_link", "share_link",
                  "whats_new", "made_for_you", "wrapped", "taste_link", "check_import", "show_link", "fetch_show",
                  "flow_features", "flow_measure", "flow_order", "server_songs", "server_playable", "search",
                  "search_artists", "genre_overview", "playlist_tracks", "album_for", "artist_card"]


from test_android_bridge import bridge  # noqa: E402,F401  (the phones' bridge with a fake internet)


def test_bridge_functions_answer_junk_with_an_error_not_a_crash(bridge, tmp_path):
    rng = random.Random(SEED)
    names = [n for n in TEXT_FUNCTIONS if hasattr(bridge, n)]
    assert len(names) >= 20
    for name in names:
        fn = getattr(bridge, name)
        for _ in range(25):
            args = [junk(rng) if rng.random() < 0.5 else json.dumps(junk_json(rng)) for _ in range(rng.randint(0, 3))]
            out = quick(fn, *args, limit=5.0)
            res = json.loads(out)                     # always an answer the app can read
            assert isinstance(res, dict) and "ok" in res
    # flow_measure never reads or deletes anything but its own energy-*.pcm files
    victim = tmp_path / "keep.txt"
    victim.write_text("mine")
    for path in (str(victim), str(tmp_path / ".." / "keep.txt"), "/etc/passwd", str(tmp_path / "energy-1.pcm.txt")):
        json.loads(bridge.flow_measure("{}", "{}", path))
    assert victim.read_text() == "mine"
