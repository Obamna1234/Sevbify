"""Portable mode: keep everything (playlists, settings, caches) in a "Sevbify data" folder next to the app instead
of the usual per-user folder (AppData on Windows), e.g. to carry Sevbify on a USB stick.

It's on when that folder exists next to Sevbify.exe (or next to app.py when run from source). app.py checks this
before anything else loads; Settings → Your Library → "Keep my data next to the app" switches it on or off by
copying your data across (the old copy is left where it was, so nothing is lost if a copy goes wrong).
"""
import os
import threading
import shutil
import sys

FOLDER = "Sevbify data"


def app_folder():
    if getattr(sys, "frozen", False):
        exe = os.path.dirname(sys.executable)
        # macOS: next to Sevbify.app, not inside it
        if sys.platform == "darwin" and exe.endswith(os.path.join("Contents", "MacOS")):
            return os.path.dirname(os.path.dirname(os.path.dirname(exe)))
        return exe
    return os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def portable_dir():
    return os.path.join(app_folder(), FOLDER)


def _owned(d):
    return not hasattr(os, "getuid") or (not os.path.islink(d) and os.path.isdir(d) and os.stat(d).st_uid == os.getuid())


def apply_at_start():
    """Called first thing by app.py: use the portable folder when it exists, otherwise a folder you chose in
    Settings (written down in the usual folder), otherwise the usual folder (AppData on Windows)."""
    if os.environ.get("SEVBIFY_DATA_DIR"):
        return False
    d = portable_dir()
    if os.path.isdir(d) and _owned(d):
        os.environ["SEVBIFY_DATA_DIR"] = d
        return True
    chosen = chosen_dir()
    if chosen:
        try:
            safe = _check_downloaded_code(chosen)
        except OSError:
            safe = False
        if safe:
            os.environ["SEVBIFY_DATA_DIR"] = chosen
            return True
        # Changed downloader code that can't be removed (e.g. a write-protected stick): that folder isn't used this
        # time; the usual folder is, exactly as when the stick isn't plugged in.
    return False


# --- a data folder of your own choosing (Settings → Storage → "Data folder") ---------------------------------
# The usual folder keeps one small file saying where your data is now ("data-location.json"). Moving copies
# everything across and checks the copy; the old folder is left as it was until you click "Remove old copy".
POINTER = "data-location.json"
_pointer_lock = threading.Lock()


def _usual_dir():
    from core.storage import default_data_dir
    saved = os.environ.pop("SEVBIFY_DATA_DIR", None)
    try:
        return default_data_dir()
    finally:
        if saved is not None:
            os.environ["SEVBIFY_DATA_DIR"] = saved


def _read_pointer():
    import json
    try:
        with open(os.path.join(_usual_dir(), POINTER), encoding="utf-8") as f:
            data = json.load(f)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _write_pointer(data):
    import json
    usual = _usual_dir()
    os.makedirs(usual, exist_ok=True)
    path = os.path.join(usual, POINTER)
    if not data:
        try:
            os.remove(path)
        except OSError:
            pass
        return
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=1)
    os.replace(tmp, path)


def chosen_dir():
    """The folder you chose for your data, if it's still there (a USB stick that isn't plugged in: the usual one)."""
    d = str(_read_pointer().get("data_dir") or "")
    return d if d and os.path.isabs(d) and os.path.isdir(d) and _owned(d) else ""


def previous_dir():
    """The folder your data was copied from (kept as a backup until you remove it), or ""."""
    d = str(_read_pointer().get("previous") or "")
    return d if d and os.path.isdir(d) else ""


def has_data(folder):
    from core.storage import DATA_FILE_NAME
    return os.path.isfile(os.path.join(folder, DATA_FILE_NAME))


MARKER = ".sevbify-data-folder"          # written only into folders Sevbify itself started empty: all of it is Sevbify's


def _real(path):
    return os.path.normcase(os.path.realpath(path))


def _same(a, b):
    """The same folder, whatever it's called (shortcuts, junctions, drive letters, upper/lower case)."""
    try:
        if os.path.exists(a) and os.path.exists(b) and os.path.samefile(a, b):
            return True
    except OSError:
        pass
    return _real(a) == _real(b)


def _inside(child, parent):
    return _real(child).startswith(_real(parent).rstrip("\\/") + os.sep)


