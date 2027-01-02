"""Small HTTP client for Sevbify's online features.

- Respects the Settings -> "Online features" switch (raises OnlineDisabled).
- Caches JSON responses and images on disk, so things you have looked at
  before still show when you are offline.
- Spaces out requests per website so we stay within each service's limits.
- Never used on the UI thread: call it from a background task.
"""
import hashlib
import http.client
import ipaddress
import json
import os
import socket
import ssl
import threading
import time
import urllib.error
import urllib.parse
import urllib.request

# Just the app name: no link or anything else that points back to the project or to you.
USER_AGENT = "Sevbify/5.0"


# Only web addresses are ever opened. Links come from outside (podcast feeds, imported playlists), and a
# "file:" link would otherwise read a file on this computer.
WEB_SCHEMES = ("http", "https")
MAX_RESPONSE_BYTES = 40 * 1024 * 1024     # pages, feeds, JSON and pictures; anything bigger isn't one of them


def looks_like_picture(data):
    """True if the bytes begin like a JPEG, PNG, WebP, GIF, BMP, ICO, TIFF or AVIF/HEIC."""
    return (data[:3] == b"\xff\xd8\xff" or data[:4] == b"\x89PNG" or data[:6] in (b"GIF87a", b"GIF89a")
            or (data[:4] == b"RIFF" and data[8:12] == b"WEBP") or data[:2] == b"BM"
            or data[:4] in (b"\x00\x00\x01\x00", b"II*\x00", b"MM\x00*")
            or data[4:12] in (b"ftypavif", b"ftypavis", b"ftypheic", b"ftypmif1"))


def is_web_url(url):
    """True for an http(s) address with a host (what Sevbify may open or fetch)."""
    try:
        p = urllib.parse.urlparse((url or "").strip())
    except ValueError:
        return False
    return p.scheme.lower() in WEB_SCHEMES and bool(p.netloc)


LOCAL_SUFFIXES = (".local", ".lan", ".home", ".home.arpa", ".internal", ".localdomain", ".intranet", ".corp",
                  ".localhost", ".box", ".svc", ".ip", ".router", ".gateway", ".private")


def is_outside_link(url):
    """A web link that doesn't name a device on your own network or this computer, judged from the link alone
    (no lookup, so it's quick enough to check everywhere: songs, episodes, covers from feeds and files)."""
    if not is_web_url(url):
        return False
    try:
        parts = urllib.parse.urlparse(url.strip())
        host = (parts.hostname or "").lower().rstrip(".")
    except ValueError:
        return False
    # Nothing that different programs read differently: a name and password in the link, a backslash (some players
    # take it as the end of the host), or control characters anywhere; spaces in the host part.
    if "@" in parts.netloc or "\\" in url or any(ord(c) < 32 or ord(c) == 127 for c in url.strip()) \
            or any(c.isspace() for c in parts.netloc):
        return False
    if not host or host == "localhost" or host.endswith(LOCAL_SUFFIXES) or "." not in host and ":" not in host:
        return False
    try:
        ipaddress.ip_address(host.strip("[]"))
        return is_public_ip(host.strip("[]"))     # written as an address
    except ValueError:
        pass
    last = host.rsplit(".", 1)[-1]
    if host.replace(".", "").isdigit() or host.startswith("0x") or last.isdigit() or last.startswith("0x"):
        return False                         # odd number forms (decimal, hex, mixed): refused, never a real site
    return True


_HOST_OK = {}             # host -> (public?, when checked)


NO_LOOKUP = "no internet connection right now (check Wi-Fi or mobile data and try again)"


def is_public_host(host):
    """False for an address on your own network or computer (192.168.x.x, 10.x, 127.0.0.1, 169.254.x.x, ...).
    Links from outside (podcast feeds, imported files, web answers) must never make Sevbify reach your router,
    printer or other devices at home."""
    return _judge_host(host) is True


def _judge_host(host):
    """True: on the open internet. False: your own network or computer. None: the name couldn't be looked up
    (no connection), so it isn't opened, but it isn't a device of yours either."""
    host = (host or "").strip("[]").lower()
    if not host or host == "localhost" or host.endswith((".local", ".lan", ".home.arpa", ".internal")):
        return False
    hit = _HOST_OK.get(host)
    if hit and time.time() - hit[1] < 600:
        return hit[0]
    try:
        addrs = {info[4][0].split("%")[0] for info in socket.getaddrinfo(host, None)}
    except OSError:
        # Can't look it up: only allowed when a proxy does the looking up; otherwise refused (and not remembered,
        # so it is tried again next time).
        try:
            direct = bool(urllib.request.proxy_bypass(host))
        except Exception:
            direct = True
        return True if _using_proxy() and not direct else None
    ok = bool(addrs) and all(is_public_ip(a) for a in addrs)
    _HOST_OK[host] = (ok, time.time())
    return ok


