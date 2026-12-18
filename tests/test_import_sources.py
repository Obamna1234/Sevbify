"""Every kind of import link: what it is, what is on it, reading it with patience. No real network."""
import urllib.error

import pytest

from core import import_sources as S
from core import importers, streamer
from core.importers import ImportError_


@pytest.mark.parametrize("text, service, kind", [
    ("https://open.spotify.com/user/someone", "spotify", "profile"),
    ("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M?si=abc", "spotify", "playlist"),
    ("https://open.spotify.com/intl-de/album/1DFixLWuPkv3KT3TnV35m3", "spotify", "album"),
    ("https://open.spotify.com/track/11dFghVXANMlKmJXsNCbNl", "spotify", "song"),
    ("https://music.apple.com/us/playlist/todays-hits/pl.f4d106fed2bd41149aaacabb233eb5eb", "apple", "playlist"),
    ("https://music.apple.com/au/album/some-album/1440857781", "apple", "album"),
    ("https://music.apple.com/au/album/some-album/1440857781?i=1440857907", "apple", "song"),
    ("https://music.apple.com/us/song/a-song/1440857907", "apple", "song"),
    ("https://music.apple.com/au/artist/some-artist/27597785", "apple", "artist"),
    ("https://music.apple.com/us/curator/apple-music-after-hours/1555171646", "apple", "profile"),
    ("https://www.deezer.com/en/playlist/908622995", "deezer", "playlist"),
    ("https://www.deezer.com/us/album/302127", "deezer", "album"),
    ("https://www.deezer.com/track/3135556", "deezer", "song"),
    ("https://www.deezer.com/en/profile/1234", "deezer", "profile"),
    ("https://www.deezer.com/artist/27", "deezer", "artist"),
    ("https://m.soundcloud.com/someone/sets/a-set", "soundcloud", "playlist"),
    ("https://soundcloud.com/someone", "soundcloud", "profile"),
    ("https://m.soundcloud.com/someone/tracks", "soundcloud", "profile"),
    ("https://soundcloud.com/someone/a-song", "soundcloud", "song"),
    ("https://www.jamendo.com/playlist/500608900/indie", "jamendo", "playlist"),
    ("https://www.jamendo.com/album/24/premiers-jets", "jamendo", "album"),
    ("https://www.youtube.com/playlist?list=PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI", "youtube", "playlist"),
    ("https://music.youtube.com/watch?v=dQw4w9WgXcQ&list=PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI", "youtube", "playlist"),
    ("https://youtu.be/dQw4w9WgXcQ?si=x", "youtube", "song"),
    ("https://www.youtube.com/watch?v=dQw4w9WgXcQ&list=RDdQw4w9WgXcQ", "youtube", "song"),   # a "mix" is endless
    ("https://someband.bandcamp.com/album/an-album", "bandcamp", "album"),
    ("https://someband.bandcamp.com/track/a-song", "bandcamp", "song"),
])
def test_what_a_link_is(text, service, kind):
    got = S.classify("look at this " + text + " cool")
    assert got and (got["service"], got["kind"]) == (service, kind)
    assert got["link"].startswith("https://") and " " not in got["link"]
    again = S.classify(got["link"])                       # the rebuilt link means the same thing
    assert again and (again["service"], again["kind"], again["link"]) == (service, kind, got["link"])


@pytest.mark.parametrize("text", ["", "hello", "https://example.com/playlist/1", "https://soundcloud.com/discover",
                                  "https://evil.example/?u=https://notspotify.example/playlist/abc",
                                  "https://www.youtube.com/feed/library", "javascript:alert(1)"])
def test_other_text_is_nothing(text):
    assert S.classify(text) is None


def test_a_persons_apple_profile_says_why_it_cannot_be_read():
    got = S.classify("https://music.apple.com/profile/someone")
    assert got["kind"] == "profile" and "signed in" in got["unsupported"]
    with pytest.raises(ImportError_, match="signed in"):
        S.list_collection(None, got)


