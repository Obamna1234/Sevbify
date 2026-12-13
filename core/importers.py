"""Bring playlists in from other apps (no UI code).

- A Spotify playlist or album link: read from Spotify's public embed page (what any browser loads for a shared
  link). No Spotify login, nothing is changed on the user's account. The embed page lists up to 100 songs; for
  longer playlists, export a CSV with Exportify (exportify.net) and import the file.
- Spotify song links copied from the Spotify app (select songs, Ctrl+A, Ctrl+C): one public embed page per
  song. This is how a playlist longer than 100 songs comes in complete, in order, still without a login.
- An Apple Music playlist or album link (public): SEVBY's reader.
- A file: .csv (Exportify, TuneMyMusic, Soundiiz...), .txt ("Artist - Title" per line), .m3u / .m3u8.

Songs come back as OnlineTrack slots in the playlist's order; the app fills them with your own files when it
finds them in your music folders, streams them while online, and they can be downloaded.
"""
import json
import os
import re

from core.online.models import OnlineTrack

SPOTIFY_RE = re.compile(r"(?:open\.spotify\.com/(?:intl-[a-z]{2}/)?(?:embed/)?(?:user/[A-Za-z0-9._-]{1,64}/)?|spotify:(?:user:[A-Za-z0-9._-]{1,64}:)?)"
                        r"(playlist|album)[/:]([A-Za-z0-9]{10,})")      # old links name the user first
APPLE_RE = re.compile(r"https?://music\.apple\.com/\S+")
DEEZER_RE = re.compile(r"(?:www\.)?deezer\.com/(?:[a-z]{2}(?:-[a-z]{2})?/)?(playlist|album)/(\d+)", re.I)
SOUNDCLOUD_RE = re.compile(r"(?:https?://)?(?:www\.|m\.)?soundcloud\.com/([\w-]+)/sets/([\w-]+)", re.I)
JAMENDO_RE = re.compile(r"(?:www\.)?jamendo\.com/(?:[a-z]{2}/)?(playlist|album)/(?:[a-z]\d*/)?(\d+)", re.I)
NEXT_DATA_RE = re.compile(r'<script id="__NEXT_DATA__" type="application/json">(.*?)</script>', re.S)
DASHES = (" - ", " – ", " — ", " － ", "－", " —", " –")


class ImportError_(Exception):
    """Something the user should see, e.g. "That isn't a Spotify playlist link"."""


def parse_link(text):
    """("spotify", kind, id) / ("apple", url, None) / ("deezer", kind, id) / ("jamendo", kind, id) /
    ("soundcloud", url, None) / None."""
    text = (text or "").strip()
    m = SPOTIFY_RE.search(text)
    if m:
        return ("spotify", m.group(1), m.group(2))
    m = DEEZER_RE.search(text)
    if m:
        return ("deezer", m.group(1).lower(), m.group(2))
    m = JAMENDO_RE.search(text)
    if m:
        return ("jamendo", m.group(1).lower(), m.group(2))
    m = SOUNDCLOUD_RE.search(text)
    if m:
        return ("soundcloud", f"https://soundcloud.com/{m.group(1)}/sets/{m.group(2)}", None)
    m = APPLE_RE.search(text)
    if m:
        return ("apple", m.group(0), None)
    return None


def origin_of(text):
    """Where an imported playlist came from, for the optional coloured border:
    "spotify", "apple", "deezer", "jamendo" or "soundcloud" (pasted Spotify song links count as Spotify)."""
    found = parse_link(text)
    if found:
        return found[0]
    return "spotify"


TRACK_LINK_RE = re.compile(r"(?:open\.spotify\.com/(?:intl-[a-z]{2}/)?(?:embed/)?track/|spotify:track:)([A-Za-z0-9]{22})")


def parse_track_links(text):
    """Spotify song ids, in the pasted order, from links / spotify:track: URIs (one or many per line)."""
    return TRACK_LINK_RE.findall(text or "")