def is_public_ip(a):
    """An address on the open internet (not your home network, this computer, carrier-NAT/Tailscale, ...)."""
    try:
        ip = ipaddress.ip_address(str(a).split("%")[0])
    except ValueError:
        return False
    if ip.version == 6:
        inner = ip.ipv4_mapped
        n = int(ip)
        if inner is None and n >> 32 == 0x0064FF9B << 64:             # 64:ff9b::/96 (NAT64): judged by the IPv4 inside
            inner = ipaddress.IPv4Address(n & 0xFFFFFFFF)
        if inner is None and (n >> 32 == 0 or n >> 32 == 0xFFFF0000):  # ::a.b.c.d and ::ffff:0:a.b.c.d (old forms)
            return False
        if inner is not None:
            ip = inner
        elif ip.is_site_local or ip.is_link_local or ip.is_private:
            return False
    return ip.is_global and not ip.is_multicast and not ip.is_private and not ip.is_loopback \
        and not ip.is_link_local and not ip.is_unspecified and not ip.is_reserved


def _using_proxy(scheme=None):
    """True when requests (of this kind: "http"/"https"; any kind when not said) go to a proxy, which then reaches
    the site: the address connected to is the proxy's. Only what Python's opener really uses counts."""
    try:
        found = urllib.request.getproxies()
    except Exception:
        found = {}
    return bool(found.get(scheme)) if scheme else bool(found.get("http") or found.get("https"))


def _is_proxy(host, scheme):
    """True when `host` (what a connection was made to) is the proxy set up for this kind of link: then the
    address connected to is the proxy's, and the proxy reaches the site. A site that is reached directly although
    a proxy is set up (a "no proxy for..." exception) is checked like any other."""
    try:
        proxy = urllib.request.getproxies().get(scheme) or ""
        name = urllib.parse.urlsplit(proxy if "://" in proxy else "//" + proxy).hostname or ""
    except Exception:
        return False
    return bool(name) and name.lower() == (host or "").lower().strip("[]")


class _CheckedHTTPS(urllib.request.HTTPSHandler):
    """Checks the address actually connected to, so a website can't answer "public" first and "your router"
    when the connection is made (DNS rebinding)."""

    def https_open(self, req):
        return self.do_open(_checked(http.client.HTTPSConnection), req, context=self._context)


class _CheckedHTTP(urllib.request.HTTPHandler):
    def http_open(self, req):
        return self.do_open(_checked(http.client.HTTPConnection), req)


def _checked(base):
    class Conn(base):
        def connect(self):
            super().connect()
            if getattr(self, "_tunnel_host", None) or _is_proxy(self.host, "https" if isinstance(self, http.client.HTTPSConnection) else "http"):
                return                      # connected to your proxy; it reaches the site
            try:
                peer = self.sock.getpeername()[0]
            except OSError:
                return
            if not is_public_ip(peer):
                self.sock.close()
                raise OSError("That link points to a device on your own network, so Sevbify didn't open it.")
    return Conn


def check_public_url(url):
    if not is_web_url(url):
        raise ServiceError("Only web (http/https) addresses can be opened.")
    public = _judge_host(urllib.parse.urlparse(url).hostname)
    if public is None:
        raise OfflineError(NO_LOOKUP)     # offline: pages already read are still shown from the cache
    if not public:
        raise ServiceError("That link points to a device on your own network, so Sevbify didn't open it.")


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    """Follow a redirect only to another public web address (never file:, ftp: or your own network)."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        newurl = urllib.parse.urljoin(req.full_url, newurl)
        if is_web_url(newurl):
            newurl = plain_url(newurl)          # a space or an accent in the next address, like in the first
        if not is_web_url(newurl) or not is_public_host(urllib.parse.urlparse(newurl).hostname):
            raise urllib.error.HTTPError(newurl, code, "redirect refused", headers, fp)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    """Redirects are not followed: settle_link looks at each one itself."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def _probe(url, timeout):
    """(status, where it redirects to or "") for one address, asking for a single byte. The connection itself is
    checked (the address really connected to must be on the open internet)."""
    opener = urllib.request.build_opener(_CheckedHTTPS(context=_ssl_context()), _CheckedHTTP, _NoRedirect)
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT, "Range": "bytes=0-0"})
    try:
        with opener.open(req, timeout=timeout) as resp:
            return resp.status, ""
    except urllib.error.HTTPError as e:
        try:
            return e.code, (e.headers.get("Location") or "") if e.headers else ""
        finally:
            e.close()


