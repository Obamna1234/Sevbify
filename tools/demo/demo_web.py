"""Sevbify's demo internet: made-up artists, songs, covers and a podcast, for the pictures and how-to videos.

The real app runs unchanged; only its internet is swapped for this one (NetClient's opener), so every screen is the
real thing with made-up music on it. Used by the computer capture and by the demo builds of the phone apps
(tools/demo/patch_phone.py, CI only: the published apps never contain this file).

Pictures are the made-up covers in tools/demo/covers. Their web address is this repo's copy on GitHub, so the phone
apps' own picture loaders (which don't go through the core) show them too; the core gets them from this file.
"""
import json
import os
import urllib.error

HERE = os.path.dirname(os.path.abspath(__file__))
REPO_RAW = "https://raw.githubusercontent.com/Obamna1234/Sevbify/{ref}/tools/demo/covers/"


def _read(name):
    """A file next to this one (also when packed inside the Android app, where files may not be on disk)."""
    try:
        with open(os.path.join(HERE, name), "rb") as f:
            return f.read()
    except OSError:
        import pkgutil
        return pkgutil.get_data(__name__.rpartition(".")[0] or __name__, name)


def _load(name):
    return json.loads(_read(name).decode("utf-8"))


class FakeWeb:
    """NetClient(opener=...): the longest matching route wins; anything else is "not found"."""

    def __init__(self, routes):
        self.routes = routes

    def __call__(self, url):
        bare = url.split("://", 1)[-1]
        best = None
        for k in self.routes:
            if (bare.startswith(k) or k in bare) and (best is None or len(k) > len(best)):
                best = k
        if best is None:
            raise urllib.error.HTTPError(url, 404, "not found", {}, None)
        value = self.routes[best]
        if callable(value):
            value = value()
        if isinstance(value, bytes):
            return value
        if isinstance(value, str):
            return value.encode("utf-8")
        return json.dumps(value).encode("utf-8")