def parse_spotify_track_embed(html, track_id=""):
    """One song (OnlineTrack) from a Spotify song's embed page, or None."""
    m = NEXT_DATA_RE.search(html or "")
    if not m:
        return None
    try:
        entity = json.loads(m.group(1))["props"]["pageProps"]["state"]["data"]["entity"]
    except (ValueError, KeyError, TypeError):
        return None
    title = entity.get("name") or entity.get("title") or ""
    artists = entity.get("artists")
    if isinstance(artists, list) and artists:
        artist = ", ".join(a.get("name", "") for a in artists if isinstance(a, dict) and a.get("name"))
    else:
        artist = entity.get("subtitle") or ""
    artist = ", ".join(a.strip() for a in artist.replace("\u00a0", " ").split(",") if a.strip())
    if not title:
        return None
    cover = ""
    images = (entity.get("visualIdentity") or {}).get("image") or []
    for src in ((entity.get("coverArt") or {}).get("sources") or []) + list(images):
        if isinstance(src, dict) and src.get("url"):
            cover = src["url"]
            break
    album = (entity.get("album") or {}).get("name", "") if isinstance(entity.get("album"), dict) else ""
    uri = entity.get("uri") or (f"spotify:track:{track_id}" if track_id else "")
    return OnlineTrack(title=title, artist=artist, album=album, duration_ms=int(entity.get("duration") or 0),
                       source="spotify", cover_url=cover,
                       page_url=("https://open.spotify.com/track/" + uri.split(":")[-1]) if uri else "",
                       explicit=bool(entity.get("isExplicit")))


def fetch_tracks_from_links(net, text, progress=None, should_stop=lambda: False):
    """Read every pasted Spotify song link (network, one small page each, cached for a month).
    Returns {"tracks": [...], "failed": n}. progress(done, total) is called as it goes."""
    import time as _t
    ids = parse_track_links(text)
    tracks, failed = [], 0
    for i, tid in enumerate(ids):
        if should_stop():
            break
        try:
            t = parse_spotify_track_embed(net.get_text(spotify_embed_url("track", tid), ttl=30 * 86400), tid)
        except Exception:
            t = None
        if t is None:
            failed += 1
        else:
            tracks.append(t)
        if progress is not None:
            progress(i + 1, len(ids))
        _t.sleep(0.05)
    return {"tracks": tracks, "failed": failed}


def spotify_embed_url(kind, item_id):
    return f"https://open.spotify.com/embed/{kind}/{item_id}"


LOCAL_FILES_HELP = ("Spotify's shared page lists no songs for this playlist. That happens when it only holds songs from "
                    "its owner's own computer (\"local files\"). Turn on Settings → Read whole Spotify playlists and "
                    "import again: Sevbify then reads their titles and finds the songs itself.")


def parse_spotify_embed(html, allow_empty=False):
    """Name, cover and songs from a Spotify embed page. Raises ImportError_ when the page has no list (with
    allow_empty, a playlist page with no songs comes back with an empty list and its key instead)."""
    m = NEXT_DATA_RE.search(html or "")
    if not m:
        raise ImportError_("Spotify's page didn't contain a song list (the link may be private, or Spotify "
                           "changed its page). Try exporting the playlist with Exportify and importing the file.")
    try:
        entity = json.loads(m.group(1))["props"]["pageProps"]["state"]["data"]["entity"]
    except (ValueError, KeyError, TypeError):
        raise ImportError_("Spotify's page format wasn't recognised. Try exporting with Exportify instead.")
    cover = ""
    for src in ((entity.get("coverArt") or {}).get("sources") or []):
        if isinstance(src, dict) and src.get("url"):
            cover = src["url"]
            break
    album_name = entity.get("name") if entity.get("type") == "album" else ""
    tracks = []
    for row in entity.get("trackList") or []:
        if not isinstance(row, dict) or row.get("entityType") not in (None, "track"):
            continue
        title = row.get("title") or row.get("name") or ""
        artist = ", ".join(a.strip() for a in (row.get("subtitle") or "").replace(" ", " ").split(",") if a.strip())
        if not title:
            continue
        uri = row.get("uri") or ""
        tracks.append(OnlineTrack(title=title, artist=artist, album=album_name,
                                  duration_ms=int(row.get("duration") or 0), source="spotify",
                                  page_url=("https://open.spotify.com/track/" + uri.split(":")[-1]) if uri else "",
                                  explicit=bool(row.get("isExplicit"))))
    if not tracks and not (allow_empty and entity.get("type") == "playlist"):
        raise ImportError_("That Spotify link has no songs Sevbify can read.")
    token = ""
    m2 = re.search(r'"accessToken":\s*"([A-Za-z0-9_\-]{20,})"', m.group(1))
    if m2:
        token = m2.group(1)
    return {"name": entity.get("name") or entity.get("title") or "Spotify playlist", "cover_url": cover,
            "tracks": tracks, "owner": entity.get("subtitle") or "", "truncated": len(tracks) >= 100,
            "_token": token}


