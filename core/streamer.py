"""Find a full-length stream for a song you don't have yet, with SEVBY's matching (no UI code).

Used when an online song (from Search or Radio) is played and Settings -> "Songs you don't have" is set to
"Full song": look on Bandcamp first, then YouTube (the same choice SEVBY makes when downloading), pick the
best match using the song's real length, and ask yt-dlp for a direct audio link that VLC can play. Nothing is
saved; the song stays "not downloaded" until you download it.

Streaming YouTube audio this way skips YouTube's own player (and its ads), which goes against YouTube's terms
of service, like downloading does. Sevbify shows this once, the first time, and the user decides.
"""
import json
import re
import os
import threading
import time
import urllib.parse

from core import downloader

CACHE_SECONDS = 30 * 60          # direct links from YouTube expire after a few hours; stay well inside that
_cache = {}
_pages = {}                      # song -> the page it was found on (kept all session: finding it again skips the searches)
_inflight = {}                   # song -> a lookup already running (a second ask waits for it instead of repeating it)
_lock = threading.Lock()
_store_path = ""                 # where the found pages are kept between runs (set by the phone app)
_MAX_PAGES = 1500
_PAGE_HOSTS = ("youtube.com", "youtu.be", "bandcamp.com", "soundcloud.com")
SOURCE_NAMES = ("Bandcamp", "YouTube", "SoundCloud")


def _page_ok(name, page):
    """A remembered page is only trusted when it is an https page on YouTube, Bandcamp or SoundCloud (the file is
    on disk)."""
    if name not in SOURCE_NAMES or not isinstance(page, str):
        return False
    try:
        u = urllib.parse.urlparse(page)
    except ValueError:
        return False
    host = (u.hostname or "").lower()
    if name == "SoundCloud" and not is_soundcloud_track(page):
        return False                               # one track only, never a profile or a set
    return u.scheme == "https" and any(host == h or host.endswith("." + h) for h in _PAGE_HOSTS)


def set_page_store(path):
    """Keep where each song was found (not the links: they expire) in `path`, so a song played before skips the
    searches even after the app was closed. Loads what is there."""
    global _store_path
    _store_path = path
    _load_allowed()
    try:
        with open(path, encoding="utf-8") as f:
            rows = json.load(f)
    except (OSError, ValueError):
        return
    with _lock:
        for row in (rows if isinstance(rows, list) else [])[-_MAX_PAGES:]:
            if (isinstance(row, list) and len(row) == 4 and all(isinstance(x, str) for x in row)
                    and row[1] in (downloader.SOURCE_BOTH, downloader.SOURCE_BANDCAMP, downloader.SOURCE_YOUTUBE)
                    and _page_ok(row[2], row[3])):
                _pages[(row[0], row[1])] = (row[2], row[3])


private = False                  # Private session: nothing new is written to the page store


def _save_pages():
    if not _store_path or private:
        return
    with _lock:
        rows = [[k[0], k[1], v[0], v[1]] for k, v in list(_pages.items())[-_MAX_PAGES:]]
    tmp = _store_path + ".tmp"
    try:
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(rows, f)
        os.replace(tmp, _store_path)
    except OSError:
        pass


class NoFullSong(Exception):
    """No full-length version could be found (the preview is used instead)."""


def _pick_youtube(e, line, duration_s):
    meta = dict(e.meta_for(line))
    if duration_s:
        meta["duration"] = duration_s
    ranked = e.rank_youtube_results(e.search_youtube_candidates(line, 8), line, meta)
    # Same rule as the downloader: the video title must contain most of the song title's words. Words are compared
    # in one plain spelling (core/online/translit.py), so a song the catalogue lists as "Kукушка" (a Latin K) or
    # "Gruppa krovi" still matches the video named «Кукушка» / «Группа крови».
    from core.online import translit
    words = set(translit.words(meta.get("title") or e._split_query(line)[1]))
    if words:
        ranked = [(sc, en) for sc, en in ranked
                  if len(words & set(translit.words(en.get("title") or ""))) / len(words) >= 0.5]
    if duration_s:      # a whole album, a mix or a clip is not this song: its length must be in the same region
        ranked = [(sc, en) for sc, en in ranked if not wrong_length(en.get("duration"), duration_s)]
    if not ranked:
        return None
    entry = ranked[0][1]
    url = entry.get("url") or ""
    return url if url.startswith("http") else f"https://www.youtube.com/watch?v={entry.get('id')}"


def wrong_length(found_s, want_s):
    """Is a video this long plainly not the song? (An hour-long "full album" for a four-minute song, or a
    30-second clip.) Videos often have an intro or outro, so the rule is loose; an unknown length is let through."""
    try:
        found_s, want_s = float(found_s or 0), float(want_s or 0)
    except (TypeError, ValueError):
        return False
    if found_s <= 0 or want_s <= 0:
        return False
    return found_s > 2 * want_s + 60 or found_s < 0.5 * want_s


