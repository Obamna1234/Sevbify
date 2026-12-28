"""The Android app's bridge into the shared core (android/app/src/main/python/sevbify_bridge.py).
Runs on the PC with fake web answers, so a core change that would break Android fails here first."""
import importlib.util
import json
import os

import pytest

from online_fixtures import FakeWeb, ROUTES
from test_podcasts import ROUTES as SHOW_ROUTES
from test_import import embed_page

BRIDGE = os.path.join(os.path.dirname(__file__), "..", "android", "app", "src", "main", "python", "sevbify_bridge.py")


@pytest.fixture
def bridge(tmp_path, monkeypatch):
    spec = importlib.util.spec_from_file_location("sevbify_bridge", BRIDGE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setenv("SEVBIFY_DATA_DIR", str(tmp_path / "data"))
    out = json.loads(mod.setup(str(tmp_path / "data"), str(tmp_path / "cache"), True, ""))
    assert out["ok"], out
    routes = dict(ROUTES)
    routes.update(SHOW_ROUTES)
    routes["open.spotify.com/embed/playlist/37i9dQZF1DXcBWIGoYBM5M"] = embed_page()
    mod._state["net"]._opener = FakeWeb(routes)
    return mod


def call(mod, name, *args):
    res = json.loads(getattr(mod, name)(*args))
    assert res["ok"], res.get("trace")
    return res["value"]


def test_bridge_search_import_podcasts_and_errors(bridge):
    found = call(bridge, "search", "narc")
    assert found and found[0]["title"] == "NARC" and found[0]["key"]
    pl = call(bridge, "import_link", "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M", "")
    assert pl["name"] == "Road Trip" and [t["title"] for t in pl["tracks"]][:1] == ["Highway Run"]
    show = call(bridge, "show_link", "https://feeds.example.com/fvh")
    got = call(bridge, "fetch_show", json.dumps(show))
    assert got["show"]["title"] == "Fin vs History" and len(got["episodes"]) == 2
    assert "official feed" in got["note"]
    # Errors come back as text, never as a crash
    bad = json.loads(bridge.show_link("not a link"))
    assert bad["ok"] is False and "Paste" in bad["error"]
    assert call(bridge, "set_online", False) is False
    offline = json.loads(bridge.search("anything"))
    assert offline["ok"] is False


def test_bridge_errors_are_readable(bridge):
    class E(Exception):
        pass
    out = json.loads(bridge._fail(E("ERROR: [youtube] abc: Sign in to confirm you\u2019re not a bot. Use --cookies")))
    assert out["error"].startswith("YouTube is blocking") and "--cookies" not in out["error"]


def test_bridge_book_chapters_and_quality(bridge, monkeypatch):
    from core import audiobooks
    from core.online.models import OnlineTrack
    seen = {}

    def fake(net, book, quality="standard"):
        seen["quality"] = quality
        return book, [OnlineTrack("Chapter 1", "Author", source="audiobook", stream_url="https://archive.org/a.mp3")]
    monkeypatch.setattr(audiobooks, "chapters", fake)
    book = audiobooks.Book(identifier="x", title="A Book")
    got = call(bridge, "book_chapters", json.dumps(book.to_dict()), "high")
    assert [t["title"] for t in got] == ["Chapter 1"] and seen["quality"] == "high"


def test_bridge_opens_shared_playlists_and_blends(bridge):
    from core import share_playlist as SP
    link = call(bridge, "share_link", "Road trip", json.dumps([{"title": "Siesta", "artist": "Jahzzar"}]))
    got = call(bridge, "import_link", "Here: " + link)
    assert got["shared"] == "playlist" and got["name"] == "Road trip" and got["tracks"][0]["title"] == "Siesta"
    taste = SP.taste_link([["Jahzzar", "Siesta", 1]], "Sam")
    got = call(bridge, "import_link", taste, "", "", False, json.dumps([["Kevin MacLeod", "Sneaky Snitch", 1]]))
    assert got["shared"] == "blend" and got["name"] == "You + Sam" and len(got["tracks"]) == 2
    assert call(bridge, "taste_link", json.dumps([["A", "B", 1]])).startswith("sevbify://taste#")
    bad = json.loads(bridge.import_link("sevbify://playlist#v1.%%%"))
    assert not bad["ok"]


def test_bridge_debug_log_is_a_local_text_file_without_emails(bridge, tmp_path):
    call(bridge, "log_event", "play", "Jahzzar - Siesta from https://cdn.example.com/a/b?token=secret")
    call(bridge, "log_event", "note", "signed in as someone.private@example.org")
    call(bridge, "log_private", True)
    call(bridge, "log_event", "play", "Kevin MacLeod - Sneaky Snitch")
    call(bridge, "log_private", False)
    out = call(bridge, "problem_report", str(tmp_path / "report.txt"))
    text = open(out, encoding="utf-8").read()
    assert "Jahzzar - Siesta" in text and "[example.com link]" in text and "token=secret" not in text
    assert "someone.private" not in text and "[email]" in text
    assert "Sneaky Snitch" not in text and "Private Session" in text


def test_bridge_made_for_you(bridge, monkeypatch):
    from core import discovery
    from core.online.models import OnlineTrack
    assert call(bridge, "made_for_you", "[]") == []
    songs = [OnlineTrack(f"Song {i}", f"Artist {i % 3}", source="deezer", source_id=str(i)) for i in range(20)]
    monkeypatch.setattr(discovery, "discover_weekly", lambda m, l, k: songs)
    monkeypatch.setattr(discovery, "release_radar", lambda m, l: [])
    monkeypatch.setattr(discovery, "daily_mixes", lambda m, l: [{"title": "Daily Mix 1", "subtitle": "x", "tracks": songs}])
    monkeypatch.setattr(discovery, "daylist", lambda m, l: None)
    monkeypatch.setattr(discovery, "mood_mix", lambda m, mood, l: (_ for _ in ()).throw(RuntimeError("down")))
    listens = json.dumps([["Jahzzar", "Siesta", 1700000000 + i] for i in range(10)])
    got = call(bridge, "made_for_you", listens, json.dumps([["Jahzzar", "Siesta"]]))
    assert [m["title"] for m in got] == ["Discover Weekly", "Daily Mix 1"] and got[0]["tracks"][0]["title"] == "Song 0"


def test_bridge_soundcloud_search_skips_known_songs(bridge, monkeypatch):
    from core import streamer
    from core.online.models import OnlineTrack
    monkeypatch.setattr(streamer, "search_soundcloud", lambda q, n: [
        OnlineTrack("Siesta", "Jahzzar", source="soundcloud", page_url="https://soundcloud.com/a/b"),
        OnlineTrack("Only Here", "Someone", source="soundcloud", page_url="https://soundcloud.com/a/c")])
    got = call(bridge, "search_soundcloud", "siesta", json.dumps([["jahzzar", "siesta"]]))
    assert [t["title"] for t in got] == ["Only Here"]
    assert call(bridge, "search_soundcloud", "si") == []
    call(bridge, "set_source", "YouTube only")
    assert call(bridge, "search_soundcloud", "siesta") == []


def test_bridge_recommend_skips_songs_already_there(bridge, monkeypatch):
    from core.online.models import OnlineTrack
    monkeypatch.setattr(bridge._state["music"], "radio", lambda a, t="", limit=50, **k: [
        OnlineTrack("Siesta", "Jahzzar"), OnlineTrack("New One", "Someone"), OnlineTrack("New Two", "Other")])
    got = call(bridge, "recommend", json.dumps([{"artist": "Jahzzar", "title": "Siesta"}]), 10)
    assert sorted(t["title"] for t in got) == ["New One", "New Two"]
    assert call(bridge, "recommend", "[]") == []


def test_bridge_credits(bridge, monkeypatch):
    from core import credits as C
    monkeypatch.setattr(C, "for_song", lambda net, a, t: [{"name": "Jahzzar", "roles": ["performer", "composer"]}])
    assert call(bridge, "credits", "Jahzzar", "Siesta")[0]["roles"] == ["performer", "composer"]


def test_bridge_flow(bridge):
    """Flow on the phones: features a few songs at a time, then the order and a description."""
    bridge._state["online_on"] = False                            # genre and title only here
    songs = [{"artist": f"A{i}", "title": f"T{i}", "genre": g}
             for i, g in enumerate(["Metal", "Ambient", "Jazz", "Rock", "Chillwave", "Synthwave"])]
    feats = call(bridge, "flow_features", json.dumps(songs[:3])) + call(bridge, "flow_features", json.dumps(songs[3:]))
    assert len(feats) == 6 and all("energy" in f for f in feats)
    out = call(bridge, "flow_order", json.dumps(songs), json.dumps(feats), "build", True, "calm")
    assert sorted(out["order"]) == list(range(6)) and out["mode_name"] == "Calm → Ramping up → Energetic"
    assert songs[out["order"][0]]["genre"] == "Ambient" and songs[out["order"][-1]]["genre"] == "Metal"
    assert os.path.exists(os.path.join(os.environ["SEVBIFY_DATA_DIR"], "flow_features.json"))


def test_bridge_measures_a_songs_sound_and_deletes_the_sample(bridge, tmp_path):
    """Sort by energy on the phones: the app decodes a preview to energy-….pcm; flow_measure reads and deletes it."""
    from test_audio_energy import busy
    (tmp_path / "energy").mkdir()
    f = tmp_path / "energy" / "energy-1.pcm"                 # <app cache>/energy/ (the bridge's cache is <app cache>/cache)
    f.write_bytes(busy())
    t = {"artist": "A", "title": "B", "genre": "folk"}
    feat = {"energy": 0.3, "family": "folk", "genre": "folk", "bpm": 0, "known": True, "prior": 0.3, "deezer_id": "1"}
    out = call(bridge, "flow_measure", json.dumps(t), json.dumps(feat), str(f))
    assert out["measured"] and out["energy"] > 0.5 and not f.exists()
    bad = tmp_path / "secret.txt"
    bad.write_text("x")
    res = json.loads(bridge.flow_measure(json.dumps(t), json.dumps(feat), str(bad)))
    assert not res["ok"] and bad.exists()            # only the app's own sample files are read or deleted
    elsewhere = tmp_path / "energy-2.pcm"                  # the right name in the wrong folder
    elsewhere.write_bytes(busy())
    res = json.loads(bridge.flow_measure(json.dumps(t), json.dumps(feat), str(elsewhere)))
    assert not res["ok"] and elsewhere.exists()
    f.write_bytes(busy())
    res = json.loads(bridge.flow_measure("not json", json.dumps(feat), str(f)))
    assert not res["ok"] and not f.exists()          # the sample goes even when the song's details are junk


# --- the import screens: look first, then take; profile imports one playlist at a time -------------------
def test_bridge_looks_at_a_link_before_importing_and_logs_it(bridge):
    seen = call(bridge, "import_look", "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M?si=x")
    assert (seen["service"], seen["kind"], seen["label"]) == ("spotify", "playlist", "Spotify playlist")
    assert seen["songs"] >= 1 and seen["name"] and "tracks" not in seen
    got = call(bridge, "import_take", seen["token"])
    assert len(got["playlist"]["tracks"]) == seen["songs"] and got["playlist"]["origin"] == "spotify"
    assert got["playlist"]["source_link"] == "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"
    again = json.loads(bridge.import_take(seen["token"]))               # a token works once
    assert not again["ok"] and "Paste it again" in again["error"]
    rows = call(bridge, "activity_recent")
    assert rows and rows[0]["kind"] == "import" and "songs" in rows[0]["text"]
    assert "import" in call(bridge, "activity_text")
    call(bridge, "activity_clear")
    assert call(bridge, "activity_recent") == []
    assert "start" in call(bridge, "debug_log_text")                     # the rest of the debug log is still there


def test_bridge_says_plainly_when_a_link_is_not_known(bridge):
    res = json.loads(bridge.import_look("https://example.com/whatever"))
    assert not res["ok"] and "doesn't know that link" in res["error"]
    res = json.loads(bridge.import_look("https://music.apple.com/profile/someone"))
    assert not res["ok"] and "signed in" in res["error"]


def test_bridge_profile_import_goes_one_playlist_at_a_time_with_reasons(bridge, monkeypatch):
    from core import import_sources, importers
    monkeypatch.setattr(import_sources, "RETRY_WAITS", ())

    def fetch(net, text, jam="", full=False):
        if text.endswith("BAD0000000"):
            raise importers.ImportError_("That Spotify link has no songs Sevbify can read.")
        return {"name": "Good", "cover_url": "", "owner": "", "truncated": False,
                "tracks": [importers.OnlineTrack(title="S", artist="A")]}
    monkeypatch.setattr(importers, "fetch_from_link", fetch)
    ok = call(bridge, "import_one", "https://open.spotify.com/playlist/GOOD000000")
    assert ok["ok"] and ok["playlist"]["name"] == "Good" and ok["playlist"]["tracks"][0]["title"] == "S"
    bad = call(bridge, "import_one", "https://open.spotify.com/playlist/BAD0000000")
    assert bad == {"ok": False, "reason": "That Spotify link has no songs Sevbify can read.", "tries": 1}
    assert not call(bridge, "import_one", "https://evil.example/x")["ok"]
    call(bridge, "import_stop", True)
    assert call(bridge, "import_one", "https://open.spotify.com/playlist/GOOD000000").get("cancelled")
    call(bridge, "import_stop", False)
    call(bridge, "import_summary", 1, 2, json.dumps([{"name": "Bad one", "reason": "no songs"}]))
    text = call(bridge, "activity_text")
    assert "finished: 1 of 2 playlists · 1 skipped" in text and "skipped “Bad one”: no songs" in text
    assert "open.spotify.com/playlist" not in text                      # links are shortened in the log


def test_bridge_reads_a_spreadsheet_of_songs(bridge, tmp_path):
    p = tmp_path / "Liked_Songs.csv"
    p.write_text('"Track Name","Artist Name(s)"\n"A Song","Someone"\n', encoding="utf-8")
    got = call(bridge, "import_csv", str(p))
    assert got["name"] == "Liked Songs" and got["tracks"][0]["artist"] == "Someone"
    assert call(bridge, "import_accepts")["profile"] == ["Spotify", "Apple Music", "Deezer", "SoundCloud"]


def test_unknown_link_never_counts_as_a_service_failing(bridge):
    """"Sevbify doesn't know that link. It reads … YouTube …" names every service; typing a few wrong links must not
    end with "YouTube doesn't seem to be working" under the box."""
    for _ in range(8):
        bad = json.loads(bridge.import_look("not a link"))
        assert bad["ok"] is False and "doesn't know that link" in bad["error"]
        assert "doesn't seem to be working" not in bad["error"] and bad["engine_check"] is False


def test_no_connection_and_protected_songs_are_said_plainly(bridge):
    said = bridge._readable(Exception("not found on Bandcamp, YouTube or SoundCloud (SoundCloud search failed: A - B: Unable to "
                                      "download API page: [Errno 7] No address associated with hostname)"))
    assert said.startswith("no internet connection right now")
    assert "SoundCloud protects this song" in bridge._readable(Exception("[soundcloud] 1: This video is DRM protected"))


def test_bridge_change_source_link_checks_the_pasted_text_and_the_new_link(bridge):
    pl = "37i9dQZF1DXcBWIGoYBM5M"
    ok = call(bridge, "source_link_pick", f"Listen! https://open.spotify.com/playlist/{pl}?si=abc", "playlist")
    assert ok["ok"] and ok["link"] == f"https://open.spotify.com/playlist/{pl}" and ok["service"] == "spotify" and ok["kind"] == "playlist"
    for text, want in (("https://example.com/list.txt", "only"), ("file:///etc/passwd", "no link"),
                       (f"https://open.spotify.com/album/{pl}", "album"), ("x" * 9000, "too much")):
        got = call(bridge, "source_link_pick", text, "playlist")
        assert got["ok"] is False and want in got["reason"].lower(), (text[:30], got)
    assert call(bridge, "source_link_problem", "https://a/1", "https://a/1", "[]").startswith("That is already")
    assert call(bridge, "source_link_problem", "https://a/1", "https://a/2", '["https://a/2"]').startswith("Another playlist")
    assert call(bridge, "source_link_problem", "https://a/1", "https://a/2", "not json") == ""


def test_bridge_source_link_pick_also_refuses_a_source_already_in_use_however_it_is_written(bridge):
    sc = "https://soundcloud.com/Some-DJ/sets/Summer-Mix"
    used = call(bridge, "source_link_pick", sc, "playlist", "https://www.deezer.com/playlist/101",
                '["https://soundcloud.com/some-dj/sets/summer-mix"]')
    assert used["ok"] is False and used["reason"].startswith("Another playlist")
    own = call(bridge, "source_link_pick", sc, "playlist", "https://soundcloud.com/some-dj/sets/summer-mix", "[]")
    assert own["ok"] is False and own["reason"].startswith("That is already")
    for others in ("[]", "not json", "5", "null", '{"a": 1}'):
        free = call(bridge, "source_link_pick", sc, "playlist", "https://www.deezer.com/playlist/101", others)
        assert free["ok"] and free["link"] == sc, others


def test_bridge_refuses_a_phone_update_that_sevbifys_release_key_did_not_sign(bridge, monkeypatch):
    import hashlib
    import io
    import urllib.request
    from core import update_sign
    seed = "11" * 32
    monkeypatch.setattr(update_sign, "PUBLIC_KEY_HEX", update_sign.public_from_seed(seed))
    url = "https://github.com/Obamna1234/Sevbify/releases/download/v9.9.9/Sevbify-Android.apk"
    sha = hashlib.sha256(b"the apk").hexdigest()
    signed = json.dumps({"tag": "v9.9.9", "files": {"Sevbify-Android.apk": {
        "sha256": sha, "signature": update_sign.sign(seed, "v9.9.9", "Sevbify-Android.apk", sha)}}}).encode()
    asked = []

    class Resp(io.BytesIO):
        def __enter__(self): return self
        def __exit__(self, *a): return False

    def fake_open(req, timeout=0):
        asked.append(req.full_url)
        return Resp(signed)
    monkeypatch.setattr(urllib.request, "urlopen", fake_open)
    assert call(bridge, "update_signed", url, sha, "9.9.9", "5.0.0-beta.55") == {"ok": True}
    assert asked == ["https://github.com/Obamna1234/Sevbify/releases/download/v9.9.9/Sevbify-update-signatures.json"]
    # it must be the release that was offered, and newer than the app asking (an old signed app is not an update)
    assert call(bridge, "update_signed", url, sha, "9.9.9", "5.0.0-beta.55") == {"ok": True}
    for latest, running in (("", "5.0.0-beta.55"), ("9.9.9", "")):            # both are needed: nothing is skipped
        assert call(bridge, "update_signed", url, sha, latest, running)["ok"] is False
    wrong = call(bridge, "update_signed", url, sha, "10.0.0", "5.0.0-beta.55")
    assert wrong["ok"] is False and "isn't the version that was offered" in wrong["reason"]
    for running in ("9.9.9", "10.0.0"):
        old = call(bridge, "update_signed", url, sha, "9.9.9", running)
        assert old["ok"] is False and "isn't newer" in old["reason"], running
    other = call(bridge, "update_signed", url, hashlib.sha256(b"a different apk").hexdigest(), "9.9.9", "5.0.0-beta.55")
    assert other["ok"] is False and "release key" in other["reason"]
    elsewhere = call(bridge, "update_signed", "https://example.com/Sevbify-Android.apk", sha, "9.9.9", "5.0.0-beta.55")
    assert elsewhere["ok"] is False
    monkeypatch.setattr(urllib.request, "urlopen", lambda req, timeout=0: Resp(b""))
    assert call(bridge, "update_signed", url, sha, "9.9.9", "5.0.0-beta.55")["ok"] is False          # no signature list: not installed


def test_the_phones_player_is_given_the_checked_relays_address_and_a_home_link_is_refused(bridge):
    """An episode, chapter or preview link is played through the core's relay on the phone itself (127.0.0.1); a link
    that isn't on the open internet gets no address at all."""
    from core import stream_relay
    try:
        got = call(bridge, "checked_stream", "https://cdn.example.net/ep1.mp3")
        assert got["url"].startswith("http://127.0.0.1:") and "example" not in got["url"]
        assert stream_relay.is_ours(got["url"])
        for bad in ("http://192.168.1.1/a.mp3", "http://router.lan/a", "file:///data/data/x", "", "http://fritz.box/x", "http://a@10.0.0.1/"):
            res = json.loads(bridge.checked_stream(bad))
            assert res["ok"] is False and "own network" in res["error"], (bad, res)
    finally:
        stream_relay.stop()
