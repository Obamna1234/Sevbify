"""Automatic Canvas: a short, silent loop cut from the song's official music video on YouTube (Spotify's Canvas
videos aren't available to other apps). Settings → Canvas from music videos; your own Canvas videos always win.

How it stays small and private:
- One clip per song: about 8 seconds, no sound, at most 720p, re-encoded small (usually 0.5-1.5 MB). The whole
  video is never downloaded: only those seconds are fetched.
- Clips live in a cache with a size limit (default 200 MB). The clips played longest ago are removed first, so it
  never grows past the limit. Settings shows its size and has Clear.
- A downloaded song keeps its clip next to it (in a "canvas" folder beside the song), so it loops offline too.
- The lookup is the same YouTube search Sevbify already uses for full songs: only the song's name is sent.
- Only a video that really is the song's official music video is used (title has the song and says it's the
  official/music video, or it's on the artist's own / VEVO channel). Lyric videos, live shows, covers, reactions
  and "audio" uploads are skipped. No match: no Canvas, nothing guessed.

The clip is landscape (16:9). The side panel shows its middle, tall like Spotify's Canvas; the expanded view and
full screen show it whole.
"""
import hashlib
import os
import re
import shutil
import subprocess

from core import ffsafe
import tempfile
import threading
import time

STILL_BYTES = 150_000          # an 8-second clip smaller than this is a still picture, not a video
CLIP_SECONDS = 8
DEFAULT_LIMIT_MB = 200
_lock = threading.Lock()
_misses = {}                 # key -> time: songs without a music video aren't searched again for a day
SKIP_WORDS = ("lyric", "lyrics", "live", "cover", "reaction", "karaoke", "audio", "remix", "instrumental", "8d",
              "slowed", "sped up", "nightcore", "tutorial", "lesson", "behind the scenes", "teaser", "trailer",
              "interview", "fan made", "fanmade", "amv")
VIDEO_WORDS = ("official video", "official music video", "music video", "official mv", "(mv)", "[mv]", "videoclip",
               "video oficial", "clip officiel")


def _norm(s):
    return " ".join(re.findall(r"\w+", (s or "").casefold()))


def key(artist, title):
    return hashlib.sha1(f"{_norm(artist)}|{_norm(title)}".encode()).hexdigest()[:24]


def cache_dir(data_dir):
    return os.path.join(data_dir, "canvas-cache")


def cached(data_dir, artist, title):
    p = os.path.join(cache_dir(data_dir), key(artist, title) + ".mp4")
    if os.path.isfile(p):
        try:
            os.utime(p)                  # recently played: kept longest
        except OSError:
            pass
        return p
    return ""


def is_music_video(entry, artist, title):
    """True if this search result is the song's official music video."""
    name = _norm(entry.get("title"))
    channel = _norm(entry.get("channel") or entry.get("uploader"))
    want = _norm(title)
    if not want or want not in name:
        return False
    raw = (entry.get("title") or "").casefold()
    if any(w in raw for w in SKIP_WORDS) and not any(w in _norm(title) for w in ("live", "remix", "cover")):
        return False
    dur = entry.get("duration") or 0
    if dur and (dur < 60 or dur > 900):
        return False
    says_video = any(w in raw for w in VIDEO_WORDS)
    artist_n = _norm(artist).replace(" ", "")
    own_channel = bool(artist_n) and (artist_n in channel.replace(" ", "") or channel.endswith("vevo"))
    return says_video or own_channel


def find_music_video(search, artist, title):
    """The official music video's URL, or "". `search(query, n)` returns YouTube results (dicts with title,
    channel, duration, url/id), e.g. sevby_engine.search_youtube_candidates."""
    for entry in search(f"{artist} {title} official music video", 8) or []:
        if is_music_video(entry, artist, title):
            vid = entry.get("id") or ""
            url = entry.get("url") or (f"https://www.youtube.com/watch?v={vid}" if vid else "")
            if re.match(r"^https://(www\.)?youtube\.com/watch\?v=[\w-]{6,20}$", url):
                return url
    return ""