DESKTOP_FALLBACK_CLIENTS = ("tv", "web_safari", "mweb", "android_vr")
def is_soundcloud_track(url):
    try:
        u = urllib.parse.urlparse(url)
    except ValueError:
        return False
    host = (u.hostname or "").lower()
    parts = [x for x in u.path.split("/") if x]
    return u.scheme == "https" and host in ("soundcloud.com", "www.soundcloud.com", "m.soundcloud.com") \
        and len(parts) == 2 and parts[1] not in ("sets", "albums", "tracks", "reposts", "likes")


def _sc_search(e, query, n):
    """SoundCloud's search through yt-dlp: {"entries": [...]} (tests replace this: no real network)."""
    if e.yt_dlp is None:
        return {}
    opts = {"quiet": True, "no_warnings": True, "logger": e._QuietLogger(), "extract_flat": True,
            "skip_download": True, "socket_timeout": 15, "allowed_extractors": ["soundcloud", "soundcloud:.*"]}
    with e.yt_dlp.YoutubeDL(opts) as ydl:
        return ydl.extract_info(f"scsearch{int(n)}:{query}", download=False) or {}


def _pick_soundcloud(e, line, duration_s):
    """SoundCloud: lots of music that's on neither Bandcamp nor YouTube (or not in the catalogue at all). Same
    rule as YouTube: the title must have most of the song title's words; and the length must be close when it is
    known, so a 30-second preview, a DJ mix or a different version isn't picked."""
    info = _sc_search(e, line, 8)
    artist, title = e._split_query(line)
    want = set(e._words(title or line))
    who = set(e._words(artist or ""))
    best, best_score = None, 0.0
    for entry in info.get("entries") or []:
        url = entry.get("webpage_url") or entry.get("url") or ""   # the search gives api links in "url"
        if not is_soundcloud_track(url):
            continue
        name = entry.get("title") or ""
        got = set(e._words(name))
        uploader = set(e._words(entry.get("uploader") or ""))
        if want and len(want & got) / len(want) < 0.6:
            continue
        if who and not who & (got | uploader):
            continue                                   # someone else's song with a similar name
        secs = entry.get("duration") or 0
        if duration_s and secs and abs(secs - duration_s) > max(12, 0.12 * duration_s):
            continue
        score = (len(want & got) / max(1, len(want))) + (0.5 if who and (who & (got | uploader)) else 0)
        if score > best_score:
            best, best_score = url, score
    return best


_preferred_attempt = 0           # which of the attempts below worked last time (tried first from then on)


def _attempts(e):
    """The yt-dlp settings to try for a link, fastest first. On the phones yt-dlp is told to ask several YouTube
    clients, one after the other, which is slow; a single fast client usually works, so those go first and the
    full list is the fallback. Desktop (no override) has just the one attempt."""
    base = dict(e.yt_extractor_args() or {})
    clients = list((base.get("youtube") or {}).get("player_client") or [])
    if not clients:
        # Desktop: yt-dlp's own choice first. Its link is checked before the player gets it; if YouTube refuses
        # it (seen on Windows: every first try ended at once and the song had to be saved to a file first), the
        # next client is asked instead of retrying the same kind of link.
        return [base] + [{"youtube": {"player_client": [c]}} for c in DESKTOP_FALLBACK_CLIENTS]
    # "ios" is asked alone too: on a phone where the first three were refused (seen on mobile data: each song then
    # took 10 to 18 seconds, because the full list below asks five clients one after the other), the one client
    # that works is found once, remembered (also for the next start), and asked alone from then on.
    fast = [{"youtube": {**base["youtube"], "player_client": [c]}} for c in FAST_PHONE_CLIENTS if c in clients]
    return fast + [base]


FAST_PHONE_CLIENTS = ("android_vr", "tv", "mweb", "ios")


def _client_file():
    return os.path.join(os.path.dirname(_store_path), "youtube_client.json") if _store_path else ""


def _load_preferred(e):
    """Start with the YouTube client that worked last time the app ran (a name, checked against today's list)."""
    global _preferred_attempt, _preferred_loaded
    if _preferred_loaded or not _client_file():
        return
    _preferred_loaded = True
    try:
        with open(_client_file(), encoding="utf-8") as f:
            name = json.load(f).get("client")
    except (OSError, ValueError, AttributeError):
        return
    names = [_client_name(a) for a in _attempts(e)]
    if isinstance(name, str) and name in names:
        _preferred_attempt = names.index(name)


def _save_preferred(name):
    if not _client_file() or private:
        return
    try:
        with open(_client_file() + ".tmp", "w", encoding="utf-8") as f:
            json.dump({"client": name}, f)
        os.replace(_client_file() + ".tmp", _client_file())
    except OSError:
        pass


_preferred_loaded = False


