"""Every link Sevbify can import, in one place: what a pasted link is, what is on it, and reading it.

The import screens on the PC, Android and iPhone all ask here, so the three apps behave the same:

- classify(text)            what the link is: service + kind ("profile", "playlist", "album", "song", "artist")
- list_collection(net, …)   the playlists on a profile / curator page, or the albums on an artist page (only listed)
- fetch_collection(net, …)  one playlist or album, with its songs
- fetch_song(net, …)        one song from its link
- import_one(net, …)        fetch_collection with patience: waits and tries again when a site says "too busy",
                            and says in plain words why it gave up
- read_csv(text)            a spreadsheet of songs (the export sites' CSV files, e.g. of Liked Songs)

Nobody is ever signed in to: every page read here is one its owner made public. No UI code.
"""
import csv
import io
import ipaddress
import unicodedata
import re
import time
import urllib.error
import urllib.parse
import urllib.request

from core import importers
from core.importers import ImportError_
from core.online.models import OnlineTrack

SERVICES = {"spotify": "Spotify", "apple": "Apple Music", "deezer": "Deezer", "soundcloud": "SoundCloud",
            "jamendo": "Jamendo", "youtube": "YouTube", "bandcamp": "Bandcamp"}
KINDS = ("profile", "playlist", "album", "song", "artist")
# What each import choice accepts (shown under the rows of the import menu; kept here so the three apps agree).
ACCEPTS = {
    "profile": ("spotify", "apple", "deezer", "soundcloud"),
    "playlist": ("spotify", "apple", "deezer", "soundcloud", "jamendo", "youtube"),
    "album": ("spotify", "apple", "deezer", "soundcloud", "jamendo", "bandcamp"),
    "song": ("spotify", "apple", "deezer", "soundcloud", "youtube", "bandcamp"),
    "artist": ("apple", "deezer"),
}
MAX_LISTED = 200                 # playlists shown for one profile
_ID = r"[A-Za-z0-9]{10,40}"

_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)
_SPOTIFY_ARTIST = re.compile(r"open\.spotify\.com/(?:intl-[a-z-]+/)?artist/(" + _ID + ")", re.I)
_APPLE = re.compile(r"https?://(?:geo\.)?music\.apple\.com/(?:([a-z]{2})/)?"
                    r"(playlist|album|artist|curator|song|profile)/([^/?#\s]+)(?:/([A-Za-z0-9.\-_]+))?([^\s]*)", re.I)
_DEEZER = re.compile(r"(?:www\.)?deezer\.com/(?:[a-z]{2}(?:-[a-z]{2})?/)?(playlist|album|track|artist|profile)/(\d+)",
                     re.I)
_SC = re.compile(r"(?:https?://)?(?:www\.|m\.)?soundcloud\.com/([\w-]+)(?:/([\w-]+))?(?:/([\w-]+))?", re.I)
_SC_RESERVED = {"discover", "stream", "you", "search", "upload", "charts", "pages", "terms-of-use", "settings",
                "notifications", "messages", "people", "tags", "popular", "feed", "jobs", "imprint", "mobile"}
_SC_SUBPAGES = {"sets", "albums", "tracks", "reposts", "likes", "popular-tracks", "followers", "following",
                "comments", "toptracks", "spotlight"}
_YT_HOSTS = ("youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com", "youtu.be")
_YT_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
_YT_LIST = re.compile(r"^[A-Za-z0-9_-]{13,64}$")
_BANDCAMP = re.compile(r"https?://([a-z0-9][a-z0-9-]{0,62})\.bandcamp\.com/(album|track)/([a-z0-9][a-z0-9-]*)", re.I)
_SHORT_HOSTS = ("link.deezer.com", "deezer.page.link", "on.soundcloud.com", "spotify.link", "spotify.app.link",
                "soundcloud.app.goo.gl")


def _found(service, kind, link, **more):
    more.setdefault("label", f"{SERVICES[service]} {kind}")
    return dict(service=service, kind=kind, link=link, **more)


