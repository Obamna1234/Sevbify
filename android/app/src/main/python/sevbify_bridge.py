"""The Android app's door into Sevbify's shared core (the same core/ folder the Windows app uses).

Kotlin calls these functions through Chaquopy. Everything goes in and out as JSON text, so the Android side
stays simple and a change in core/ (search, radio, imports, podcasts, audiobooks, finding full songs, ...)
reaches both apps. No UI code here. Nothing is sent anywhere unless the app is online.
"""
import json
import os
import traceback

_state = {"net": None, "online": None, "music": None, "online_on": True, "source": "Bandcamp + YouTube"}


def _ok(value):
    return json.dumps({"ok": True, "value": value}, ensure_ascii=False)


_FRIENDLY = (
    ("confirm you\u2019re not a bot", "YouTube is blocking this connection for now (try again later or on another network)"),
    ("confirm you're not a bot", "YouTube is blocking this connection for now (try again later or on another network)"),
    ("Video unavailable", "that video isn't available"),
    ("HTTP Error 429", "too many requests right now; try again in a few minutes"),
    # the phone couldn't look a site's address up at all: that is the connection, not the song
    ("No address associated with hostname", "no internet connection right now (check Wi-Fi or mobile data and try again)"),
    ("Temporary failure in name resolution", "no internet connection right now (check Wi-Fi or mobile data and try again)"),
    ("getaddrinfo failed", "no internet connection right now (check Wi-Fi or mobile data and try again)"),
    ("DRM protected", "SoundCloud protects this song, so it can only be played in SoundCloud's own app"),
)


def _readable(exc):
    """yt-dlp's errors are long and technical; show a short sentence for the common ones."""
    text = str(exc) or type(exc).__name__
    for needle, nice in _FRIENDLY:
        if needle.lower() in text.lower():
            return nice
    return text.replace("ERROR: ", "")[:300]


def _fail(exc, name=""):
    error = _readable(exc)
    checking = False
    try:
        from core import activity_log, source_status, engine_fix
        activity_log.log("error", f"{name}: {error}" if name else error)
        mine = getattr(exc, "no_source", False)      # Sevbify's own explanation, not a service failing
        note = "" if mine else source_status.failed(f"{_SOURCE_OF.get(name, '')} {exc}")
        if note:
            error = f"{error}\n\n{note}"
            # YouTube / SoundCloud keep failing: look for a newer yt-dlp now; the app asks engine_fix_result()
            # and tells you what happened.
            checking = engine_fix.start_if_due(source_status.source_of(f"{_SOURCE_OF.get(name, '')} {exc}"))
    except Exception:
        pass
    return json.dumps({"ok": False, "error": error, "engine_check": checking,
                       "trace": traceback.format_exc()[-1500:]}, ensure_ascii=False)


# Which outside service a bridge call mostly depends on (for the "isn't working right now" note).
_SOURCE_OF = {"resolve": "youtube", "youtube_stream": "youtube", "youtube_video": "youtube", "download_song": "youtube",
              "download_youtube": "youtube", "search": "deezer", "radio": "deezer", "genres": "deezer",
              "import_link": "", "top_shows": "itunes.apple", "search_podcasts": "itunes.apple",
              "search_soundcloud": "soundcloud"}


def _call(fn):
    def wrapped(*args):
        try:
            value = fn(*args)
        except Exception as exc:          # every error goes back to Kotlin as text, never a crash
            return _fail(exc, fn.__name__)
        if _SOURCE_OF.get(fn.__name__):
            try:
                from core import source_status
                source_status.worked(_SOURCE_OF[fn.__name__])
            except Exception:
                pass
        return _ok(value)
    wrapped.__name__ = fn.__name__
    return wrapped


def _track(t):
    d = t.to_dict()
    d["key"] = t.key
    return d


def _tracks(ts):
    return [_track(t) for t in ts]


def _show(s):
    d = s.to_dict()
    d["key"] = s.key
    return d


def _book(b):
    d = b.to_dict()
    d["key"] = b.key
    d["cover_url"] = b.cover_url
    return d


def _net():
    if _state["net"] is None:
        raise RuntimeError("setup() wasn't called")
    return _state["net"]


# --- start-up and settings ----------------------------------------------------------------------------------
@_call
def setup(data_dir, cache_dir, online=True, lastfm_key="", version=""):
    os.environ["SEVBIFY_DATA_DIR"] = data_dir
    os.environ["SEVBIFY_PHONE"] = "1"      # no Deno/JS runtime here: prefer YouTube clients that don't need one
    if version:
        os.environ["SEVBIFY_VERSION"] = version
    os.makedirs(data_dir, exist_ok=True)
    # the app's cache folder (the core's own is <cache>/online; Sort by energy samples are in <cache>/energy)
    _state["app_cache"] = os.path.dirname(os.path.realpath(cache_dir)) if cache_dir else ""
    from core.online.net import NetClient
    from core.online.providers import OnlineMusic
    _state["online_on"] = bool(online)
    _state["net"] = NetClient(cache_dir, enabled=lambda: _state["online_on"])
    _state["music"] = OnlineMusic(_state["net"], lastfm_key or "")
    from core.version import app_version
    from core import streamer
    streamer.set_page_store(os.path.join(data_dir, "song_pages.json"))     # songs found before skip the searches
    from core import activity_log
    activity_log.start(data_dir)                 # the phone's own debug log (a text file here; never sent)
    return {"version": app_version()}


@_call
def log_event(kind, text):
    """A line in the debug log (activity.log in the app's data folder; only on this phone)."""
    from core import activity_log
    activity_log.log(str(kind)[:12], str(text)[:1000])
    return True


@_call
def log_private(on):
    from core import activity_log
    activity_log.set_private(bool(on))
    return True


@_call
def problem_report(dest):
    """The debug log as one .txt file at dest (links shortened, no email addresses), to save or send yourself."""
    from core import activity_log
    if not activity_log.path():
        raise RuntimeError("The debug log hasn't started yet.")
    return activity_log.report(dest)


