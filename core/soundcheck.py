"""Is this data SOUND (or video), judged by how it begins?

Why: a link from outside (a podcast episode from a feed, a chapter, a preview, a link in an imported file) is handed
to a player, and players are helpful: given a LIST of addresses instead of sound (an HLS, DASH or Smooth Streaming
manifest, an M3U/PLS/ASX/XSPF playlist, a web page, a link file) they go and fetch the addresses in it themselves,
past every check Sevbify makes. Such lists come in endless disguises (after a comment, after a tag, in another text
encoding, under a false name), so nothing is refused by what it looks like: only data that BEGINS LIKE a known sound
or video file is let through, and everything else is not.

No UI code, no network: plain bytes in, an answer out.
"""

MAX_TAG = 16 * 1024 * 1024        # an ID3 tag (it can hold cover pictures and chapters) bigger than this is not believed
HEAD_AFTER_TAG = 8192             # how much is looked at after the tag (padding, then the first sound frames)
MAX_JUNK = 4096                   # stray bytes allowed before the first MP3/AAC frame (see _frames_after_junk)


def id3_size(data):
    """The length of the ID3v2 tag `data` begins with (header included), or 0 if it doesn't begin with one."""
    if len(data) < 10 or data[:3] != b"ID3" or data[3] == 0xFF or data[4] == 0xFF or any(b & 0x80 for b in data[6:10]):
        return 0
    size = (data[6] << 21) | (data[7] << 14) | (data[8] << 7) | data[9]
    return size + 10 + (10 if data[5] & 0x10 else 0)          # a footer adds ten more


def needed(data):
    """How many bytes from the start are needed to judge `data` (so a caller knows how much to read first)."""
    total, rest = 0, data
    for _ in range(4):                                          # a few tags in a row at most
        n = id3_size(rest)
        if not n:
            break
        total += n
        if total > MAX_TAG or len(data) < total + 10:
            break
        rest = data[total:]
    return min(total, MAX_TAG + 1) + HEAD_AFTER_TAG


_MPEG1 = {2: (0, 32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384),          # layer II
          1: (0, 32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320)}          # layer III
_MPEG2 = {2: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),
          1: (0, 8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160)}
_RATES = {3: (44100, 48000, 32000), 2: (22050, 24000, 16000), 0: (11025, 12000, 8000)}


def _frame(b):
    """(kind, length) of the MPEG audio (MP3/MP2) or ADTS (AAC) frame `b` begins with, or ("", 0).
    Layer I and "free format" are not believed: nobody publishes them, and "FF FE" is how UTF-16 text begins."""
    if len(b) < 7 or b[0] != 0xFF or b[1] & 0xE0 != 0xE0:
        return "", 0
    version, layer = (b[1] >> 3) & 3, (b[1] >> 1) & 3
    if layer == 0:                                              # ADTS: 12 sync bits, layer 00, a real sample rate
        size = ((b[3] & 3) << 11) | (b[4] << 3) | (b[5] >> 5)
        if b[1] & 0xF0 != 0xF0 or (b[2] >> 2) & 0xF >= 13 or size < 7:
            return "", 0
        return "audio/aac", size
    kbps_i, rate_i = b[2] >> 4, (b[2] >> 2) & 3
    if version == 1 or layer == 3 or kbps_i in (0, 15) or rate_i == 3:
        return "", 0
    kbps = (_MPEG1 if version == 3 else _MPEG2)[layer][kbps_i]
    size = (144 if version == 3 or layer == 2 else 72) * kbps * 1000 // _RATES[version][rate_i] + ((b[2] >> 1) & 1)
    return ("audio/mpeg", size) if size >= 24 else ("", 0)


def _two_frames(b):
    """The kind of sound if `b` begins with a frame AND the next frame is exactly where the first says it is
    (one header alone can be chance, or made up)."""
    kind, size = _frame(b)
    if not kind or len(b) < size + 7:
        return ""
    return kind if _frame(b[size:size + 7])[0] == kind else ""


_TEXTY = (b"#", b"<", b"[", b"://")        # what every list of addresses needs somewhere near its start


def _frames_after_junk(b):
    """MP3s in the wild sometimes carry stray bytes before the first frame (padding, a tag that states the wrong
    size). Players skip them, so this does too, but only when the stray bytes could not be the start of a list
    of addresses (no "#", "<", "[" or "://" among them) and real frames follow."""
    kind = _two_frames(b)
    if kind:
        return kind
    limit = min(MAX_JUNK, len(b) - 8)
    at = b.find(b"\xff", 1)
    while 0 < at <= limit:
        kind = _two_frames(b[at:])
        if kind:
            junk = b[:at]
            return "" if any(mark in junk for mark in _TEXTY) else kind
        at = b.find(b"\xff", at + 1)
    return ""