def classify(text):
    """What a pasted link is, or None: {"service", "kind", "link", "label", …}. `link` is rebuilt from the parts
    that were recognised, so nothing else that was pasted travels on."""
    text = (text or "").strip()
    if not text:
        return None
    user = importers.parse_profile_link(text)
    if user:
        return _found("spotify", "profile", f"https://open.spotify.com/user/{urllib.parse.quote(user)}", id=user)
    ids = importers.parse_track_links(text)
    if ids and not importers.SPOTIFY_RE.search(text):
        return _found("spotify", "song", f"https://open.spotify.com/track/{ids[0]}", id=ids[0], count=len(ids))
    m = importers.SPOTIFY_RE.search(text)
    if m:
        return _found("spotify", m.group(1), f"https://open.spotify.com/{m.group(1)}/{m.group(2)}", id=m.group(2))
    if _SPOTIFY_ARTIST.search(text):
        return _found("spotify", "artist", "", unsupported="Sevbify can't list a Spotify artist's albums without "
                      "signing in. Paste an album's own link instead.")
    m = _APPLE.search(text)
    if m:
        return _apple(m)
    m = _DEEZER.search(text)
    if m:
        kind = {"track": "song"}.get(m.group(1).lower(), m.group(1).lower())
        return _found("deezer", kind, f"https://www.deezer.com/{m.group(1).lower()}/{m.group(2)}", id=m.group(2))
    m = importers.JAMENDO_RE.search(text)
    if m:
        return _found("jamendo", m.group(1).lower(), f"https://www.jamendo.com/{m.group(1).lower()}/{m.group(2)}",
                      id=m.group(2))
    yt = _youtube(text)
    if yt:
        return yt
    m = _BANDCAMP.search(text)
    if m:
        kind = "album" if m.group(2).lower() == "album" else "song"
        return _found("bandcamp", kind, f"https://{m.group(1).lower()}.bandcamp.com/{m.group(2).lower()}/{m.group(3).lower()}")
    m = _SC.search(text)
    if m and m.group(1).lower() not in _SC_RESERVED:
        who, second, third = m.group(1), m.group(2), m.group(3)
        if second and second.lower() == "sets" and third:
            return _found("soundcloud", "playlist", f"https://soundcloud.com/{who}/sets/{third}")
        if not second or second.lower() in _SC_SUBPAGES:
            return _found("soundcloud", "profile", f"https://soundcloud.com/{who}")
        if not third:
            return _found("soundcloud", "song", f"https://soundcloud.com/{who}/{second}")
    return None


def _apple(m):
    country, kind, slug, ident, rest = (m.group(1) or "us").lower(), m.group(2).lower(), m.group(3), m.group(4), m.group(5)
    if kind == "profile":
        return _found("apple", "profile", "", unsupported="Apple Music only shows a person's profile to people who "
                      "are signed in, so Sevbify can't read it. A curator page (music.apple.com/…/curator/…) or the "
                      "playlists' own links work.")
    if not ident:                                   # …/album/1234567 with no name in the address
        slug, ident = "-", slug
    if not re.fullmatch(r"[A-Za-z0-9.\-_]{1,80}", ident) or not re.fullmatch(r"[^\s\"'<>\\]{1,200}", slug):
        return None
    base = f"https://music.apple.com/{country}/{kind}/{slug}/{ident}"
    song = re.search(r"[?&]i=(\d{4,15})", rest or "")
    if kind == "album" and song:
        return _found("apple", "song", base + "?i=" + song.group(1), id=song.group(1), country=country)
    if kind == "song":
        return _found("apple", "song", base, id=ident, country=country) if ident.isdigit() else None
    if kind == "curator":
        return _found("apple", "profile", base, country=country, label="Apple Music curator")
    return _found("apple", kind, base, id=ident, country=country)


def _youtube(text):
    for raw in _URL_RE.findall(text) or ([("https://" + text)] if text.lower().startswith(("youtu", "www.youtu",
                                                                                               "music.youtu",
                                                                                               "m.youtu")) else []):
        try:
            u = urllib.parse.urlparse(raw)
        except ValueError:
            continue
        host = (u.hostname or "").lower()
        if host not in _YT_HOSTS:
            continue
        q = urllib.parse.parse_qs(u.query)
        lst = (q.get("list") or [""])[0]
        vid = u.path.strip("/") if host == "youtu.be" else (q.get("v") or [""])[0]
        if u.path.startswith("/shorts/"):
            vid = u.path.split("/")[2] if len(u.path.split("/")) > 2 else ""
        if _YT_LIST.match(lst) and not lst.startswith(("RD", "UL")):       # RD… / UL… are endless "mixes"
            return _found("youtube", "playlist", f"https://www.youtube.com/playlist?list={lst}", id=lst)
        if _YT_ID.match(vid or ""):
            return _found("youtube", "song", f"https://www.youtube.com/watch?v={vid}", id=vid)
    return None


# --- short links ("link.deezer.com/s/…", "on.soundcloud.com/…") ---------------------------------------------
class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *a, **k):
        return None


def is_short_link(text):
    """Is this one of the music sites' short share links (which have to be opened to see where they lead)?"""
    m = _URL_RE.search(text or "")
    try:
        return bool(m) and (urllib.parse.urlparse(m.group(0)).hostname or "").lower() in _SHORT_HOSTS
    except ValueError:
        return False