@_call
def warm():
    """Load yt-dlp and the song finder now (in the background at start-up), so the first song isn't slowed by it."""
    from core import downloader, streamer
    downloader.engine()
    return True


@_call
def set_online(on):
    _state["online_on"] = bool(on)
    return _state["online_on"]


@_call
def set_source(source):
    from core import downloader
    if source in downloader.SOURCES:
        _state["source"] = source
    return _state["source"]


# --- music --------------------------------------------------------------------------------------------------
@_call
def search(query, limit=30):
    return _tracks(_state["music"].search(query, int(limit)))


@_call
def search_soundcloud(query, known_json="[]", limit=10):
    """Songs only on SoundCloud for a search (like the PC's): ones not already in the results (known_json:
    [[artist, title], ...]). Only with "Bandcamp + YouTube" chosen, as on the PC."""
    from core import downloader, streamer
    if _state.get("source", downloader.SOURCE_BOTH) != downloader.SOURCE_BOTH or len(str(query).strip()) < 3:
        return []
    try:
        known = {(" ".join(str(a).lower().split()), " ".join(str(t).lower().split()))
                 for a, t in json.loads(known_json or "[]")[:500]}
    except (ValueError, TypeError):
        known = set()
    out = [t for t in streamer.search_soundcloud(str(query)[:200], int(limit))
           if (" ".join(t.artist.lower().split()), " ".join(t.title.lower().split())) not in known]
    return _tracks(out)


@_call
def search_artists(query, limit=10):
    return _state["music"].deezer.search_artists(query, int(limit))


@_call
def search_albums(query, limit=20):
    """Albums matching a search (Spotify's search has an Albums row)."""
    return _state["music"].deezer.search_albums(query, int(limit))


@_call
def search_playlists(query, limit=20):
    """Public playlists matching a search (Spotify's search has a Playlists row)."""
    return _state["music"].deezer.search_playlists(query, int(limit))


@_call
def credits(artist, title):
    """Who wrote, produced and performed a song (MusicBrainz, the open music encyclopedia): [{"name", "roles"}]."""
    from core import credits as C
    if not _state["online_on"]:
        return []
    return C.for_song(_net(), str(artist)[:200], str(title)[:300])


@_call
def recommend(tracks_json, limit=10):
    """Songs like these (song radio from up to 3 of them), none already in the list: for Recommended songs under a
    playlist and for Smart Shuffle (like the PC's). Same Deezer requests as song radio."""
    import random
    try:
        tracks = [t for t in json.loads(tracks_json or "[]") if isinstance(t, dict)][:5000]
    except ValueError:
        tracks = []
    seeds = [t for t in tracks if t.get("artist") and t.get("artist") != "Unknown Artist" and t.get("title")]
    seeds = random.sample(seeds, min(3, len(seeds)))
    seen = {(str(t.get("artist", "")).casefold(), str(t.get("title", "")).casefold()) for t in tracks}
    out = []
    for s in seeds:
        try:
            found = _state["music"].radio(str(s["artist"]), str(s["title"]), 20)
        except Exception:
            continue
        for t in found:
            k = (t.artist.casefold(), t.title.casefold())
            if k not in seen:
                seen.add(k)
                out.append(t)
    random.shuffle(out)
    return _tracks(out[:max(1, min(int(limit), 50))])


@_call
def radio(artist, title="", limit=50):
    return _tracks(_state["music"].radio(artist, title, int(limit)))


@_call
def artist_card(name):
    return _state["music"].artist_card(name)


@_call
def artist_top(name, limit=10):
    d = _state["music"].deezer
    a = d.find_artist(name)
    if not a:
        return {"artist": None, "tracks": []}
    return {"artist": a, "tracks": _tracks(d.top_tracks(a.get("id"), int(limit)))}


@_call
def book_categories():
    from core import audiobooks
    return [{"name": n, "subject": q} for n, q in audiobooks.BOOK_CATEGORIES]


@_call
def artist_releases(name):
    """Albums, singles & EPs and compilations of an artist, newest first (for the artist page)."""
    d = _state["music"].deezer
    a = d.find_artist(name)
    if not a:
        return {"albums": [], "singles": [], "compilations": []}
    out = d.artist_albums(a.get("id"))
    for group in out.values():
        for album in group:
            album.setdefault("artist", {"name": a.get("name", name), "id": a.get("id")})
    return out


@_call
def profile_pack(json_text):
    """Your Sevbify profile file (base64 of its bytes; Kotlin / Swift write it where you chose)."""
    from core import profile
    return profile.pack_b64(json_text)


@_call
def profile_unpack(b64):
    from core import profile
    return profile.unpack_b64(b64)


@_call
def genres():
    return _state["music"].deezer.genres()


@_call
def genre_overview(genre_id, name=""):
    """A Browse genre page: Deezer's top songs for it (up to 100), albums, artists, playlists, and (with the genre's
    name) many more playlists like the computer's page ("more": featured / popular / moods)."""
    d = _state["music"].deezer
    o = d.genre_overview(int(genre_id))
    o["tracks"] = _tracks(o["tracks"])
    o["more"] = {}
    if name:
        try:
            o["more"] = d.genre_playlists(str(name)[:60])          # no country: nothing about where you are is used
        except Exception:
            pass
    return o


@_call
def playlist_tracks(playlist_id):
    return _tracks(_state["music"].deezer.playlist_tracks(playlist_id))


@_call
def album_for(artist, album):
    """The album a song is on (for "Go to album"), or None."""
    return _state["music"].deezer.find_album(artist, album)


@_call
def album_tracks(album_json):
    return _tracks(_state["music"].deezer.album_tracks(json.loads(album_json)))


