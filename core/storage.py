"""Saving and loading user data (playlists + settings) as a versioned JSON file.

File location (Windows): %APPDATA%\\Sevbify\\library.json
The file is written atomically (temp file + rename) so a crash or power cut
while saving can't leave a half-written file. If the file is unreadable it is
renamed to library.corrupt-<timestamp>.json and the app starts with defaults,
so the user's data is never silently thrown away.
"""
import json
import re
import os
import sys
import time
from dataclasses import dataclass, field
from typing import Any, Dict, List

from .paths import AUDIO_FOLDER, to_stored_path, from_stored_path

APP_DIR_NAME = "Sevbify"
# Folders used under the app's earlier names; data is copied from the newest one once.
LEGACY_APP_DIR_NAMES = ["Aurvo", "Custom Spotify Replica"]  # newest first
SCHEMA_VERSION = 1
DATA_FILE_NAME = "library.json"


def default_data_dir() -> str:
    if os.environ.get("SEVBIFY_DATA_DIR"):            # the Android app keeps everything in its own folder
        return os.environ["SEVBIFY_DATA_DIR"]
    if sys.platform == "win32":
        base = os.environ.get("APPDATA") or os.path.expanduser("~\\AppData\\Roaming")
    elif sys.platform == "darwin":
        base = os.path.expanduser("~/Library/Application Support")
    else:
        base = os.environ.get("XDG_DATA_HOME") or os.path.expanduser("~/.local/share")
    return os.path.join(base, APP_DIR_NAME)


def keep_private(folder: str) -> None:
    """Only you can open Sevbify's data folder and the files in it (Mac and Linux; on Windows the AppData
    folder is already yours alone). Other accounts on a shared computer can't read your playlists,
    history or music-server sign-ins."""
    if os.name != "posix" or not os.path.isdir(folder):
        return
    try:
        os.chmod(folder, 0o700)
        for name in os.listdir(folder):
            p = os.path.join(folder, name)
            if os.path.isfile(p) and not os.path.islink(p):
                os.chmod(p, 0o600)
    except OSError:
        pass


def write_private(path: str, text: str) -> None:
    """Write a file safely (all or nothing) that only you can read."""
    tmp = path + ".tmp"
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def migrate_legacy_data(new_dir: str) -> bool:
    """Copy playlists/settings saved under the app's old name into new_dir.

    Runs only if new_dir has no library.json yet. The old folder is left in
    place as a backup. Returns True if something was copied.
    """
    import shutil
    if os.path.exists(os.path.join(new_dir, DATA_FILE_NAME)):
        return False
    parent = os.path.dirname(new_dir)
    for old_name in LEGACY_APP_DIR_NAMES:
        old_dir = os.path.join(parent, old_name)
        old_file = os.path.join(old_dir, DATA_FILE_NAME)
        if os.path.isfile(old_file):
            os.makedirs(new_dir, exist_ok=True)
            shutil.copy2(old_file, os.path.join(new_dir, DATA_FILE_NAME))
            return True
    return False


def _times_ok(times, count):
    """A list of `count` sensible times (whole seconds, 0 to the year 2200)."""
    return (isinstance(times, list) and len(times) == count
            and all(isinstance(x, (int, float)) and not isinstance(x, bool) and x == x and 0 <= x < 7.3e9 for x in times))


@dataclass
class StoredPlaylist:
    name: str
    # Each entry is either an absolute file path (str) or, for a song that is
    # not on this computer yet, a dict like {"pending": {"title":..., "artist":...}}.
    tracks: List[Any] = field(default_factory=list)
    folder: str = ""             # Your Library folder ("" = none)
    created: float = 0.0
    last_played: float = 0.0
    cover: str = ""              # custom cover picture
    origin: str = ""             # where it came from: "" made in Sevbify | "spotify" | "apple" | "deezer" | "jamendo" | "soundcloud" | "file"
    description: str = ""        # Edit details → Description (up to 300 characters, shown under the name)
    pinned: bool = False         # Pin playlist: kept at the top of Your Library
    cover_history: List[str] = field(default_factory=list)   # the last 3 covers before this one ("" = song covers)
    source_link: str = ""        # the link it was imported from (for "Check for new songs"); "" otherwise
    kind: str = ""               # "" a playlist, or "album" (an album saved from its link)
    # When each song was added, one whole number of seconds per entry of `tracks` (0 = it was there before times were
    # kept). None = a save made before times were kept: the songs count as added in the order they stand in.
    added: Any = None


