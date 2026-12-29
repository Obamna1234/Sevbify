"""Streams a song's web link to the player through Sevbify, the same way Sevbify's downloads fetch it.

Seen on a home connection on Windows (beta.47 log): YouTube refused the song links when the player (VLC) or a
plain Python request asked for them, while the very same link downloaded fine through yt-dlp, so every song
had to be saved to a file before it could start (16-20 s). yt-dlp's own networking is what YouTube accepts, so
the player is given a 127.0.0.1 address instead, and this relay fetches the audio through yt-dlp, piece by
piece as the player asks (seeking works: the player's Range requests are passed on).

Only this computer can reach the relay (127.0.0.1, random port), every address carries a random secret, and
only https links on the song sites' own servers are relayed that way.

Podcast episodes go through it too (checked_address), for another reason: their links come from feeds anyone can
write, and a player follows whatever such a link answers. Through the relay, Sevbify's guarded networking does the
fetching, so a link can never make the player contact a device on your own network.
"""
import http.server
import secrets
import shutil
import threading
import time
import urllib.parse

_lock = threading.Lock()
_server = None
_secret = secrets.token_hex(16)
_links = {}              # id -> (url, headers)
ALLOWED_HOSTS = ("googlevideo.com", "sndcdn.com", "soundcloud.cloud", "bcbits.com", "youtube.com")


def allowed(url):
    try:
        u = urllib.parse.urlsplit(url)
    except ValueError:
        return False
    host = (u.hostname or "").lower()
    return u.scheme == "https" and any(host == h or host.endswith("." + h) for h in ALLOWED_HOSTS)


def _open(url, headers):
    """The response, fetched with yt-dlp's networking (what its downloads use)."""
    from core import downloader
    e = downloader.engine()
    if e.yt_dlp is None:
        import urllib.request
        return urllib.request.urlopen(urllib.request.Request(url, headers=headers), timeout=30)
    from yt_dlp.networking import Request
    ydl = e.yt_dlp.YoutubeDL({"quiet": True, "no_warnings": True, "logger": e._QuietLogger(), "socket_timeout": 30})
    return ydl.urlopen(Request(url, headers=headers))


def _open_checked(url, headers):
    """A link from outside (a podcast episode): fetched by Sevbify's own guarded networking, where the address
    connected to and every redirect must be on the open internet. The player never talks to the site itself, so
    nothing the site answers can send the player to a device at home."""
    from core.online import net
    return net.open_outside(url, headers)


LIST_TYPES = ("mpegurl", "x-scpls", "pls+xml", "+xml", "x-ms-asx", "x-ms-wax", "x-ms-wvx", "x-ms-wpl", "smil", "x-cue",
              "application/sdp", "application/xml", "text/xml", "text/html", "quicktimeplayer", "realaudio-plugin")
_verified = set()         # ids of checked links whose beginning was seen to be sound
_refused = set()          # ids of checked links that were cut off or refused for what they contain: never served again


def _range_start(value):
    """Where a "Range: bytes=N-..." asks to begin (0 if there is none, None if it can't be read)."""
    if not value:
        return 0
    text = value.strip().lower()
    if not text.startswith("bytes="):
        return None
    first = text[6:].split(",")[0].strip()
    if first.startswith("-"):
        return -1                                   # "the last N bytes": not the beginning
    try:
        return int(first.split("-")[0])
    except ValueError:
        return None


def _body_start(status, hdrs):
    """Where the body the site sent begins in the file (0 for a whole answer, N for "bytes N-..."), or None."""
    if status != 206:
        return 0
    text = (hdrs.get("Content-Range") or "").strip().lower()
    if not text.startswith("bytes "):
        return None
    try:
        return int(text[6:].split("-")[0])
    except ValueError:
        return None


def _read_head(resp):
    """The beginning of an answer: as much as is needed to judge whether it is sound (see core.soundcheck)."""
    from core import soundcheck
    head = b""
    want = 64 * 1024
    while len(head) < want:
        try:
            more = resp.read(want - len(head))
        except Exception:
            break
        if not more:
            break
        head += more
        want = max(want, min(soundcheck.needed(head), soundcheck.MAX_TAG + soundcheck.HEAD_AFTER_TAG))
        if len(head) >= soundcheck.needed(head):
            break
    return head