@_call
def enrich(tracks_json):
    """Cover art / album / preview for songs that only have artist + title (e.g. imported ones)."""
    from core.online.models import OnlineTrack
    out = []
    for d in json.loads(tracks_json):
        t = OnlineTrack.from_dict(d)
        try:
            t = _state["music"].enrich(t)
        except Exception:
            pass
        out.append(_track(t))
    return out


@_call
def did_you_mean(query):
    """A corrected spelling when a finished search's results look unrelated (DuckDuckGo), or ""."""
    from core.online import spelling
    return spelling.did_you_mean(_state["net"], _state["music"], query)


@_call
def preview_url(artist, title):
    """The 30-second clip for a song (only for the song menu's Preview), or ""."""
    t = _state["music"].deezer.find_track(artist, title)
    return (t.preview_url if t is not None else "") or ""


@_call
def album_of(artist, title):
    """Which album a song is on ({"album": name, or ""}): for Go to album on a song that was imported without it."""
    t = _state["music"].deezer.find_track(artist, title)
    return {"album": (t.album if t is not None else "") or ""}


@_call
def resolve(artist, title, duration_ms=0, soundcloud_page=""):
    """Full-length stream for a song you don't have: {"url", "headers", "page", "source", "duration_ms"}.
    soundcloud_page: a SoundCloud search result is played from exactly that track (like the PC)."""
    from core import streamer
    if soundcloud_page and streamer.is_soundcloud_track(soundcloud_page):
        streamer.remember_page(artist, title, "SoundCloud", soundcloud_page)
    return streamer.find_full_song(artist, title, int(duration_ms or 0), _state["source"], page_hint=str(soundcloud_page or ""))


@_call
def link_failed(url):
    """The player was refused this stream link (HTTP 403 and the like): drop it and switch YouTube client."""
    from core import streamer, podcasts
    podcasts.link_failed(url)
    return streamer.link_failed(url)


@_call
def download_song(artist, title, duration_ms, folder, quality="best", soundcloud_page="", album="",
                  cover_url=""):
    from core import streamer, downloader, tagging
    out_dir = os.path.join(folder, downloader.artist_folder(artist))
    os.makedirs(out_dir, exist_ok=True)
    base = downloader.song_line(artist, title).replace("/", "-").replace("\\", "-")
    path, source = streamer.download_full_song(artist, title, int(duration_ms or 0), os.path.join(out_dir, base),
                                               _state["source"], quality=quality,
                                               page_hint=str(soundcloud_page or ""))
    from core import soundcheck
    if not soundcheck.file_is_sound(path, whole=True):     # kept only if it really is a sound file
        os.remove(path)
        raise ValueError("The download wasn't a sound file, so it wasn't kept. Try again.")
    album, cover_url = str(album or ""), str(cover_url or "")
    if not cover_url:                       # a typed or pasted song: look its cover up, like opening a playlist does
        try:
            from core.online.models import OnlineTrack
            found = _state["music"].enrich(OnlineTrack(title=title, artist=artist, album=album))
            album, cover_url = album or found.album, found.cover_url
        except Exception:
            pass                            # no cover found: the song is still saved
    tagging.tag_song(_net(), path, artist, title, album, cover_url)
    return {"path": path, "source": source}


@_call
def download_url(url, path):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    return _net().download(url, path)


# --- importing ----------------------------------------------------------------------------------------------
@_call
def import_link(text, song_links="", jamendo_client_id="", spotify_full=False, listens_json="[]"):
    from core import importers
    if "sevbify://" in (text or "") or (text or "").lstrip().startswith("{"):
        return _open_shared(text, listens_json)
    head = None
    if importers.parse_link(text) is not None:
        try:
            head = importers.fetch_from_link(_net(), text, jamendo_client_id, bool(spotify_full))
        except importers.ImportError_:
            if not importers.parse_track_links(song_links):
                raise
    ids = importers.parse_track_links(song_links) or ([] if head else importers.parse_track_links(text))
    if ids:
        got = importers.fetch_tracks_from_links(_net(), song_links or text)
        head = dict(head or {"name": "Imported from Spotify", "cover_url": ""})
        head.update(tracks=got["tracks"], truncated=False, failed=got["failed"], chosic_url="")
    if head is None:
        raise importers.ImportError_(importers.LINK_HELP + ", or Spotify song links.")
    head["tracks"] = _tracks(head["tracks"])
    head["origin"] = importers.origin_of(text)
    return head


# The import screens (PC, Android, iPhone share core/import_sources.py): look at a link first, then take it.
_pending = {}            # token -> what import_look found, kept until import_take (a few at most)
_import = {"stop": False, "note": ""}


def _stash(value):
    import secrets
    token = secrets.token_hex(8)
    while len(_pending) >= 4:
        _pending.pop(next(iter(_pending)))
    _pending[token] = value
    return token


def _head_json(head):
    out = {k: head.get(k) for k in ("name", "cover_url", "owner", "kind", "origin", "source_link")}
    out["truncated"] = bool(head.get("truncated"))
    out["tracks"] = _tracks(head.get("tracks") or [])
    return out


@_call
def import_look(text, jamendo_client_id=""):
    """What a pasted link is, before anything is imported. A profile, curator or artist page comes back with its
    list ("items"); a playlist or album with its name and size and a token for import_take; a song the same."""
    from core import import_sources as S, importers
    text = S.expand_short_link(str(text or "")[:4000])
    info = S.classify(text)
    if info is None:
        unknown = importers.ImportError_("Sevbify doesn't know that link. It reads Spotify, Apple Music, Deezer, "
                                         "SoundCloud, Jamendo, YouTube and Bandcamp links.")
        unknown.no_source = True          # it names every service: it must not count as "YouTube isn't working"
        raise unknown
    out = {"service": info["service"], "kind": info["kind"], "label": info["label"], "link": info["link"]}
    if info.get("unsupported"):
        cant = importers.ImportError_(info["unsupported"])
        cant.no_source = True
        raise cant
    if info["kind"] in ("profile", "artist"):
        got = S.list_collection(_net(), info)
        out.update(name=got["name"], items=got["items"], picture=got.get("picture") or "")
    elif info["kind"] == "song":
        t = S.fetch_song(_net(), info)
        out.update(name=t.title, artist=t.artist, songs=1, seconds=int(t.duration_ms / 1000),
                   cover_url=t.cover_url, token=_stash({"song": _track(t)}))
    else:
        head = S.fetch_collection(_net(), info, jamendo_client_id)
        tracks = head.get("tracks") or []
        out.update(name=head.get("name") or info["label"], songs=len(tracks), cover_url=head.get("cover_url") or "",
                   seconds=int(sum(t.duration_ms for t in tracks) / 1000), truncated=bool(head.get("truncated")),
                   token=_stash({"playlist": _head_json(head)}))
    return out