@dataclass
class UserData:
    volume: int = 80
    muted: bool = False
    music_folders: List[str] = field(default_factory=lambda: [AUDIO_FOLDER])
    playlists: List[StoredPlaylist] = field(default_factory=list)
    shuffle: bool = False
    repeat: str = "off"                 # "off" | "all" | "one"
    right_panel: str = "nowplaying"     # "" | "queue" | "nowplaying"
    right_panel_width: int = 340        # dragged wider / narrower by its left edge, like Spotify
    online_enabled: bool = True         # Settings -> Online features
    lastfm_api_key: str = ""
    jamendo_client_id: str = ""
    download_source: str = "Bandcamp + YouTube"   # Settings -> Downloads (see core/downloader.SOURCES)
    download_notice_accepted: bool = False        # the one-time notice about downloading/streaming
    whats_new_seen: float = 0.0                   # the bell's dot: things newer than this are new
    phone_remote: bool = True                     # Settings: paired phones may control music here (remote, Jam)
    spotify_full: bool = False                    # Settings: read whole Spotify playlists (web player, anonymous)
    tour_seen: bool = False                       # the feature tour was closed with "Don't show this again"
    stream_full: bool = True                      # Settings: play full songs you don't have (else previews)
    download_folder: str = ""                     # Settings: where downloads go ("" = automatic)
    use_browser_cookies: bool = False             # Settings: let YouTube downloads use Chrome's sign-in
    download_quality: str = "best"                # Settings: "best" (original) | "mp3" | "small" (core/quality)
    audiobook_quality: str = "standard"           # Settings: "standard" (64 kbps) | "high" (128 kbps)
    video_quality: str = "auto"                   # Settings: video podcasts "auto" | "360" | "480" | "720" | "1080"
    show_playlist_origin: bool = False            # Settings: coloured border = where a playlist came from
    skip_sponsors: bool = True                    # Settings: SponsorBlock for YouTube episodes (hash prefix only)
    ad_free_podcasts: bool = True                 # Settings: play a podcast episode's YouTube version (no inserted ads)
    lyrics_enabled: bool = True                   # Settings: Lyrics button (your .lrc files, or LRCLIB online)
    audio_device: str = ""                        # Connect: VLC output device id ("" = Windows' default)
    playlist_files: bool = True                   # Settings: keep .m3u8 playlist files next to downloads
    folders: List[str] = field(default_factory=list)   # Your Library folders, in order
    library_sort: str = "recents"                 # "recents" | "added" | "alpha"
    library_view: str = "list"                    # "list" | "compact" | "grid"
    library_collapsed: bool = False               # Your Library shrunk to a strip of covers
    explicit_ok: bool = True   # Settings: allow songs marked explicit (online results)
    autoplay: bool = True   # Settings: keep playing similar songs when the queue ends
    fade_seconds: int = 0   # Settings: fade out/in between songs (0 = off)
    normalize: bool = False   # Settings: Volume levelling (core/loudness.py)
    mono: bool = False        # Settings: Mono audio (needs restart)
    speed: float = 1.0        # podcast / audiobook playback speed
    smart_downloads: bool = False   # Settings: download songs you keep playing (core/smart_downloads.py)
    smart_dl_day: str = ""     # "YYYYMMDD:n": how many smart downloads today
    eq_enabled: bool = False   # Settings: equaliser on
    eq_preset: str = 'Flat'   # equaliser preset name (or 'Custom')
    eq_bands: List[float] = field(default_factory=lambda: [0.0] * 10)   # 10 values in dB (-20..20)
    eq_points: List[float] = field(default_factory=list)   # Spotify's 6 dots as shown ([] = work out from eq_bands)
    np_on_play: bool = True   # Settings: open the Now playing panel when you play
    notify_track: bool = False   # Settings: desktop notification when the song changes
    canvas_enabled: bool = True   # Settings: Canvas loop videos
    canvas_auto: bool = True      # Settings: Canvas from music videos (core/canvas_loops.py)
    canvas_cache_mb: int = 200    # its size limit
    canvas_keep_downloads: bool = True   # a downloaded song keeps its clip (loops offline)
    phone_link: bool = True       # Settings → Your phone: listen for paired phones on the local network
    zoom: int = 100   # Settings: zoom level in % (applies after restart)
    startup: str = 'no'   # Settings: open after login (Windows)
    close_to_tray: bool = False   # Settings: close button minimises to the tray
    proxy_mode: str = 'auto'   # Settings: proxy (applies after restart)
    proxy_url: str = ''   # e.g. http://127.0.0.1:8080
    hw_accel: bool = True   # Settings: hardware acceleration (applies after restart)
    language: str = ""      # Settings: Sevbify's language ("" = the computer's; applies after restart)
    save_space: bool = True  # Settings: keep downloaded podcasts / audiobooks as small Opus files
    auto_update_check: bool = True   # Settings: check GitHub once a day for a new Sevbify / yt-dlp
    last_update_check: float = 0.0
    update_asked: str = ""     # the newest version Sevbify already offered to install (asked once per version)
    disabled_folders: List[str] = field(default_factory=list)   # music folders switched off in Settings
    recent: List[str] = field(default_factory=list)       # recently played file paths
    # What you listened to ([artist, title, unix time], newest last, at most 5000), for the Made for you
    # playlists (core/discovery.py). Only on this computer; nothing is recorded during a Private session.
    listens: List[list] = field(default_factory=list)
    hidden_songs: List[dict] = field(default_factory=list)       # core/hidden.py
    hidden_artists: List[dict] = field(default_factory=list)
    hide_note_seen: bool = False                                 # "You can bring it back in Settings" shown once
    taste_excluded: List[str] = field(default_factory=list)      # "artist|title" keys left out of mixes and Wrapped
    recent_searches: List[str] = field(default_factory=list)  # Search ▸ Recent searches (newest first, max 30)
    save_for_later: Dict[str, list] = field(default_factory=dict)  # genre -> [song dicts]
    shows: List[dict] = field(default_factory=list)       # followed podcasts / YouTube channels (Show dicts)
    books: List[dict] = field(default_factory=list)       # audiobooks in Your Library (Book dicts)
    resume: Dict[str, dict] = field(default_factory=dict) # episode / chapter key -> {"ms", "t", "track", "show"}
    finished: List[str] = field(default_factory=list)     # episode / chapter keys listened to the end
    saved_episodes: List[dict] = field(default_factory=list)  # Your Episodes: episode track dicts (newest first)
    loudness: Dict[str, float] = field(default_factory=dict)  # song key -> measured LUFS (Volume levelling)
    offline: Dict[str, str] = field(default_factory=dict) # episode / chapter key -> downloaded file
    offline_info: Dict[str, dict] = field(default_factory=dict)  # same keys -> {"track", "show", "book", "t"}
    # Song file in a playlist -> {"title", "artist", "album", "ms"}, so a moved or deleted file still shows what it
    # was and can be played online or downloaded again.
    song_info: Dict[str, dict] = field(default_factory=dict)
    is_new: bool = True        # True when no save file existed yet (first run)
    load_warning: str = ""     # message for the user if the file had to be reset