def _is_empty(folder):
    try:
        return not any(True for _ in os.scandir(folder))
    except OSError:
        return True


def target_for(folder):
    """Where your data would really go if you chose `folder`: the folder itself when it's empty or already holds
    Sevbify data, otherwise a "Sevbify data" folder inside it. So choosing Documents or a whole drive never mixes
    Sevbify's files in with yours (and "Remove old copy" can never touch your own files)."""
    folder = os.path.abspath(folder)
    if has_data(folder) or not os.path.exists(folder) or _is_empty(folder):
        return folder
    return os.path.join(folder, FOLDER)


def _files(folder):
    out = {}
    for root, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if not os.path.islink(os.path.join(root, d))]
        for n in names:
            p = os.path.join(root, n)
            if not os.path.islink(p) and not n.endswith((".part", ".tmp")):
                out[os.path.relpath(p, folder)] = os.path.getsize(p)
    return out


def _drop_downloaded_code(folder):
    """A folder from somewhere else never brings its own copy of the downloader (yt-dlp-update holds code that runs):
    Sevbify uses the one it shipped with and downloads the update again itself."""
    p = os.path.join(folder, "yt-dlp-update")

    def writable_then_again(func, path, _exc):          # Windows: a read-only file can't be deleted until it's cleared
        import stat
        os.chmod(path, stat.S_IWRITE | stat.S_IREAD)
        func(path)
    if os.path.islink(p) or os.path.isfile(p):
        os.remove(p)
    elif os.path.isdir(p):
        # "onerror" is being retired by Python (3.12 on); "onexc" takes the same kind of helper. The 32-bit car build
        # still runs on Python 3.11, which only knows the old name.
        import sys
        how = "onexc" if sys.version_info >= (3, 12) else "onerror"
        shutil.rmtree(p, **{how: writable_then_again})
    if os.path.lexists(p):
        raise OSError("The downloaded yt-dlp in that folder couldn't be removed.")


def _code_mark(folder):
    """The checksum written next to the downloaded yt-dlp update in `folder` ("" if there is none)."""
    try:
        with open(os.path.join(folder, "yt-dlp-update", "yt-dlp.sha256"), encoding="ascii") as f:
            mark = f.read().strip().lower()
        return mark if len(mark) == 64 else ""
    except (OSError, ValueError):
        return ""


def _check_downloaded_code(chosen):
    """A folder you chose can travel (a USB stick, a shared drive) and be changed somewhere else. The downloaded
    yt-dlp update in it is code, so it is only used while it is still the one this computer downloaded and checked
    (its checksum is written down in the usual folder). Anything else is removed; Sevbify fetches it again itself."""
    if os.path.lexists(os.path.join(chosen, "yt-dlp-update")):
        known = str(_read_pointer().get("downloader") or "")
        if not known or _code_mark(chosen) != known:
            _drop_downloaded_code(chosen)                # raises OSError when it can't: the folder is then not used
    return True


def note_downloaded_code(data_dir):
    """Called after Sevbify itself downloaded and checked a yt-dlp update into `data_dir` (core/updates.py)."""
    with _pointer_lock:                # never over a "Change…" happening at the same moment (this runs on a thread)
        data = _read_pointer()
        if data.get("data_dir") and _same(str(data["data_dir"]), data_dir):
            data["downloader"] = _code_mark(data_dir)
            _write_pointer(data)