@_call
def import_take(token):
    """What import_look found, now that the user tapped Import: {"playlist": …} or {"song": …}."""
    got = _pending.pop(str(token), None)
    if got is None:
        raise ValueError("That link was looked at too long ago. Paste it again.")
    from core import activity_log, streamer
    streamer.allow_pages([t.get("page_url") for t in (got.get("playlist") or {}).get("tracks") or [got.get("song") or {}]])
    if "playlist" in got:
        p = got["playlist"]
        activity_log.log("import", f"{p.get('kind') or 'playlist'} “{p.get('name')}” · {len(p['tracks'])} songs"
                                   + (" · came in short" if p.get("truncated") else ""))
    else:
        activity_log.log("import", f"song “{got['song'].get('title')}”")
    return got


@_call
def import_one(link, jamendo_client_id=""):
    """One playlist or album of a profile import, with patience (see import_sources.import_one). The phone calls
    this once per playlist, so it can show real progress and stop between two."""
    from core import import_sources as S, activity_log
    _import["note"] = ""

    def note(text):
        _import["note"] = text
    got = S.import_one(_net(), str(link or "")[:2000], jamendo_client_id, should_stop=lambda: _import["stop"],
                       note=note)
    _import["note"] = ""
    if got.get("ok"):
        got["playlist"] = _head_json(got["playlist"])
        from core import streamer
        streamer.allow_pages([t.get("page_url") for t in got["playlist"]["tracks"]])
        activity_log.log("import", f"{got['playlist'].get('kind') or 'playlist'} “{got['playlist'].get('name')}” · "
                                   f"{len(got['playlist']['tracks'])} songs"
                                   + (f" · {got['tries']} tries" if got["tries"] > 1 else ""))
    elif not got.get("cancelled"):
        activity_log.log("import", f"skipped {link}: {got.get('reason')}")
    return got


@_call
def source_link_pick(text, want_kind="playlist", current_link="", others_json="[]"):
    """Playlist ••• → Change source link: the one music link in what was pasted, checked (see import_sources.pick_link):
    {"ok": True, "link", "label", "service", "kind"} or {"ok": False, "reason"}. Nothing is read from the internet except
    where a short share link has to be opened to see where it leads. With current_link / others_json (the links of the
    other playlists) it also refuses a link this playlist or another one already comes from, however it is written."""
    import json
    from core import import_sources as S
    got = S.pick_link(str(text or "")[:S.MAX_PASTE + 1], str(want_kind or "playlist"))
    if not got.get("ok"):
        return {"ok": False, "reason": got["reason"]}
    info = got["info"]
    try:
        listed = json.loads(others_json or "[]")
        others = [str(x) for x in listed][:5000] if isinstance(listed, list) else []
    except (ValueError, TypeError):
        others = []
    why = S.source_change_problem(str(current_link or ""), info["link"], others) if (current_link or others) else ""
    if why:
        return {"ok": False, "reason": why}
    return {"ok": True, "link": info["link"], "label": info["label"], "service": info["service"], "kind": info["kind"]}


@_call
def source_link_problem(current_link, new_link, others_json="[]"):
    """"" when a playlist can take new_link as its source, else why not."""
    import json
    from core import import_sources as S
    try:
        others = [str(x) for x in json.loads(others_json or "[]")][:5000]
    except ValueError:
        others = []
    return S.source_change_problem(str(current_link or ""), str(new_link or ""), others)


def import_note():
    """What the import is waiting for right now ("The site was too busy · trying again"), or ""."""
    return _ok(_import["note"])


def import_stop(stop=True):
    """Cancel import: the playlist being read finishes or gives up, and no other is started."""
    _import["stop"] = bool(stop)
    return _ok(True)


@_call
def import_summary(done, total, skipped_json="[]"):
    """One line for the activity log when a profile import ends."""
    from core import activity_log
    try:
        skipped = [x for x in json.loads(skipped_json or "[]") if isinstance(x, dict)][:300]
    except ValueError:
        skipped = []
    activity_log.log("import", f"finished: {int(done)} of {int(total)} playlists"
                               + (f" · {len(skipped)} skipped" if skipped else ""))
    for s in skipped:
        activity_log.log("import", f"  skipped “{str(s.get('name'))[:120]}”: {str(s.get('reason'))[:200]}")
    return True


@_call
def import_csv(path):
    """A spreadsheet of songs (the export sites' CSV file, e.g. of Liked Songs) as a playlist."""
    from core import import_sources as S, importers
    with open(path, "rb") as f:
        text = importers.decode_text(f.read(8_000_000))
    tracks = S.read_csv(text)
    if not tracks:
        raise importers.ImportError_("That spreadsheet has no songs in it.")
    name = os.path.splitext(os.path.basename(path))[0].replace("_", " ").strip() or "Imported songs"
    return {"name": name[:200], "tracks": _tracks(tracks), "kind": "playlist", "origin": "file"}


@_call
def import_accepts():
    """Which services each import choice takes (the small line under each row of the import menu)."""
    from core import import_sources as S
    return {k: [S.SERVICES[s] for s in v] for k, v in S.ACCEPTS.items()}