# Settings → Reset: which values go back to how Sevbify starts. Never your playlists, folders, downloads,
# podcasts or keys you typed in.
APPEARANCE_SETTINGS = ("zoom", "library_view", "library_sort", "library_collapsed", "right_panel", "right_panel_width", "np_on_play",
                       "canvas_enabled")
ALL_SETTINGS = APPEARANCE_SETTINGS + (
    "volume", "muted", "shuffle", "repeat", "online_enabled", "download_source", "stream_full", "use_browser_cookies",
    "download_quality", "audiobook_quality", "video_quality", "lyrics_enabled", "show_playlist_origin", "skip_sponsors",
    "ad_free_podcasts", "playlist_files", "explicit_ok", "autoplay", "fade_seconds", "normalize", "mono", "smart_downloads", "eq_enabled", "eq_preset", "eq_bands", "eq_points",
    "notify_track", "startup", "close_to_tray", "proxy_mode", "proxy_url", "hw_accel", "auto_update_check",
    "disabled_folders", "language", "save_space", "phone_link")


def default_settings(which="all"):
    """{name: default value} for Settings → Reset ("appearance" or "all")."""
    fresh = UserData()
    names = APPEARANCE_SETTINGS if which == "appearance" else ALL_SETTINGS
    return {n: getattr(fresh, n) for n in names}