def expand_short_link(text, opener=None, hops=4):
    """The phones' Share buttons often give a short link. Follow it (a few steps at most, and only between the
    music sites' own addresses) and return the long link; anything else comes back unchanged."""
    m = _URL_RE.search(text or "")
    if not m:
        return text
    url = m.group(0)
    allowed = set(_SHORT_HOSTS) | {"open.spotify.com", "www.deezer.com", "deezer.com", "soundcloud.com",
                                   "www.soundcloud.com", "m.soundcloud.com"}
    try:
        if (urllib.parse.urlparse(url).hostname or "").lower() not in _SHORT_HOSTS:
            return text
    except ValueError:
        return text
    opener = opener or urllib.request.build_opener(_NoRedirect)
    for _ in range(hops):
        host, why = _gate(url)                      # https, no name/password, no port, no numbers, a music site
        if why or host not in allowed:
            return text
        if host not in _SHORT_HOSTS:
            return url
        req = urllib.request.Request(url, headers={"User-Agent": importers.BROWSER_UA}, method="GET")
        try:
            with opener.open(req, timeout=12) as r:
                nxt = r.headers.get("Location") if 300 <= getattr(r, "status", 200) < 400 else None
        except urllib.error.HTTPError as e:
            nxt = e.headers.get("Location") if 300 <= e.code < 400 else None
        except Exception:
            return text
        if not nxt:
            return text
        try:
            url = urllib.parse.urljoin(url, nxt)
        except ValueError:
            return text
    return text


# --- what is on a profile / curator / artist page ----------------------------------------------------------
def list_collection(net, info):
    """The playlists on a profile or curator page, or the albums on an artist page: {"name", "items": [{"link",
    "name", "songs", "cover_url", "kind"}]}. Nothing is imported here."""
    if not info or info.get("kind") not in ("profile", "artist"):
        raise ImportError_("That link is one playlist, album or song, not a profile.")
    if info.get("unsupported"):
        raise ImportError_(info["unsupported"])
    service = info["service"]
    picture = ""                 # the profile's own picture, when the service gives one (shown above the list)
    if service == "spotify":
        rows = importers.spotify_profile_playlists(net, info["link"])
        items = [dict(link=f"https://open.spotify.com/playlist/{p['id']}", name=p["name"], songs=p.get("songs") or 0,
                      cover_url=p.get("cover_url") or "", kind="playlist") for p in rows]
        name = ""
    elif service == "deezer":
        name, items, picture = _deezer_list(net, info)
    elif service == "soundcloud":
        name, items, picture = _soundcloud_list(info["link"])
    elif service == "apple":
        name, items = _apple_list(net, info)
    else:
        raise ImportError_(f"Sevbify can't list a {SERVICES.get(service, service)} profile.")
    seen, out = set(), []
    for it in items:
        ok = classify(it["link"])
        if not ok or ok["kind"] not in ("playlist", "album") or ok["link"] in seen:
            continue
        seen.add(ok["link"])
        out.append(dict(link=ok["link"], name=str(it.get("name") or ok["label"])[:200],
                        songs=int(it.get("songs") or 0), kind=ok["kind"],
                        cover_url=it["cover_url"] if str(it.get("cover_url") or "").startswith("https://") else ""))
    picture = picture if isinstance(picture, str) and picture.startswith("https://") else ""
    return {"name": str(name or "")[:200], "service": service, "kind": info["kind"], "items": out[:MAX_LISTED],
            "picture": picture[:500]}


def _deezer_list(net, info):
    what, key = ("playlists", "playlist") if info["kind"] == "profile" else ("albums", "album")
    who = "user" if info["kind"] == "profile" else "artist"
    items, index = [], 0
    while len(items) < MAX_LISTED:
        data = net.get_json(f"{importers.DEEZER_API}/{who}/{info['id']}/{what}", {"limit": 100, "index": index},
                            ttl=300) or {}
        if isinstance(data.get("error"), dict):
            raise ImportError_("Deezer: " + str(data["error"].get("message") or "that page couldn't be read")[:120])
        rows = data.get("data") or []
        for r in rows:
            if not isinstance(r, dict) or not str(r.get("id") or "").lstrip("-").isdigit() or r.get("public") is False:
                continue
            if r.get("is_loved_track"):
                continue                                    # "Loved tracks" isn't a playlist its owner made public
            items.append(dict(link=f"https://www.deezer.com/{key}/{r['id']}", name=r.get("title") or "",
                              songs=r.get("nb_tracks") or 0,
                              cover_url=r.get("picture_medium") or r.get("cover_medium") or ""))
        if not rows or not data.get("next"):
            break
        index += len(rows)
    name = picture = ""
    try:
        who_is = net.get_json(f"{importers.DEEZER_API}/{who}/{info['id']}", ttl=3600) or {}
        name = who_is.get("name") or ""
        picture = who_is.get("picture_medium") or ""
    except Exception:
        pass
    return name, items, picture


def _soundcloud_list(link):
    from core import streamer
    try:
        user = streamer._sc_api("resolve", {"url": link})
    except Exception as e:
        raise ImportError_("SoundCloud couldn't be reached: " + plain_reason(e))
    if not isinstance(user, dict) or user.get("kind") != "user" or not user.get("id"):
        raise ImportError_("That isn't a SoundCloud profile Sevbify can read.")
    got = streamer._sc_api(f"users/{int(user['id'])}/playlists", {"limit": MAX_LISTED, "linked_partitioning": 1}) or {}
    items = []
    for r in got.get("collection") or []:
        if isinstance(r, dict) and (r.get("sharing") or "public") == "public":
            items.append(dict(link=r.get("permalink_url") or "", name=r.get("title") or "",
                              songs=r.get("track_count") or 0, cover_url=streamer._artwork(r.get("artwork_url"))))
    return user.get("username") or "", items, streamer._artwork(user.get("avatar_url"))