def _is_sound(url):
    """Ask the link for its beginning and judge it (used when a player's first question is about the middle)."""
    from core import soundcheck
    try:
        resp = _open_checked(url, {})
    except Exception:
        return False
    try:
        kind = (getattr(resp, "headers", {}) or {}).get("Content-Type") or ""
        if any(word in kind.lower() for word in LIST_TYPES):
            return False
        head = _read_head(resp)
        return bool(soundcheck.sound_kind(head)) and not soundcheck.points_elsewhere(head)
    finally:
        try:
            resp.close()
        except Exception:
            pass


class _Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):        # never print the addresses
        pass

    def do_HEAD(self):
        self.do_GET(head=True)

    def do_GET(self, head=False):
        parts = self.path.split("/")
        target = None
        try:
            known = len(parts) in (3, 4) and secrets.compare_digest(parts[1].encode("utf-8", "replace"), _secret.encode())
        except Exception:
            known = False
        if known and "?" not in self.path and (len(parts) == 3 or parts[3] == "a" or (
                parts[3].startswith("a.") and parts[3][2:].isalnum() and len(parts[3]) <= 6)):
            target = _links.get(parts[2])
        if target is None:
            self.send_error(404)
            return
        url, headers, checked = target
        if checked and parts[2] in _refused:
            self.send_error(415)                       # (a player that asks again gets no second try at the rest)
            return
        extra = dict(headers)
        if self.headers.get("Range"):
            extra["Range"] = self.headers["Range"]
        asked_from = _range_start(self.headers.get("Range"))
        if checked and asked_from is None:
            self.send_error(416)
            return
        try:
            resp = _open_checked(url, extra) if checked else _open(url, extra)
        except Exception as e:
            code = getattr(e, "status", None) or getattr(getattr(e, "response", None), "status", None) or 502
            try:
                e.close()
            except Exception:
                pass
            self.send_error(int(code) if 400 <= int(code) < 600 else 502)
            return
        try:
            status = getattr(resp, "status", 200) or 200
            hdrs = getattr(resp, "headers", {}) or {}
            first = b""
            kind = (hdrs.get("Content-Type") or "").split(";")[0].strip()
            if checked:
                # An episode must be SOUND (or video), never a list of other addresses: a player handed a playlist
                # or manifest fetches the addresses in it on its own, past every check. Lists come in endless
                # disguises, so the rule is the other way round: only what begins like a known sound file passes
                # (core.soundcheck), and the answer must be the part of the file that was asked for.
                from core import soundcheck
                if any(word in kind.lower() for word in LIST_TYPES):
                    self.send_error(415)
                    return
                starts = _body_start(status, hdrs)
                # "the last N bytes" (asked_from -1; players read the end of an M4A that way) may begin anywhere
                # but at the beginning; any other answer must begin where it was asked to
                if starts is None or (starts != 0 and starts != asked_from and asked_from != -1):
                    self.send_error(502)                   # not the part that was asked for
                    return
                if starts == 0 and not head:
                    first = _read_head(resp)
                    found = soundcheck.sound_kind(first)
                    if not found or soundcheck.points_elsewhere(first):
                        if found:
                            _refused.add(parts[2])
                        self.send_error(415)
                        return
                    _verified.add(parts[2])
                    if kind.lower() in ("", "application/octet-stream", "binary/octet-stream", "text/plain"):
                        kind = found                       # say what it is (a player can't go by the address here)
                elif parts[2] not in _verified:
                    # the middle (or only the headers) was asked for before the beginning was ever seen
                    if not _is_sound(url):
                        self.send_error(415)
                        return
                    _verified.add(parts[2])
            self.send_response(status)
            if kind:
                self.send_header("Content-Type", kind)
            for name in ("Content-Length", "Content-Range", "Accept-Ranges"):
                value = hdrs.get(name)
                if value:
                    self.send_header(name, value)
            if not hdrs.get("Accept-Ranges"):
                self.send_header("Accept-Ranges", "bytes")
            if not hdrs.get("Content-Length"):
                # no length given: the end of the sound is the end of the connection (otherwise the player waits
                # for more for ever at the end of the episode)
                self.send_header("Connection", "close")
                self.close_connection = True
            self.end_headers()
            if not head:
                try:
                    if not checked:
                        shutil.copyfileobj(resp, self.wfile, 64 * 1024)
                    else:
                        # everything handed on is looked at as it passes: a file that says "the sound is at
                        # another address" (soundcheck.points_elsewhere) is cut off before that part goes out
                        from core import soundcheck
                        watch = soundcheck.Watch()
                        piece = first or resp.read(64 * 1024)
                        while piece:
                            if watch.bad(piece):
                                _refused.add(parts[2])
                                self.close_connection = True
                                break
                            self.wfile.write(piece)
                            piece = resp.read(64 * 1024)
                except Exception:
                    self.close_connection = True       # the player stopped or seeked, or the site cut off
        finally:
            try:
                resp.close()
            except Exception:
                pass