def sound_kind(data):
    """What kind of sound/video file `data` begins like (a MIME type), or "" if it doesn't begin like one.
    Leading ID3v2 tags are stepped over by their stated size."""
    total = 0
    for _ in range(4):
        n = id3_size(data[total:])
        if not n:
            break
        total += n
        if total > MAX_TAG:
            return ""
    if total and len(data) <= total:
        return ""                                               # nothing but a tag was seen: not judged as sound
    b = data[total:total + HEAD_AFTER_TAG]
    if len(b) < 12:
        return ""
    if b[:4] == b"fLaC":
        return "audio/flac"
    if b[:4] == b"OggS":
        return "audio/ogg"
    if b[:4] == b"RIFF" and b[8:12] in (b"WAVE", b"AVI ", b"RMP3"):
        return "audio/wav"
    if b[:4] == b"FORM" and b[8:12] in (b"AIFF", b"AIFC"):
        return "audio/aiff"
    if b[4:8] in (b"ftyp", b"moov", b"mdat", b"free", b"skip", b"wide", b"styp", b"sidx", b"moof"):
        return "audio/mp4"
    if b[:4] == b"\x1a\x45\xdf\xa3":
        return "video/webm"
    if b[:8] == b"\x30\x26\xb2\x75\x8e\x66\xcf\x11":
        return "video/x-ms-asf"
    if b[0] == 0x47 and len(b) > 188 and b[188] == 0x47:
        return "video/mp2t"
    if b[:4] in (b"ADIF", b"MAC ", b"wvpk", b"MPCK", b"TTA1", b"DSD ", b".snd", b"caff") or b[:3] == b"MP+" or b[:5] == b"#!AMR":
        return "application/octet-stream"
    if b[:2] == b"\x0b\x77":
        return "audio/ac3"
    return _frames_after_junk(b)


_REF_KINDS = (b"url ", b"urn ", b"alis", b"rsrc", b"cios")


def points_elsewhere(data):
    """True if this stretch of an MP4/QuickTime file says "the sound is somewhere else": a reference movie
    (rdrf), a track whose data lives at another address (a dref entry that isn't "in this file"), or a packed
    header (cmov) that could hide either. A player could go and fetch that other address by itself. Real
    podcast and audiobook files never have these.
    This is an EXTRA lock, not the lock: the players are also set up not to follow such references (the PC
    player never opens a file's sub-items, the iPhone player is told to forbid references, Android's ignores
    them). It looks for the usual spellings; it is not a full reader of the file format."""
    at = data.find(b"rdrf")
    while at >= 0:
        if data[at + 8:at + 12].lower() in _REF_KINDS:
            return True
        at = data.find(b"rdrf", at + 1)
    at = data.find(b"cmov")
    while at >= 0:
        near = data[at + 4:at + 96]
        if b"dcom" in near or b"cmvd" in near:
            return True
        at = data.find(b"cmov", at + 1)
    at = data.find(b"dref")
    while at >= 0:
        # dref: version+flags (4), number of entries (4), then entries of [size (4), kind (4), version+flags (4), ...]
        count = int.from_bytes(data[at + 8:at + 12], "big")
        if data[at + 4:at + 5] in (b"\x00", b"\x01") and 0 < count <= 64:
            entry = at + 12
            for _ in range(count):
                if len(data) < entry + 12:
                    break
                size = int.from_bytes(data[entry:entry + 4], "big")
                if size < 12 or size > 65536:
                    break
                if size > 12:                                    # it carries an address: the data is elsewhere
                    return True
                entry += size
        at = data.find(b"dref", at + 1)
    return False


class Watch:
    """Looks at a stream as it passes, piece by piece, for points_elsewhere (with enough of the last piece kept
    that a mark split over two pieces is still seen)."""
    KEEP = 4096

    def __init__(self):
        self._tail = b""

    def bad(self, piece):
        data = self._tail + piece
        self._tail = data[-self.KEEP:]
        return points_elsewhere(data)


def file_is_sound(path, whole=False):
    """True if the file at `path` begins like sound (see sound_kind) and doesn't point elsewhere (points_elsewhere;
    `whole`: looked for through the whole file, not only its beginning). A missing or unreadable file: False."""
    try:
        with open(path, "rb") as f:
            head = f.read(64 * 1024)
            want = needed(head)
            if want > len(head):
                head += f.read(min(want, MAX_TAG + HEAD_AFTER_TAG) - len(head))
            if not sound_kind(head):
                return False
            watch = Watch()
            if watch.bad(head):
                return False
            while whole:                                        # a download is looked through to its end
                piece = f.read(1024 * 1024)
                if not piece:
                    break
                if watch.bad(piece):
                    return False
    except OSError:
        return False
    return True
