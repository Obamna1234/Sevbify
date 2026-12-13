"""Sevbify's activity log: a plain-text diary of what the app did, so a problem can be traced afterwards.

Help → "Show activity log" opens it; Help → "Save a problem report…" makes a copy to send. It's only on this
computer (<data folder>/activity.log, at most ~3 MB: two older files are kept and the oldest dropped), nothing
is sent anywhere. Lines look like:

    2026-11-15 02:14:07  play      Jet Pack - Cassetter (playlist "I'm the Law Radio")
    2026-11-15 02:14:11  stream    found on YouTube in 3.8 s (search 2.1, link 1.7)
    2026-11-15 02:14:12  error     VLC couldn't open the stream -> trying a fresh link

Web addresses are shortened to their site (no sign-ins or long links), email addresses are replaced with
[email], and music-server passwords never appear.
"""
import os
import re
import threading
import time

MAX_BYTES = 1_000_000
KEEP = 2
_lock = threading.Lock()
_path = [""]

_URL = re.compile(r"([a-z][a-z0-9+.-]*)://[^\s\"')]+", re.I)
_BARE_QUERY = re.compile(r"(\b[\w-]+(?:\.[\w-]+)+\.[A-Za-z]{2,}(?::\d+)?/[^\s?\"']*)\?[^\s\"')]+")
_SECRET_PARAM = re.compile(r"(?i)\b(api_?key|key|token|access_token|sig|signature|auth|password|pass|secret)=[^&\s\"')]+")
_EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}")
_private = [False]
# While Private Session is on, these say what was played/searched, so only the kind of event is kept.
PRIVATE_KINDS = {"play", "stream", "retry", "skip", "status", "player", "podcast", "download", "online", "error",
                 "canvas",
                 "radio", "import"}


def set_private(on):
    _private[0] = bool(on)


def start(data_dir):
    os.makedirs(data_dir, exist_ok=True)
    _path[0] = os.path.join(data_dir, "activity.log")
    import platform
    import sys
    from core.version import app_version
    log("start", f"Sevbify {app_version()} on {platform.system()} {platform.release()} "
                 f"({platform.machine()}), Python {sys.version.split()[0]}")
    return _path[0]


def path():
    return _path[0]


def _short(text):
    """Links → just their site, e.g. https://rr3---sn-x.googlevideo.com/... → [googlevideo.com link]."""
    def site(m):
        if m.group(1).lower() == "file":
            return "[file]"
        from urllib.parse import urlsplit
        try:
            host = urlsplit(m.group(0)).hostname or ""
        except ValueError:
            host = ""
        parts = host.split(".")
        return f"[{'.'.join(parts[-2:]) if len(parts) >= 2 else host} link]"
    text = _EMAIL.sub("[email]", _URL.sub(site, str(text)))          # never an email address
    # Links written without "https://" (as some error messages print them): no query string (keys, tokens).
    text = _BARE_QUERY.sub(r"\1?…", text)
    return _SECRET_PARAM.sub(r"\1=…", text)