_APPLE_ITEM = re.compile(r"https://music\.apple\.com/([a-z]{2})/(album|playlist)/([^\"\\/?&<> ]+)/([A-Za-z0-9.\-_]+)")
_TITLE = re.compile(r"<title>(.*?)</title>", re.S | re.I)


def _apple_list(net, info):
    """An Apple Music curator page lists its playlists and an artist page its albums, as links in the page. Their
    names are read from the links (…/playlist/the-late-night-menu/…); the real name comes when one is imported."""
    html = net.get_text(info["link"], ttl=300)
    want = "playlist" if info["kind"] == "profile" else "album"
    items = []
    for m in _APPLE_ITEM.finditer(html or ""):
        if m.group(2) != want:
            continue
        slug = urllib.parse.unquote(m.group(3))
        items.append(dict(link=m.group(0), name=re.sub(r"\s+", " ", slug.replace("-", " ")).strip().title(), songs=0,
                          cover_url=""))
    t = _TITLE.search(html or "")
    name = re.sub(r"\s*(on|[-–—|])\s*Apple\s*Music.*$", "", _unescape(t.group(1)).strip(), flags=re.I) if t else ""
    return name, items


def _unescape(s):
    import html
    return html.unescape(s or "")


# --- one playlist or album ------------------------------------------------------------------------------------
def fetch_collection(net, info, jamendo_client_id=""):
    """One playlist or album with its songs: {"name", "cover_url", "tracks", "owner", "truncated", "kind",
    "origin", "source_link"}. Spotify playlists are always read whole (see importers.fetch_from_link)."""
    if not info or info.get("kind") not in ("playlist", "album"):
        raise ImportError_("That link isn't a playlist or an album.")
    service = info["service"]
    if service == "youtube":
        head = _flat_list(info["link"], ("youtube", "youtube:.*"), "YouTube playlist", _youtube_track)
    elif service == "bandcamp":
        head = _flat_list(info["link"], ("bandcamp", "bandcamp:.*"), "Bandcamp album", _bandcamp_track)
    else:
        head = importers.fetch_from_link(net, info["link"], jamendo_client_id, True)
    head = dict(head)
    head.update(kind=info["kind"], origin=service, source_link=info["link"])
    head["name"] = clean_text(head.get("name"), MAX_NAME) or f"{SERVICES[service]} {info['kind']}"   # never a blank-looking name
    if "owner" in head:
        head["owner"] = clean_text(head.get("owner"), MAX_NAME)
    for t in head.get("tracks") or []:                  # whatever a site (or a hostile playlist) put in a title is only text
        t.title, t.artist, t.album = clean_text(t.title), clean_text(t.artist), clean_text(t.album)
    if info["kind"] == "album":
        for t in head.get("tracks") or []:
            if not t.album:
                t.album = head.get("name") or ""
    return head


def _flat_list(url, extractors, fallback_name, make):
    from core import downloader
    e = downloader.engine()
    if e.yt_dlp is None:
        raise ImportError_("This needs Sevbify's downloader, which isn't installed here.")
    data = _extract_flat(e, url, extractors)
    tracks = [t for t in (make(x, data) for x in (data.get("entries") or []) if isinstance(x, dict)) if t]
    if not tracks:
        raise ImportError_(f"That {fallback_name.split()[0]} link has no songs Sevbify can read (is it public?).")
    return {"name": (data.get("title") or fallback_name).strip()[:200], "cover_url": _thumb(data), "tracks": tracks,
            "owner": data.get("uploader") or data.get("channel") or "", "truncated": len(tracks) >= importers.MAX_IMPORT}


def _extract_flat(e, url, extractors):
    """The list behind a link, without downloading anything (tests replace this: no real network)."""
    opts = {"quiet": True, "no_warnings": True, "logger": e._QuietLogger(), "extract_flat": "in_playlist",
            "skip_download": True, "socket_timeout": 15, "playlistend": importers.MAX_IMPORT,
            "allowed_extractors": list(extractors)}
    with e.yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(url, download=False) or {}


def _thumb(data):
    thumbs = [t.get("url") for t in (data.get("thumbnails") or []) if isinstance(t, dict)]
    url = data.get("thumbnail") or (thumbs[-1] if thumbs else "")
    return url if str(url).startswith("https://") else ""


_NOISE = re.compile(r"\s*[\(\[](?:official\s+)?(?:music\s+|lyric\s+|lyrics\s+)?(?:video|audio|visuali[sz]er|lyrics?|"
                    r"hd|hq|4k|mv)[^\)\]]{0,20}[\)\]]", re.I)