def url_works(url, headers=None, timeout=8):
    """Does this audio link actually give out data? A YouTube link can be extracted without trouble and still be
    refused (HTTP 403) when the player asks for it, depending on which YouTube client produced it. This asks for
    the first two bytes. False only when the server clearly refuses; if the check itself can't be done (no
    answer, odd reply) it says True and lets the player try."""
    import urllib.error
    import urllib.request
    if not str(url).startswith("https://"):
        return True
    e = downloader.engine() if downloader._engine is not None else None
    if e is not None and getattr(e, "yt_dlp", None) is not None:
        # Ask the way yt-dlp's downloads do (YouTube refused plain Python requests for links that downloaded
        # fine, so the check said "refused" for every YouTube client and the lookup took 15 s).
        try:
            from yt_dlp.networking import Request
            with e.yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "logger": e._QuietLogger(),
                                     "socket_timeout": timeout}) as ydl:
                with ydl.urlopen(Request(url, headers={**(headers or {}), "Range": "bytes=0-1"})) as r:
                    r.read(2)
                    return (getattr(r, "status", 200) or 200) < 400
        except Exception as exc:
            code = getattr(exc, "status", None) or getattr(getattr(exc, "response", None), "status", None)
            return not (isinstance(code, int) and code in (400, 401, 403, 404, 410))
    try:
        req = urllib.request.Request(url, headers={**(headers or {}), "Range": "bytes=0-1"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            r.read(2)
            return r.status < 400
    except urllib.error.HTTPError as exc:
        return exc.code not in (400, 401, 403, 404, 410)
    except Exception:
        return True


def _client_name(attempt):
    return "/".join((attempt.get("youtube") or {}).get("player_client") or ["default"])


def _note(text):
    try:
        from core import activity_log
        activity_log.log("stream", text)
    except Exception:
        pass


def link_failed(url):
    """The player was refused this link: forget it, and start the next lookups with the next YouTube client."""
    global _preferred_attempt
    with _lock:
        for k in [k for k, v in _cache.items() if v[1].get("url") == url]:
            _cache.pop(k, None)
    n = len(_attempts(downloader.engine()))
    _preferred_attempt = (_preferred_attempt + 1) % max(n, 1)
    return True


BANDCAMP_PAUSE_S = 30 * 60
_bandcamp_paused_until = 0.0


def bandcamp_refused(exc):
    """Bandcamp asked this connection to prove it's a browser (a "client challenge"): it will ask again for every song
    for a while, so Bandcamp is skipped for half an hour and songs come straight from YouTube (no wait per song)."""
    global _bandcamp_paused_until
    text = str(exc).lower()
    if "challenge" in text or "prove it's a browser" in text or "http error 403" in text:
        if time.time() >= _bandcamp_paused_until:
            _note("Bandcamp is refusing this connection for now: songs come from YouTube for the next 30 minutes")
        _bandcamp_paused_until = time.time() + BANDCAMP_PAUSE_S
        return True
    return False


def bandcamp_paused():
    return time.time() < _bandcamp_paused_until


def _extract(e, page):
    """Direct audio link (+ the HTTP headers it needs) for a Bandcamp or YouTube page, without downloading."""
    global _preferred_attempt
    from core import bandcamp
    if bandcamp.is_track_page(page):
        try:
            return bandcamp.stream(page)          # Bandcamp's own player link (yt-dlp's reader needs curl_cffi now)
        except Exception as exc:
            if bandcamp_refused(exc):
                raise NoFullSong("Bandcamp refused this connection for now") from exc
            # page changed: try yt-dlp below
    if e.yt_dlp is None:
        raise NoFullSong("yt-dlp is not installed")
    attempts = _attempts(e)
    _load_preferred(e)
    youtube_page = not ("bandcamp.com" in page or "soundcloud.com" in page)
    if not youtube_page:
        attempts = attempts[:1]           # the YouTube player clients mean nothing to Bandcamp / SoundCloud: ask once
    start = _preferred_attempt if youtube_page else 0
    order = list(range(start, len(attempts))) + list(range(0, min(start, len(attempts))))
    last = None
    for i in order:
        fmt = __import__("core.quality", fromlist=["x"]).STREAM_AUDIO_FORMAT
        if is_soundcloud_track(page):      # a plain MP3 when SoundCloud has one (every player can stream it), else HLS
            fmt = "bestaudio[protocol^=http][protocol!*=m3u8]/" + fmt
        opts = {"quiet": True, "no_warnings": True, "logger": e._QuietLogger(), "noplaylist": True,
                "format": fmt,
                "socket_timeout": 15 if len(attempts) > 1 else 20,
                "skip_download": True, "allowed_extractors": e.SONG_EXTRACTORS, "extractor_args": attempts[i]}
        try:
            with e.yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(page, download=False)
            url = (info or {}).get("url")
            if not url:
                raise NoFullSong("no playable audio link")
            if is_soundcloud_track(page) and ("preview" in str(info.get("format_id", "")).lower()
                                             or 0 < (info.get("duration") or 0) <= 35):
                raise NoFullSong("SoundCloud only has a 30-second preview of this one (Go+)")
            headers = dict(info.get("http_headers") or {})
            if i != order[-1] and not url_works(url, headers):       # refused: this client's links don't play, try the next
                raise NoFullSong("the link was refused")
        except Exception as exc:
            last = exc
            site = "Bandcamp" if "bandcamp.com" in page else "SoundCloud" if "soundcloud.com" in page else "YouTube"
            _note(f"{site} link {_client_name(attempts[i]) if youtube_page else ''}: {str(exc)[:160]}".replace(" :", ":"))
            if site == "Bandcamp" and bandcamp_refused(exc):
                break
            continue
        if youtube_page:
            if i != _preferred_attempt or last is not None:
                # Which way in worked, and which of YouTube's clients the link is from (the "c=" in the link): the
                # debug log then says why songs start quickly or slowly on this connection.
                made_by = re.search(r"[?&]c=([A-Za-z0-9_]{2,24})", url)
                _note(f"YouTube link {_client_name(attempts[i])}: ok" + (f" (from {made_by.group(1)})" if made_by else ""))
                _save_preferred(_client_name(attempts[i]))
            _preferred_attempt = i
        return url, headers, info.get("duration") or 0
    raise last if last else NoFullSong("no playable audio link")


def find_full_song(artist, title, duration_ms=0, source=downloader.SOURCE_BOTH, extract=None, page_hint=""):
    """Return {"url", "headers", "page", "source", "duration_ms", "timings"} for a full-length stream, or raise
    NoFullSong. `timings` says where the seconds went (for the Playback status log). The same song asked for twice
    at once (a prefetch and a tap) is looked up once."""
    if page_hint and is_soundcloud_track(page_hint) and page_allowed(page_hint) and source != downloader.SOURCE_BANDCAMP:
        own = _from_own_page(page_hint, duration_ms, extract or (lambda page: _extract(downloader.engine(), page)))
        if own is not None:
            return own
    line = downloader.song_line(artist, title)
    key = (line.casefold(), source)
    with _lock:
        hit = _cache.get(key)
        if hit and time.time() - hit[0] < CACHE_SECONDS:
            return dict(hit[1])
        slot = _inflight.get(key)
        owner = slot is None
        if owner:
            slot = _inflight[key] = {"event": threading.Event(), "result": None, "error": None}
    if not owner:
        slot["event"].wait(180)
        if slot["error"] is not None:
            raise slot["error"]
        if slot["result"] is not None:
            return dict(slot["result"])
        raise NoFullSong("the lookup took too long")
    try:
        result = _find(line, key, duration_ms, source, extract)
        slot["result"] = result
        return dict(result)
    except Exception as exc:
        slot["error"] = exc
        raise
    finally:
        slot["event"].set()
        with _lock:
            _inflight.pop(key, None)


def _find(line, key, duration_ms, source, extract):
    t0 = time.time()
    timings = {}
    e = downloader.engine()
    extract = extract or (lambda page: _extract(e, page))
    found = {}
    search_errors = {}                  # why a search came back empty (kept for the message, e.g. "not a bot")

    def bandcamp():
        t = time.time()
        try:
            bc = e.search_bandcamp(line)
        except Exception as exc:
            bc = {}
            search_errors["Bandcamp"] = str(exc)[:300]
        found["bc"] = bc if (bc or {}).get("found") and bc.get("url") else None
        if not found["bc"] and (bc or {}).get("error"):
            search_errors["Bandcamp"] = str(bc["error"])[:300]          # refused / failed, not "not there"
        if not found["bc"] and "Bandcamp" in search_errors:
            bandcamp_refused(search_errors["Bandcamp"])
        timings["bandcamp"] = round(time.time() - t, 1)

    def youtube():
        t = time.time()
        try:
            found["yt"] = _pick_youtube(e, line, int((duration_ms or 0) / 1000))
        except Exception as exc:
            found["yt"] = None
            search_errors["YouTube"] = str(exc)[:300]
        timings["youtube_search"] = round(time.time() - t, 1)

    def soundcloud():
        t = time.time()
        try:
            found["sc"] = _pick_soundcloud(e, line, int((duration_ms or 0) / 1000))
        except Exception as exc:
            found["sc"] = None
            search_errors["SoundCloud"] = str(exc)[:300]
        timings["soundcloud"] = round(time.time() - t, 1)

    def candidates():
        """(name, page) to try, in order; the searches run at the same time and YouTube is only waited for when
        Bandcamp has nothing, SoundCloud when neither has it."""
        threads = {}
        for name, fn, wanted in (("bc", bandcamp, source != downloader.SOURCE_YOUTUBE and not bandcamp_paused()),
                                 ("yt", youtube, source != downloader.SOURCE_BANDCAMP)):
            if wanted:
                threads[name] = threading.Thread(target=fn, daemon=True)
                threads[name].start()
        if "bc" in threads:
            threads["bc"].join()
            if found.get("bc"):
                yield "Bandcamp", found["bc"]["url"]
        if "yt" in threads:
            threads["yt"].join()
            if found.get("yt"):
                yield "YouTube", found["yt"]
        if source == downloader.SOURCE_BOTH:
            soundcloud()       # only asked when the others had nothing playable (one site fewer per song)
            if found.get("sc"):
                yield "SoundCloud", found["sc"]

    last = None
    known = _pages.get(key)
    tried = set()
    if known and known[0] == "Bandcamp" and bandcamp_paused() and source != downloader.SOURCE_BANDCAMP:
        known = None                                # Bandcamp is refusing for now: look on YouTube instead
    if known:                                       # found before: no searches, just a fresh link
        tried.add(known[1])
        t = time.time()
        try:
            url, headers, seconds = extract(known[1])
            if wrong_length(seconds, (duration_ms or 0) / 1000):
                raise NoFullSong("the remembered page isn't this song (wrong length)")
            timings["extract"] = round(time.time() - t, 1); timings["total"] = round(time.time() - t0, 1)
            timings["searches"] = "remembered"
            result = {"url": url, "headers": headers, "page": known[1], "source": known[0],
                      "duration_ms": int((seconds or 0) * 1000), "timings": timings}
            with _lock:
                _cache[key] = (time.time(), dict(result))
            return result
        except Exception as exc:
            last = exc
            with _lock:
                _pages.pop(key, None)
    for name, page in candidates():
        if page in tried:
            continue
        t = time.time()
        try:
            url, headers, seconds = extract(page)
        except Exception as exc:              # e.g. a Bandcamp track that isn't streamable: try YouTube
            last = exc
            search_errors[name + " link"] = str(exc)[:300]
            continue
        timings["extract"] = round(time.time() - t, 1); timings["total"] = round(time.time() - t0, 1)
        result = {"url": url, "headers": headers, "page": page, "source": name,
                  "duration_ms": int((seconds or 0) * 1000), "timings": timings,
                  "skipped": dict(search_errors)}          # why an earlier place wasn't used (for the logs)
        with _lock:
            _cache[key] = (time.time(), dict(result))
            _pages[key] = (name, page)
        _save_pages()
        return result
    if last and len(search_errors) <= 1:
        raise NoFullSong(str(last))
    why = "; ".join(f"{k} search failed: {v}" for k, v in search_errors.items())
    raise NoFullSong("not found on Bandcamp, YouTube or SoundCloud" + (f" ({why})" if why else ""))


_searched = set()        # SoundCloud pages that Sevbify's own search returned (this session)


def remember_page(artist, title, source_name, page):
    """A song picked straight from a site's own search (e.g. "On SoundCloud" in Search): play / download exactly
    that page instead of searching for the song again. Only pages Sevbify's own search found are remembered: a
    shared playlist or a Jam song names its page itself, and must never decide what a song name plays."""
    if not _page_ok(source_name, page) or page not in _searched:
        return False
    line = downloader.song_line(artist, title)
    with _lock:
        for src in (downloader.SOURCE_BOTH,):
            _pages[(line.casefold(), src)] = (source_name, page)
    _save_pages()
    return True


_allowed = {}            # SoundCloud pages of songs the user imported from SoundCloud itself, oldest first (allow_pages)
_MAX_ALLOWED = 5000
_allowed_path = ""


def set_allowed_store(path):
    """Where the list of imported SoundCloud pages is kept (the PC sets this; the phones keep it beside the page
    store). Loads what is there."""
    global _allowed_path
    _allowed_path = path
    _load_allowed()


def _allowed_file():
    if _allowed_path:
        return _allowed_path
    return os.path.join(os.path.dirname(_store_path), "soundcloud_pages.json") if _store_path else ""


def _load_allowed():
    try:
        with open(_allowed_file(), encoding="utf-8") as f:
            rows = json.load(f)
    except (OSError, ValueError):
        return
    with _lock:
        for p in (rows if isinstance(rows, list) else [])[-_MAX_ALLOWED:]:
            if isinstance(p, str) and is_soundcloud_track(p):
                _allowed[p] = True


def allow_pages(pages):
    """The user has just imported these songs from SoundCloud (they tapped Import on a playlist Sevbify itself read
    from SoundCloud): each may be played from its own page. Only the pages are kept, never "this song name plays
    that page": an upload called "Famous Artist - Famous Song" can't take over that name anywhere else."""
    fresh = [p for p in pages if isinstance(p, str) and is_soundcloud_track(p)]
    if not fresh:
        return
    with _lock:
        for p in fresh:
            _allowed.pop(p, None)
            _allowed[p] = True                      # newest last: when the list is full the oldest go
        for old in list(_allowed)[:-_MAX_ALLOWED]:
            _allowed.pop(old, None)
        rows = list(_allowed)
    if not _allowed_file() or private:
        return
    try:
        with open(_allowed_file() + ".tmp", "w", encoding="utf-8") as f:
            json.dump(rows, f)
        os.replace(_allowed_file() + ".tmp", _allowed_file())
    except OSError:
        pass


def page_allowed(page):
    """May this song be played straight from this SoundCloud page? Only when Sevbify's own search returned it this
    session, or the user imported it from SoundCloud. A page named by a shared playlist or a Jam is not."""
    with _lock:
        return page in _searched or page in _allowed


_own_page_cache = {}


def _from_own_page(page, duration_ms, extract):
    """A song imported from SoundCloud, played from its own page (an upload is often named after its uploader, so
    searching by name found the wrong thing or nothing). None when the page doesn't play or is plainly not a song
    of this length: the usual search is used then."""
    with _lock:
        hit = _own_page_cache.get(page)
        if hit and time.time() - hit[0] < CACHE_SECONDS \
                and not wrong_length(hit[1].get("duration_ms", 0) / 1000, (duration_ms or 0) / 1000):
            return dict(hit[1])
    t = time.time()
    try:
        url, headers, seconds = extract(page)
    except Exception as exc:
        _note(f"SoundCloud link: {str(exc)[:160]}")
        return None
    if wrong_length(seconds, (duration_ms or 0) / 1000):
        return None
    took = round(time.time() - t, 1)
    result = {"url": url, "headers": headers, "page": page, "source": "SoundCloud",
              "duration_ms": int((seconds or 0) * 1000), "timings": {"extract": took, "total": took, "searches": "its own page"}}
    with _lock:
        _own_page_cache[page] = (time.time(), dict(result))
    return result


def remembered_page(artist, title, source_name):
    line = downloader.song_line(artist, title)
    with _lock:
        for (key_line, _src), (name, page) in _pages.items():
            if key_line == line.casefold() and name == source_name:
                return page
    return ""


def search_soundcloud(query, limit=10):
    """Songs on SoundCloud for a search (for the "On SoundCloud" part of Search): [OnlineTrack]."""
    from core.online.models import OnlineTrack
    info = _sc_search(downloader.engine(), query, limit)
    out = []
    for entry in info.get("entries") or []:
        url = entry.get("webpage_url") or entry.get("url") or ""   # the search gives api links in "url"
        if not is_soundcloud_track(url) or not entry.get("title"):
            continue
        secs = entry.get("duration") or 0
        if 0 < secs <= 35:
            continue                                   # a preview or a jingle
        title = entry["title"]
        # SoundCloud also answers with things that only share a tag or a description with the search: for
        # "Lastochka Leningrad" it gave two podcast episodes, shown under Songs (beta.53). A result counts when its
        # name, artist or uploader has the words you typed, in any spelling. Half of them is enough for something
        # as long as a song (the uploader is often a label, and one word may be misspelled), but not for something
        # longer than 12 minutes: a podcast or a mix that happens to share one word.
        from core.online import translit
        share = translit.share_of_words(query, title, " ".join(str(a) for a in entry.get("artists") or [] if a),
                                        entry.get("uploader") or "")
        if share < 0.5 or (share < 1.0 and secs > 720):
            continue
        artist = ((entry.get("artists") or [None])[0]) or entry.get("uploader") or ""   # the label's artist name
        # Uploads are often named "Artist - Title" (or "Artist : Title") by someone else: the uploader isn't the
        # artist then (beta.47: "Abyssic Hate : Bloodletting" by "Rob_rob_" went to Rob_rob_'s page).
        m = re.match(r"^\s*(.{1,60}?)\s+[-–—:|]\s+(.+)$", title)
        if m:
            artist, title = m.group(1), m.group(2)
        thumbs = entry.get("thumbnails") or []
        cover = (thumbs[-1].get("url") if thumbs and isinstance(thumbs[-1], dict) else "") or entry.get("thumbnail") or ""
        with _lock:
            if len(_searched) > 5000:
                _searched.clear()
            _searched.add(url)
        out.append(OnlineTrack(title=title.strip(), artist=artist.strip() or "SoundCloud", duration_ms=int(secs * 1000),
                               cover_url=cover if str(cover).startswith("https://") else "", source="soundcloud",
                               page_url=url))
    return out


def _sc_api(path, query, ident="sevbify"):
    """SoundCloud's public API through yt-dlp's SoundCloud reader (it handles SoundCloud's client id).
    Tests replace this."""
    e = downloader.engine()
    if e.yt_dlp is None:
        return {}
    with e.yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "logger": e._QuietLogger(),
                             "socket_timeout": 15}) as ydl:
        ie = ydl.get_info_extractor("SoundcloudSearch")
        ie.initialize()
        return ie._call_api(ie._API_V2_BASE + path, ident, query=query, headers=ie._HEADERS) or {}