# --- the activity log and the debug log, as text (Settings: Help and troubleshooting) -----------------------
@_call
def activity_recent(limit=200):
    from core import activity_log
    return activity_log.recent(limit=int(limit))


@_call
def activity_text():
    from core import activity_log
    return activity_log.recent_text()


@_call
def activity_clear():
    from core import activity_log
    activity_log.clear()
    return True


@_call
def debug_log_text():
    from core import activity_log
    return activity_log.report_text()


@_call
def list_profile(text):
    """A Spotify profile link: the public playlists on it, only listed ({"playlists": [{"id", "name", "songs"}]}).
    Nothing is imported here: the phone shows the list and asks first. Nobody signs in."""
    from core import importers
    found = importers.spotify_profile_playlists(_net(), text)[:_PROFILE_MAX]
    return {"playlists": [{"id": p["id"], "name": str(p["name"])[:200], "songs": int(p.get("songs") or 0)}
                          for p in found]}


_PROFILE_MAX = 200


@_call
def import_profile(ids_json, spotify_full=False):
    """The playlists the user agreed to (ids from list_profile, as a JSON list): {"playlists": [...], "failed": n}."""
    import re
    from core import importers
    try:
        ids = json.loads(ids_json or "[]")
    except ValueError:
        ids = []
    ids = [i for i in ids if isinstance(i, str) and re.fullmatch(r"[A-Za-z0-9]{10,40}", i)][:_PROFILE_MAX]
    out, failed = [], 0
    for pid in ids:
        try:
            head = importers.fetch_from_link(_net(), f"https://open.spotify.com/playlist/{pid}", "",
                                             bool(spotify_full))
        except Exception:
            failed += 1
            continue
        head["tracks"] = _tracks(head["tracks"])
        head["origin"] = "spotify"
        out.append(head)
    return {"playlists": out, "failed": failed}


def _open_shared(text, listens_json="[]"):
    """A playlist or taste a friend shared (core/share_playlist.py): read strictly, nothing looked up or opened."""
    from core import share_playlist as SP
    from core.online.models import OnlineTrack
    try:
        got = SP.read(text)
    except SP.ShareError as e:
        raise ValueError(str(e))
    if got["type"] == "taste":
        try:
            listens = [x for x in json.loads(listens_json or "[]") if isinstance(x, list)][-5000:]
        except ValueError:
            listens = []
        b = SP.blend(listens, got)
        name, songs, kind = b["name"], b["songs"], "blend"
    else:
        name, songs, kind = got["name"], got["songs"], "playlist"
    tracks = [OnlineTrack(title=s["title"], artist=s["artist"], album=s.get("album", ""),
                          duration_ms=s.get("duration_ms", 0), source=s.get("source", ""), page_url=s.get("page_url", ""))
              for s in songs]
    return {"name": name, "cover_url": "", "tracks": _tracks(tracks), "origin": "file", "shared": kind,
            "truncated": False, "chosic_url": ""}


@_call
def share_link(name, tracks_json, description=""):
    """A sevbify://playlist link holding this playlist (only song names and their public links)."""
    from core import share_playlist as SP
    songs = [t for t in json.loads(tracks_json or "[]") if isinstance(t, dict)]
    return SP.playlist_link(name, songs, description)


@_call
def whats_new(shows_json="[]", listens_json="[]"):
    """New episodes of followed shows and new releases from artists you play (last two weeks), newest first."""
    from core import podcasts, whats_new as W
    if not _state["online_on"]:
        return []
    shows = [podcasts.Show.from_dict(d) for d in json.loads(shows_json or "[]") if isinstance(d, dict)][:30]
    listens = [x for x in json.loads(listens_json or "[]") if isinstance(x, list)][-5000:]
    items = W.gather(_net(), _state["music"], shows, listens)
    return [{"title": x["title"], "subtitle": x["subtitle"], "kind": x["kind"], "when": x["when"],
             "track": _track(x["track"])} for x in items[:60]]


@_call
def made_for_you(listens_json="[]", known_json="[]"):
    """Made for you, worked out on the phone like the PC's: daylist, Discover Weekly, Release Radar, Daily Mixes and
    mood mixes: [{"title", "subtitle", "tracks"}]. Only Deezer's public catalogue is asked (as for search)."""
    from core import discovery
    try:
        raw = json.loads(listens_json or "[]")
    except ValueError:
        raw = []
    listens = [[str(r[0]), str(r[1]), int(r[2])] for r in raw
               if isinstance(r, list) and len(r) >= 3 and isinstance(r[2], (int, float)) and r[0] and r[1]][-5000:]
    if len(listens) < 5:
        return []
    try:
        known = {(discovery._norm(a), discovery._norm(t)) for a, t in json.loads(known_json or "[]")[:20000]}
    except (ValueError, TypeError):
        known = set()
    music = _state["music"]
    out = []

    def add(title, subtitle, tracks):
        if tracks:
            out.append({"title": title, "subtitle": subtitle, "tracks": _tracks(tracks)})
    for make in (lambda: discovery.daylist(music, listens),
                 lambda: {"title": "Discover Weekly", "subtitle": "Your weekly mixtape of fresh music",
                          "tracks": discovery.discover_weekly(music, listens, known)},
                 lambda: {"title": "Release Radar", "subtitle": "New music from artists you listen to",
                          "tracks": discovery.release_radar(music, listens)}):
        try:
            m = make()
            if m:
                add(m["title"], m["subtitle"], m["tracks"])
        except Exception:
            pass
    try:
        for m in discovery.daily_mixes(music, listens):
            add(m["title"], m["subtitle"], m["tracks"])
    except Exception:
        pass
    for mood, _label in discovery.MOODS[:3]:
        try:
            m = discovery.mood_mix(music, mood, listens)
            if m:
                add(m["title"], m["subtitle"], m["tracks"])
        except Exception:
            pass
    return out