LINK_HELP = "Paste a Spotify, Apple Music, Deezer, SoundCloud or Jamendo playlist or album link (or a Spotify profile link for all its public playlists)"
DEEZER_API = "https://api.deezer.com"
JAMENDO_API = "https://api.jamendo.com/v3.0"
MAX_IMPORT = 2000


def fetch_deezer(net, kind, item_id):
    """A public Deezer playlist or album, from Deezer's free public API (no account, no key)."""
    from core.online.providers import Deezer
    def get(path, params=None):
        data = net.get_json(DEEZER_API + path, params, ttl=600)
        if not isinstance(data, dict) or "error" in data:
            raise ImportError_("Deezer couldn't find that " + kind + " (it may be private or deleted).")
        return data
    head = get(f"/{kind}/{item_id}")
    tracks, index = [], 0
    while len(tracks) < MAX_IMPORT:
        page = get(f"/{kind}/{item_id}/tracks", {"limit": 100, "index": index})
        rows = [d for d in page.get("data") or [] if isinstance(d, dict)]
        for d in rows:
            t = Deezer.track_from(d)
            if kind == "album":
                t.album = t.album or head.get("title", "")
                t.cover_url = t.cover_url or head.get("cover_xl") or head.get("cover_big") or ""
                t.artist = t.artist or (head.get("artist") or {}).get("name", "")
            if t.title and t.artist:
                tracks.append(t)
        index += len(rows)
        if not rows or not page.get("next"):
            break
    if not tracks:
        raise ImportError_("That Deezer link has no songs Sevbify can read.")
    owner = (head.get("creator") or head.get("artist") or {}).get("name", "")
    return {"name": head.get("title") or "Deezer " + kind, "tracks": tracks, "owner": owner, "truncated": False,
            "cover_url": head.get("picture_xl") or head.get("cover_xl") or head.get("picture_big") or ""}


def fetch_jamendo(net, kind, item_id, client_id):
    """A Jamendo playlist or album (free, Creative Commons music). Jamendo's API needs the free client ID
    from Settings → Online."""
    if not (client_id or "").strip():
        raise ImportError_("Importing from Jamendo needs a free Jamendo client ID: add it in Settings "
                           "(Online → Jamendo client ID).")
    data = net.get_json(f"{JAMENDO_API}/{kind}s/tracks/", {"client_id": client_id.strip(), "format": "json",
                                                           "id": item_id, "limit": 200, "audioformat": "mp32"},
                        ttl=600)
    head = (data or {}).get("headers") or {}
    if head.get("status") not in (None, "success"):
        raise ImportError_(f"Jamendo: {head.get('error_message') or head.get('status')}")
    results = (data or {}).get("results") or []
    if not results:
        raise ImportError_("Jamendo couldn't find that " + kind + ".")
    info = results[0]
    tracks = []
    for r in info.get("tracks") or []:
        if not isinstance(r, dict) or not r.get("name"):
            continue
        tracks.append(OnlineTrack(
            title=r.get("name", ""), artist=r.get("artist_name") or info.get("artist_name", ""),
            album=r.get("album_name") or (info.get("name", "") if kind == "album" else ""),
            duration_ms=int(r.get("duration") or 0) * 1000,
            cover_url=r.get("image") or r.get("album_image") or info.get("image", ""),
            stream_url=r.get("audio", ""), source="jamendo", source_id=str(r.get("id", "")),
            download_url=r.get("audiodownload", "") if r.get("audiodownload_allowed", True) else "",
            page_url=r.get("shareurl", "")))
    if not tracks:
        raise ImportError_("That Jamendo link has no songs Sevbify can read.")
    return {"name": info.get("name") or "Jamendo " + kind, "cover_url": info.get("image", ""), "tracks": tracks,
            "owner": info.get("artist_name") or info.get("user_name", ""), "truncated": False}