def _artwork(url, size="t500x500"):
    url = url or ""
    return re.sub(r"-(large|t\d+x\d+|crop|original)\.(jpg|png)$", rf"-{size}.\2", url) if url.startswith("https://") else ""


def soundcloud_albums(artist, limit=12):
    """The artist's albums and EPs on SoundCloud, like a Spotify discography: [{"title", "url", "cover", "year",
    "count", "kind"}]. Only ones credited to this artist (the label's artist name, the uploader, or a title like
    "Artist - Album"), each with its own cover; the same album uploaded twice is listed once."""
    words = lambda t: re.findall(r"\w+", (t or "").casefold())
    want = words(artist)
    data = _sc_api("search/albums", {"q": artist, "limit": max(limit * 2, 20)})
    out, seen = [], set()
    for item in (data or {}).get("collection") or []:
        url = item.get("permalink_url") or ""
        title = item.get("title") or ""
        pub = item.get("publisher_metadata") or {}
        user = (item.get("user") or {}).get("username") or ""
        m = re.match(r"^\s*(.{1,60}?)\s+[-–—:|]\s+(.+)$", title)
        credited = pub.get("artist") or (m.group(1) if m else "") or user
        if words(credited) != want or not url.startswith("https://soundcloud.com/") or "/sets/" not in url:
            continue
        name = m.group(2) if m and words(m.group(1)) == want else title
        key = tuple(words(name))
        if key in seen:
            continue
        seen.add(key)
        kind = {"album": "Album", "ep": "EP", "single": "Single", "compilation": "Compilation"}.get(
            (item.get("set_type") or "").lower(), "Album")
        out.append({"title": name, "url": url, "cover": _artwork(item.get("artwork_url")),
                    "year": (item.get("release_date") or item.get("display_date") or item.get("created_at") or "")[:4],
                    "count": int(item.get("track_count") or 0), "kind": kind, "artist": artist})
        if len(out) >= limit:
            break
    return out