def _alive(server):
    """The listener still answers (a phone can take a listening socket away while the app was asleep)."""
    import socket
    try:
        with socket.create_connection(("127.0.0.1", server.server_address[1]), timeout=1.5) as c:
            c.settimeout(1.5)
            c.sendall(b"HEAD / HTTP/1.0\r\n\r\n")          # a real question: a dead listener can still "connect"
            return c.recv(5) == b"HTTP/"
    except OSError:
        return False


_checked_alive = 0.0      # when the listener was last seen answering


def _start():
    global _server, _checked_alive
    with _lock:
        server = _server
        recent = 0 <= time.time() - _checked_alive < 5      # (a clock set back must not count as "just now")
    # (asked outside the lock, and not more often than every few seconds: nothing else waits for this question)
    if server is not None and not recent:
        ok = _alive(server)
        with _lock:
            if ok:
                _checked_alive = time.time()
            elif _server is server:
                _server = None

                def bury():
                    try:
                        server.shutdown()
                        server.server_close()
                    except Exception:
                        pass
                threading.Thread(target=bury, daemon=True).start()
    with _lock:
        if _server is None:
            _server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
            _server.daemon_threads = True
            threading.Thread(target=_server.serve_forever, daemon=True, name="sevbify-stream-relay").start()
            _checked_alive = time.time()
        return _server.server_address[1]


def local_address(url, headers=None):
    """A 127.0.0.1 address the player can open for this link, or "" if the link isn't one we relay."""
    if not allowed(url):
        return ""
    port = _start()
    link_id = secrets.token_hex(8)
    with _lock:
        while len(_links) > 200:
            _links.pop(next(iter(_links)))          # the oldest goes (never all at once: one of them is playing)
        _links[link_id] = (url, dict(headers or {}), False)
    return f"http://127.0.0.1:{port}/{_secret}/{link_id}"


def checked_address(url):
    """A 127.0.0.1 address the player can open for a link that came from outside (a podcast feed), or "" if the
    link isn't a web link on the open internet. See _open_checked."""
    from core.online import net
    if not net.is_outside_link(url):
        return ""
    port = _start()
    # the same link gets the same address for as long as Sevbify runs (a player's cache can then find it again)
    import hashlib
    link_id = hashlib.sha256((_secret + "\n" + url).encode("utf-8", "replace")).hexdigest()[:24]
    with _lock:
        _links.pop(link_id, None)
        while len(_links) > 200:
            _links.pop(next(iter(_links)))          # the oldest goes; the one playing was added or asked for last
        _links[link_id] = (url, {}, True)
    # a player that goes by the end of an address still sees a sound file's ending (never a playlist's)
    ending = urllib.parse.urlsplit(url).path.rsplit(".", 1)[-1].lower()
    name = "a." + ending if ending in ("mp3", "m4a", "m4b", "mp4", "aac", "ogg", "oga", "opus", "flac", "wav", "webm", "mka", "mp2") else "a"
    return f"http://127.0.0.1:{port}/{_secret}/{link_id}/{name}"


def is_ours(location):
    """True for an address this relay itself gave out (the only web address a player may be handed as it is)."""
    with _lock:
        if _server is None:
            return False
        return str(location).startswith(f"http://127.0.0.1:{_server.server_address[1]}/{_secret}/")


def for_player(location):
    """What a player may be given for `location`: a file path as it is, one of the relays' own addresses as it is,
    and for any other web link the checked relay's address ("" if the link isn't on the open internet).
    Everything a player opens on the computer goes through here, so no link reaches it unchecked."""
    text = str(location or "")
    if "://" not in text:
        return text
    if is_ours(text):
        return text
    try:
        from core import server_relay
        if server_relay.is_ours(text):
            return text
    except Exception:
        pass
    return checked_address(text)


def stop():
    global _server
    with _lock:
        if _server is not None:
            _server.shutdown()
            _server.server_close()
            _server = None
        _links.clear()
        _verified.clear()
        _refused.clear()