CHOSIC_EXPORTER = "https://www.chosic.com/spotify-playlist-exporter/"


def fetch_spotify_rest(net, playlist_id, token, have, opener=None):
    """Songs after the first `have` of a public Spotify playlist, read with the embed page's anonymous key.
    Raises on any refusal (the caller falls back to Chosic)."""
    import urllib.request
    if not token or not re.fullmatch(r"[A-Za-z0-9]{10,40}", playlist_id or ""):
        raise ImportError_("no key")
    out, offset = [], have
    while offset < MAX_IMPORT:
        url = (f"https://api.spotify.com/v1/playlists/{playlist_id}/tracks?offset={offset}&limit=100"
               "&fields=next,items(track(name,duration_ms,explicit,id,artists(name),album(name,images)))")
        req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token, "User-Agent": "Mozilla/5.0"})
        if opener is not None:
            body = opener(url)
        else:
            with urllib.request.urlopen(req, timeout=20) as r:
                body = r.read(5_000_000)
        data = json.loads(body.decode("utf-8") if isinstance(body, bytes) else body)
        items = data.get("items") or []
        for it in items:
            t = (it or {}).get("track") or {}
            if not t.get("name"):
                continue
            images = (t.get("album") or {}).get("images") or []
            out.append(OnlineTrack(title=t["name"], artist=", ".join(a.get("name", "") for a in t.get("artists") or []),
                                   album=(t.get("album") or {}).get("name") or "",
                                   duration_ms=int(t.get("duration_ms") or 0), source="spotify",
                                   cover_url=images[0].get("url", "") if images else "",
                                   page_url=f"https://open.spotify.com/track/{t['id']}" if t.get("id") else "",
                                   explicit=bool(t.get("explicit"))))
        if not data.get("next") or not items:
            break
        offset += len(items)
    return out


# --- Option B: whole Spotify playlists (Settings → "Read whole Spotify playlists", off by default) -------------
# Spotify's own web player reads playlists through its "pathfinder" service, with the same anonymous key the embed
# page hands any visitor. No sign-in and nothing about the user is sent: only the playlist's id. The query's id is
# read from the web player's own script (it changes now and then), so nothing is hard-coded that could go stale.
SPOTIFY_WEB = "https://open.spotify.com/"
PATHFINDER = "https://api-partner.spotify.com/pathfinder/v1/query"
_SCRIPT_RE = re.compile(r'src="(https://open\.spotifycdn\.com/cdn/build/web-player/[A-Za-z0-9._/-]+\.js)"')
_QUERY_RE = re.compile(r'"fetchPlaylistContents","query","([0-9a-f]{64})"')
_query_id = {"at": 0.0, "id": ""}
BROWSER_UA = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) "
              "Chrome/130.0.0.0 Safari/537.36")


def _http(url, headers=None, data=None, opener=None, limit=8_000_000):
    import urllib.request
    if opener is not None:
        return opener(url, headers or {}, data)
    req = urllib.request.Request(url, data=data, headers={"User-Agent": BROWSER_UA, **(headers or {})})
    with urllib.request.urlopen(req, timeout=25) as r:
        return r.read(limit)