def _sc_set(url, most=1000):
    """A SoundCloud playlist or album as SoundCloud's API gives it ("resolve"), with all its songs in order: after
    the first few, songs come only as ids, which are then asked for together. (yt-dlp's quick listing gives api
    links without the songs' pages.)"""
    data = _sc_api("resolve", {"url": url}) or {}
    if not isinstance(data, dict):
        return {}, []
    items = [t for t in (data.get("tracks") or []) if isinstance(t, dict)][:most]
    missing = [str(t.get("id")) for t in items if not t.get("permalink_url") and t.get("id")]
    if missing:
        full = {}
        for k in range(0, len(missing), 50):
            got = _sc_api("tracks", {"ids": ",".join(missing[k:k + 50])}) or []
            for t in got if isinstance(got, list) else []:
                if isinstance(t, dict):
                    full[str(t.get("id"))] = t
        items = [full.get(str(t.get("id")), t) if not t.get("permalink_url") else t for t in items]
    return data, items


def tracks_from_soundcloud(items, owner=""):
    """SoundCloud's own track records as OnlineTracks. Each song is credited to its artist (the label's artist
    name, an "Artist - Title" upload, or else the uploader) and carries its own page (see allow_pages)."""
    from core.online.models import OnlineTrack
    out = []
    for t in items:
        page, title = t.get("permalink_url") or "", (t.get("title") or "").strip()
        if not title or not is_soundcloud_track(page):
            continue
        pub = t.get("publisher_metadata") if isinstance(t.get("publisher_metadata"), dict) else {}
        user = (t.get("user") or {}).get("username") if isinstance(t.get("user"), dict) else ""
        artist = (pub.get("artist") or "").strip()
        m = re.match(r"^\s*(.{1,60}?)\s+[-–—:|]\s+(.+)$", title)
        if m and (not artist or re.findall(r"\w+", m.group(1).casefold()) == re.findall(r"\w+", artist.casefold())):
            artist, title = m.group(1).strip(), m.group(2).strip()
        out.append(OnlineTrack(title=title, artist=artist or user or owner or "SoundCloud",
                               album=(pub.get("album_title") or "").strip(), duration_ms=int(t.get("duration") or 0),
                               cover_url=_artwork(t.get("artwork_url")), source="soundcloud", page_url=page))
    return out


