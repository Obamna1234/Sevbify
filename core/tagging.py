"""Write a song's title, artist, album and cover into a downloaded file (no UI code).

The phones save YouTube's and Bandcamp's sound as it arrives, with nothing written inside, so the download had no
artwork and no proper name in Your Songs or in other music apps. The computer's engine already writes these.
"""
from __future__ import annotations

import base64
import os
import shutil

MAX_COVER_BYTES = 5 * 1024 * 1024


def fetch_cover(net, url):
    """(bytes, mime) of the song's cover, or (None, ""). Only a real JPEG or PNG from a public web address."""
    if not url or not str(url).startswith("https://"):
        return None, ""
    try:
        with open(net.get_image(str(url)), "rb") as f:
            data = f.read(MAX_COVER_BYTES + 1)
    except Exception:
        return None, ""
    if len(data) > MAX_COVER_BYTES:
        return None, ""
    if data[:3] == b"\xff\xd8\xff":
        return data, "image/jpeg"
    if data[:8] == b"\x89PNG\r\n\x1a\n":
        return data, "image/png"
    return None, ""


def tag_song(net, path, artist, title, album="", cover_url=""):
    """Tag the file at `path`. Works on a copy, so a failure leaves the downloaded song exactly as it was.
    Returns True when the tags were written. Never raises: a song without artwork beats no song."""
    ext = os.path.splitext(path)[1].lower()
    if ext not in (".m4a", ".mp4", ".mp3", ".opus", ".ogg"):
        return False                                   # .webm has no tags to write
    # Without an album name, phones group songs by folder and show one song's cover on all of them.
    album = (album or "").strip() or title
    # A leading dot: if the app is closed half-way, the iPhone's song scan must not list the copy as a song.
    tmp = os.path.join(os.path.dirname(path), f".{os.path.basename(path)}.tagging{ext}")
    try:
        cover, mime = fetch_cover(net, cover_url)
        shutil.copyfile(path, tmp)
        if ext in (".m4a", ".mp4"):
            _mp4(tmp, artist, title, album, cover, mime)
        elif ext == ".mp3":
            _mp3(tmp, artist, title, album, cover, mime)
        else:
            _ogg(tmp, ext, artist, title, album, cover, mime)
        os.replace(tmp, path)
        return True
    except Exception:
        return False
    finally:
        if os.path.exists(tmp):
            os.remove(tmp)


def _mp4(path, artist, title, album, cover, mime):
    from mutagen.mp4 import MP4, MP4Cover
    f = MP4(path)
    if f.tags is None:
        f.add_tags()
    f["\xa9nam"], f["\xa9ART"], f["\xa9alb"] = [title], [artist], [album]
    if cover:
        kind = MP4Cover.FORMAT_PNG if mime == "image/png" else MP4Cover.FORMAT_JPEG
        f["covr"] = [MP4Cover(cover, imageformat=kind)]
    f.save()


def _mp3(path, artist, title, album, cover, mime):
    from mutagen.id3 import APIC, ID3, TALB, TIT2, TPE1, ID3NoHeaderError
    try:
        tags = ID3(path)
    except ID3NoHeaderError:
        tags = ID3()
    tags.setall("TIT2", [TIT2(encoding=3, text=[title])])
    tags.setall("TPE1", [TPE1(encoding=3, text=[artist])])
    tags.setall("TALB", [TALB(encoding=3, text=[album])])
    if cover:
        tags.setall("APIC", [APIC(encoding=3, mime=mime, type=3, desc="Cover", data=cover)])
    tags.save(path, v2_version=3)


def _ogg(path, ext, artist, title, album, cover, mime):
    from mutagen.flac import Picture
    from mutagen.oggopus import OggOpus
    from mutagen.oggvorbis import OggVorbis
    f = OggOpus(path) if ext == ".opus" else OggVorbis(path)
    f["title"], f["artist"], f["album"] = [title], [artist], [album]
    if cover:
        picture = Picture()
        picture.type, picture.mime, picture.data = 3, mime, cover
        f["metadata_block_picture"] = [base64.b64encode(picture.write()).decode("ascii")]
    f.save()