@_call
def match_keys(pairs_json="[]"):
    """The matching key of each [artist, title] (core/online/models.local_key), so a song on the phone and the same
    song imported from a link are known to be one song, exactly as on the computer."""
    from core.online.models import local_key
    pairs = json.loads(pairs_json or "[]")
    if not isinstance(pairs, list):
        raise ValueError("a list of [artist, title]")
    return [local_key(str(p[0])[:300], str(p[1])[:400]) if isinstance(p, list) and len(p) >= 2 else ""
            for p in pairs[:50000]]


@_call
def wrapped(listens_json="[]", period="This year"):
    """Your listening stats (core/wrapped.py), worked out on the phone."""
    from core import wrapped as W
    listens = [x for x in json.loads(listens_json or "[]") if isinstance(x, list)][-5000:]
    st = W.stats(listens, period if period in W.PERIODS else "This year")
    st["story"] = W.story(st)                       # the full-screen cards, the same as on the computer
    return st


@_call
def taste_link(listens_json="[]", nickname=""):
    """Blend: your top artists and songs as a link (no dates, nothing else)."""
    from core import share_playlist as SP
    listens = [x for x in json.loads(listens_json or "[]") if isinstance(x, list)][-5000:]
    return SP.taste_link(listens, nickname)


# --- your own music servers (Jellyfin, Nextcloud / WebDAV) ------------------------------------------------------
@_call
def server_add(kind, address, user, secret, folder=""):
    """Sign in. Returns the server (Jellyfin: a revocable token, not the password). The app keeps it privately."""
    from core import servers
    if kind == "jellyfin":
        return servers.jellyfin_sign_in(address, user, secret)
    return servers.webdav_connect(address, user, secret, folder)


@_call
def server_songs(server_json):
    from core import servers
    return _tracks(servers.songs(json.loads(server_json)))


@_call
def server_playable(server_json, track_json):
    """{"url", "headers"} to stream one of the server's songs (the sign-in travels only in the headers)."""
    from core import servers
    from core.online.models import OnlineTrack
    url, headers = servers.playable(json.loads(server_json), OnlineTrack.from_dict(json.loads(track_json)))
    return {"url": url, "headers": headers}


@_call
def server_download(server_json, track_json, folder):
    """Save a server song (straight from your server) into folder/<Artist>/. {"path"}."""
    from core import servers
    from core.online.models import OnlineTrack
    return {"path": servers.download(json.loads(server_json), OnlineTrack.from_dict(json.loads(track_json)), folder)}


@_call
def check_import(tracks_json):
    """Imported songs, looked up one by one: [{"status": ok / suggest / missing, "track", "suggestion" or None}].
    The app sends a few at a time to show progress."""
    from core import import_check
    from core.online.models import OnlineTrack
    tracks = [OnlineTrack.from_dict(d) for d in json.loads(tracks_json)]
    out = []
    for r in import_check.check_tracks(_state["music"], _state["net"], tracks):
        sug = r["suggestion"]
        out.append({"status": r["status"], "track": _track(r["track"]),
                    "suggestion": import_check.as_text(sug) if sug is not None else ""})
    return out


@_call
def import_file(path):
    from core import importers
    res = importers.read_playlist_file(path)
    items = []
    for kind, value in res["items"]:
        items.append({"kind": kind, "path": value} if kind == "file" else {"kind": "track", "track": _track(value)})
    return {"name": res["name"], "items": items}


# --- podcasts -----------------------------------------------------------------------------------------------
@_call
def top_shows(country="us"):
    from core import podcasts
    return [_show(s) for s in podcasts.top_shows(_net(), country)]


@_call
def podcast_categories():
    from core import podcasts
    return [{"id": i, "name": n} for i, n in podcasts.PODCAST_CATEGORIES]


@_call
def top_in_category(genre_id, country="us"):
    from core import podcasts
    return [_show(s) for s in podcasts.top_in_category(_net(), int(genre_id), country)]


@_call
def sponsor_segments(page_url):
    """Sponsor reads to skip in a YouTube episode (SponsorBlock; only a 4-character hash prefix is sent)."""
    from core import sponsorblock
    return sponsorblock.segments(_net(), page_url)


@_call
def search_podcasts(query, country="us", full=False):
    """full (the Podcasts chip): also the show's own YouTube channel when Apple doesn't have it. Otherwise (the All
    page) only shows whose name or host has the words you typed."""
    from core import podcasts
    if full:
        return [_show(s) for s in podcasts.search_with_youtube(_net(), query, 25, country)]
    return [_show(s) for s in podcasts.relevant(query, podcasts.search(_net(), query, 25, country))]


@_call
def show_link(text):
    """A pasted YouTube channel / playlist or RSS feed link, as a show to open."""
    from core import podcasts
    text = (text or "").strip()
    if podcasts.is_youtube_link(text):
        return _show(podcasts.Show(title="YouTube channel", feed_url=text, kind="youtube"))
    if text.startswith(("http://", "https://")):
        return _show(podcasts.Show(title="Podcast", feed_url=text))
    raise ValueError("Paste a YouTube channel link or a podcast feed (RSS) address.")


@_call
def fetch_show(show_json):
    from core import podcasts
    show, episodes = podcasts.fetch_show(_net(), podcasts.Show.from_dict(json.loads(show_json)))
    return {"show": _show(show), "note": podcasts.source_note(show),
            "episodes": [{"track": _track(e.track), "published": e.published, "date": e.date_text,
                          "description": e.description[:600], "guid": e.guid} for e in episodes]}


@_call
def youtube_stream(page_url, video=False):
    from core import podcasts
    url, headers = podcasts.youtube_stream(page_url, bool(video))
    return {"url": url, "headers": headers}


@_call
def canvas_source(artist, title, duration_ms=0):
    """Canvas from the song's official music video (core/canvas_loops.py): the video link and where the 8-second
    loop starts. The phone cuts and keeps the clip itself. None if the song has no music video."""
    from core import canvas_loops, downloader
    if not _state["online_on"]:
        return None
    return canvas_loops.phone_source(artist, title, downloader.engine().search_youtube_candidates,
                                     int(duration_ms or 0) / 1000)