def tidy_video_title(title, channel=""):
    """("Artist", "Song") from a YouTube title: "Artist - Song (Official Video)" is split; otherwise the channel is
    the artist ("Artist - Topic" and "ArtistVEVO" are YouTube's own artist channels)."""
    title = _NOISE.sub("", title or "").strip()
    channel = re.sub(r"\s*-\s*Topic$|VEVO$", "", channel or "", flags=re.I).strip()
    m = re.match(r"^\s*(.{1,80}?)\s+[-–—]\s+(.+)$", title)
    if m:
        return m.group(1).strip(), m.group(2).strip()
    return channel or "Unknown Artist", title


def _youtube_track(x, _data=None):
    vid = x.get("id") or ""
    if not _YT_ID.match(vid) or not (x.get("title") or "").strip() or x.get("title") in ("[Private video]",
                                                                                         "[Deleted video]"):
        return None
    artist, title = tidy_video_title(x.get("title"), x.get("channel") or x.get("uploader") or "")
    return OnlineTrack(title=title, artist=artist, duration_ms=int((x.get("duration") or 0) * 1000), source="youtube",
                       page_url=f"https://www.youtube.com/watch?v={vid}", youtube_id=vid,
                       cover_url=f"https://i.ytimg.com/vi/{vid}/hqdefault.jpg")


def _bandcamp_track(x, data=None):
    title = (x.get("title") or x.get("track") or "").strip()
    m = _BANDCAMP.match(x.get("url") or x.get("webpage_url") or "")
    if not title or not m or m.group(2).lower() != "track":
        return None
    page = f"https://{m.group(1).lower()}.bandcamp.com/track/{m.group(3).lower()}"      # rebuilt: nothing else travels on
    artist = (x.get("artist") or (data or {}).get("artist") or (data or {}).get("uploader") or "").strip()
    m = re.match(r"^\s*(.{1,80}?)\s+[-–—]\s+(.+)$", title)
    if m and not artist:
        artist, title = m.group(1).strip(), m.group(2).strip()
    return OnlineTrack(title=title, artist=artist or "Unknown Artist", album=((data or {}).get("title") or "").strip(),
                       duration_ms=int((x.get("duration") or 0) * 1000), source="bandcamp", page_url=page,
                       cover_url=_thumb(data or {}))


# --- one song -------------------------------------------------------------------------------------------------
def fetch_song(net, info):
    """One song from its link, as an OnlineTrack."""
    if not info or info.get("kind") != "song":
        raise ImportError_("That link isn't one song.")
    service = info["service"]
    if service == "spotify":
        got = importers.fetch_tracks_from_links(net, info["link"])
        if not got["tracks"]:
            raise ImportError_("Spotify didn't share that song.")
        return got["tracks"][0]
    if service == "deezer":
        r = net.get_json(f"{importers.DEEZER_API}/track/{info['id']}", ttl=600) or {}
        if isinstance(r.get("error"), dict) or not r.get("title"):
            raise ImportError_("Deezer couldn't find that song.")
        album = r.get("album") or {}
        return OnlineTrack(title=r["title"], artist=(r.get("artist") or {}).get("name") or "",
                           album=album.get("title") or "", duration_ms=int(r.get("duration") or 0) * 1000,
                           cover_url=album.get("cover_medium") or "", preview_url=r.get("preview") or "",
                           source="deezer", source_id=str(r.get("id") or ""), page_url=r.get("link") or "",
                           explicit=bool(r.get("explicit_lyrics")))
    if service == "apple":
        data = net.get_json("https://itunes.apple.com/lookup", {"id": info["id"], "entity": "song",
                                                                "country": info.get("country") or "us"}, ttl=600) or {}
        rows = [r for r in data.get("results") or [] if isinstance(r, dict) and r.get("wrapperType") == "track"]
        if not rows:
            raise ImportError_("Apple Music couldn't find that song.")
        r = rows[0]
        return OnlineTrack(title=r.get("trackName") or "", artist=r.get("artistName") or "",
                           album=r.get("collectionName") or "", duration_ms=int(r.get("trackTimeMillis") or 0),
                           cover_url=str(r.get("artworkUrl100") or "").replace("100x100", "600x600"),
                           preview_url=r.get("previewUrl") or "", source="apple", explicit=r.get("trackExplicitness") == "explicit")
    if service == "soundcloud":
        from core import streamer
        try:
            t = streamer._sc_api("resolve", {"url": info["link"]})
        except Exception as e:
            raise ImportError_("SoundCloud couldn't be reached: " + plain_reason(e))
        if not isinstance(t, dict) or t.get("kind") != "track" or not t.get("title"):
            raise ImportError_("That isn't a SoundCloud song Sevbify can read.")
        got = streamer.tracks_from_soundcloud([t], "")
        if not got:
            raise ImportError_("That isn't a SoundCloud song Sevbify can read.")
        return got[0]
    if service == "youtube":
        # YouTube's own "what is this video" answer (the one websites use to show a video's title): no player is
        # opened, so it also works where YouTube asks visitors to prove they aren't robots.
        r = net.get_json("https://www.youtube.com/oembed", {"url": info["link"], "format": "json"}, ttl=600) or {}
        t = _youtube_track({"id": info["id"], "title": r.get("title") or "", "channel": r.get("author_name") or ""})
        if not t:
            raise ImportError_("YouTube didn't share that video's name (is it public?).")
        return t
    if service == "bandcamp":
        from core import downloader
        e = downloader.engine()
        if e.yt_dlp is None:
            raise ImportError_("This needs Sevbify's downloader, which isn't installed here.")
        x = dict(_extract_flat(e, info["link"], ("bandcamp", "bandcamp:.*")))
        x.setdefault("url", info["link"])
        t = _bandcamp_track(x, {"artist": x.get("artist") or x.get("uploader"), "title": x.get("album") or "",
                                "thumbnail": x.get("thumbnail")})
        if not t:
            raise ImportError_("Bandcamp didn't share that song.")
        return t
    raise ImportError_(f"Sevbify can't read a single {SERVICES.get(service, service)} song from its link.")


