"""Carrying on after the app was closed: what you were listening to (or had just chosen), kept in a small file of its
own in the data folder. It never leaves the computer. Nothing is written in a Private Session.

The rules are the same as on Android (SessionLogic.kt) and the iPhone (ios/Logic/SessionLogic.swift), with the same
tests (tests/test_session.py), so the three apps can't drift apart."""
import json
import os
import time

FINDING, PLAYING, PAUSED = "finding", "playing", "paused"
CONTINUE_MS = 15 * 60 * 1000      # a song still being found is carried on with when you are back within this long
KEEP = 300                        # the most songs of a queue that are kept
MAX_BYTES = 4_000_000
FILE = "session.json"


def on_open(state, saved_at_ms, now_ms, songs):
    """"continue" = find and play it (you chose it moments ago and closed before it started); "paused" = show it as the
    song you were on, not playing (like Spotify); "none"."""
    if songs <= 0:
        return "none"
    if state == FINDING and now_ms >= saved_at_ms and now_ms - saved_at_ms <= CONTINUE_MS:
        return "continue"
    if state in (FINDING, PLAYING, PAUSED):
        return "paused"
    return "none"


def window(size, index, keep=KEEP):
    """The part of a queue of `size` songs to keep around the song at `index`: (first, last) inclusive; (-1, -1) if empty."""
    if size <= 0 or keep <= 0:
        return (-1, -1)
    i = min(max(index, 0), size - 1)
    if size <= keep:
        return (0, size - 1)
    first = min(max(i - keep // 6, 0), size - keep)
    return (first, first + keep - 1)


def start_at(saved_ms, length_ms):
    """Where a restored song starts from: its saved place, unless that is the very start or (nearly) the end."""
    return 0 if saved_ms < 5000 or (length_ms > 0 and saved_ms > length_ms - 15000) else saved_ms


def pack(state, source, songs, index, position_ms, now_ms=None):
    """The session as a plain dict. A song on this computer is kept as its path, any other as its details."""
    a, b = window(len(songs), index)
    if a < 0:
        return None
    entries = []
    for s in songs[a:b + 1]:
        track = getattr(s, "track", None)
        if getattr(s, "is_remote", False) and track is not None:
            entries.append({"track": track.to_dict()})
        else:
            entries.append({"path": str(getattr(s, "file_path", "") or "")})
    return {"v": 1, "state": state, "saved_at": int(time.time() * 1000) if now_ms is None else int(now_ms),
            "source": str(source or "")[:200], "index": min(max(index, a), b) - a,
            "position_ms": max(0, int(position_ms or 0)), "tracks": entries}


def unpack(raw, local_song, remote_song):
    """(state, saved_at, source, songs, index, position_ms) from a saved dict, or None. `local_song(path)` gives the
    scanned song for a path (None if it is gone); `remote_song(details)` builds an online song. Songs that are gone
    are left out, and the index follows the song that was playing (None if that one is gone)."""
    try:
        entries = list(raw.get("tracks") or [])[:KEEP]
        index = int(raw.get("index") or 0)
        songs, at = [], None
        for i, e in enumerate(entries):
            song = None
            if isinstance(e, dict) and isinstance(e.get("track"), dict):
                d = e["track"]
                if str(d.get("title") or "") and len(json.dumps(d)) < 20_000:
                    song = remote_song(d)
            elif isinstance(e, dict) and isinstance(e.get("path"), str) and e["path"]:
                song = local_song(e["path"])
            if song is None:
                continue
            if i == index:
                at = len(songs)
            songs.append(song)
        if at is None:
            return None
        return (str(raw.get("state") or ""), int(raw.get("saved_at") or 0), str(raw.get("source") or "")[:200],
                songs, at, max(0, int(raw.get("position_ms") or 0)))
    except (AttributeError, TypeError, ValueError):
        return None                  # a damaged file is simply no session


def save(folder, packed):
    if not packed:
        return
    from core.storage import write_private
    write_private(os.path.join(folder, FILE), json.dumps(packed))


def load(folder):
    path = os.path.join(folder, FILE)
    try:
        if os.path.getsize(path) > MAX_BYTES:
            return None
        with open(path, encoding="utf-8") as f:
            raw = json.load(f)
        return raw if isinstance(raw, dict) else None
    except (OSError, ValueError):
        return None


def forget(folder):
    try:
        os.remove(os.path.join(folder, FILE))
    except OSError:
        pass