ZOOM_LEVELS = (50, 67, 75, 80, 90, 100, 110, 125, 150, 175, 200)   # like Spotify's (Ctrl + / Ctrl -)


def _bands(value):
    """Ten equaliser values in dB, clamped to VLC's range."""
    out = [0.0] * 10
    if isinstance(value, list):
        for i, v in enumerate(value[:10]):
            out[i] = max(-20.0, min(20.0, float(v)))
    return out


def _store_track(t):
    if isinstance(t, dict):
        return t
    return to_stored_path(t)


def _load_track(t):
    if isinstance(t, dict):
        return t if isinstance(t.get("pending"), dict) else None
    return from_stored_path(str(t))


class Storage:
    def __init__(self, data_dir: str = None):
        self.data_dir = data_dir or default_data_dir()
        if data_dir is None:
            try:
                migrate_legacy_data(self.data_dir)
            except OSError as e:
                print(f"Could not copy data from the old app folder: {e}")
        self.path = os.path.join(self.data_dir, DATA_FILE_NAME)

    # ------------------------------------------------------------------
    def load(self) -> UserData:
        if not os.path.exists(self.path):
            return UserData()
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                raw = json.load(f)
            return self._from_dict(raw)
        except Exception as e:
            backup = self._quarantine()
            data = UserData()
            data.is_new = False
            data.load_warning = (
                f"Your saved library could not be read ({e}). "
                f"A copy was kept at {backup} and defaults were loaded."
            )
            print(data.load_warning)
            return data

    def save(self, data: UserData) -> None:
        os.makedirs(self.data_dir, mode=0o700, exist_ok=True)
        payload = {
            "version": SCHEMA_VERSION,
            "settings": {
                "volume": int(data.volume),
                "muted": bool(data.muted),
                "music_folders": [to_stored_path(p) for p in data.music_folders],
                "shuffle": bool(data.shuffle),
                "repeat": data.repeat if data.repeat in ("off", "all", "one") else "off",
                "right_panel": data.right_panel,
                "right_panel_width": int(data.right_panel_width),
                "online_enabled": bool(data.online_enabled),
                "lastfm_api_key": data.lastfm_api_key,
                "jamendo_client_id": data.jamendo_client_id,
                "download_source": data.download_source,
                "download_notice_accepted": bool(data.download_notice_accepted),
                "tour_seen": bool(data.tour_seen),
                "spotify_full": bool(data.spotify_full),
                "phone_remote": bool(data.phone_remote),
                "whats_new_seen": float(data.whats_new_seen),
                "stream_full": bool(data.stream_full),
                "download_folder": to_stored_path(data.download_folder) if data.download_folder else "",
                "use_browser_cookies": bool(data.use_browser_cookies),
                "download_quality": data.download_quality,
                "audiobook_quality": data.audiobook_quality,
                "video_quality": data.video_quality,
                "lyrics_enabled": bool(data.lyrics_enabled),
                "show_playlist_origin": bool(data.show_playlist_origin),
                "skip_sponsors": bool(data.skip_sponsors),
                "ad_free_podcasts": bool(data.ad_free_podcasts),
                "audio_device": data.audio_device,
                "playlist_files": bool(data.playlist_files),
                "folders": list(data.folders),
                "library_sort": data.library_sort,
                "library_view": data.library_view,
                "library_collapsed": bool(data.library_collapsed),
                "explicit_ok": data.explicit_ok,
                "autoplay": data.autoplay,
                "fade_seconds": data.fade_seconds,
                "normalize": data.normalize,
                "mono": bool(data.mono),
                "speed": float(data.speed),
                "smart_downloads": bool(data.smart_downloads),
                "smart_dl_day": str(data.smart_dl_day)[:20],
                "eq_enabled": data.eq_enabled,
                "eq_preset": data.eq_preset,
                "eq_bands": list(data.eq_bands),
                "eq_points": list(data.eq_points),
                "np_on_play": data.np_on_play,
                "notify_track": data.notify_track,
                "canvas_enabled": data.canvas_enabled,
                "canvas_auto": bool(data.canvas_auto), "canvas_cache_mb": int(data.canvas_cache_mb),
                "canvas_keep_downloads": bool(data.canvas_keep_downloads),
                "phone_link": data.phone_link,
                "zoom": data.zoom,
                "startup": data.startup,
                "close_to_tray": data.close_to_tray,
                "proxy_mode": data.proxy_mode,
                "proxy_url": data.proxy_url,
                "hw_accel": data.hw_accel,
                "language": data.language,
                "save_space": bool(data.save_space),
                "auto_update_check": bool(data.auto_update_check),
                "last_update_check": float(data.last_update_check or 0),
                "update_asked": str(data.update_asked or "")[:40],
                "disabled_folders": [to_stored_path(p) for p in data.disabled_folders],
            },
            "playlists": [
                {"name": p.name, "tracks": [_store_track(t) for t in p.tracks],
                 **({"folder": p.folder} if p.folder else {}),
                 **({"created": round(p.created, 3)} if p.created else {}),
                 **({"last_played": round(p.last_played, 3)} if p.last_played else {}),
                 **({"cover": to_stored_path(p.cover)} if p.cover else {}),
                 **({"origin": p.origin} if getattr(p, "origin", "") else {}),
                 **({"description": p.description[:300]} if getattr(p, "description", "") else {}),
                 **({"pinned": True} if getattr(p, "pinned", False) else {}),
                 **({"source_link": p.source_link[:500]} if getattr(p, "source_link", "") else {}),
                 **({"kind": "album"} if getattr(p, "kind", "") == "album" else {}),
                 **({"added": [int(x) for x in p.added]} if _times_ok(getattr(p, "added", None), len(p.tracks)) else {}),
                 **({"cover_history": [to_stored_path(c) if c else "" for c in p.cover_history[:3]]}
                    if getattr(p, "cover_history", None) else {})}
                for p in data.playlists
            ],
            "recent": [to_stored_path(t) for t in data.recent],
            "listens": [list(x) for x in data.listens[-5000:]],
            "hidden_songs": list(data.hidden_songs), "hidden_artists": list(data.hidden_artists),
            "hide_note_seen": bool(data.hide_note_seen),
            "taste_excluded": list(data.taste_excluded)[-2000:],
            "recent_searches": list(data.recent_searches[:30]),
            "save_for_later": data.save_for_later,
            "shows": data.shows,
            "books": data.books,
            "resume": data.resume,
            "finished": data.finished[-2000:],
            "saved_episodes": data.saved_episodes[:500],
            "loudness": dict(list(data.loudness.items())[-5000:]),
            "offline": {k: to_stored_path(v) for k, v in data.offline.items()},
            "offline_info": {k: v for k, v in data.offline_info.items() if k in data.offline},
            "song_info": {to_stored_path(k): v for k, v in data.song_info.items()},
        }
        write_private(self.path, json.dumps(payload, ensure_ascii=False, indent=2))

    # ------------------------------------------------------------------
    def _from_dict(self, raw) -> UserData:
        if not isinstance(raw, dict):
            raise ValueError("unexpected file format")
        version = raw.get("version", 1)
        if version > SCHEMA_VERSION:
            raise ValueError(f"file was saved by a newer version of the app (v{version})")

        settings = raw.get("settings", {}) or {}
        data = UserData(is_new=False)
        data.volume = max(0, min(100, int(settings.get("volume", data.volume))))
        data.muted = bool(settings.get("muted", False))
        folders = settings.get("music_folders")
        if isinstance(folders, list):
            data.music_folders = [from_stored_path(str(p)) for p in folders]
        data.shuffle = bool(settings.get("shuffle", False))
        data.repeat = settings.get("repeat", "off") if settings.get("repeat") in ("off", "all", "one") else "off"
        try:
            data.right_panel_width = min(720, max(300, int(settings.get("right_panel_width", 340))))
        except (TypeError, ValueError):
            data.right_panel_width = 340
        data.right_panel = settings.get("right_panel", "") if settings.get("right_panel") in ("", "queue", "nowplaying") else ""
        data.online_enabled = bool(settings.get("online_enabled", True))
        data.lastfm_api_key = str(settings.get("lastfm_api_key", "") or "")
        data.jamendo_client_id = str(settings.get("jamendo_client_id", "") or "")
        if settings.get("download_source") in ("Bandcamp + YouTube", "Bandcamp only", "YouTube only"):
            data.download_source = settings["download_source"]
        data.download_notice_accepted = bool(settings.get("download_notice_accepted", False))
        data.tour_seen = bool(settings.get("tour_seen", False))
        data.spotify_full = bool(settings.get("spotify_full", False))
        data.phone_remote = bool(settings.get("phone_remote", True))
        try:
            data.whats_new_seen = float(settings.get("whats_new_seen", 0) or 0)
        except (TypeError, ValueError):
            data.whats_new_seen = 0.0
        data.stream_full = bool(settings.get("stream_full", True))
        folder = settings.get("download_folder") or ""
        data.download_folder = from_stored_path(folder) if folder else ""
        data.use_browser_cookies = bool(settings.get("use_browser_cookies", False))
        from core import quality as _q
        data.download_quality = _q.song_quality(settings.get("download_quality"))
        data.audiobook_quality = settings.get("audiobook_quality") if settings.get("audiobook_quality") in \
            _q.AUDIOBOOK_QUALITIES else _q.DEFAULT_AUDIOBOOK_QUALITY
        data.video_quality = str(settings.get("video_quality")) if str(settings.get("video_quality")) in \
            _q.VIDEO_QUALITIES else _q.DEFAULT_VIDEO_QUALITY
        data.lyrics_enabled = bool(settings.get("lyrics_enabled", True))
        data.show_playlist_origin = bool(settings.get("show_playlist_origin", False))
        data.skip_sponsors = bool(settings.get("skip_sponsors", True))
        data.ad_free_podcasts = bool(settings.get("ad_free_podcasts", True))
        data.audio_device = str(settings.get("audio_device") or "")
        data.playlist_files = bool(settings.get("playlist_files", True))
        data.folders = [str(f) for f in settings.get("folders", []) or [] if str(f).strip()]
        data.library_sort = settings.get("library_sort") if settings.get("library_sort") in ("recents", "added", "alpha") \
            else "recents"
        data.library_view = settings.get("library_view") if settings.get("library_view") in ("list", "compact", "grid") \
            else "list"
        data.library_collapsed = bool(settings.get("library_collapsed", False))
        try:
            data.explicit_ok = bool(settings.get('explicit_ok', True))
        except (TypeError, ValueError):
            pass
        try:
            data.autoplay = bool(settings.get('autoplay', True))
        except (TypeError, ValueError):
            pass
        try:
            data.fade_seconds = max(0, min(12, int(settings.get('fade_seconds', 0) or 0)))
        except (TypeError, ValueError):
            pass
        try:
            data.normalize = bool(settings.get('normalize', False))
            data.mono = settings.get('mono') is True
            data.smart_downloads = settings.get('smart_downloads') is True
            data.smart_dl_day = str(settings.get('smart_dl_day') or "")[:20]
            sp = settings.get('speed', 1.0)
            data.speed = max(0.5, min(3.0, float(sp))) if isinstance(sp, (int, float)) else 1.0
        except (TypeError, ValueError):
            pass
        try:
            data.eq_enabled = bool(settings.get('eq_enabled', False))
        except (TypeError, ValueError):
            pass
        try:
            data.eq_preset = str(settings.get('eq_preset', 'Flat') or 'Flat')
        except (TypeError, ValueError):
            pass
        try:
            data.eq_bands = _bands(settings.get('eq_bands'))
        except (TypeError, ValueError):
            pass
        try:
            pts = settings.get('eq_points')
            data.eq_points = ([max(-12.0, min(12.0, float(v))) for v in pts[:6]]
                              if isinstance(pts, list) and len(pts) == 6 else [])
        except (TypeError, ValueError):
            data.eq_points = []
        try:
            data.np_on_play = bool(settings.get('np_on_play', True))
        except (TypeError, ValueError):
            pass
        try:
            data.notify_track = bool(settings.get('notify_track', False))
        except (TypeError, ValueError):
            pass
        try:
            data.canvas_enabled = bool(settings.get('canvas_enabled', True))
            data.canvas_auto = bool(settings.get("canvas_auto", True))
            try:
                data.canvas_cache_mb = max(0, min(5000, int(settings.get("canvas_cache_mb", 200))))
            except (TypeError, ValueError):
                data.canvas_cache_mb = 200
            data.canvas_keep_downloads = bool(settings.get("canvas_keep_downloads", True))
            data.phone_link = bool(settings.get('phone_link', True))
        except (TypeError, ValueError):
            pass
        try:
            data.zoom = int(settings.get('zoom', 100)) if int(settings.get('zoom', 100) or 100) in ZOOM_LEVELS else 100
        except (TypeError, ValueError):
            pass
        try:
            data.startup = settings.get('startup') if settings.get('startup') in ('no', 'yes', 'minimized') else 'no'
        except (TypeError, ValueError):
            pass
        try:
            data.close_to_tray = bool(settings.get('close_to_tray', False))
        except (TypeError, ValueError):
            pass
        try:
            data.proxy_mode = settings.get('proxy_mode') if settings.get('proxy_mode') in ('auto', 'none', 'http') else 'auto'
        except (TypeError, ValueError):
            pass
        try:
            data.proxy_url = str(settings.get('proxy_url', '') or '')
        except (TypeError, ValueError):
            pass
        try:
            data.hw_accel = bool(settings.get('hw_accel', True))
            from core import i18n as _i18n
            lang = str(settings.get("language") or "")
            data.language = lang if lang in _i18n.CODES else ""
            data.save_space = bool(settings.get("save_space", True))
            data.auto_update_check = bool(settings.get("auto_update_check", True))
            try:
                data.last_update_check = float(settings.get("last_update_check") or 0)
            except (TypeError, ValueError):
                data.last_update_check = 0.0
            data.update_asked = str(settings.get("update_asked") or "")[:40]
        except (TypeError, ValueError):
            pass
        try:
            data.disabled_folders = [from_stored_path(str(p)) for p in settings.get('disabled_folders', []) or []]
        except (TypeError, ValueError):
            pass
        data.recent = [from_stored_path(str(t)) for t in raw.get("recent", []) or [] if isinstance(t, str)]
        data.listens = [[str(x[0])[:200], str(x[1])[:300], int(x[2])] for x in (raw.get("listens") or [])[-5000:]
                        if isinstance(x, list) and len(x) == 3 and isinstance(x[0], str) and isinstance(x[1], str)
                        and isinstance(x[2], int) and not isinstance(x[2], bool)]
        from core import hidden as _hidden
        data.hidden_songs = _hidden._clean(raw.get("hidden_songs") if isinstance(raw.get("hidden_songs"), list) else [], "song")
        data.hidden_artists = _hidden._clean(raw.get("hidden_artists") if isinstance(raw.get("hidden_artists"), list) else [],
                                             "artist")
        data.hide_note_seen = bool(raw.get("hide_note_seen", False))
        data.taste_excluded = [str(k)[:500] for k in (raw.get("taste_excluded") or []) if isinstance(k, str)][-2000:]
        data.recent_searches = [str(q)[:200] for q in raw.get("recent_searches", []) or [] if str(q).strip()][:30]
        data.shows = [d for d in raw.get("shows", []) or [] if isinstance(d, dict) and (d.get("feed_url") or d.get("apple_id"))]
        data.books = [d for d in raw.get("books", []) or [] if isinstance(d, dict) and d.get("identifier")]
        resume = raw.get("resume", {}) or {}
        data.resume = {str(k): v for k, v in resume.items() if isinstance(v, dict) and "ms" in v} \
            if isinstance(resume, dict) else {}
        data.finished = [str(k) for k in raw.get("finished", []) or []]
        lo = raw.get("loudness") or {}
        data.loudness = {str(k)[:600]: float(v) for k, v in (lo.items() if isinstance(lo, dict) else [])
                         if isinstance(v, (int, float)) and -70 < v < 10}
        data.saved_episodes = [d for d in raw.get("saved_episodes", []) or []
                               if isinstance(d, dict) and d.get("title") and d.get("source_id")][:500]
        offline = raw.get("offline", {}) or {}
        data.offline = {str(k): from_stored_path(str(v)) for k, v in offline.items()} if isinstance(offline, dict) else {}
        info = raw.get("offline_info", {}) or {}
        data.offline_info = {str(k): v for k, v in info.items() if isinstance(v, dict) and isinstance(v.get("track"), dict)} \
            if isinstance(info, dict) else {}
        si = raw.get("song_info", {}) or {}
        data.song_info = {}
        for k, v in (si.items() if isinstance(si, dict) else ()):
            if not isinstance(v, dict) or not isinstance(v.get("title"), str):
                continue
            entry = {f: v[f] for f in ("title", "artist", "album") if isinstance(v.get(f), str)}
            if isinstance(v.get("ms"), int) and not isinstance(v.get("ms"), bool) and v["ms"] >= 0:
                entry["ms"] = v["ms"]
            data.song_info[from_stored_path(str(k))] = entry
        sfl = raw.get("save_for_later", {}) or {}
        data.save_for_later = {str(k): list(v) for k, v in sfl.items() if isinstance(v, list)} if isinstance(sfl, dict) else {}

        playlists = []
        for item in raw.get("playlists", []) or []:
            name = str(item.get("name", "")).strip()
            if not name:
                continue
            tracks = [_load_track(t) for t in item.get("tracks", []) or []]
            # the "added" times run alongside the tracks as they were written; a track that can't be read takes its
            # time with it. Anything odd (wrong length, not numbers) = no times, never a crash.
            times = item.get("added")
            times = ([int(x) for x, t in zip(times, tracks) if t is not None]
                     if _times_ok(times, len(tracks)) else None)
            tracks = [t for t in tracks if t is not None]
            def num(key):
                try:
                    return float(item.get(key) or 0)
                except (TypeError, ValueError):
                    return 0.0
            folder = str(item.get("folder") or "")
            cover = item.get("cover") or ""
            origin = str(item.get("origin") or "")
            playlists.append(StoredPlaylist(name, tracks, folder if folder in data.folders else "",
                                            num("created"), num("last_played"),
                                            from_stored_path(str(cover)) if cover else "",
                                            origin if (origin in ("spotify", "apple", "deezer", "jamendo", "soundcloud", "youtube", "bandcamp", "file", "link", "liked")
                                                      or re.fullmatch(r"server:[0-9a-f]{12}", origin)) else "",
                                            str(item.get("description") or "")[:300] if isinstance(item.get("description"), str) else "",
                                            item.get("pinned") is True,
                                            [from_stored_path(str(c)) if c else "" for c in (item.get("cover_history") or [])[:3]
                                             if isinstance(c, str)] if isinstance(item.get("cover_history"), list) else [],
                                            item["source_link"] if (isinstance(item.get("source_link"), str)
                                                                    and item["source_link"].startswith("https://")
                                                                    and len(item["source_link"]) <= 500) else "",
                                            "album" if item.get("kind") == "album" else "", times))
        data.playlists = playlists
        return data

    def _quarantine(self) -> str:
        backup = os.path.join(self.data_dir, f"library.corrupt-{time.strftime('%Y%m%d-%H%M%S')}.json")
        try:
            os.replace(self.path, backup)
        except OSError:
            backup = self.path
        return backup