# --- patience, and plain reasons --------------------------------------------------------------------------------
def plain_reason(exc):
    """Why something couldn't be read, in a few plain words (for the import summary and the activity log)."""
    text = str(exc) or type(exc).__name__
    low = text.lower()
    code = getattr(exc, "code", None)
    if isinstance(exc, ImportError_):
        return text[:200]
    if code == 429 or "429" in low or "too many requests" in low or "rate limit" in low:
        return "The site was too busy (it asked Sevbify to slow down)"
    if code in (401, 403) or "403" in low or "forbidden" in low:
        return "The site refused the request"
    if code == 404 or "404" in low or "not found" in low:
        return "It isn't there any more, or it isn't public"
    if isinstance(code, int) and code >= 500 or re.search(r"\b50[0234]\b", low):
        return "The site had a problem of its own"
    if "timed out" in low or "timeout" in low:
        return "The connection was too slow (it timed out)"
    if any(w in low for w in ("no address", "name or service", "getaddrinfo", "unreachable", "offline",
                              "can't reach", "connection", "network", "ssl")):
        return "No connection, or the site couldn't be reached"
    return text[:160]


def is_passing(exc):
    """Could trying again in a moment work? (Too busy, a slow connection, a hiccup on the site's side.)"""
    if isinstance(exc, ImportError_):
        return False
    why = plain_reason(exc)
    return why.startswith(("The site was too busy", "The site had a problem", "The connection was too slow",
                           "No connection"))


RETRY_WAITS = (3, 8, 20)


def import_one(net, link, jamendo_client_id="", sleep=time.sleep, should_stop=lambda: False, note=None):
    """One playlist or album from its link, with patience: {"ok": True, "playlist": head, "tries": n} or
    {"ok": False, "reason": "…", "tries": n}. `note(text)` hears "too busy, trying again" while it waits."""
    info = classify(link)
    if not info or info.get("kind") not in ("playlist", "album"):
        return {"ok": False, "reason": "That link isn't a playlist or an album", "tries": 0}
    tries, last = 0, None
    for wait in (0,) + RETRY_WAITS:
        if should_stop():
            return {"ok": False, "reason": "Cancelled", "tries": tries, "cancelled": True}
        if wait:
            if note:
                note(f"{plain_reason(last)} · trying again")
            sleep(wait)
        tries += 1
        try:
            head = fetch_collection(net, info, jamendo_client_id)
            return {"ok": True, "playlist": head, "tries": tries}
        except Exception as exc:
            last = exc
            if not is_passing(exc):
                break
    why = plain_reason(last)
    if tries > 1:
        why += f" ({tries} tries)"
    return {"ok": False, "reason": why, "tries": tries}


# --- a spreadsheet of songs -----------------------------------------------------------------------------------
_CSV_TITLE = ("track name", "title", "name", "song", "track", "song name", "track title")
_CSV_ARTIST = ("artist name(s)", "artist name", "artist", "artists", "artist(s)")
_CSV_ALBUM = ("album name", "album", "release")
_CSV_MS = ("duration (ms)", "track duration (ms)", "duration_ms")


def looks_like_csv(text):
    first = (text or "").lstrip("\ufeff").splitlines()[:1]
    if not first:
        return False
    heads = [h.strip().strip('"').casefold() for h in next(csv.reader(first), [])]
    return any(h in _CSV_TITLE for h in heads) and any(h in _CSV_ARTIST for h in heads)


