"""Checking for updates (no UI code).

- yt-dlp: YouTube changes often and an old yt-dlp is the usual reason full songs or downloads stop working. The
  newest official yt-dlp release (github.com/yt-dlp/yt-dlp) is checked against its published SHA-256, saved
  in Sevbify's own data folder, and used from the next start (only while it still matches that checksum).
- Sevbify: the newest release on Sevbify's GitHub page; core/app_update.py downloads and installs it.
Only GitHub is contacted, and only when online features are on.
"""
from core import downloader
from core.version import app_version

RELEASES_API = "https://api.github.com/repos/Obamna1234/Sevbify/releases"
RELEASES_PAGE = "https://github.com/Obamna1234/Sevbify/releases"


def ytdlp_version():
    return downloader.engine().ytdlp_version()


def ytdlp_age_days():
    return downloader.engine().ytdlp_age_days()


def check_ytdlp(latest_tag=None):
    """{"current", "latest", "newer"}; latest is None when GitHub couldn't be reached."""
    e = downloader.engine()
    current = e.ytdlp_version()
    latest = latest_tag if latest_tag is not None else e.ytdlp_latest_tag()
    newer = bool(latest) and e.ver_tuple(latest) > e.ver_tuple(current)
    return {"current": current, "latest": latest, "newer": newer}


MAX_YTDLP_BYTES = 40 * 1024 * 1024          # yt-dlp is a few MB; anything far bigger is not it


def _get(url, timeout=60):
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "Sevbify"})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        data = r.read(MAX_YTDLP_BYTES + 1)
    if len(data) > MAX_YTDLP_BYTES:
        raise ValueError("the download is far bigger than yt-dlp")
    return data


def ytdlp_version_inside(data):
    """The version a yt-dlp release file says it is (read from the file, never run), or ""."""
    import io
    import re
    import zipfile
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as z:
            info = z.getinfo("yt_dlp/version.py")
            if info.file_size > 64 * 1024:
                return ""
            text = z.read(info).decode("utf-8", "replace")
    except Exception:
        return ""
    m = re.search(r"""^__version__\s*=\s*['"]([0-9]{4}\.[0-9]{2}\.[0-9]{2}(?:\.[0-9]+)?)['"]""", text, re.M)
    return m.group(1) if m else ""


def download_verified_ytdlp(tag, fetch=None, dest_dir=None, signed=None, running=None):
    """Download the official yt-dlp release file and check it against the SHA-256 that yt-dlp publishes with
    the release (SHA2-256SUMS) before it's ever used. A file that doesn't match is thrown away.
    Returns (ok, message)."""
    import hashlib
    import os
    import re
    fetch = fetch or _get
    if not re.fullmatch(r"[0-9]{4}\.[0-9]{2}\.[0-9]{2}(\.[0-9]+)?", tag or ""):
        return False, "GitHub gave an unexpected yt-dlp version name."
    base = f"https://github.com/yt-dlp/yt-dlp/releases/download/{tag}/"
    try:
        sums_raw = fetch(base + "SHA2-256SUMS")
        # The checksum list comes from the same page as the file, so by itself it only shows the download isn't
        # damaged. yt-dlp also signs that list; the signature shows the list was made with yt-dlp's own key
        # (pinned in core/pgp_verify.py), so a tampered release page is refused.
        from core import pgp_verify
        try:
            signature = fetch(base + "SHA2-256SUMS.sig")
        except Exception:
            signature = b""
        if len(sums_raw) > 64 * 1024 or not (signed or pgp_verify.verify)(sums_raw, signature):
            return False, ("yt-dlp's checksum list isn't signed with yt-dlp's release key, so the update wasn't "
                           "installed. Nothing was changed.")
        sums = sums_raw.decode("utf-8", "replace")
        expected = next((line.split()[0].lower() for line in sums.splitlines()
                         if line.split()[-1:] == ["yt-dlp"]), "")
        if not re.fullmatch(r"[0-9a-f]{64}", expected):
            return False, "Couldn't find yt-dlp's checksum, so the update wasn't installed."
        data = fetch(base + "yt-dlp")
    except Exception as e:
        return False, f"Couldn't download the update ({e})."
    if hashlib.sha256(data).hexdigest() != expected:
        return False, "The downloaded yt-dlp didn't match its official checksum, so it was thrown away."
    import zipfile
    import io
    if not zipfile.is_zipfile(io.BytesIO(data)):
        return False, "The download wasn't a valid yt-dlp file, so it wasn't installed."
    e = downloader.engine()
    # yt-dlp's signature shows yt-dlp made this file, not WHICH release it is: an old (genuinely signed) yt-dlp
    # put up under a new name would pass. So the file itself must say it is the version asked for, and that
    # must not be older than the yt-dlp already in use.
    inside = ytdlp_version_inside(data)
    if e.ver_tuple(inside) != e.ver_tuple(tag) or not inside:
        return False, "The download wasn't the yt-dlp version it claimed to be, so it wasn't installed."
    if e.ver_tuple(tag) < e.ver_tuple(running if running is not None else e.ytdlp_version()):
        return False, "That yt-dlp is older than the one Sevbify already has, so it wasn't installed."
    folder = dest_dir or str(e.YTDLP_UPDATE_DIR)
    os.makedirs(folder, mode=0o700, exist_ok=True)
    import tempfile
    import time
    with _ytdlp_lock:                # two updates at once (start-up check + the Settings button) used the same file
        for old in os.listdir(folder):
            if old.endswith(".part"):            # left over from an update that was stopped half-way
                try:
                    os.remove(os.path.join(folder, old))
                except OSError:
                    pass
        for name, blob in (("yt-dlp", data), ("yt-dlp.sha256", expected.encode("ascii"))):
            fd, tmp = tempfile.mkstemp(prefix=name + ".", suffix=".part", dir=folder)   # a new name each time
            try:
                with os.fdopen(fd, "wb") as f:
                    f.write(blob)
                for attempt in range(5):         # Windows: a virus scanner may hold the new file for a moment
                    try:
                        os.replace(tmp, os.path.join(folder, name))
                        break
                    except PermissionError:
                        if attempt == 4:
                            raise
                        time.sleep(0.5)
            except OSError as err:
                try:
                    os.remove(tmp)
                except OSError:
                    pass
                return False, f"Couldn't save the update ({err}). Close other copies of Sevbify and try again."
    if not dest_dir:
        try:                                     # a data folder you chose: write down which update this computer checked
            from core import portable
            portable.note_downloaded_code(os.path.dirname(folder))
        except OSError:
            pass
    return True, "ok"