@_call
def download_youtube(page_url, out_without_ext, quality="best"):
    from core import streamer
    os.makedirs(os.path.dirname(out_without_ext), exist_ok=True)
    try:
        return streamer.download_original_audio(page_url, out_without_ext, quality=quality)
    finally:
        streamer.cleanup_leftovers(out_without_ext)


@_call
def youtube_video(page_url, quality="auto"):
    """Video + audio links for watching a video podcast at the chosen quality (Settings)."""
    from core import podcasts, quality as q
    return podcasts.youtube_video_streams(page_url, q.video_height(quality))


@_call
def youtube_episode_for(show_title, episode_title, duration_ms=0, channel_url=""):
    """{"url": the YouTube video of a podcast episode ("" if there isn't one), "note": why/what was found}."""
    from core import podcasts
    r = podcasts.find_youtube_episode_info(show_title, episode_title, int(duration_ms or 0), channel_url=channel_url)
    return {"url": r["url"], "note": r["note"], "channel": r["channel"], "channel_url": r["channel_url"]}


@_call
def youtube_channel_for(title, author="", episode_title="", known_url="", known_name="", episode_titles_json=""):
    """A podcast's own YouTube channel (its video version), or None. `known_url` is a channel already found for this
    show (from one of its episodes' videos): used as it is, no search. Otherwise the episode titles let it find the
    channel by the show's episodes when no channel is named like the show."""
    from core import podcasts
    if known_url:
        known = podcasts.channel_show(known_url, known_name)
        if known:
            return _show(known)
    try:
        titles = [t for t in json.loads(episode_titles_json) if isinstance(t, str)] if episode_titles_json else []
    except ValueError:
        titles = []
    show = podcasts.find_youtube_channel(title, author, episode_title=episode_title, episode_titles=titles)
    return _show(show) if show else None


# --- audiobooks ---------------------------------------------------------------------------------------------
@_call
def books(kind="popular", query=""):
    from core import audiobooks
    fn = {"popular": lambda: audiobooks.popular(_net()), "newest": lambda: audiobooks.newest(_net()),
          "search": lambda: audiobooks.search(_net(), query),
          "category": lambda: audiobooks.in_category(_net(), query)}[kind]
    return [_book(b) for b in fn()]


@_call
def book_chapters(book_json, quality="standard"):
    from core import audiobooks
    book = audiobooks.Book.from_dict(json.loads(book_json))
    _book_details, tracks = audiobooks.chapters(_net(), book, quality)     # (book, [chapters])
    return _tracks(tracks)


# --- updates ------------------------------------------------------------------------------------------------
@_call
def check_updates(current, plat="android", fresh=False, include_pre=None):
    """Newest Sevbify for this phone: {"newer", "latest", "url" (the .apk / .ipa), "sha256", "size", "message"}.
    `fresh` skips the 6-hour cache (manual check); `include_pre` offers betas too (Settings ▸ beta updates)."""
    from core import updates
    return updates.check_app(_net(), current, plat, fresh=fresh, include_pre=include_pre)


@_call
def checked_stream(url):
    """The address the phone's player is given for a link that came from outside (a podcast episode from a feed, an
    audiobook chapter, a preview, a link from an imported file): an address on this phone (127.0.0.1) served by the
    core's relay, which fetches the sound itself with every connection and redirect checked to be on the open
    internet, and refuses anything that is a list of other addresses instead of sound (core.stream_relay). The
    player never talks to the site, so nothing the site answers can send it to a device on your own network."""
    from core import stream_relay
    from core.online import net
    via = stream_relay.checked_address(str(url or ""))
    if not via:
        raise net.OwnNetworkError("That link points to a device on your own network, so Sevbify didn't open it.")
    return {"url": via}


@_call
def update_signed(url, sha256, latest="", current=""):
    """Before the phone installs a downloaded update: is that file signed with Sevbify's own release key
    (core/update_sign.py, the same check the computer app makes)? {"ok": True} or {"ok": False, "reason"}.
    GitHub's checksum alone only shows the download isn't damaged; this shows Sevbify's release build made it."""
    import urllib.request
    from core import update_sign

    def fetch(link):
        if not link.startswith("https://github.com/Obamna1234/Sevbify/releases/download/"):
            raise ValueError("not a Sevbify release file")
        req = urllib.request.Request(link, headers={"User-Agent": "Sevbify"})
        with urllib.request.urlopen(req, timeout=30) as r:
            return r.read(update_sign.MAX_SIGNATURES_BYTES + 1)
    from core import app_update
    try:
        tag = update_sign.check_download(str(url), str(sha256), fetch)
        # The signature shows Sevbify made the file, not that it is the release on offer: an old signed app under
        # a new release's name is refused here (the file's own tag must be the one offered, and newer than this app).
        if not latest or not current or tag.lstrip("vV") != str(latest).lstrip("vV"):
            return {"ok": False, "reason": "That download isn't the version that was offered, so it wasn't installed."}
        app_update.refuse_older(tag, str(current))
    except (update_sign.SignatureError, app_update.UpdateError) as e:
        return {"ok": False, "reason": str(e)}
    return {"ok": True}


@_call
def lyrics(artist, title, album="", duration_ms=0):
    """Lyrics for a song from LRCLIB ({"lines": [[ms, text]], "plain", "source", "synced"}), or None."""
    from core import lyrics as L
    net = _net() if _state["online_on"] else None
    got = L.find(net, artist, title, album or "", int(duration_ms or 0))
    return got.to_dict() if got else None


