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


PLAYLIST_TYPES = ("mpegurl", "x-scpls", "pls+xml", "xspf", "dash+xml", "x-ms-asf", "x-ms-asx", "x-ms-wax", "x-ms-wvx",
                  "smil", "x-cue", "text/", "application/xml", "application/json", "x-ms-wpl", "itunes", "ram")
PLAYLIST_STARTS = (b"#extm3u", b"#ext-x-", b"[playlist]", b"<asx", b"<?xml", b"<smil", b"<playlist", b"<mpd", b"<!doctype",
                   b"<html", b"<?wpl", b"<wpl", b"[reference]", b"rtsp://", b"http://", b"https://", b"mms://", b"file:", b"pnm://")


def is_playlist(content_type, first_bytes):
    """True when an answer is a list of addresses (or a web page) and not sound: judged by what the site says it is
    and by how the data itself begins."""
    kind = (content_type or "").lower()
    if any(word in kind for word in PLAYLIST_TYPES):
        return True
    start = (first_bytes or b"").lstrip(b"\xef\xbb\xbf \t\r\n").lower()
    return start.startswith(PLAYLIST_STARTS)


class _Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):        # never print the addresses
        pass

    def do_HEAD(self):
        self.do_GET(head=True)

    def do_GET(self, head=False):
        parts = self.path.split("/")
        target = None
        if len(parts) == 3 and secrets.compare_digest(parts[1], _secret):
            target = _links.get(parts[2])
        if target is None:
            self.send_error(404)
            return
        url, headers, checked = target
        extra = dict(headers)
        if self.headers.get("Range"):
            extra["Range"] = self.headers["Range"]
        try:
            resp = _open_checked(url, extra) if checked else _open(url, extra)
        except Exception as e:
            code = getattr(e, "status", None) or getattr(getattr(e, "response", None), "status", None) or 502
            self.send_error(int(code) if 400 <= int(code) < 600 else 502)
            return
        try:
            status = getattr(resp, "status", 200) or 200
            hdrs = getattr(resp, "headers", {}) or {}
            first = b""
            if checked:
                # An episode must be sound (or video), never a LIST of other addresses: a player handed a playlist
                # (HLS, M3U, PLS, ASX, XSPF, DASH...) fetches the addresses in it on its own, past every check.
                kind = (hdrs.get("Content-Type") or "").split(";")[0].strip().lower()
                if not head:
                    try:
                        first = resp.read(512)
                    except Exception:
                        first = b""
                if is_playlist(kind, first):
                    self.send_error(415)
                    return
            self.send_response(status)
            for name in ("Content-Type", "Content-Length", "Content-Range", "Accept-Ranges"):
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
                    if first:
                        self.wfile.write(first)
                    shutil.copyfileobj(resp, self.wfile, 64 * 1024)
                except OSError:
                    pass                   # the player stopped or seeked
        finally:
            try:
                resp.close()
            except Exception:
                pass


def _start():
    global _server
    with _lock:
        if _server is None:
            _server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
            _server.daemon_threads = True
            threading.Thread(target=_server.serve_forever, daemon=True, name="sevbify-stream-relay").start()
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
    return f"http://127.0.0.1:{port}/{_secret}/{link_id}"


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
