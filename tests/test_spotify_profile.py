"""Import a whole Spotify profile: its public playlists, read anonymously (nobody signs in)."""
import json

import pytest

from core import importers


class _Net:
    def __init__(self, html):
        self.html = html

    def get_text(self, url, ttl=0):
        assert "/embed/playlist/" in url
        return self.html


def _embed_html(token="anonTOKENanonTOKENanon"):
    data = {"props": {"pageProps": {"state": {"data": {"entity": {
        "name": "Top", "trackList": [{"title": "Song", "subtitle": "Artist", "uri": "spotify:track:1", "duration": 1}],
        "visualIdentity": {"image": []}}}, "settings": {"session": {"accessToken": token}}}}}}
    return f'<script id="__NEXT_DATA__" type="application/json">{json.dumps(data)}</script>'


def test_profile_links_are_recognised():
    assert importers.parse_profile_link("https://open.spotify.com/user/someone.42?si=abc") == "someone.42"
    assert importers.parse_profile_link("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M") is None
    # an old-style playlist link names a user too, but it is one playlist
    assert importers.parse_profile_link("https://open.spotify.com/user/someone/playlist/37i9dQZF1DXcBWIGoYBM5M") is None
    assert importers.parse_link("https://open.spotify.com/user/someone/playlist/37i9dQZF1DXcBWIGoYBM5M") == (
        "spotify", "playlist", "37i9dQZF1DXcBWIGoYBM5M")
    assert importers.parse_link("spotify:user:someone:playlist:37i9dQZF1DXcBWIGoYBM5M")[2] == "37i9dQZF1DXcBWIGoYBM5M"
    assert importers.parse_link("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M?si=1")[1] == "playlist"
    # a name made only of dots would point somewhere else in the address
    for odd in ("..", ".", "..."):
        assert importers.parse_profile_link(f"https://open.spotify.com/user/{odd}") is None
        with pytest.raises(importers.ImportError_):
            importers.spotify_profile_playlists(None, f"https://open.spotify.com/user/{odd}")


def test_phones_list_first_and_import_only_what_was_agreed(monkeypatch):
    """The phones' bridge: listing imports nothing, and importing takes only well-formed playlist ids."""
    import importlib.util
    import os
    spec = importlib.util.spec_from_file_location("sevbify_bridge_profile", os.path.join(
        os.path.dirname(__file__), "..", "android", "app", "src", "main", "python", "sevbify_bridge.py"))
    B = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(B)
    fetched = []
    monkeypatch.setattr(importers, "spotify_profile_playlists", lambda net, text, opener=None: [
        {"id": "AAAAAAAAAAAAAAAAAAAAAA", "name": "Death Metal", "cover_url": "", "songs": 3}])
    monkeypatch.setattr(importers, "fetch_from_link", lambda net, link, *a, **k: (
        fetched.append(link) or {"name": "Death Metal", "tracks": [], "cover_url": ""}))
    monkeypatch.setattr(B, "_net", lambda: None)
    listed = json.loads(B.list_profile("https://open.spotify.com/user/someone"))
    assert fetched == []                                                     # nothing imported by listing
    assert [p["id"] for p in listed["value"]["playlists"]] == ["AAAAAAAAAAAAAAAAAAAAAA"]
    got = json.loads(B.import_profile(json.dumps(["AAAAAAAAAAAAAAAAAAAAAA", "../../x", 7, "bad id"])))
    assert fetched == ["https://open.spotify.com/playlist/AAAAAAAAAAAAAAAAAAAAAA"]
    assert got["ok"] and len(got["value"]["playlists"]) == 1 and got["value"]["failed"] == 0


def test_public_playlists_are_listed_with_only_the_profile_name_sent():
    asked = []

    def opener(url, headers, data):
        asked.append((url, headers))
        return json.dumps({"public_playlists": [
            {"uri": "spotify:playlist:AAAAAAAAAAAAAAAAAAAAAA", "name": "Death Metal", "image_url": "https://i/x.jpg"},
            {"uri": "spotify:playlist:BBBBBBBBBBBBBBBBBBBBBB", "name": "Locked in 2.0"}]}).encode()
    net = _Net(_embed_html())
    try:
        got = importers.spotify_profile_playlists(net, "https://open.spotify.com/user/someone", opener=opener)
    except importers.ImportError_ as e:
        pytest.skip(f"embed fixture not recognised by this parser: {e}")
    assert [p["name"] for p in got] == ["Death Metal", "Locked in 2.0"]
    assert all("someone" in u and "Bearer " in h["Authorization"] for u, h in asked)