@_call
def share_links(artist, title, page_url="", duration_ms=0):
    """Spotify / YouTube / song.link links for sharing a song (looked up only when you press Share)."""
    from core import share, streamer
    if not _state["online_on"]:
        return dict(share.search_links(artist, title), songlink="", exact={"spotify": False, "youtube": False})
    # song.link first; YouTube is only searched when that didn't give a YouTube link (less sent to YouTube).
    yt = streamer.youtube_page(artist, title, int(duration_ms or 0), search=False)
    res = share.links(_net(), artist, title, page_url or "", yt)
    if not res["exact"].get("youtube"):
        yt = streamer.youtube_page(artist, title, int(duration_ms or 0), search=True)
        if yt:
            res = share.links(_net(), artist, title, page_url or "", yt)
    return res


@_call
def support_links(artist, title, page_url="", source=""):
    """Where to buy this music straight from the artist (core/support.py): the song's own Bandcamp page, then the
    artist's own links from MusicBrainz. https only; [] when none can be trusted (never guessed)."""
    from core import support, streamer
    if not _state["online_on"]:
        return []
    page = page_url or ""
    if "bandcamp.com" not in page:
        page = streamer.remembered_page(artist, title, "Bandcamp") or page
    return support.for_song(_net(), artist, title, page, source)


@_call
def show_support_links(show_json):
    """A podcast's own support links (its <podcast:funding> link and website), https only. Nothing is fetched."""
    from core import podcasts, support
    return support.for_show(podcasts.Show.from_dict(json.loads(show_json)))


@_call
def update_ytdlp():
    """Fetch the newest official yt-dlp (checksum-checked); it's used from the next start."""
    from core import updates
    changed, message = updates.update_ytdlp()
    return {"changed": changed, "message": message}


@_call
def engine_fix_result():
    """After a failure that started a lookup for a newer yt-dlp: {"title", "text", "offer", "fixed", "source"}
    once it's done (waits up to 2 minutes), or None. Nothing is downloaded until engine_fix_download()."""
    from core import engine_fix
    return engine_fix.wait(120)


@_call
def engine_fix_download(source):
    """You said yes to the offered fix: download the newer yt-dlp (checksum-checked) and say what happened."""
    from core import engine_fix
    return engine_fix.download(str(source)[:40])


@_call
def ytdlp_info():
    from core import downloader
    e = downloader.engine()
    return {"version": e.ytdlp_version(), "age_days": e.ytdlp_age_days(), "updated_copy": bool(e.YTDLP_ACTIVE)}


@_call
def image(url):
    """Local file for a picture (downloaded once, then from the cache)."""
    return _net().cached_image(url) or _net().get_image(url) or ""


# --- Flow: a playlist in a nice listening order (core/flow_order.py, the same as the computer) ----------------------
def _flow_store():
    from core import flow_order
    st = _state.get("flow_store")
    if st is None:
        st = flow_order.FeatureStore(os.path.join(os.environ.get("SEVBIFY_DATA_DIR", "."), "flow_features.json"))
        _state["flow_store"] = st
    return st


@_call
def flow_features(tracks_json):
    """Each song's feel ({"energy", "family", "genre", "bpm", "known"}), for a few songs at a time so the app
    can show progress. Remembered between runs (flow_features.json), so the next Flow is instant."""
    from core import flow_order
    tracks = [t for t in json.loads(tracks_json or "[]") if isinstance(t, dict)][:200]
    online = bool(_state["online_on"]) and _state["music"] is not None
    deezer = _state["music"].deezer if online else None
    store = _flow_store()
    return flow_order.features_many(tracks, deezer, store, online)     # a few songs at a time


@_call
def flow_preview(deezer_id):
    """A song's fresh 30-second preview link (Sort by energy measures its sound), or ""."""
    from core import flow_order
    if not (_state["online_on"] and _state["music"] is not None):
        return ""
    return flow_order.preview_url(_state["music"].deezer, str(deezer_id)[:20])


@_call
def flow_measure(track_json, feat_json, pcm_path=""):
    """The song's details with its measured sound. pcm_path: the start of its preview decoded by the phone to
    16-bit mono samples at 22050 Hz (deleted afterwards); "" when it couldn't be fetched (not asked again)."""
    from core import audio_energy, flow_order
    analysis = None
    if pcm_path:
        path = os.path.realpath(str(pcm_path))
        name = os.path.basename(path)
        folder = os.path.basename(os.path.dirname(path))
        # Only the app's own sample files (<cache>/energy/energy-….pcm): anything else is neither read nor deleted.
        if not (name.startswith("energy-") and name.endswith(".pcm") and folder == "energy"
                and os.path.dirname(os.path.dirname(path)) == _state.get("app_cache")):
            raise ValueError("not a Sort by energy sample")
        try:
            if os.path.getsize(path) <= 4_000_000:
                with open(path, "rb") as f:
                    analysis = audio_energy.analyse(f.read())
        finally:
            try:
                os.remove(path)                       # always, even if the song's details below are wrong
            except OSError:
                pass
    t = json.loads(track_json or "{}")
    feat = json.loads(feat_json or "{}")
    if not isinstance(t, dict) or not flow_order.valid(feat):
        raise ValueError("Sort by energy needs the song's details")
    store = _flow_store()
    out = flow_order.measured(t, feat, analysis, store)
    store.save()
    return out


@_call
def flow_order(tracks_json, feats_json, mode="smooth", artists_apart=True, start="calm"):
    """The new order (indexes into the songs) plus a short description for the new playlist."""
    from core import flow_order as fo
    tracks = [t if isinstance(t, dict) else {} for t in json.loads(tracks_json or "[]")]
    feats = json.loads(feats_json or "[]")
    if mode not in fo.MODES or not isinstance(feats, list):
        raise ValueError("Sort by energy needs every song's details")
    # (fo.order checks every song's details and the playlist size)
    order = fo.order(tracks, feats, mode, bool(artists_apart), "energetic" if start == "energetic" else "calm")
    return {"order": order, "summary": fo.summary(feats, order), "mode_name": fo.MODE_NAMES[mode]}