def settle_link(url, hops=10, timeout=10, probe=None):
    """The address a PLAYER may be given for a link that came from outside (a podcast episode from a feed).

    A link can look harmless and still lead into your home: its name can stand for 192.168.x.x, or the site can
    answer "go to http://192.168.1.1/..." (a redirect), and a player follows that on its own. So Sevbify walks the
    way first: the link and every redirect after it are looked up and must be on the open internet, and the
    address actually connected to is checked too. The LAST address is returned, so the player starts where the
    checking ended. Raises OwnNetworkError (a device on your own network) or ServiceError (couldn't be checked).
    """
    probe = probe or _probe
    for _ in range(hops + 1):
        if not is_web_url(url):
            raise ServiceError("Only web (http/https) addresses can be opened.")
        if not is_outside_link(url) or not is_public_host(urllib.parse.urlparse(url).hostname):
            raise OwnNetworkError("That link points to a device on your own network, so Sevbify didn't open it.")
        try:
            status, location = probe(url, timeout)
        except (OSError, http.client.HTTPException, ValueError) as e:
            if "own network" in str(e):
                raise OwnNetworkError("That link points to a device on your own network, so Sevbify didn't open it.")
            raise ServiceError("Sevbify couldn't check where that link leads, so it wasn't opened.")
        if status in (301, 302, 303, 307, 308) and location:
            import string
            location = urllib.parse.quote(location.strip(), encoding="iso-8859-1", safe=string.punctuation)
            url = urllib.parse.urljoin(url, location)
            continue
        return url
    raise ServiceError("That link is passed on too many times, so Sevbify didn't open it.")


def plain_url(url):
    """The same address in the plain characters a request may carry: a space or an accented letter in a link (feeds
    are full of them) becomes its %XX form, a host in another script its ASCII form. Players do this by themselves;
    Python's own opener refuses such links instead."""
    import string
    try:
        p = urllib.parse.urlsplit((url or "").strip())
        host = p.hostname or ""
        try:
            host.encode("ascii")
        except UnicodeEncodeError:
            host = host.encode("idna").decode("ascii")
        if ":" in host:
            host = f"[{host}]"
        netloc = host + (f":{p.port}" if p.port else "")
        safe = string.punctuation
        return urllib.parse.urlunsplit((p.scheme, netloc, urllib.parse.quote(p.path, safe=safe),
                                        urllib.parse.quote(p.query, safe=safe), ""))
    except (ValueError, UnicodeError):
        return url


def open_outside(url, headers=None, timeout=30):
    """Open a link from outside for reading (the computer's player is fed through this): the address connected to
    and every redirect must be on the open internet."""
    url = plain_url(url)
    check_public_url(url)
    opener = urllib.request.build_opener(_CheckedHTTPS(context=_ssl_context()), _CheckedHTTP, _SafeRedirect)
    wanted = {"User-Agent": USER_AGENT}
    wanted.update(headers or {})
    return opener.open(urllib.request.Request(url, headers=wanted), timeout=timeout)


class OfflineError(Exception):
    """No connection (or the service could not be reached) and nothing cached."""


class OnlineDisabled(OfflineError):
    """The user switched online features off in Settings."""


class ServiceError(Exception):
    """The service answered, but with an error (bad key, not found, limit reached…)."""


class OwnNetworkError(ServiceError):
    """A link from outside that leads to a device on your own network: never opened."""


def _ssl_context():
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except Exception:
        return ssl.create_default_context()


