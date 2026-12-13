# Live look at what each service shares about a public profile without signing in (run by online_check.py).
# Prints only counts and the *shape* of the answers (field names), never people's names or playlist titles.
import json as _json
import re as _re
import urllib.request as _rq

net = globals().get("net")          # both set by online_check.py, which runs this file
check = globals().get("check")


def _shape(v, depth=0):
    if depth > 5:
        return "…"
    if isinstance(v, dict):
        return {k: _shape(x, depth + 1) for k, x in list(v.items())[:30]}
    if isinstance(v, list):
        return [_shape(v[0], depth + 1), f"×{len(v)}"] if v else []
    return type(v).__name__


def _page(url):
    req = _rq.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
                                                  "(KHTML, like Gecko) Chrome/130.0.0.0 Safari/537.36",
                                    "Accept-Language": "en-US,en;q=0.9", "Accept": "text/html,application/xhtml+xml"})
    try:
        with _rq.urlopen(req, timeout=25) as r:
            return r.status, r.read(6_000_000).decode("utf-8", "replace")
    except Exception as e:
        return getattr(e, "code", 0), str(e)


def deezer_profile():
    data = net.get_json("https://api.deezer.com/user/637006841/playlists", {"limit": 100}, ttl=0)
    rows = data.get("data") or []
    return f"{len(rows)} playlists, total={data.get('total')}, next={bool(data.get('next'))}, shape={_shape(rows[:1])}"[:900]


def soundcloud_profile():
    from core import streamer
    user = streamer._sc_api("resolve", {"url": "https://soundcloud.com/soundcloud"})
    assert isinstance(user, dict) and user.get("id"), _shape(user)
    out = []
    for path in ("playlists", "playlists_without_albums", "albums"):
        try:
            got = streamer._sc_api(f"users/{user['id']}/{path}", {"limit": 50, "linked_partitioning": 1})
            rows = got.get("collection") or []
            out.append(f"{path}: {len(rows)} next={bool(got.get('next_href'))} "
                       f"keys={sorted(rows[0].keys())[:40] if rows else []}")
        except Exception as e:
            out.append(f"{path}: {type(e).__name__} {str(e)[:80]}")
    return f"user kind={user.get('kind')} | " + " | ".join(out)[:1500]


def _apple(url):
    status, html = _page(url)
    found = _re.search(r'<script[^>]+id="serialized-server-data"[^>]*>(.*?)</script>', html, _re.S)
    info = f"HTTP {status}, {len(html)} bytes, server-data={bool(found)}, "
    info += f"playlist links={len(set(_re.findall(r'/playlist/[^\"/]+/(pl\\.[A-Za-z0-9.-]+)', html)))}, "
    info += f"sign-in words={len(_re.findall(r'(?i)sign in', html))}"
    if found:
        try:
            data = _json.loads(found.group(1))
            info += f", shape={_json.dumps(_shape(data))[:1200]}"
        except Exception as e:
            info += f", json {type(e).__name__}"
    return info


def apple_curator():
    return _apple("https://music.apple.com/us/curator/apple-music/976439514")


def apple_profile():
    return _apple("https://music.apple.com/profile/applemusic")


check("Profile probe: Deezer", deezer_profile)
check("Profile probe: SoundCloud", soundcloud_profile)
check("Profile probe: Apple curator", apple_curator)
check("Profile probe: Apple profile", apple_profile)


# --- the import screens' own code (core/import_sources.py) against the real sites: counts only ---------------
def _listed(link, least=1):
    from core import import_sources as S
    got = S.list_collection(net, S.classify(link))
    assert len(got["items"]) >= least, f"only {len(got['items'])} listed"
    first = S.import_one(net, got["items"][0]["link"], sleep=lambda s: None)
    assert first.get("ok"), first.get("reason")
    return (f"{len(got['items'])} listed ({got['items'][0]['kind']}s); the first one read: "
            f"{len(first['playlist']['tracks'])} songs in {first['tries']} tries")


def _read(link, least=1):
    from core import import_sources as S
    got = S.import_one(net, link, sleep=lambda s: None)
    assert got.get("ok"), got.get("reason")
    tracks = got["playlist"]["tracks"]
    assert len(tracks) >= least, f"only {len(tracks)} songs"
    return (f"{len(tracks)} songs, {sum(1 for t in tracks if t.duration_ms)} with a length, "
            f"{sum(1 for t in tracks if t.page_url)} with their own page, {sum(1 for t in tracks if t.album)} with an album")


def _song(link):
    from core import import_sources as S
    t = S.fetch_song(net, S.classify(link))
    assert t.title and t.artist
    return f"title and artist read; length {bool(t.duration_ms)}, album {bool(t.album)}, cover {bool(t.cover_url)}"


check("Import: Deezer profile", lambda: _listed("https://www.deezer.com/en/profile/637006841"))
check("Import: SoundCloud profile", lambda: _listed("https://soundcloud.com/soundcloud"))
check("Import: Apple Music curator", lambda: _listed("https://music.apple.com/us/curator/apple-music-after-hours/1555171646"))
check("Import: Apple Music artist", lambda: _listed("https://music.apple.com/au/artist/mark-hoppus/27597785"))
check("Import: Deezer artist", lambda: _listed("https://www.deezer.com/artist/27"))
check("Import: YouTube playlist", lambda: _read("https://www.youtube.com/playlist?list=PLrAXtmErZgOeiKm4sgNOknGvNjby9efdf"))
check("Import: Bandcamp album", lambda: _read("https://chriszabriskie.bandcamp.com/album/divider"))
check("Import: Deezer song link", lambda: _song("https://www.deezer.com/track/3135556"))
check("Import: Apple Music song link", lambda: _song("https://music.apple.com/us/album/x/1440857781?i=1440857907"))
check("Import: YouTube song link", lambda: _song("https://www.youtube.com/watch?v=jNQXAC9IVRw"))