def _playlist_query_id(opener=None):
    import time as _t
    if _query_id["id"] and _t.time() - _query_id["at"] < 86400:
        return _query_id["id"]
    html = _http(SPOTIFY_WEB, opener=opener, limit=2_000_000).decode("utf-8", "replace")
    for src in _SCRIPT_RE.findall(html)[:12]:
        js = _http(src, opener=opener, limit=12_000_000).decode("utf-8", "replace")
        m = _QUERY_RE.search(js)
        if m:
            _query_id.update(at=_t.time(), id=m.group(1))
            return m.group(1)
    raise ImportError_("Spotify's web player has changed; whole playlists can't be read right now.")


def parse_pathfinder_items(items):
    """OnlineTracks from the web player's playlist items (songs only; podcast episodes and local files skipped)."""
    out = []
    for it in items or []:
        d = (((it or {}).get("itemV2") or {}).get("data")) or {}
        if d.get("__typename") == "LocalTrack" and d.get("name"):
            # a song from the playlist owner's own computer: Spotify only knows what it's called, which is all
            # Sevbify needs (it finds the song itself)
            title, artist = str(d["name"]).strip(), str(d.get("artistName") or "").strip()
            if not artist:                                   # a file with no tags is often named "Artist - Title"
                m = re.match(r"^\s*(.{1,80}?)\s+[-–—]\s+(.+)$", title)
                if m:
                    artist, title = m.group(1).strip(), m.group(2).strip()
            out.append(OnlineTrack(title=title[:300], artist=artist[:300],
                                   album=str(d.get("albumName") or "")[:300], source="spotify",
                                   duration_ms=int(((d.get("localTrackDuration") or {}).get("totalMilliseconds")) or 0)))
            continue
        if d.get("__typename") != "Track" or not d.get("name"):
            continue
        artists = ", ".join(str(((a or {}).get("profile") or {}).get("name") or "")
                            for a in ((d.get("artists") or {}).get("items") or []) if a)
        album = d.get("albumOfTrack") or {}
        sources = sorted(((album.get("coverArt") or {}).get("sources") or []),
                         key=lambda x: -(x.get("width") or 0) if isinstance(x, dict) else 0)
        cover = next((x.get("url", "") for x in sources if isinstance(x, dict)
                      and str(x.get("url", "")).startswith("https://")), "")
        uri = str(d.get("uri") or "")
        tid = uri.split(":")[-1] if re.fullmatch(r"spotify:track:[A-Za-z0-9]{22}", uri) else ""
        out.append(OnlineTrack(title=str(d["name"])[:300], artist=artists[:300], album=str(album.get("name") or "")[:300],
                               duration_ms=int(((d.get("trackDuration") or {}).get("totalMilliseconds")) or 0),
                               source="spotify", cover_url=cover,
                               page_url=f"https://open.spotify.com/track/{tid}" if tid else "",
                               explicit=((d.get("contentRating") or {}).get("label") == "EXPLICIT")))
    return out


def fetch_spotify_full(playlist_id, token, have, opener=None):
    """Songs after the first `have` of a public Spotify playlist, read the way Spotify's web player does
    (anonymously). Raises on any refusal; the caller then offers Paste copied songs / Chosic."""
    import time as _t
    if not token or not re.fullmatch(r"[A-Za-z0-9]{10,40}", playlist_id or ""):
        raise ImportError_("no key")
    qid = _playlist_query_id(opener)
    headers = {"Authorization": "Bearer " + token, "Content-Type": "application/json;charset=UTF-8",
               "App-Platform": "WebPlayer", "Accept": "application/json"}
    out, offset, total = [], have, None
    while offset < MAX_IMPORT and (total is None or offset < total):
        body = json.dumps({"variables": {"uri": f"spotify:playlist:{playlist_id}", "offset": offset, "limit": 100},
                           "operationName": "fetchPlaylistContents",
                           "extensions": {"persistedQuery": {"version": 1, "sha256Hash": qid}}}).encode()
        data = json.loads(_http(PATHFINDER, headers, body, opener))
        if data.get("errors"):
            raise ImportError_("Spotify refused: " + str((data["errors"][0] or {}).get("message", ""))[:100])
        content = (((data.get("data") or {}).get("playlistV2") or {}).get("content")) or {}
        items = content.get("items") or []
        total = int(content.get("totalCount") or 0)
        out.extend(parse_pathfinder_items(items))
        if not items:
            break
        offset += len(items)
        _t.sleep(0.3)                                    # gently, like a person scrolling the playlist
    return out