def move_to(current_dir, new_dir, use_existing=False):
    """Use `new_dir` (see target_for) for your data from the next start. Unless `use_existing` (that folder already
    has Sevbify data you want to keep, e.g. from a USB stick), everything is copied there first and the copy is
    checked file by file. Nothing is moved or deleted: the old folder stays as it was. Returns the folder used;
    raises OSError if anything goes wrong."""
    new_dir = target_for(new_dir)
    cur = os.path.abspath(current_dir)
    if _same(new_dir, cur):
        raise OSError("That's the folder Sevbify is using already.")
    if _inside(new_dir, cur):
        raise OSError("Choose a folder outside Sevbify's current data folder.")
    if use_existing and not has_data(new_dir):
        raise OSError("That folder has no Sevbify data in it.")
    fresh = not os.path.exists(new_dir) or _is_empty(new_dir)
    os.makedirs(new_dir, exist_ok=True)
    probe = os.path.join(new_dir, ".sevbify-write-test")
    with open(probe, "w") as f:
        f.write("x")
    os.remove(probe)
    _drop_downloaded_code(new_dir)
    if not use_existing:
        _copy(cur, new_dir)
        want, got = _files(cur), _files(new_dir)
        missing = [k for k, size in want.items() if got.get(k) != size and k not in (POINTER, MARKER)]
        if missing:
            raise OSError(f"{len(missing)} file(s) didn't copy properly (e.g. {missing[0]}), so nothing was changed.")
        try:
            os.remove(os.path.join(new_dir, POINTER))        # the note only belongs in the usual folder
        except OSError:
            pass
    if fresh:
        with open(os.path.join(new_dir, MARKER), "w", encoding="utf-8") as f:
            f.write("Sevbify made this folder for its data. Everything in it belongs to Sevbify.\n")
    with _pointer_lock:
        if _same(new_dir, _usual_dir()):
            _write_pointer({"previous": cur})            # back to the usual folder
        else:
            _write_pointer({"data_dir": new_dir, "previous": cur, "downloader": _code_mark(new_dir)})
    return new_dir


def can_remove_previous(current_dir):
    """True when the old copy is a folder Sevbify made itself (the usual folder, the portable one, or one it started
    empty), isn't the folder in use or around it, and isn't a drive or your home folder. Only then may it be deleted."""
    old = previous_dir()
    if not old or os.path.islink(old) or not has_data(old):
        return False
    home = os.path.expanduser("~")
    if (_same(old, current_dir) or _inside(current_dir, old) or _inside(old, current_dir)
            or os.path.dirname(os.path.realpath(old)) == os.path.realpath(old) or _same(old, home) or _inside(home, old)):
        return False
    return (_same(old, _usual_dir()) or _same(old, portable_dir())
            or os.path.isfile(os.path.join(old, MARKER)))


def forget_previous():
    """Stop listing the old copy in Settings (nothing is deleted)."""
    with _pointer_lock:
        data = _read_pointer()
        data.pop("previous", None)
        _write_pointer(data)


def remove_previous(current_dir):
    """Delete the old copy left behind by a move (Settings → "Remove old copy"); see can_remove_previous."""
    old = previous_dir()
    if not old:
        return False
    if not can_remove_previous(current_dir):
        raise OSError("Sevbify didn't make that folder itself, so it won't delete it. Delete it yourself if you're sure.")
    old_abs = os.path.abspath(old)
    if _same(old_abs, _usual_dir()):
        # The old copy is the usual folder, which also holds the note saying where your data is: empty it but keep
        # the note.
        for name in os.listdir(old_abs):
            if name == POINTER:
                continue
            p = os.path.join(old_abs, name)
            if os.path.isdir(p) and not os.path.islink(p):
                shutil.rmtree(p)
            else:
                os.remove(p)
    else:
        shutil.rmtree(old_abs)
    forget_previous()
    return True


def is_portable(current_dir):
    return os.path.normcase(os.path.abspath(current_dir)) == os.path.normcase(os.path.abspath(portable_dir()))


def _copy(src, dst):
    os.makedirs(dst, exist_ok=True)
    for name in os.listdir(src):
        s, d = os.path.join(src, name), os.path.join(dst, name)
        if os.path.islink(s) or name == MARKER:
            continue                # never copy what a shortcut points at; "Sevbify made this folder" is never copied
        if os.path.isdir(s):
            shutil.copytree(s, d, dirs_exist_ok=True, symlinks=True)
        else:
            shutil.copy2(s, d)


def enable(current_dir):
    """Copy your data next to the app. Used from the next start. Raises OSError if the folder can't be written
    (e.g. the app is in Program Files)."""
    target = portable_dir()
    probe = os.path.join(app_folder(), ".sevbify-write-test")
    with open(probe, "w") as f:
        f.write("x")
    os.remove(probe)
    _copy(current_dir, target)
    return target


def disable(current_dir, normal_dir):
    """Copy your data back to the usual folder and rename the portable one so it's no longer used."""
    _copy(current_dir, normal_dir)
    old = portable_dir() + " (not used)"
    n = 2
    while os.path.exists(old):
        old = f"{portable_dir()} (not used {n})"
        n += 1
    os.rename(portable_dir(), old)
    return normal_dir