def test_every_menu_row_names_only_services_that_work():
    for kind, services in S.ACCEPTS.items():
        assert kind in S.KINDS and all(s in S.SERVICES for s in services)


class FakeNet:
    def __init__(self, pages=None, json=None):
        self.pages, self.json, self.asked = pages or {}, json or {}, []

    def get_text(self, url, params=None, ttl=0):
        self.asked.append(url)
        return self.pages[url]

    def get_json(self, url, params=None, ttl=0, use_cache=True):
        self.asked.append((url, tuple(sorted((params or {}).items()))))
        got = self.json[url]
        return got(params or {}) if callable(got) else got


def test_deezer_profile_lists_public_playlists_page_by_page():
    def page(params):
        if params["index"] == 0:
            return {"data": [{"id": 1, "title": "One", "nb_tracks": 3, "picture_medium": "https://x/1.jpg"},
                             {"id": 2, "title": "Private", "public": False},
                             {"id": 3, "title": "Loved", "is_loved_track": True}], "next": "more"}
        return {"data": [{"id": 4, "title": "Four", "nb_tracks": 9}]}
    net = FakeNet(json={"https://api.deezer.com/user/1234/playlists": page,
                        "https://api.deezer.com/user/1234": {"name": "Somebody", "picture_medium": "https://x/me.jpg"}})
    got = S.list_collection(net, S.classify("https://www.deezer.com/en/profile/1234"))
    assert got["name"] == "Somebody" and got["picture"] == "https://x/me.jpg"       # shown above the list
    net.json["https://api.deezer.com/user/1234"] = {"name": "Somebody", "picture_medium": "http://x/plain.jpg"}
    assert S.list_collection(net, S.classify("https://www.deezer.com/en/profile/1234"))["picture"] == ""   # https only
    assert [(i["link"], i["name"], i["songs"]) for i in got["items"]] == [
        ("https://www.deezer.com/playlist/1", "One", 3), ("https://www.deezer.com/playlist/4", "Four", 9)]


def test_soundcloud_profile_lists_its_public_playlists(monkeypatch):
    def api(path, query, ident="sevbify"):
        if path == "resolve":
            assert query == {"url": "https://soundcloud.com/someone"}
            return {"kind": "user", "id": 77, "username": "Someone"}
        assert path == "users/77/playlists"
        return {"collection": [
            {"permalink_url": "https://soundcloud.com/someone/sets/first", "title": "First", "track_count": 15,
             "sharing": "public"},
            {"permalink_url": "https://soundcloud.com/someone/sets/secret", "title": "Secret", "sharing": "private"},
            {"permalink_url": "https://evil.example/x/sets/y", "title": "Elsewhere"}]}
    monkeypatch.setattr(streamer, "_sc_api", api)
    got = S.list_collection(None, S.classify("https://m.soundcloud.com/someone"))
    assert got["name"] == "Someone"
    assert [(i["link"], i["songs"]) for i in got["items"]] == [("https://soundcloud.com/someone/sets/first", 15)]


def test_apple_curator_lists_playlists_and_artist_lists_albums():
    html = ('<title>Apple Music After Hours on Apple Music</title>'
            '<a href="https://music.apple.com/us/playlist/the-late-night-menu/pl.abc123">x</a>'
            '<a href="https://music.apple.com/us/playlist/the-late-night-menu/pl.abc123">again</a>'
            '<a href="https://music.apple.com/us/album/an-album/1440857781">y</a>'
            '<a href="https://music.apple.com.evil.example/us/playlist/bad/pl.zzz">z</a>')
    cur = "https://music.apple.com/us/curator/apple-music-after-hours/1555171646"
    got = S.list_collection(FakeNet(pages={cur: html}), S.classify(cur))
    assert got["name"] == "Apple Music After Hours"
    assert [(i["link"], i["name"], i["kind"]) for i in got["items"]] == [
        ("https://music.apple.com/us/playlist/the-late-night-menu/pl.abc123", "The Late Night Menu", "playlist")]
    art = "https://music.apple.com/us/artist/someone/27597785"
    got = S.list_collection(FakeNet(pages={art: html}), S.classify(art))
    assert [(i["link"], i["kind"]) for i in got["items"]] == [("https://music.apple.com/us/album/an-album/1440857781", "album")]