def fetch_from_link(net, text, jamendo_client_id="", spotify_full=False):
    """Read a playlist from a Spotify / Apple Music / Deezer / Jamendo / SoundCloud link (network). Returns the same dict as
    parse_spotify_embed."""
    link = parse_link(text)
    if link is None:
        raise ImportError_(LINK_HELP + ", e.g. https://open.spotify.com/playlist/…")
    spotify_full = True       # whole playlists, always (the "Read whole Spotify playlists" switch is gone): the
                              # shared page's first 100 songs are only the fallback when that way is refused
    if link[0] == "spotify":
        res = parse_spotify_embed(net.get_text(spotify_embed_url(link[1], link[2]), ttl=600), allow_empty=True)
        token = res.pop("_token", "")
        tried_whole = False
        if spotify_full and link[1] == "playlist":
            # "Read whole Spotify playlists" is on: read it from the first song the way Spotify's web player does.
            # That is the only way that gives everything: the shared page stops after 100 songs, leaves out songs
            # from the owner's own computer, and doesn't say how many songs there are. Anonymous, like the page.
            tried_whole = True
            try:
                whole = fetch_spotify_full(link[2], token or _anonymous_token(net), 0)
            except Exception:
                whole = []
            if whole and len(whole) >= len(res["tracks"]):
                res["tracks"] = whole
                res["truncated"] = len(whole) >= MAX_IMPORT
                res["chosic_url"] = ""
                return res
        if not res["tracks"]:
            # Nothing on the shared page (a playlist of its owner's own files): only the web player's way lists it.
            raise ImportError_("That Spotify link has no songs Sevbify can read." if spotify_full else LOCAL_FILES_HELP)
        if res["truncated"] and link[1] == "playlist":
            # More than 100 songs and the whole-playlist way is off or was refused: try the embed player's key on
            # the public API (often refused; anonymous too). If that fails, the app offers Paste copied songs and
            # Chosic.
            ways = (([] if tried_whole or not spotify_full else [fetch_spotify_full])
                    + [lambda pid, tok, have: fetch_spotify_rest(net, pid, tok, have)])
            for way in ways:
                try:
                    more = way(link[2], token, len(res["tracks"]))
                except Exception:
                    continue
                if more:
                    res["tracks"] = res["tracks"] + more
                    res["truncated"] = len(res["tracks"]) >= MAX_IMPORT
                    break
        res["chosic_url"] = CHOSIC_EXPORTER if res["truncated"] and link[1] == "playlist" else ""
        return res
    if link[0] == "deezer":
        return fetch_deezer(net, link[1], link[2])
    if link[0] == "jamendo":
        return fetch_jamendo(net, link[1], link[2], jamendo_client_id)
    if link[0] == "soundcloud":
        return fetch_soundcloud(link[1])
    from core import downloader
    try:
        name, lines = downloader.engine().fetch_apple_playlist(link[1])
    except ValueError as e:
        raise ImportError_(str(e))
    tracks = [track_from_line(line) for line in lines]
    return {"name": name or "Apple Music playlist", "cover_url": "", "tracks": [t for t in tracks if t],
            "owner": "", "truncated": False}