def soundcloud_set(url, most=1000):
    """A public SoundCloud playlist or album (soundcloud.com/<user>/sets/<name>) for importing: {"name", "cover_url",
    "owner", "tracks": [OnlineTrack]} in SoundCloud's order. Each song is credited to its artist (the label's
    artist name, an "Artist - Title" upload, or else the uploader). Nobody is signed in to."""
    if not is_soundcloud_set(url):
        return {"name": "", "cover_url": "", "owner": "", "tracks": []}
    data, items = _sc_set(url, most)
    owner = ((data.get("user") or {}).get("username") or "") if isinstance(data.get("user"), dict) else ""
    out = tracks_from_soundcloud(items, owner)
    return {"name": (data.get("title") or "").strip(), "cover_url": _artwork(data.get("artwork_url"), "t500x500"),
            "owner": owner, "tracks": out}


def soundcloud_album_tracks(album):
    """The songs of a SoundCloud album (from soundcloud_albums), in order, as OnlineTracks credited to the artist."""
    from core.online.models import OnlineTrack
    if not is_soundcloud_set(album.get("url")):
        return []
    _data, items = _sc_set(album["url"])
    out = []
    for t in items:
        url = t.get("permalink_url") or ""
        title = t.get("title") or ""
        if not title or not is_soundcloud_track(url):
            continue
        m = re.match(r"^\s*(.{1,60}?)\s+[-–—:|]\s+(.+)$", title)
        if m and re.findall(r"\w+", m.group(1).casefold()) == re.findall(r"\w+", album["artist"].casefold()):
            title = m.group(2)
        cover = _artwork(t.get("artwork_url")) or album.get("cover", "")
        out.append(OnlineTrack(title=title.strip(), artist=album["artist"], album=album["title"],
                               duration_ms=int(t.get("duration") or 0), cover_url=cover,
                               source="soundcloud", page_url=url))
    return [t for t in out if t.page_url]