class NetClient:
    # Minimum seconds between requests to the same host.
    MIN_INTERVAL = {"api.deezer.com": 0.12, "ws.audioscrobbler.com": 0.25,
                    "musicbrainz.org": 1.05, "en.wikipedia.org": 0.1,
                    "archive.org": 0.2, "api.jamendo.com": 0.2}

    def __init__(self, cache_dir, enabled=lambda: True, timeout=12, opener=None):
        self.cache_dir = cache_dir
        self.enabled = enabled
        self.timeout = timeout
        self._opener = opener          # tests inject a fake opener: (url) -> bytes
        self._ctx = _ssl_context()
        self._web = urllib.request.build_opener(_CheckedHTTPS(context=self._ctx), _CheckedHTTP, _SafeRedirect)
        self._lock = threading.Lock()
        self._last_request = {}
        self.online = None             # None = unknown, True/False after a request
        self.last_error = ""
        os.makedirs(os.path.join(cache_dir, "json"), exist_ok=True)
        os.makedirs(os.path.join(cache_dir, "images"), exist_ok=True)

    # ------------------------------------------------------------------
    @staticmethod
    def build_url(url, params=None):
        if not params:
            return url
        return url + ("&" if "?" in url else "?") + urllib.parse.urlencode(
            {k: v for k, v in params.items() if v is not None})

    def _cache_path(self, kind, url, ext):
        h = hashlib.sha1(url.encode("utf-8"), usedforsecurity=False).hexdigest()   # a file name, not security
        return os.path.join(self.cache_dir, kind, h + ext)

    def _throttle(self, url):
        host = urllib.parse.urlparse(url).hostname or ""
        gap = self.MIN_INTERVAL.get(host, 0.05)
        with self._lock:
            wait = self._last_request.get(host, 0) + gap - time.monotonic()
            self._last_request[host] = max(time.monotonic(), self._last_request.get(host, 0) + gap)
        if wait > 0:
            time.sleep(wait)

    def _fetch(self, url):
        if not self.enabled():
            raise OnlineDisabled("Online features are switched off in Settings.")
        if not is_web_url(url):
            raise ServiceError("Only web (http/https) addresses can be opened.")
        self._throttle(url)
        try:
            if self._opener is not None:
                data = self._opener(url)
            else:
                check_public_url(url)
                req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT,
                                                           "Accept": "application/json, */*"})
                with self._web.open(req, timeout=self.timeout) as r:
                    data = r.read(MAX_RESPONSE_BYTES + 1)
                if len(data) > MAX_RESPONSE_BYTES:
                    raise ServiceError(f"{urllib.parse.urlparse(url).hostname} sent far more than expected")
            self.online = True
            self.last_error = ""
            return data
        except urllib.error.HTTPError as e:
            self.online = True            # we reached the server
            raise ServiceError(f"HTTP {e.code} from {urllib.parse.urlparse(url).hostname}") from e
        except OfflineError as e:         # the name couldn't be looked up
            self.online = False
            self.last_error = str(e)
            raise
        except (urllib.error.URLError, OSError, TimeoutError) as e:
            self.online = False
            self.last_error = str(getattr(e, "reason", e))
            raise OfflineError(f"Can't reach {urllib.parse.urlparse(url).hostname}: {self.last_error}") from e

    # ------------------------------------------------------------------
    def get_json(self, url, params=None, ttl=24 * 3600, use_cache=True):
        """GET a JSON document. Fresh cache is used first; stale cache is the
        fallback when the network is unavailable."""
        if not self.enabled():
            raise OnlineDisabled("Online features are switched off in Settings.")
        full = self.build_url(url, params)
        path = self._cache_path("json", full, ".json")
        cached = None
        if use_cache and os.path.exists(path):
            try:
                with open(path, "r", encoding="utf-8") as f:
                    cached = json.load(f)
                if time.time() - cached.get("t", 0) < ttl:
                    return cached["data"]
            except (OSError, ValueError):
                cached = None
        try:
            data = json.loads(self._fetch(full).decode("utf-8"))
        except OnlineDisabled:
            raise                      # switched off: show nothing online, not even cached
        except OfflineError:
            if cached is not None:     # just offline: last known answer is better than nothing
                return cached["data"]
            raise
        except ValueError as e:
            raise ServiceError(f"Unexpected reply from {urllib.parse.urlparse(full).hostname}") from e
        if use_cache:
            try:
                tmp = path + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump({"t": time.time(), "data": data}, f)
                os.replace(tmp, path)
            except OSError:
                pass
        return data

    def get_text(self, url, params=None, ttl=3600):
        """GET a web page as text (cached like JSON; the cache is used when offline)."""
        if not self.enabled():
            raise OnlineDisabled("Online features are switched off in Settings.")
        full = self.build_url(url, params)
        path = self._cache_path("pages", full, ".html")
        if os.path.exists(path) and time.time() - os.path.getmtime(path) < ttl:
            with open(path, "r", encoding="utf-8", errors="replace") as f:
                return f.read()
        try:
            text = self._fetch(full).decode("utf-8", errors="replace")
        except OfflineError:
            if os.path.exists(path):
                with open(path, "r", encoding="utf-8", errors="replace") as f:
                    return f.read()
            raise
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp = path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            f.write(text)
        os.replace(tmp, path)
        return text

    def cached_image(self, url):
        """The already-downloaded picture for `url`, or None (never goes online)."""
        if not url:
            return None
        path = self._cache_path("images", url, ".img")
        return path if os.path.exists(path) else None

    def get_image(self, url, ttl=60 * 24 * 3600):
        """Download an image (cover art, artist photo) and return the local file path."""
        if not url:
            return None
        path = self._cache_path("images", url, ".img")
        if not self.enabled():
            raise OnlineDisabled("Online features are switched off in Settings.")
        if os.path.exists(path) and time.time() - os.path.getmtime(path) < ttl:
            return path
        try:
            data = self._fetch(url)
            if not looks_like_picture(data):       # never keep something else under a picture's name
                raise OfflineError("That link didn't answer with a picture.")
        except OnlineDisabled:
            raise
        except OfflineError:
            if os.path.exists(path):
                return path
            raise
        # The same picture is often asked for twice at once (the top result and the song list). Each request
        # writes its own temporary file; on Windows the final rename fails while the other copy is being read or
        # renamed, and then the picture that's already there is used.
        tmp = f"{path}.{os.getpid()}.{threading.get_ident()}.tmp"
        try:
            with open(tmp, "wb") as f:
                f.write(data)
            try:
                os.replace(tmp, path)
            except OSError:
                if not os.path.exists(path):
                    raise
        finally:
            try:
                os.remove(tmp)
            except OSError:
                pass
        return path

    MAX_DOWNLOAD_BYTES = 3 * 1024 ** 3      # an episode or chapter is never bigger (a full day of audio is ~1 GB)

    def download(self, url, dest_path, progress=None, cancelled=lambda: False, chunk=64 * 1024, sound_only=True):
        """Download a file (only used for sources that allow downloading: podcast episodes, audiobook chapters).
        What arrives must be SOUND (core.soundcheck): a list of other addresses saved under an episode's name would
        later be handed to a player, which fetches the addresses in it itself, unchecked."""
        if not self.enabled():
            raise OnlineDisabled("Online features are switched off in Settings.")
        if not is_web_url(url):
            raise ServiceError("Only web (http/https) addresses can be downloaded.")
        check_public_url(url)
        self._throttle(url)
        tmp = dest_path + ".part"
        url = plain_url(url)
        req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with self._web.open(req, timeout=self.timeout * 3) as r, open(tmp, "wb") as f:
                total = int(r.headers.get("Content-Length") or 0)
                done = 0
                while True:
                    if cancelled():
                        raise InterruptedError("Download cancelled")
                    block = r.read(chunk)
                    if not block:
                        break
                    f.write(block)
                    done += len(block)
                    if done > self.MAX_DOWNLOAD_BYTES:
                        raise OSError("the file is far bigger than an episode can be")
                    if progress:
                        progress(done, total)
            if sound_only:
                from core import soundcheck
                if not soundcheck.file_is_sound(tmp, whole=True):
                    os.remove(tmp)
                    raise ServiceError("That link didn't lead to a sound file, so nothing was saved.")
            os.replace(tmp, dest_path)
            return dest_path
        except (urllib.error.URLError, OSError) as e:
            if os.path.exists(tmp):
                try:
                    os.remove(tmp)
                except OSError:
                    pass
            if isinstance(e, InterruptedError):
                raise
            raise OfflineError(f"Download failed: {getattr(e, 'reason', e)}") from e

    def clear_cache(self):
        """Settings → Clear cache: every saved answer, picture and page (feeds, imported playlist pages)."""
        for kind in ("json", "images", "pages"):
            folder = os.path.join(self.cache_dir, kind)
            if not os.path.isdir(folder):
                continue
            for name in os.listdir(folder):
                try:
                    os.remove(os.path.join(folder, name))
                except OSError:
                    pass