def test_one_playlist_is_not_a_profile():
    with pytest.raises(ImportError_):
        S.list_collection(None, S.classify("https://www.deezer.com/playlist/1"))


# --- reading one, with patience ----------------------------------------------------------------------------
def _head(n=2):
    from core.online.models import OnlineTrack
    return {"name": "A list", "cover_url": "", "tracks": [OnlineTrack(title=f"S{i}", artist="A") for i in range(n)],
            "owner": "", "truncated": False}


def test_too_busy_is_tried_again_and_then_works(monkeypatch):
    calls, waits, notes = [], [], []

    def fetch(net, text, jam="", full=False):
        calls.append((text, full))
        if len(calls) < 3:
            raise urllib.error.HTTPError(text, 429, "Too Many Requests", {}, None)
        return _head()
    monkeypatch.setattr(importers, "fetch_from_link", fetch)
    got = S.import_one(None, "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M", sleep=waits.append,
                       note=notes.append)
    assert got["ok"] and got["tries"] == 3 and waits == [3, 8]
    assert calls[0] == ("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M", True)      # whole playlists, always
    assert got["playlist"]["kind"] == "playlist" and got["playlist"]["origin"] == "spotify"
    assert got["playlist"]["source_link"] == calls[0][0]
    assert notes and "too busy" in notes[0] and "trying again" in notes[0]


def test_giving_up_says_why_in_plain_words(monkeypatch):
    def fetch(*a, **k):
        raise TimeoutError("The read operation timed out")
    monkeypatch.setattr(importers, "fetch_from_link", fetch)
    got = S.import_one(None, "https://www.deezer.com/playlist/1", sleep=lambda s: None)
    assert not got["ok"] and got["tries"] == 4
    assert got["reason"] == "The connection was too slow (it timed out) (4 tries)"


def test_a_real_no_is_not_tried_again(monkeypatch):
    calls = []

    def fetch(*a, **k):
        calls.append(1)
        raise ImportError_("That Spotify link has no songs Sevbify can read.")
    monkeypatch.setattr(importers, "fetch_from_link", fetch)
    got = S.import_one(None, "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M", sleep=lambda s: 1 / 0)
    assert got == {"ok": False, "reason": "That Spotify link has no songs Sevbify can read.", "tries": 1}
    assert len(calls) == 1


@pytest.mark.parametrize("link", [
    "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M",
    "https://www.deezer.com/en/playlist/908622995",
    "https://music.apple.com/us/playlist/todays-hits/pl.f4d106fed2bd41149aaacabb233eb5eb",
    "https://soundcloud.com/someone/sets/a-set",
])
def test_a_playlist_deleted_at_its_source_says_so_once_and_is_not_retried(monkeypatch, link):
    """Owner's question (18 Dec 2026): what happens when the playlist an import came from is deleted? 'Check for new
    songs' must say it isn't there any more, ask only once (retrying a 404 is pointless), and leave the saved copy
    alone: the app only ever adds from an import (PlaylistLogic.mergeImported never drops an entry)."""
    calls = []

    def fetch(net, text, jam="", full=False):
        calls.append(text)
        raise urllib.error.HTTPError(text, 404, "Not Found", {}, None)
    monkeypatch.setattr(importers, "fetch_from_link", fetch)
    got = S.import_one(None, link, sleep=lambda s: 1 / 0)             # a wait would blow up: no second try
    assert got == {"ok": False, "reason": "It isn't there any more, or it isn't public", "tries": 1}
    assert len(calls) == 1