def routes(ref="main"):
    base = REPO_RAW.format(ref=ref)
    alb = _load("albums.json")
    songs = _load("songs.json")

    def pic(name):
        return lambda: _read("covers/" + name)

    def cover(i):
        return f"{base}album{i}.jpg"

    def face(i):
        return f"{base}artist{i}.jpg"

    r = {}
    names = [f"album{i}.jpg" for i in range(len(alb))] + [f"artist{i}.jpg" for i in range(len(alb))] + ["podcast.jpg", "canvas.jpg"]
    for f in names:
        r[f"tools/demo/covers/{f}"] = pic(f)
    r["tools/demo/preview.mp3"] = lambda: _read("preview.mp3")

    def track(k):
        title, artist, album, i = songs[k]
        return {"id": 9000 + k, "readable": True, "title": title, "title_short": title, "duration": 150 + (k * 37) % 110,
                "link": f"https://www.deezer.com/track/{9000 + k}", "preview": base.replace("covers/", "preview.mp3"),
                "artist": {"id": 700 + i, "name": artist, "picture_xl": face(i), "link": f"https://www.deezer.com/artist/{700 + i}",
                           "type": "artist"},
                "album": {"id": 800 + i, "title": album, "cover_xl": cover(i), "type": "album"}, "type": "track"}

    every = [track(k) for k in range(len(songs))]
    order = [0, 6, 2, 1, 9, 12, 4, 15, 18, 3]
    r["api.deezer.com/search/artist"] = {"data": [{"id": 700, "name": alb[0][1], "nb_fan": 120400, "type": "artist",
                                                   "picture_xl": face(0), "link": "https://www.deezer.com/artist/700"}], "total": 1}
    r["api.deezer.com/search"] = {"data": [every[k] for k in order], "total": len(order)}
    # search's Albums and Playlists rows (ids match the album pages and the playlist further down)
    r["api.deezer.com/search/album"] = {"data": [
        {"id": 990 + i, "title": alb[i][0] + " (Deluxe)", "cover_xl": cover(i), "cover_medium": cover(i), "nb_tracks": 2,
         "record_type": "album", "type": "album", "artist": {"id": 700 + i, "name": alb[i][1]}} for i in (0, 3, 7, 5)], "total": 4}
    r["api.deezer.com/search/playlist"] = {"data": [
        {"id": 1234567, "title": "Neon Nights", "picture_xl": cover(7), "picture_medium": cover(7), "nb_tracks": 8,
         "user": {"name": "Deezer"}, "type": "playlist"}], "total": 1}
    r["api.deezer.com/chart"] = {"tracks": {"data": every[:10]}, "albums": {"data": []}, "artists": {"data": []},
                                 "playlists": {"data": []}}
    for i in range(len(alb)):
        r[f"api.deezer.com/artist/{700 + i}/top"] = {"data": [every[2 * i], every[2 * i + 1]]}
        r[f"api.deezer.com/artist/{700 + i}/radio"] = {"data": every[:12]}
        r[f"api.deezer.com/artist/{700 + i}"] = {"id": 700 + i, "name": alb[i][1], "nb_fan": 50000 + i * 1234,
                                                 "picture_xl": face(i)}

    # a public Deezer playlist to import: made-up songs that aren't on the device yet
    new = [("Midnight Signal", 7), ("City Lights Run", 7), ("Arcade Heart", 5), ("Glow Stick", 5), ("Satellite Love", 2),
           ("Night Shift", 4), ("Frozen Lake", 8), ("Late Train", 1)]

    def dz_new(n):
        title, i = new[n]
        d = json.loads(json.dumps(track(0)))
        d.update(id=9500 + n, title=title, title_short=title, duration=170 + n * 13, link=f"https://www.deezer.com/track/{9500 + n}")
        d["artist"].update(id=700 + i, name=alb[i][1], picture_xl=face(i))
        d["album"].update(id=800 + i, title=alb[i][0], cover_xl=cover(i))
        return d

    r["api.deezer.com/playlist/1234567/tracks"] = {"data": [dz_new(n) for n in range(len(new))]}
    r["api.deezer.com/playlist/1234567"] = {"id": 1234567, "title": "Neon Nights", "picture_xl": cover(7),
                                            "creator": {"name": "Deezer"}, "nb_tracks": len(new)}
    # a made-up Deezer profile with six public playlists (one of them can't be read, to show the import summary)
    lists = [("Neon Nights", 8, 7), ("Late Drives", 5, 4), ("Sunday Slow", 4, 2), ("Arcade Hours", 6, 5), ("Cold Mornings", 3, 8),
             ("Old Mixes", 0, 1)]
    r["api.deezer.com/user/4242"] = {"id": 4242, "name": "Mika", "picture_medium": cover(3)}
    r["api.deezer.com/user/4242/playlists"] = {"data": [
        {"id": 1234601 + n, "title": title, "nb_tracks": count or 12, "public": True, "picture_medium": cover(c)}
        for n, (title, count, c) in enumerate(lists)]}
    for n, (title, count, c) in enumerate(lists):
        if not count:
            r[f"api.deezer.com/playlist/{1234601 + n}"] = {"error": {"type": "DataException", "message": "no data", "code": 800}}
            continue
        r[f"api.deezer.com/playlist/{1234601 + n}/tracks"] = {"data": [dz_new((n + k) % len(new)) for k in range(count)]}
        r[f"api.deezer.com/playlist/{1234601 + n}"] = {"id": 1234601 + n, "title": title, "picture_xl": cover(c),
                                                       "creator": {"name": "Mika"}, "nb_tracks": count}
    for k in range(len(songs)):
        r[f"api.deezer.com/track/{9000 + k}"] = dict(every[k], bpm=[96, 128, 84, 140, 76, 122, 70, 132, 90, 118][k % 10],
                                                    gain=[-8.1, -6.2, -11.5, -5.4, -12.8, -7.0, -13.5, -5.9, -10.2, -7.7][k % 10])
    genres = ["Pop", "Hip-hop", "Dance", "Rock", "R&B", "Indie", "Jazz", "Electronic", "Chill", "Classical", "Latin", "Soul"]
    r["api.deezer.com/genre"] = {"data": [{"id": 0, "name": "All"}] + [
        {"id": 100 + i, "name": g, "picture_xl": cover(i % 10)} for i, g in enumerate(genres)]}
    # made-up artists you haven't played yet, "related" to the ones you have (Discover Weekly)
    fresh = [("Coral Drive", 1), ("Juniper Lane", 6), ("Static Bloom", 5)]
    titles = [("Sea Glass", "Tidewater", "Slow Motion"), ("Pine Light", "Small Hours", "Hearth"), ("Bright Noise", "Pixel Rain", "Overdrive")]
    for j, (name, ci) in enumerate(fresh):
        aid = 760 + j
        out = []
        for m, title in enumerate(titles[j]):
            d = json.loads(json.dumps(track(0)))
            d.update(id=9700 + j * 10 + m, title=title, title_short=title, duration=180 + m * 17)
            d["artist"].update(id=aid, name=name, picture_xl=face(ci))
            d["album"].update(id=880 + j, title=title, cover_xl=cover(ci))
            out.append(d)
        r[f"api.deezer.com/artist/{aid}/top"] = {"data": out}
        r[f"api.deezer.com/artist/{aid}"] = {"id": aid, "name": name, "nb_fan": 8000 + j * 900, "picture_xl": face(ci)}
    for i in range(len(alb)):
        r[f"api.deezer.com/artist/{700 + i}/related"] = {"data": [
            {"id": 760 + j, "name": n, "picture_xl": face(ci)} for j, (n, ci) in enumerate(fresh)]}
        r[f"api.deezer.com/artist/{700 + i}/albums"] = {"data": [
            {"id": 990 + i, "title": alb[i][0] + " (Deluxe)", "release_date": "2026-11-27", "record_type": "album",
             "cover_xl": cover(i)}]}
        r[f"api.deezer.com/album/{990 + i}/tracks"] = {"data": [every[2 * i], every[2 * i + 1]]}
        r[f"api.deezer.com/album/{990 + i}"] = {"id": 990 + i, "title": alb[i][0] + " (Deluxe)", "release_date": "2026-11-27",
                                               "cover_xl": cover(i), "artist": {"id": 700 + i, "name": alb[i][1]},
                                               "tracks": {"data": [every[2 * i], every[2 * i + 1]]}}
    # a made-up podcast
    eps = [("Starting small", "Why the first version should be tiny.", "Tue, 01 Dec 2026 07:00:00 GMT", 42),
           ("Slow mornings", "Routines that make room to think.", "Tue, 24 Nov 2026 07:00:00 GMT", 38),
           ("Learning in public", "Sharing work before it's finished.", "Tue, 17 Nov 2026 07:00:00 GMT", 51),
           ("The long walk", "Ideas that arrive away from the desk.", "Tue, 10 Nov 2026 07:00:00 GMT", 35)]
    r["feeds.example.org/quiet-hour.xml"] = (
        '<?xml version="1.0"?><rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel>'
        "<title>The Quiet Hour</title><itunes:author>Small Studio</itunes:author>"
        "<description>Calm conversations about making things.</description>"
        f'<itunes:image href="{base}podcast.jpg"/>' + "".join(
            f"<item><title>{t}</title><description>{d}</description><pubDate>{p}</pubDate><itunes:duration>{m}:00</itunes:duration>"
            f'<enclosure url="https://audio.example.org/ep{n}.mp3" type="audio/mpeg" length="1000"/><guid>ep{n}</guid></item>'
            for n, (t, d, p, m) in enumerate(eps)) + "</channel></rss>")
    # Support the artist: the made-up artists' own (made-up) shop and website, on example.org
    r["musicbrainz.org/ws/2/recording"] = {"recordings": []}
    r["musicbrainz.org/ws/2/artist"] = {"artists": [{"id": f"demo-{i}", "name": a, "score": 100} for i, (_al, a) in enumerate(alb)]}
    for i, (_al, a) in enumerate(alb):
        slug = "".join(c for c in a.lower() if c.isalnum())
        r[f"musicbrainz.org/ws/2/artist/demo-{i}"] = {"relations": [
            {"type": "purchase for download", "url": {"resource": f"https://shop.{slug}.example.org/"}},
            {"type": "purchase for mail-order", "url": {"resource": f"https://merch.{slug}.example.org/"}},
            {"type": "official homepage", "url": {"resource": f"https://{slug}.example.org/"}}]}
    show = {"collectionName": "The Quiet Hour", "artistName": "Small Studio", "feedUrl": "https://feeds.example.org/quiet-hour.xml",
            "artworkUrl600": f"{base}podcast.jpg", "collectionId": 4242, "primaryGenreName": "Arts"}
    r["itunes.apple.com/search"] = {"resultCount": 1, "results": [show]}
    r["itunes.apple.com/lookup"] = {"resultCount": 1, "results": [show]}
    return r


def install(net, ref="main"):
    """Swap a NetClient's internet for the demo one."""
    net._opener = FakeWeb(routes(ref))
    return net
