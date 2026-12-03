"""When YouTube or SoundCloud stop working: check for a fix straight away, and ask before downloading it.

Both are read through yt-dlp. When one of them keeps failing while you use it (core/source_status.py: a few
failures in a short time, not your connection), Sevbify looks up whether a newer yt-dlp exists (at most once every
6 hours; only the version number is fetched from GitHub, nothing is downloaded). Then it tells you plainly:
- a newer yt-dlp is out: "Download the fix?" - only if you say yes is it downloaded (checksum-checked), then
  restart to use it;
- you already have the newest one: the site probably changed something, an update to Sevbify usually follows;
- GitHub couldn't be reached.
"""
import threading
import time

SOURCES = ("YouTube", "SoundCloud")
STILL_WORKS = ("Sevbify still works: your own music files and downloaded songs play as normal, and so do songs "
               "from Bandcamp.")
EVERY = 6 * 3600

_lock = threading.Lock()
_last = float("-inf")
_thread = None
_result = None


def start_if_due(source, check=None, now=None):
    """Start looking up (in the background) whether a newer yt-dlp exists, if `source` is YouTube or SoundCloud and
    it hasn't been looked up in the last 6 hours. Nothing is downloaded here. True if a lookup was started (then
    wait() gives what to tell you)."""
    global _last, _thread, _result
    if source not in SOURCES:
        return False
    now = now or time.time()
    with _lock:
        if (_thread is not None and _thread.is_alive()) or now - _last < EVERY:
            return False
        _last = now
        _result = None

        def run():
            global _result
            try:
                if check is None:
                    from core import updates
                    info = updates.check_ytdlp()
                else:
                    info = check()
            except Exception:                           # noqa: BLE001 (any failure: say we couldn't check)
                info = {"latest": None, "newer": False}
            _result = explain_check(source, info)

        _thread = threading.Thread(target=run, name="sevbify-engine-fix", daemon=True)
        _thread.start()
        return True


def wait(timeout=120):
    """What to tell you once the lookup started by start_if_due has finished: {"title", "text", "offer", "fixed",
    "source"}; None if it's still going after `timeout` seconds or none was started. "offer": ask whether to
    download the fix (download() does it)."""
    t = _thread
    if t is not None:
        t.join(timeout)
    return _result


def download(source, update=None):
    """You said yes: download the newer yt-dlp (checksum-checked, core/updates.py). What to tell you after."""
    try:
        if update is None:
            from core import updates
            changed, message = updates.update_ytdlp()
        else:
            changed, message = update()
    except Exception as err:                            # noqa: BLE001
        changed, message = False, f"Couldn't download the fix ({err})"
    return explain(source, bool(changed), str(message))


def explain_check(source, info):
    if info.get("newer") and info.get("latest"):
        return {"source": source, "offer": True, "fixed": False, "title": f"A fix for {source} may be available",
                "text": f"{source} stopped working in Sevbify. A newer yt-dlp (the part of Sevbify that plays "
                        f"{source}) is out: version {info['latest']}. Download it now? It's checked against its "
                        "official checksum, and you restart Sevbify to use it.\n\n" + STILL_WORKS}
    if info.get("latest"):
        return explain(source, False, "newest")
    return explain(source, False, "")


def explain(source, changed, message):
    if changed:
        return {"source": source, "offer": False, "fixed": True, "title": f"The fix for {source} is ready",
                "text": f"A newer yt-dlp (the part of Sevbify that plays {source}) has been downloaded. Restart "
                        "Sevbify to use it.\n\n" + STILL_WORKS}
    if "newest" in message:
        return {"source": source, "offer": False, "fixed": False, "title": f"{source} isn't working right now",
                "text": f"{source} seems to have changed something on its side. Sevbify already has the newest "
                        f"yt-dlp (the part that plays {source}), so there's no fix to download yet. An update to "
                        "Sevbify usually fixes this within days (Settings → About → Check for updates).\n\n"
                        + STILL_WORKS}
    return {"source": source, "offer": False, "fixed": False, "title": f"{source} isn't working right now",
            "text": f"{source} stopped working in Sevbify, and Sevbify couldn't get a fix just now (GitHub couldn't "
                    "be reached, or the download didn't pass its check). Try Settings → About → Update yt-dlp "
                    "later.\n\n" + STILL_WORKS}


def reset():
    """For tests."""
    global _last, _thread, _result
    with _lock:
        _last, _thread, _result = float("-inf"), None, None