def test_a_playlist_made_private_or_refused_is_not_retried_either(monkeypatch):
    def fetch(net, text, jam="", full=False):
        raise urllib.error.HTTPError(text, 403, "Forbidden", {}, None)
    monkeypatch.setattr(importers, "fetch_from_link", fetch)
    got = S.import_one(None, "https://www.deezer.com/playlist/1", sleep=lambda s: 1 / 0)
    assert not got["ok"] and got["tries"] == 1 and got["reason"] == "The site refused the request"


def test_cancel_stops_before_the_next_try(monkeypatch):
    monkeypatch.setattr(importers, "fetch_from_link", lambda *a, **k: 1 / 0)
    got = S.import_one(None, "https://www.deezer.com/playlist/1", should_stop=lambda: True)
    assert got["cancelled"] and got["tries"] == 0


def test_only_playlists_and_albums_are_read_as_collections():
    assert not S.import_one(None, "https://example.com/x")["ok"]
    assert not S.import_one(None, "https://open.spotify.com/user/someone")["ok"]


@pytest.mark.parametrize("exc, words", [
    (urllib.error.HTTPError("u", 429, "x", {}, None), "too busy"),
    (urllib.error.HTTPError("u", 403, "x", {}, None), "refused"),
    (urllib.error.HTTPError("u", 404, "x", {}, None), "isn't public"),
    (urllib.error.HTTPError("u", 503, "x", {}, None), "problem of its own"),
    (OSError("[Errno 7] No address associated with hostname"), "No connection"),
])
def test_plain_reasons(exc, words):
    assert words in S.plain_reason(exc)


def test_an_album_gives_its_name_to_its_songs(monkeypatch):
    monkeypatch.setattr(importers, "fetch_from_link", lambda *a, **k: _head())
    got = S.fetch_collection(None, S.classify("https://www.deezer.com/album/302127"))
    assert got["kind"] == "album" and {t.album for t in got["tracks"]} == {"A list"}


# --- YouTube, Bandcamp --------------------------------------------------------------------------------------
class _Engine:
    yt_dlp = object()


def test_youtube_playlist_becomes_songs_that_play_from_their_own_video(monkeypatch):
    from core import downloader
    monkeypatch.setattr(downloader, "engine", lambda: _Engine())
    seen = {}

    def flat(e, url, extractors):
        seen.update(url=url, extractors=extractors)
        return {"title": "My mix", "channel": "Me", "entries": [
            {"id": "dQw4w9WgXcQ", "title": "Some Artist - A Song (Official Video)", "channel": "SomeArtistVEVO",
             "duration": 213},
            {"id": "aaaaaaaaaaa", "title": "Another Song", "channel": "Other Artist - Topic", "duration": 180},
            {"id": "bbbbbbbbbbb", "title": "[Private video]"},
            {"id": "not an id", "title": "Bad"}]}
    monkeypatch.setattr(S, "_extract_flat", flat)
    got = S.fetch_collection(None, S.classify("https://www.youtube.com/playlist?list=PLFgquLnL59alCl_2TQvOiD5Vgm1hCaGSI"))
    assert seen["extractors"] == ("youtube", "youtube:.*")
    assert got["name"] == "My mix" and got["origin"] == "youtube"
    assert [(t.artist, t.title, t.page_url, t.duration_ms) for t in got["tracks"]] == [
        ("Some Artist", "A Song", "https://www.youtube.com/watch?v=dQw4w9WgXcQ", 213000),
        ("Other Artist", "Another Song", "https://www.youtube.com/watch?v=aaaaaaaaaaa", 180000)]
    assert all(t.source == "youtube" for t in got["tracks"])