def fetch_soundcloud(url):
    """A public SoundCloud playlist or album (through yt-dlp's SoundCloud reader, nobody signed in)."""
    from core import streamer
    try:
        got = streamer.soundcloud_set(url, MAX_IMPORT)
    except Exception:
        raise ImportError_("Couldn't read that SoundCloud playlist. Check it's public and you're online.")
    if not got["tracks"]:
        raise ImportError_("That SoundCloud link has no songs Sevbify can read (is the playlist public?).")
    return {"name": got["name"] or "SoundCloud playlist", "cover_url": got["cover_url"], "tracks": got["tracks"],
            "owner": got["owner"], "truncated": len(got["tracks"]) >= MAX_IMPORT}


# --- files ------------------------------------------------------------------------------------------------
def decode_text(data: bytes) -> str:
    """Text files saved by any Windows app: UTF-8 (with or without BOM), UTF-16, or the older "ANSI" encodings
    Chinese / Japanese / Korean / Western Windows use (GB18030, Shift-JIS, CP949, CP1252)."""
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    for enc in ("utf-8-sig", "gb18030", "shift_jis", "cp949"):
        try:
            text = data.decode(enc)
        except UnicodeDecodeError:
            continue
        if enc != "utf-8-sig" and re.search(r"[\u0080-ÿ]{3,}", text):
            continue                       # looks like mis-decoded Western text
        return text
    return data.decode("cp1252", errors="replace")


def split_line(line):
    """("artist", "title") from "Artist - Title". Also "Artist-Title" without spaces and the full-width dash
    "－" used in Chinese and Japanese text. No dash: ("", line)."""
    line = line.strip()
    for sep in DASHES:
        if sep in line:
            a, t = line.split(sep, 1)
            if a.strip() and t.strip():
                return a.strip(), t.strip()
    if line.count("-") == 1 and not re.search(r"\d-\d", line):
        a, t = line.split("-", 1)
        if a.strip() and t.strip():
            return a.strip(), t.strip()
    return "", line


MAX_LINE = 400            # longer than any real "Artist - Title": junk in a pasted or imported list


def track_from_line(line):
    line = (line or "").strip()
    if not line or line.startswith("#") or len(line) > MAX_LINE:
        return None
    artist, title = split_line(line)
    return OnlineTrack(title=title, artist=artist)


def is_network_path(path):
    """True for a Windows network location in any spelling (\\\\host\\x, //host/x, /\\host\\x, \\/host/x) and for
    Windows' raw device paths (\\??\\UNC\\..., \\GLOBAL??\\...), which also reach other computers."""
    import ntpath
    p = (path or "").strip().replace("/", "\\")
    if p.startswith("\\\\") or ntpath.splitdrive(p)[0].startswith("\\\\"):
        return True
    low = p.lower()
    return low.startswith("\\??\\") or low.startswith("\\global??\\") or low.startswith("\\device\\")


def read_playlist_file(path):
    """Returns {"name", "tracks": [OnlineTrack], "files": [local paths in order, None for slots]}.
    For .m3u files the order mixes local files and slots: items is a list of ("file", path) / ("track", t)."""
    with open(path, "rb") as f:
        text = decode_text(f.read())
    name = os.path.splitext(os.path.basename(path))[0]
    items = []
    if path.lower().endswith((".m3u", ".m3u8")):
        base = os.path.dirname(os.path.abspath(path))
        pending_info = ""
        for raw in text.splitlines():
            line = raw.strip()
            if not line:
                continue
            if line.upper().startswith("#EXTINF:"):
                pending_info = line.split(",", 1)[1] if "," in line else ""
                continue
            if line.startswith("# not downloaded yet:"):
                t = track_from_line(line.split(":", 1)[1])
                if t:
                    items.append(("track", t))
                continue
            if line.startswith("#"):
                continue
            # Network paths (\\server\share, //host/x) and links are never opened: on Windows just looking at one
            # would send your sign-in to that computer. Such a line is treated like a song you don't have.
            remote = is_network_path(line) or "://" in line or re.match(r"^[A-Za-z]:(?![\\/])", line)
            p = "" if remote else (line if os.path.isabs(line) else
                                   os.path.normpath(os.path.join(base, line.replace("/", os.sep))))
            if p and not is_network_path(p) and os.path.exists(p):
                items.append(("file", p))
            elif pending_info:
                t = track_from_line(pending_info)
                if t:
                    items.append(("track", t))
            pending_info = ""
        return {"name": name, "items": items}
    from core import downloader
    lines = None
    try:
        lines = downloader.engine()._structured_to_lines(text)       # CSV exports (Exportify etc.)
    except Exception:
        lines = None
    if lines is None:
        lines = [ln for ln in text.splitlines() if ln.strip() and not ln.strip().startswith(("http", "==="))]
    for line in lines:
        t = track_from_line(line)
        if t:
            items.append(("track", t))
    return {"name": name, "items": items}