import threading as _threading
_ytdlp_lock = _threading.Lock()


def update_ytdlp(download=None):
    """Download the newest yt-dlp if it's newer. Returns (changed, message)."""
    info = check_ytdlp()
    if not info["latest"]:
        return False, "Couldn't reach GitHub to check yt-dlp. Try again later."
    if not info["newer"]:
        return False, f"yt-dlp {info['current']} is the newest version."
    ok, msg = (download or download_verified_ytdlp)(info["latest"])
    if not ok:
        return False, msg
    return True, f"yt-dlp {info['latest']} downloaded. Restart Sevbify to use it."


def check_app(net, current=None, plat="", fresh=False, include_pre=None):
    """{"current", "latest", "newer", "page", "url", "sha256", "size", "checked", "message"} for Sevbify itself.
    `url` is the download for `plat` (this computer by default; "android" / "android32" / "ios" from the phones).
    `fresh` skips the cache (for a manual "Check for updates", so a just-published release shows at once).
    `include_pre` offers pre-releases (betas); None = auto (on when the running version is itself a beta)."""
    e = downloader.engine()
    current = current or app_version()
    result = {"current": current, "latest": None, "newer": False, "page": RELEASES_PAGE, "url": "", "sha256": "",
              "size": 0, "checked": False, "message": ""}
    try:
        data = net.get_json(RELEASES_API, {"per_page": 30}, ttl=0 if fresh else 6 * 3600)
    except Exception as err:
        result["message"] = ("Couldn't check: Sevbify's releases page isn't public yet, or GitHub couldn't be "
                             f"reached ({err}).")
        return result
    result["checked"] = True
    if include_pre is None:
        include_pre = "-" in current                  # auto: beta testers also hear about new betas
    # The updater installs the .zip / .tar.gz. The Windows installer (.exe) and the Mac disk image (.dmg) are for
    # people downloading by hand, so they're left out here (otherwise "Setup.exe" could be picked by name).
    if plat not in ("android", "ios"):
        data = [dict(r, assets=[a for a in (r.get("assets") or []) if isinstance(a, dict)
                                and not str(a.get("name") or "").lower().endswith((".exe", ".dmg"))])
                if isinstance(r, dict) else r for r in (data if isinstance(data, list) else [])]
    # Android: the usual app, or (plat "android32", from a 32-bit car head unit) the 32-bit one. Each gets only its
    # own .apk, never the other (a 32-bit device can't install the 64-bit app, and the reverse).
    if plat in ("android", "android32"):
        want32 = plat == "android32"

        def _fits(a):
            name = str(a.get("name") or "").lower()
            return not name.endswith(".apk") or (("-32bit" in name) == want32)
        data = [dict(r, assets=[a for a in (r.get("assets") or []) if isinstance(a, dict) and _fits(a)])
                if isinstance(r, dict) else r for r in (data if isinstance(data, list) else [])]
        plat = "android"
    best = e.app_pick_release(data, include_pre, plat)
    if not best:
        result["message"] = ("No official release yet — turn on beta updates to get test builds."
                             if not include_pre else "No releases found.")
        return result
    result.update(latest=best["version"], page=best.get("page") or RELEASES_PAGE, url=best.get("url") or "",
                  sha256=best.get("sha256") or "", size=best.get("size") or 0,
                  newer=e.app_ver_cmp(best["version"], current) > 0)
    result["message"] = (f"Sevbify {best['version']} is available." if result["newer"]
                         else f"Sevbify {current} is the newest version.")
    return result