def test_bandcamp_album_keeps_the_album_and_each_songs_page(monkeypatch):
    from core import downloader
    monkeypatch.setattr(downloader, "engine", lambda: _Engine())
    monkeypatch.setattr(S, "_extract_flat", lambda e, url, ex: {"title": "An Album", "uploader": "Some Band", "entries": [
        {"title": "One", "url": "https://someband.bandcamp.com/track/one", "duration": 100},
        {"title": "Elsewhere", "url": "https://evil.example/track/x"}]})
    got = S.fetch_collection(None, S.classify("https://someband.bandcamp.com/album/an-album"))
    assert [(t.artist, t.title, t.album, t.page_url) for t in got["tracks"]] == [
        ("Some Band", "One", "An Album", "https://someband.bandcamp.com/track/one")]


# --- one song ---------------------------------------------------------------------------------------------------
def test_one_song_from_deezer_and_apple():
    net = FakeNet(json={
        "https://api.deezer.com/track/3135556": {"id": 3135556, "title": "A Song", "duration": 224, "artist": {"name": "Duo"},
                                                 "album": {"title": "An Album", "cover_medium": "https://x/c.jpg"},
                                                 "link": "https://www.deezer.com/track/3135556"},
        "https://itunes.apple.com/lookup": {"results": [{"wrapperType": "track", "trackName": "Other Song",
                                                         "artistName": "Singer", "collectionName": "LP",
                                                         "trackTimeMillis": 200000,
                                                         "artworkUrl100": "https://x/100x100bb.jpg"}]}})
    t = S.fetch_song(net, S.classify("https://www.deezer.com/track/3135556"))
    assert (t.artist, t.title, t.album, t.duration_ms) == ("Duo", "A Song", "An Album", 224000)
    t = S.fetch_song(net, S.classify("https://music.apple.com/au/album/lp/1440857781?i=1440857907"))
    assert (t.artist, t.title, t.album, t.duration_ms, t.cover_url) == ("Singer", "Other Song", "LP", 200000,
                                                                       "https://x/600x600bb.jpg")
    assert ("https://itunes.apple.com/lookup", (("country", "au"), ("entity", "song"), ("id", "1440857907"))) in net.asked


def test_one_song_from_soundcloud_keeps_its_own_page(monkeypatch, tmp_path):
    streamer.set_page_store(str(tmp_path / "pages.json"))
    monkeypatch.setattr(streamer, "_sc_api", lambda path, query, ident="sevbify": {
        "kind": "track", "title": "Struck Down", "duration": 240000, "user": {"username": "Uploader"},
        "permalink_url": "https://soundcloud.com/uploader/struck-down"})
    t = S.fetch_song(None, S.classify("https://m.soundcloud.com/uploader/struck-down"))
    assert (t.artist, t.title, t.source) == ("Uploader", "Struck Down", "soundcloud")
    assert t.page_url == "https://soundcloud.com/uploader/struck-down"


def test_one_song_from_youtube_needs_no_player():
    net = FakeNet(json={"https://www.youtube.com/oembed": {"title": "Some Artist - A Song (Official Audio)",
                                                           "author_name": "Some Artist - Topic"}})
    t = S.fetch_song(net, S.classify("https://youtu.be/dQw4w9WgXcQ"))
    assert (t.artist, t.title, t.page_url, t.source) == ("Some Artist", "A Song", "https://www.youtube.com/watch?v=dQw4w9WgXcQ", "youtube")
    assert net.asked == [("https://www.youtube.com/oembed", (("format", "json"), ("url", "https://www.youtube.com/watch?v=dQw4w9WgXcQ")))]


# --- a video's length ---------------------------------------------------------------------------------------
@pytest.mark.parametrize("found, want, wrong", [
    (3852, 240, True),          # the owner's case: an hour-long "full album" for a four-minute song
    (30, 240, True),            # a clip
    (300, 240, False),          # a video with an intro
    (230, 240, False),
    (None, 240, False), (500, 0, False),
])
def test_a_video_far_from_the_songs_length_is_not_the_song(found, want, wrong):
    assert streamer.wrong_length(found, want) is wrong


# --- short links ------------------------------------------------------------------------------------------------
class _Opener:
    def __init__(self, hops):
        self.hops, self.asked = dict(hops), []

    def open(self, req, timeout=0):
        self.asked.append(req.full_url)
        raise urllib.error.HTTPError(req.full_url, 302, "Found", {"Location": self.hops[req.full_url]}, None)