def is_soundcloud_set(url):
    try:
        u = urllib.parse.urlparse(url or "")
    except ValueError:
        return False
    parts = [x for x in u.path.split("/") if x]
    return u.scheme == "https" and (u.hostname or "").lower() in ("soundcloud.com", "www.soundcloud.com",
                                                                 "m.soundcloud.com") \
        and len(parts) == 3 and parts[1] == "sets"


def youtube_page(artist, title, duration_ms=0, search=True):
    """The YouTube video matched to a song (for sharing): the one already used for streaming if there is one,
    otherwise found with the same matching (only when `search`). "" if none."""
    line = downloader.song_line(artist, title)
    with _lock:
        for (key_line, _src), (_t, res) in _cache.items():
            if key_line == line.casefold() and res.get("source") == "YouTube":
                return res.get("page", "")
    if not search:
        return ""
    try:
        e = downloader.engine()
        return _pick_youtube(e, line, int((duration_ms or 0) / 1000)) or ""
    except Exception:
        return ""


def clear_cache():
    global _preferred_attempt
    with _lock:
        _cache.clear()
        _own_page_cache.clear()
        _pages.clear()
    _preferred_attempt = 0
    if _store_path:
        try:
            os.remove(_store_path)
        except OSError:
            pass


def download_original_audio(page, out_without_ext, progress=None, quality="best"):
    """Save a Bandcamp / YouTube page's audio as it comes (m4a, webm/opus or mp3), with no conversion, so it
    works where there's no ffmpeg (the Android app). Returns the saved file's path."""
    import os
    from core import bandcamp
    if bandcamp.is_track_page(page):
        try:
            return bandcamp.download(page, out_without_ext + ".mp3") and out_without_ext + ".mp3"
        except Exception:
            pass                                  # page changed: try yt-dlp below
    e = downloader.engine()
    if e.yt_dlp is None:
        raise NoFullSong("yt-dlp is not installed")
    hooks = []
    if progress is not None:
        def hook(d):
            if d.get("status") == "downloading" and d.get("total_bytes"):
                progress(d.get("downloaded_bytes", 0) / max(1, d["total_bytes"]))
        hooks.append(hook)
    opts = {"quiet": True, "no_warnings": True, "logger": e._QuietLogger(), "noplaylist": True,
            # m4a first: every phone plays it and it carries cover art; then whatever audio there is
            "format": __import__("core.quality", fromlist=["x"]).audio_format(quality), "socket_timeout": 20,
            "outtmpl": out_without_ext.replace("%", "%%") + ".%(ext)s", "progress_hooks": hooks, "postprocessors": [],
            "allowed_extractors": e.SONG_EXTRACTORS}
    info = _download_trying_clients(e, page, opts, out_without_ext)
    path = (info or {}).get("requested_downloads", [{}])[0].get("filepath") or ""
    if not path:
        folder = os.path.dirname(out_without_ext) or "."
        base = os.path.basename(out_without_ext)
        found = [f for f in os.listdir(folder) if f.startswith(base + ".") and not f.endswith(".part")]
        path = os.path.join(folder, found[0]) if found else ""
    if not path or not os.path.exists(path):
        raise NoFullSong("the download didn't produce a file")
    return path