def read_csv(text):
    """Songs from a spreadsheet file with a heading row (what the playlist export sites save, e.g. for your Liked
    Songs): columns named Track Name / Title, Artist Name(s) / Artist, and optionally Album and Duration (ms)."""
    rows = csv.reader(io.StringIO((text or "").lstrip("\ufeff")))
    try:
        heads = [h.strip().casefold() for h in next(rows, [])]
    except csv.Error:
        heads = []

    def col(names):
        return next((heads.index(n) for n in names if n in heads), None)

    ti, ar, al, ms = col(_CSV_TITLE), col(_CSV_ARTIST), col(_CSV_ALBUM), col(_CSV_MS)
    if ti is None or ar is None:
        raise ImportError_("That spreadsheet needs a heading row with a song column (Track Name or Title) and an "
                           "artist column (Artist Name(s) or Artist).")
    out = []
    while len(out) < importers.MAX_IMPORT:
        try:
            row = next(rows)
        except StopIteration:
            break
        except csv.Error:                       # a cell far too long to be a song: that line is left out
            continue

        def cell(i):
            return row[i].strip()[:importers.MAX_LINE] if i is not None and i < len(row) else ""

        title, artist = cell(ti), cell(ar).split(";")[0].strip()      # several artists: the first one
        if not title:
            continue
        try:
            dur = int(float(cell(ms))) if cell(ms) else 0
        except (ValueError, OverflowError):
            dur = 0
        out.append(OnlineTrack(title=title, artist=artist or "Unknown Artist", album=cell(al),
                               duration_ms=max(0, min(dur, 24 * 3600 * 1000))))
    return out


# --- "Change source link": which pasted text may become a playlist's new link ----------------------------------
# The same rules, and the same tests, on the PC, Android and iPhone (PlaylistLogic.sourceChangeProblem there).
MAX_PASTE = 4000                 # characters of pasted text looked at
MAX_LINK = 2000                  # characters in the one link
MAX_TEXT = 300                   # a song's title / artist / album once read
MAX_NAME = 200                   # a playlist's name once read
_LINK_HOSTS = {
    "spotify": ("open.spotify.com", "spotify.link", "spotify.app.link"),
    "deezer": ("www.deezer.com", "deezer.com", "link.deezer.com", "deezer.page.link"),
    "apple": ("music.apple.com", "geo.music.apple.com"),
    "soundcloud": ("soundcloud.com", "www.soundcloud.com", "m.soundcloud.com", "on.soundcloud.com", "soundcloud.app.goo.gl"),
    "jamendo": ("www.jamendo.com", "jamendo.com"),
    "youtube": _YT_HOSTS,
}
_BANDCAMP_HOST = re.compile(r"^[a-z0-9][a-z0-9-]{0,62}\.bandcamp\.com$")
_ODD_CONTROL = re.compile("[\x00-\x1f\x7f-\x9f\u2028\u2029]")
_INVISIBLE = re.compile("[\u200b\u200c\u200e\u200f\u202a-\u202e\u2060-\u2069\ufeff\u00ad\u061c\u180e"
                        "\u115f\u1160\u3164\uffa0\U000e0000-\U000e007f]")   # not \u200d: emoji need it
_WHO = "Spotify, Deezer, Apple Music, SoundCloud, YouTube, Jamendo and Bandcamp"


def clean_text(value, limit=MAX_TEXT):
    """Text from a website as plain text for a title: control characters become spaces, invisible and direction-flipping
    characters go, and it is cut to `limit`. Letters, accents, emoji and every language are untouched."""
    text = _INVISIBLE.sub("", _ODD_CONTROL.sub(" ", str(value or "")))
    return text.strip()[:limit]


def service_of_host(host):
    """"spotify" for open.spotify.com, … or None when the address isn't one of the music sites (exact match: a lookalike
    such as open.spotify.com.evil.com or a name in Cyrillic letters is not one)."""
    host = (host or "").lower()
    for service, hosts in _LINK_HOSTS.items():
        if host in hosts:
            return service
    return "bandcamp" if _BANDCAMP_HOST.match(host) else None


def _gate(url):
    """(host, None) when the address is a plain https link to one of the music sites, else (None, why)."""
    if len(url) > MAX_LINK:
        return None, "That link is far too long"
    try:
        u = urllib.parse.urlparse(url)
        port = u.port
    except ValueError:
        return None, "That isn't a proper link"
    if u.scheme.lower() != "https":
        return None, "Only https links are accepted"
    if u.username is not None or u.password is not None or "@" in u.netloc:
        return None, "A link with a name or password inside it isn't accepted"
    if port is not None:
        return None, "A link with a port number isn't accepted"
    host = (u.hostname or "").lower().rstrip(".")
    try:
        ipaddress.ip_address(host)
        return None, "A link made of numbers isn't accepted"
    except ValueError:
        pass
    if not host.isascii() or service_of_host(host) is None:
        return None, f"Sevbify reads playlists from {_WHO} only"
    return host, None


def _trim(url):
    return url.rstrip(".,;:!?)]}>'\"")