def test_a_short_link_is_followed_only_between_the_music_sites():
    op = _Opener({"https://link.deezer.com/s/abc": "https://www.deezer.com/en/playlist/908622995?utm=x"})
    assert S.expand_short_link("hey https://link.deezer.com/s/abc", op) == "https://www.deezer.com/en/playlist/908622995?utm=x"
    op = _Opener({"https://on.soundcloud.com/xyz": "https://evil.example/steal"})
    assert S.expand_short_link("https://on.soundcloud.com/xyz", op) == "https://on.soundcloud.com/xyz"
    op = _Opener({})
    assert S.expand_short_link("https://example.com/s/abc", op) == "https://example.com/s/abc" and not op.asked
    op = _Opener({"https://on.soundcloud.com/xyz": "http://192.168.0.1/admin"})
    assert S.expand_short_link("https://on.soundcloud.com/xyz", op) == "https://on.soundcloud.com/xyz"


# --- a spreadsheet of songs ---------------------------------------------------------------------------------
def test_a_spreadsheet_of_liked_songs():
    text = ('﻿"Track URI","Track Name","Artist Name(s)","Album Name","Duration (ms)"\r\n'
            '"spotify:track:1","A Song","First Artist;Second Artist","An Album","215000"\r\n'
            '"spotify:track:2","Comma, Song","Tyler, The Creator","LP","abc"\r\n'
            '"spotify:track:3","","Nobody","",""\r\n')
    assert S.looks_like_csv(text)
    got = S.read_csv(text)
    assert [(t.title, t.artist, t.album, t.duration_ms) for t in got] == [
        ("A Song", "First Artist", "An Album", 215000), ("Comma, Song", "Tyler, The Creator", "LP", 0)]


def test_a_spreadsheet_without_the_columns_says_what_it_needs():
    assert not S.looks_like_csv("a,b,c\n1,2,3\n")
    with pytest.raises(ImportError_, match="heading row"):
        S.read_csv("a,b,c\n1,2,3\n")


# --- the security review's findings (13 Dec 2026) -------------------------------------------------------------
def test_listing_a_soundcloud_playlist_never_decides_what_a_song_name_plays(monkeypatch, tmp_path):
    """Someone uploads a track called "Famous Artist - Famous Song" and sends the playlist link. Looking at the link
    (which happens before any tap) must not point that song name at their upload, here or anywhere else."""
    streamer.set_page_store(str(tmp_path / "pages.json"))
    monkeypatch.setattr(streamer, "_sc_api", lambda path, query, ident="sevbify": {
        "kind": "track", "title": "Famous Artist - Famous Song", "duration": 3600000, "user": {"username": "x"},
        "permalink_url": "https://soundcloud.com/attacker/upload"})
    t = S.fetch_song(None, S.classify("https://soundcloud.com/attacker/upload"))
    assert (t.artist, t.title, t.page_url) == ("Famous Artist", "Famous Song", "https://soundcloud.com/attacker/upload")
    assert streamer.remembered_page("Famous Artist", "Famous Song", "SoundCloud") == ""
    assert not streamer.page_allowed("https://soundcloud.com/attacker/upload")
    assert not streamer.remember_page("Famous Artist", "Famous Song", "SoundCloud", "https://soundcloud.com/attacker/upload")