# Failures another YouTube client can't help with: there's no connection, or the download was cancelled.
_NO_POINT_RETRYING = ("no address associated with hostname", "name or service not known", "getaddrinfo",
                      "temporary failure in name resolution", "network is unreachable", "timed out", "cancel",
                      "no space left", "unable to rename")


def _download_trying_clients(e, page, opts, out_without_ext):
    """yt-dlp's download, asking YouTube's next client when one is refused. Streaming always did this; a download
    asked once, so a song that played fine could fail to download with "HTTP Error 403: Forbidden"."""
    global _preferred_attempt
    youtube_page = not ("bandcamp.com" in page or "soundcloud.com" in page)
    attempts = _attempts(e)
    total, start = len(attempts), 0
    if youtube_page:
        _load_preferred(e)
        start = _preferred_attempt % total
        attempts = attempts[start:] + attempts[:start]      # the client that worked last comes first
    else:
        attempts = attempts[:1]
    for n, client in enumerate(attempts):
        try:
            with e.yt_dlp.YoutubeDL({**opts, "extractor_args": client}) as ydl:
                info = ydl.extract_info(page, download=True)
            if youtube_page and n:                  # remembered, so the next song doesn't ask the refused one first
                _preferred_attempt = (start + n) % total
                _save_preferred(_client_name(client))
            return info
        except Exception as exc:
            hopeless = any(w in str(exc).lower() for w in _NO_POINT_RETRYING)
            if not youtube_page or hopeless or n == len(attempts) - 1:
                raise
            _note(f"YouTube download {_client_name(client)}: {str(exc)[:160]}")
            cleanup_leftovers(out_without_ext)          # a half file must not be continued with another format


def download_full_song(artist, title, duration_ms, out_without_ext, source=downloader.SOURCE_BOTH, progress=None,
                       quality="best", page_hint=""):
    """Find the full song (same matching as streaming) and save its original audio. Returns (path, source)."""
    found = find_full_song(artist, title, duration_ms, source, page_hint=page_hint)
    try:
        return download_original_audio(found["page"], out_without_ext, progress, quality), found["source"]
    finally:
        cleanup_leftovers(out_without_ext)


def cleanup_leftovers(out_without_ext):
    """Remove half-finished files a download left behind (.part, .ytdl, thumbnails...)."""
    import os
    folder = os.path.dirname(out_without_ext) or "."
    base = os.path.basename(out_without_ext)
    try:
        names = os.listdir(folder)
    except OSError:
        return
    for name in names:
        if name.startswith(base + ".") and name.lower().endswith((".part", ".ytdl", ".temp", ".jpg", ".jpeg",
                                                                    ".webp", ".png")):
            try:
                os.remove(os.path.join(folder, name))
            except OSError:
                pass