def pick_link(text, want_kind="playlist", expand=None):
    """The one music link in pasted text, checked, or why not: {"ok": True, "info": classify(...)} or
    {"ok": False, "reason": "..."}. Pasted share text ("Listen to this: https://open.spotify.com/…?si=…") works; text with
    two different links, a link to another kind of thing, a file path, a script or a lookalike address does not. Short
    share links are followed (a few steps, only between the music sites) with `expand`."""
    text = str(text or "")
    if len(text) > MAX_PASTE:
        return {"ok": False, "reason": "That is too much text. Paste just the link"}
    if _ODD_CONTROL.search(text.replace("\n", " ").replace("\r", " ").replace("\t", " ")):
        return {"ok": False, "reason": "That text has characters a link never has"}
    text = _INVISIBLE.sub("", text)                    # invisible and direction-flipping characters never reach a link
    urls = []
    for raw in _URL_RE.findall(text):
        u = _trim(raw)
        if u and u not in urls:
            urls.append(u)
    if not urls:
        bare = text.strip()
        if bare and not re.search(r"\s", bare) and "." in bare.split("/")[0] and "/" in bare and "://" not in bare:
            urls = [_trim("https://" + bare)]          # "open.spotify.com/playlist/…" pasted without https://
    if not urls:
        return {"ok": False, "reason": "There is no link in that text"}
    if len(urls) > 1:
        return {"ok": False, "reason": "That text has more than one link. Paste just the one you want"}
    url = urls[0]
    if url.lower().count("://") > 1 or "%3a%2f%2f" in url.lower() or "%3a//" in url.lower():
        return {"ok": False, "reason": "That text has more than one link. Paste just the one you want"}   # a link inside a link
    host, why = _gate(url)
    if why:
        return {"ok": False, "reason": why}
    url = "https://" + host + url[len(urllib.parse.urlparse(url).netloc) + url.index("://") + 3:]   # HTTPS://OPEN.SPOTIFY.COM/… is fine
    if host in _SHORT_HOSTS:
        dead = {"ok": False, "reason": "Couldn't open that short link. Paste the long link instead"}
        try:
            url = str((expand or expand_short_link)(url) or "")
        except Exception:
            return dead
        host2, why = _gate(url)
        if why or host2 in _SHORT_HOSTS or service_of_host(host2) != service_of_host(host):   # a Spotify short link leads to Spotify
            return dead
        host = host2
    info = classify(url)
    if not info:
        return {"ok": False, "reason": "That isn't a link Sevbify can read"}
    if info.get("unsupported"):
        return {"ok": False, "reason": info["unsupported"]}
    if info["service"] != service_of_host(host):          # the address says one site, something inside it another
        return {"ok": False, "reason": "That link isn't what it looks like"}
    if not _plain_link(info):
        return {"ok": False, "reason": "That link has characters a link never has"}
    if info["kind"] != want_kind:
        a = lambda w: ("an " if w[0] in "aeiou" else "a ") + w
        return {"ok": False, "reason": f"That link is {a(info['kind'])}, not {a(want_kind)}"}
    return {"ok": True, "info": info}


def _plain_link(info):
    """Is the rebuilt link made of ordinary characters only? Everything is plain ASCII with no "..", except the name part
    of an Apple Music address, which may be in any language (letters, digits, marks and % . _ - only)."""
    link = info.get("link") or ""
    if len(link) > 500 or "/../" in link or "/./" in link or link.endswith(("/..", "/.")):
        return False
    if info.get("service") == "deezer" and not re.fullmatch(r"[0-9]{1,20}", str(info.get("id") or "")):
        return False
    if info.get("service") != "apple":
        return link.isascii()
    return all(c.isascii() and (c.isalnum() or c in ":/?=%._-") or (not c.isascii() and unicodedata.category(c)[0] in "LMN")
               for c in link)


def source_key(link):
    """One key for one source, however its link is written: SoundCloud addresses ignore capitals, an Apple Music
    playlist is its id (whatever the country or the name in the address), a Deezer one its number."""
    link = str(link or "")
    info = classify(link) if link else None
    if not info or info.get("unsupported"):
        return link
    service, kind = info["service"], info["kind"]
    if service == "apple":
        return f"apple:{kind}:{info.get('id') or link}"
    if service == "deezer" and str(info.get("id") or "").isascii() and str(info.get("id") or "").isdigit():
        return f"deezer:{kind}:{int(info['id'])}"
    if service in ("soundcloud", "bandcamp"):
        return info["link"].lower()
    return info["link"] or link


def read_new_source(net, text, want_kind="playlist", jamendo_client_id="", should_stop=lambda: False, expand=None):
    """Check what was pasted and read the new source, all before anything in the library changes:
    {"ok": True, "info": …, "playlist": head, "tries": n} or {"ok": False, "reason": "…"}."""
    got = pick_link(text, want_kind, expand)
    if not got["ok"]:
        return {"ok": False, "reason": got["reason"]}
    res = import_one(net, got["info"]["link"], jamendo_client_id, should_stop=should_stop)
    if res.get("ok"):
        res["info"] = got["info"]
    return res


def source_change_problem(current_link, new_link, other_links):
    """Why a playlist can't take `new_link` as its source ("" when it can): it is already the link, or another
    playlist already comes from it (a check for new songs would then refresh the wrong one)."""
    new = source_key(new_link)
    if new_link == current_link or new == source_key(current_link):
        return "That is already this playlist's link"
    if new_link in (other_links or ()) or new in {source_key(x) for x in (other_links or ())}:
        return "Another playlist already comes from that link"
    return ""
