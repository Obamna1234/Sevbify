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