def log(kind, text):
    if not _path[0]:
        return
    if _private[0] and kind in PRIVATE_KINDS:
        text = "(Private Session: details not kept)"
    line = f"{time.strftime('%Y-%m-%d %H:%M:%S')}  {kind:<9} {_short(text)}".replace("\n", " | ")[:2000] + "\n"
    with _lock:
        try:
            if os.path.exists(_path[0]) and os.path.getsize(_path[0]) > MAX_BYTES:
                for i in range(KEEP, 0, -1):
                    src = _path[0] if i == 1 else f"{_path[0]}.{i - 1}"
                    if os.path.exists(src):
                        os.replace(src, f"{_path[0]}.{i}")
            fd = os.open(_path[0], os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            with os.fdopen(fd, "a", encoding="utf-8") as f:
                f.write(line)
        except OSError:
            pass


def tidy(text):
    """For anything that leaves the app (the saved report, Copy, Save as .txt): links shortened, no email addresses,
    and the home folder and the computer's user name hidden."""
    import re as _re
    home = os.path.expanduser("~")
    user = os.path.basename(home.rstrip("\\/")) if home else ""
    forms = {home, home.replace("\\", "/"), home.replace("/", "\\")} if home and home not in ("/", "~") else set()
    text = _short(text)
    for f in sorted(forms, key=len, reverse=True):            # any case, either slash
        text = _re.sub(_re.escape(f), "~", text, flags=_re.IGNORECASE)
    if user and len(user) >= 3 and user.lower() not in ("root", "user", "admin", "home", "users", "files", "documents", "data"):
        text = _re.sub(r"(?i)(?<![A-Za-z0-9])" + _re.escape(user) + r"(?![A-Za-z0-9])", "<user>", text)
    return text


def report(dest):
    """One file with the activity log (older parts first) and the error log, to send when something goes wrong."""
    base = _path[0]
    folder = os.path.dirname(base)
    parts = [f"{base}.{i}" for i in range(KEEP, 0, -1)] + [base, os.path.join(folder, "error.log"),
             os.path.join(folder, "crash.txt")]          # Android: written by the app if it ever crashes
    fd = os.open(dest, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as out:
        for p in parts:
            if os.path.exists(p):
                out.write(f"===== {os.path.basename(p)} =====\n")
                with open(p, encoding="utf-8", errors="replace") as f:
                    out.write(tidy(f.read()))
                out.write("\n")
    return dest


# --- the activity log people read (Settings: Help and troubleshooting) ----------------------------------------
ACTIVITY_KINDS = ("import", "download", "update")     # what you did and how it went, in plain words
COPY_LIMIT = 400_000        # characters: well inside what a phone's clipboard takes (about a megabyte)


def _files():
    base = _path[0]
    return [f"{base}.{i}" for i in range(KEEP, 0, -1)] + [base] if base else []


def recent(kinds=ACTIVITY_KINDS, limit=300):
    """The newest lines of these kinds, newest first: [{"when": "2026-12-13 07:22", "kind", "text"}]."""
    rows = []
    with _lock:
        for p in _files():
            try:
                with open(p, encoding="utf-8", errors="replace") as f:
                    for line in f:
                        kind = line[21:31].strip()
                        if kind in kinds and len(line) > 31:
                            rows.append({"when": line[:16], "kind": kind, "text": line[31:].strip()})
            except OSError:
                continue
    rows = rows[-int(limit):][::-1]
    for r in rows:                              # only the lines that are shown are tidied (see tidy)
        r["text"] = tidy(r["text"])
    return rows


def recent_text(kinds=ACTIVITY_KINDS, limit=300):
    """The same lines as text, for Copy and Save as .txt."""
    return "\n".join(f"{r['when']}  {r['kind']:<9} {r['text']}" for r in recent(kinds, limit)[::-1])


def clear(kinds=ACTIVITY_KINDS):
    """Forget the lines of these kinds (the Activity log's Clear). Everything else in the debug log stays."""
    with _lock:
        for p in _files():
            try:
                with open(p, encoding="utf-8", errors="replace") as f:
                    keep = [line for line in f if line[21:31].strip() not in kinds]
                tmp = p + ".tmp"
                fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
                with os.fdopen(fd, "w", encoding="utf-8") as out:
                    out.writelines(keep)
                os.replace(tmp, p)
            except OSError:
                continue


def report_text(limit=COPY_LIMIT):
    """The debug log as text for the Copy button: the same tidied text as report(). When it is longer than a
    clipboard comfortably holds, the newest part is given, and the first line says so."""
    import tempfile
    if not _path[0]:
        return ""
    fd, tmp = tempfile.mkstemp(prefix="sevbify-log-", suffix=".txt", dir=os.path.dirname(_path[0]))
    os.close(fd)
    try:
        report(tmp)
        with open(tmp, encoding="utf-8", errors="replace") as f:
            text = f.read()
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
    if len(text) > limit:
        text = text[-limit:]
        text = "(Only the newest part: the whole log is too long to copy. Save as .txt has all of it.)\n" + \
               text[text.find("\n") + 1:]
    return text