def _ffmpeg():
    try:
        from core import downloader
        return downloader.engine().ffmpeg_path()
    except Exception:
        return shutil.which("ffmpeg") or ""


def is_still(path, ffmpeg=None, run=subprocess.run):
    """True when a clip's picture doesn't move for (nearly) all of it: a music video that is only the cover standing
    on screen. Such a clip can be far bigger than STILL_BYTES when the picture is detailed (beta.53 showed the cover
    of "The Turk" by Quakers as its Canvas), so the frames themselves are compared, with ffmpeg's own
    frozen-picture detector. Can't tell (no ffmpeg, an old one without the detector): False, the clip is kept."""
    ffmpeg = ffmpeg or _ffmpeg()
    if not ffmpeg or not os.path.isfile(path):
        return False
    try:
        done = run([ffmpeg, "-hide_banner", "-nostats", *ffsafe.only(path), "-i", path, "-vf", "freezedetect=n=0.003:d=1", "-an",
                    "-f", "null", "-"], capture_output=True, timeout=60,
                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    except Exception:
        return False
    text = (done.stderr or b"").decode("utf-8", "replace").replace("\r", "\n")
    if getattr(done, "returncode", 1) != 0:
        return False
    return frozen_share(text) >= 0.8


def frozen_share(text):
    """How much of a clip stood still (0..1), from ffmpeg's freezedetect lines. A picture still frozen when the clip
    ends has a start and no end: it counts to the end of the clip."""
    m = re.search(r"Duration:\s*(\d+):(\d+):(\d+(?:\.\d+)?)", text)
    length = (int(m.group(1)) * 3600 + int(m.group(2)) * 60 + float(m.group(3))) if m else float(CLIP_SECONDS)
    if length <= 0:
        return 0.0
    frozen, open_at = 0.0, None
    for kind, value in re.findall(r"freeze_(start|end):\s*(-?\d+(?:\.\d+)?)", text):
        if kind == "start":
            open_at = float(value)
        elif open_at is not None:
            frozen += max(0.0, float(value) - open_at)
            open_at = None
    if open_at is not None:
        frozen += max(0.0, length - open_at)
    return min(1.0, frozen / length)


def cut_clip(url, out_path, duration_s=0, ytdlp=None, ffmpeg=None):
    """Fetch about CLIP_SECONDS from a third of the way in (past intros and logos), silent, at most 720p, and
    re-encode it small. Raises on failure."""
    if ytdlp is None:
        import yt_dlp as ytdlp
    ffmpeg = ffmpeg or _ffmpeg()
    if not ffmpeg:
        raise RuntimeError("ffmpeg isn't available")
    start = max(10.0, (duration_s or 180) * 0.33)
    tmp = tempfile.mkdtemp(prefix="sevbify-canvas-")
    try:
        opts = {"quiet": True, "no_warnings": True, "noplaylist": True, "socket_timeout": 30,
                "format": "bestvideo[height<=720][ext=mp4]/bestvideo[height<=720]/best[height<=720]",
                "outtmpl": os.path.join(tmp, "raw.%(ext)s"),
                "download_ranges": ytdlp.utils.download_range_func(None, [(start, start + CLIP_SECONDS + 1)]),
                "ffmpeg_location": ffmpeg, "allowed_extractors": ["youtube"]}
        with ytdlp.YoutubeDL(opts) as y:
            y.download([url])
        raw = next((os.path.join(tmp, f) for f in os.listdir(tmp) if f.startswith("raw.")), "")
        if not raw:
            raise RuntimeError("nothing was downloaded")
        part = out_path + ".part.mp4"
        subprocess.run([ffmpeg, "-y", "-loglevel", "error", *ffsafe.only(raw), "-i", raw, "-t", str(CLIP_SECONDS), "-an",
                        "-vf", "scale=-2:'min(720,ih)',fps=30", "-c:v", "libx264", "-preset", "veryfast",
                        "-crf", "28", "-pix_fmt", "yuv420p", "-movflags", "+faststart", part],
                       check=True, timeout=180, capture_output=True,
                       creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        # A still picture (a visualiser, the cover art on screen) re-encodes to almost nothing: that isn't a Canvas.
        if os.path.getsize(part) < STILL_BYTES:
            raise RuntimeError("the clip came out empty")
        if is_still(part, ffmpeg):
            raise RuntimeError("the music video is a still picture")
        os.replace(part, out_path)
        return out_path
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
        try:
            os.remove(out_path + ".part.mp4")              # a rejected or broken clip leaves nothing behind
        except OSError:
            pass


def _note(text):
    """A line in the activity log (Settings → Report a problem), so "why no Canvas?" has an answer."""
    try:
        from core import activity_log
        activity_log.log("canvas", text)
    except Exception:
        pass


def _looked_file(data_dir):
    return os.path.join(cache_dir(data_dir), "looked-at.txt")


def _looked_at(data_dir, k):
    """Clips already checked for being a still picture (one key per line)."""
    try:
        with open(_looked_file(data_dir), "r", encoding="utf-8") as f:
            return k in f.read().split()
    except OSError:
        return False


def _mark_looked_at(data_dir, k):
    try:
        os.makedirs(cache_dir(data_dir), exist_ok=True)
        with _lock, open(_looked_file(data_dir), "a", encoding="utf-8") as f:
            f.write(k + "\n")
    except OSError:
        pass


def looked_at(data_dir, artist, title):
    """Has this song's kept clip been checked for being a still picture? (Clips made from beta.54 on always have.)"""
    return _looked_at(data_dir, key(artist, title))


def same_clip(a, b):
    """True when two files are the same clip (a downloaded song's copy next to it, and the one in the cache)."""
    try:
        if os.path.getsize(a) != os.path.getsize(b):
            return False
        with open(a, "rb") as fa, open(b, "rb") as fb:
            return fa.read(65536) == fb.read(65536)
    except OSError:
        return False


def checked(data_dir, artist, title, song_path="", still=is_still):
    """The kept clip for a song once it has been looked at (call from a background thread: the first look runs
    ffmpeg). A clip made before stills were recognised that is one is removed, with the copy Sevbify put next to
    the downloaded song (`song_path`) when that is the very same clip, and "" is returned: the cover shows instead.
    A Canvas video of your own (core/canvas.py) is never looked at or touched here."""
    have = cached(data_dir, artist, title)
    if not have:
        return ""
    k = key(artist, title)
    if _looked_at(data_dir, k):
        return have
    if still(have):
        if song_path:
            copy = os.path.join(os.path.dirname(song_path), "canvas",
                                os.path.splitext(os.path.basename(song_path))[0] + ".mp4")
            if os.path.isfile(copy) and same_clip(copy, have):
                try:
                    os.remove(copy)
                except OSError:
                    pass
        try:
            os.remove(have)
        except OSError:
            pass
        with _lock:
            _misses[k] = time.time()
        _note(f'Canvas: removed the loop for "{title}" (its music video is a still picture)')
        return ""
    _mark_looked_at(data_dir, k)
    return have


def get(data_dir, artist, title, search, duration_s=0, limit_mb=DEFAULT_LIMIT_MB, cut=cut_clip, still=is_still):
    """The Canvas clip for this song: cached, or found and cut now (call from a background thread). "" if none."""
    if not artist or not title or artist == "Unknown Artist":
        return ""
    k = key(artist, title)
    if cached(data_dir, artist, title):
        return checked(data_dir, artist, title, still=still)     # "" when it turned out to be a still picture
    with _lock:
        if time.time() - _misses.get(k, 0) < 86400:
            return ""
    try:                                   # disk almost full: no new loops (the ones kept still play)
        import shutil
        if shutil.disk_usage(data_dir).free < 500 * 1024 * 1024:
            return ""
    except OSError:
        pass
    url = find_music_video(search, artist, title)
    if not url:
        with _lock:
            _misses[k] = time.time()
        _note(f'Canvas: no official music video found for "{title}" by {artist}')
        return ""
    folder = cache_dir(data_dir)
    os.makedirs(folder, exist_ok=True)
    out = os.path.join(folder, k + ".mp4")
    try:
        cut(url, out, duration_s)
    except Exception as exc:
        with _lock:
            _misses[k] = time.time()
        _note(f'Canvas: couldn\'t cut the loop for "{title}" ({str(exc)[:160]})')
        return ""
    _mark_looked_at(data_dir, k)                # cut_clip has just looked at it
    _note(f'Canvas: made a loop for "{title}" from its music video')
    trim(data_dir, limit_mb)
    return out if os.path.isfile(out) else ""


def phone_source(artist, title, search, duration_s=0, streams=None):
    """For the phones (which cut the clip themselves with Android's / iOS's own video tools, no ffmpeg): the music
    video's video-only link, its headers, and where the loop starts. None if the song has no music video."""
    if not artist or not title or artist == "Unknown Artist":
        return None
    k = key(artist, title)
    with _lock:
        if time.time() - _misses.get(k, 0) < 86400:
            return None
    url = find_music_video(search, artist, title)
    if not url:
        with _lock:
            _misses[k] = time.time()
        return None
    if streams is None:
        from core import podcasts
        streams = podcasts.youtube_video_streams
    s = streams(url, 720)
    video = s.get("video") or ""
    if not video.startswith("https://"):
        return None
    return {"key": k, "url": video, "headers": s.get("headers") or {}, "start": max(10.0, (duration_s or 180) * 0.33),
            "seconds": CLIP_SECONDS, "has_audio": not s.get("audio")}


def size_mb(data_dir):
    folder = cache_dir(data_dir)
    if not os.path.isdir(folder):
        return 0.0
    return sum(os.path.getsize(os.path.join(folder, f)) for f in os.listdir(folder)
               if f.endswith(".mp4")) / 1_048_576


def trim(data_dir, limit_mb=DEFAULT_LIMIT_MB):
    """Remove the clips played longest ago until the cache is under its limit."""
    folder = cache_dir(data_dir)
    if not os.path.isdir(folder):
        return 0
    files = sorted((os.path.join(folder, f) for f in os.listdir(folder) if f.endswith(".mp4")),
                   key=lambda p: os.path.getmtime(p))
    total, removed = sum(os.path.getsize(p) for p in files), 0
    limit = max(0, int(limit_mb)) * 1_048_576
    for p in files:
        if total <= limit:
            break
        try:
            total -= os.path.getsize(p)
            os.remove(p)
            removed += 1
        except OSError:
            pass
    return removed


def clear(data_dir):
    shutil.rmtree(cache_dir(data_dir), ignore_errors=True)


def keep_with_download(clip, song_path):
    """Copy the clip next to a downloaded song (<folder>/canvas/<song name>.mp4) so it loops offline too."""
    if not clip or not os.path.isfile(clip) or not song_path:
        return ""
    folder = os.path.join(os.path.dirname(song_path), "canvas")
    os.makedirs(folder, exist_ok=True)
    target = os.path.join(folder, os.path.splitext(os.path.basename(song_path))[0] + ".mp4")
    if not os.path.isfile(target):
        shutil.copy2(clip, target)
    return target


def remove_with_song(song_path):
    """A downloaded song was deleted: its clip goes too (only the one Sevbify put there)."""
    target = os.path.join(os.path.dirname(song_path), "canvas", os.path.splitext(os.path.basename(song_path))[0] + ".mp4")
    try:
        os.remove(target)
        return True
    except OSError:
        return False
