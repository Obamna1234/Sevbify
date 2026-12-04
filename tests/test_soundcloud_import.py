"""Importing a public SoundCloud playlist or album link (soundcloud.com/<user>/sets/<name>)."""
import pytest

from core import importers, streamer


def test_soundcloud_set_links_are_recognised_and_cleaned():
    assert importers.parse_link("https://soundcloud.com/dj-made-up/sets/summer-2026?si=abc&utm_source=x") == \
        ("soundcloud", "https://soundcloud.com/dj-made-up/sets/summer-2026", None)
    assert importers.parse_link("m.soundcloud.com/a/sets/b")[1] == "https://soundcloud.com/a/sets/b"
    assert importers.parse_link("https://soundcloud.com/a/one-song") is None      # a single song isn't a playlist
    assert importers.origin_of("https://soundcloud.com/a/sets/b") == "soundcloud"


def _api(path, query, ident="x"):
    if path == "resolve":
        assert query["url"] == "https://soundcloud.com/dj/sets/mix"
        return {"title": "Night Mix", "artwork_url": "https://i1.sndcdn.com/a-large.jpg", "user": {"username": "dj"},
                "tracks": [{"id": 1, "title": "Nova Fields - Glass", "permalink_url": "https://soundcloud.com/nova/glass",
                            "duration": 200000, "user": {"username": "uploader1"}},
                           {"id": 2}, {"id": 3}]}
    assert path == "tracks" and query["ids"] == "2,3"
    return [{"id": 3, "title": "Tide", "permalink_url": "https://soundcloud.com/kel/tide", "user": {"username": "Kel"}},
            {"id": 2, "title": "Drift", "permalink_url": "https://soundcloud.com/lab/drift",
             "publisher_metadata": {"artist": "Low Arc", "album_title": "Drift EP"}, "user": {"username": "label"}},
            "junk"]


def test_a_soundcloud_playlist_imports_in_order_with_each_songs_artist(monkeypatch):
    monkeypatch.setattr(streamer, "_sc_api", _api)
    got = importers.fetch_from_link(None, "https://soundcloud.com/dj/sets/mix?si=1")
    assert got["name"] == "Night Mix" and got["owner"] == "dj" and not got["truncated"]
    assert got["cover_url"] == "https://i1.sndcdn.com/a-t500x500.jpg"
    assert [(t.artist, t.title) for t in got["tracks"]] == [("Nova Fields", "Glass"), ("Low Arc", "Drift"), ("Kel", "Tide")]
    assert all(t.source == "soundcloud" and t.page_url.startswith("https://soundcloud.com/") for t in got["tracks"])
    assert got["tracks"][1].album == "Drift EP"


def test_an_empty_or_unreadable_soundcloud_playlist_says_so(monkeypatch):
    monkeypatch.setattr(streamer, "_sc_api", lambda *a, **k: {})
    with pytest.raises(importers.ImportError_, match="SoundCloud"):
        importers.fetch_from_link(None, "https://soundcloud.com/dj/sets/mix")

    def broken(*a, **k):
        raise OSError("offline")
    monkeypatch.setattr(streamer, "_sc_api", broken)
    with pytest.raises(importers.ImportError_, match="public"):
        importers.fetch_from_link(None, "https://soundcloud.com/dj/sets/mix")