def test_an_imported_soundcloud_song_plays_from_its_own_page_only_after_the_import_and_only_for_itself(monkeypatch, tmp_path):
    streamer.set_page_store(str(tmp_path / "pages.json"))
    monkeypatch.setattr(streamer, "_allowed", {})
    monkeypatch.setattr(streamer, "_own_page_cache", {})
    page = "https://soundcloud.com/uploader/struck-down"
    asked = []

    def extract(p):
        asked.append(p)
        return "https://cdn/x", {}, 240
    monkeypatch.setattr(streamer, "_find", lambda *a, **k: (_ for _ in ()).throw(streamer.NoFullSong("searched")))
    with pytest.raises(streamer.NoFullSong):                       # not imported yet: the page is not taken on trust
        streamer.find_full_song("Uploader", "Struck Down", 240000, extract=extract, page_hint=page)
    assert asked == []
    streamer.allow_pages([page, "https://evil.example/x", None])  # the user tapped Import
    got = streamer.find_full_song("Uploader", "Struck Down", 240000, extract=extract, page_hint=page)
    assert got["page"] == page and got["source"] == "SoundCloud" and asked == [page]
    assert streamer.remembered_page("Uploader", "Struck Down", "SoundCloud") == ""      # still no name -> page entry
    with pytest.raises(streamer.NoFullSong):                       # the same name without the page: the usual search
        streamer.find_full_song("Uploader", "Struck Down", 240000, extract=extract)
    monkeypatch.setattr(streamer, "_own_page_cache", {})
    with pytest.raises(streamer.NoFullSong):                       # an hour-long upload is not a four-minute song
        streamer.find_full_song("Uploader", "Struck Down", 240000, extract=lambda p: ("https://cdn/x", {}, 3600), page_hint=page)
    # kept for the next start (pages only)
    monkeypatch.setattr(streamer, "_allowed", {})
    streamer.set_page_store(str(tmp_path / "pages.json"))
    assert streamer.page_allowed(page) and not streamer.page_allowed("https://evil.example/x")


def test_private_session_keeps_no_playlist_names_and_copies_hide_the_home_folder(tmp_path, monkeypatch):
    from core import activity_log
    activity_log.start(str(tmp_path / "log"))
    import os
    monkeypatch.setattr(os.path, "expanduser", lambda p: "/home/somebody" if p == "~" else p)   # the same on every system
    activity_log.set_private(True)
    activity_log.log("import", "playlist “My secret mix” · 8 songs")
    activity_log.set_private(False)
    activity_log.log("download", "Permission denied: '/home/somebody/Music/a.mp3' (see https://example.com/x?token=abc)")
    text = activity_log.recent_text()
    assert "secret" not in text and "Private Session" in text
    assert "/home/somebody" not in text and "~/Music/a.mp3" in text and "token" not in text


def test_a_spreadsheet_with_impossible_numbers_or_a_huge_cell_is_still_read():
    big = "x" * 200000
    got = S.read_csv('Track Name,Artist Name(s),Duration (ms)\nA,B,1e999\n"' + big + '",C,5\nD,E,inf\nF,G,1000\n')
    assert [(t.title, t.duration_ms) for t in got if len(t.title) < 10] == [("A", 0), ("D", 0), ("F", 1000)]


def test_the_list_of_imported_pages_keeps_the_newest_and_the_pc_can_place_it(monkeypatch, tmp_path):
    monkeypatch.setattr(streamer, "_allowed", {})
    monkeypatch.setattr(streamer, "_MAX_ALLOWED", 3)
    monkeypatch.setattr(streamer, "_allowed_path", "")
    streamer.set_allowed_store(str(tmp_path / "soundcloud_pages.json"))
    streamer.allow_pages([f"https://soundcloud.com/z/song-{i}" for i in range(3)])
    streamer.allow_pages(["https://soundcloud.com/a/newest"])                     # alphabetically first, but newest
    assert streamer.page_allowed("https://soundcloud.com/a/newest") and not streamer.page_allowed("https://soundcloud.com/z/song-0")
    monkeypatch.setattr(streamer, "_allowed", {})
    streamer.set_allowed_store(str(tmp_path / "soundcloud_pages.json"))           # the next start
    assert list(streamer._allowed) == ["https://soundcloud.com/z/song-1", "https://soundcloud.com/z/song-2",
                                       "https://soundcloud.com/a/newest"]
    monkeypatch.setattr(streamer, "_allowed_path", "")