# --- a whole Spotify profile: every public playlist on it ------------------------------------------------------
# Paste a profile link (open.spotify.com/user/<name>) and every playlist that person has made public is imported,
# one after another, the same way a single playlist link is. Nobody signs in: the only key used is the anonymous one
# Spotify's own embed player hands to any visitor, and the only thing sent is the profile's name. Private playlists
# can't be seen this way (on Spotify they're private too).
PROFILE_RE = re.compile(r"open\.spotify\.com/(?:intl-[a-z-]+/)?user/([A-Za-z0-9._-]{1,64})", re.IGNORECASE)
_PUBLIC_PLAYLIST = "37i9dQZF1DXcBWIGoYBM5M"          # any public playlist's embed page hands out the anonymous key


def parse_profile_link(text):
    """The profile's name from a Spotify profile link, or None. A playlist link in the old style
    (…/user/<name>/playlist/<id>) is one playlist, not a profile; and a name made only of dots ("..") is no name
    (in a web address it would mean "the folder above")."""
    text = text or ""
    m = PROFILE_RE.search(text)
    if not m or text[m.end():m.end() + 10].lower().startswith("/playlist/"):
        return None
    name = m.group(1)
    return None if not name.strip(".") else name


def _anonymous_token(net):
    res = parse_spotify_embed(net.get_text(spotify_embed_url("playlist", _PUBLIC_PLAYLIST), ttl=600))
    token = res.get("_token", "")
    if not token:
        raise ImportError_("Spotify didn't hand out its usual anonymous key, so the profile couldn't be read.")
    return token


def spotify_profile_playlists(net, text, opener=None):
    """[{"id", "name", "cover_url", "songs"}] for the public playlists on a Spotify profile link (network)."""
    user = parse_profile_link(text)
    if not user:
        raise ImportError_("That isn't a Spotify profile link (open.spotify.com/user/…).")
    token = _anonymous_token(net)
    from urllib.parse import quote
    ways = (
        # what Spotify's web player itself asks for a profile's playlists
        (f"https://spclient.wg.spotify.com/user-profile-view/v3/profile/{quote(user)}/playlists"
         "?offset=0&limit=200&market=from_token", "public_playlists"),
        # the public Web API (often refused for this key; tried second)
        (f"https://api.spotify.com/v1/users/{quote(user)}/playlists?limit=50", "items"),
    )
    last = None
    for url, key in ways:
        try:
            body = _http(url, {"Authorization": "Bearer " + token, "Accept": "application/json"}, opener=opener,
                         limit=4_000_000)
            data = json.loads(body.decode("utf-8") if isinstance(body, bytes) else body)
        except Exception as exc:
            last = exc
            continue
        out = []
        for p in (data.get(key) or []):
            pid = p.get("id") or (p.get("uri") or "").split(":")[-1]
            if not re.fullmatch(r"[A-Za-z0-9]{10,40}", pid or ""):
                continue
            images = p.get("images") or []
            out.append({"id": pid, "name": p.get("name") or "Spotify playlist",
                        "cover_url": p.get("image_url") or (images[0].get("url", "") if images else ""),
                        "songs": int((p.get("tracks") or {}).get("total") or p.get("total_tracks") or 0)})
        if out or key == "items":
            return out
    raise ImportError_("Spotify didn't share that profile's playlists"
                       + (f" ({str(last)[:120]})" if last else "") + ". Paste the playlists' own links instead.")
