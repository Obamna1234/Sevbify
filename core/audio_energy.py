"""How energetic a song really sounds, measured from a short piece of its audio (Sort by energy).

The app gets the song's free 30-second preview (Deezer), decodes the first ~15 seconds to 16-bit mono samples with
the system's own decoder (Android MediaCodec, iPhone AVFoundation, ffmpeg on the computer) and hands them here, so
every system measures the same way. Plain Python (the phones have no numpy); about 0.1-0.3 s per song.

What's measured, each 0 (calm) .. 1 (intense):
  loud    how loud it is overall (RMS level)
  punch   how hard the sound jumps up (drum hits, strums, attacks): rises in loudness between 46 ms frames
  beats   how many clear attacks per second (a waltz ~1, rock ~3, drum and bass 4+)
  bright  how much high-frequency sound there is (cymbals, distortion, synths) vs low and smooth sound
  dense   how much of the time it's near full volume (a wall of sound) vs quiet passages and space
Calibrated on openly licensed recordings (librosa's examples: a waltz, Tchaikovsky, ragtime, folk, an orchestra,
Kevin MacLeod's Vibe Ace, a drum and bass track).
The energy is a weighted mix, in the spirit of Spotify's "energy" (loud, fast, noisy songs score high; a quiet
piano piece scores low).
"""
import math
from array import array

RATE = 22050                       # samples per second the apps decode to
SECONDS = 15                       # how much of the preview is measured
FRAME = 1024                       # ~46 ms
BYTES_PER_SONG = 250_000           # roughly what's downloaded per song (shown when asking)


def _clip(x):
    return 0.0 if x < 0 else 1.0 if x > 1 else x


def _scale(x, lo, hi):
    return _clip((x - lo) / (hi - lo))


def analyse(pcm, rate=RATE):
    """{"loud", "punch", "bright", "dense", "energy"} from 16-bit little-endian mono samples (bytes), or None when
    there's too little sound to judge (silence, a broken file)."""
    a = array("h")
    a.frombytes(bytes(pcm)[: (len(pcm) // 2) * 2])
    if rate > 30000:                               # keep the cost and the scales the same: use ~22 kHz
        a = a[:: max(1, round(rate / RATE))]
        rate = RATE
    a = a[: rate * SECONDS]
    n_frames = len(a) // FRAME
    if n_frames < 40:                              # under ~2 s: not enough to say
        return None
    rms, hf = [], []
    for k in range(n_frames):
        f = a[k * FRAME:(k + 1) * FRAME]
        e = sum(x * x for x in f)
        d = sum((f[i] - f[i - 1]) ** 2 for i in range(1, FRAME, 2))   # every other step: half the work, same ratio
        rms.append(math.sqrt(e / FRAME))
        hf.append((d * 2, e))
    loudest = max(rms)
    if loudest < 60:                               # silence
        return None
    db = [20 * math.log10(max(r, 1.0) / 32768) for r in rms]
    level = 20 * math.log10(math.sqrt(sum(r * r for r in rms) / len(rms)) / 32768)
    secs = len(db) / (rate / FRAME)
    rises = [max(0.0, db[i] - db[i - 1]) for i in range(1, len(db))]
    # punch: how hard the sound jumps up (only rises count, like a drum hit), in dB per second
    punch_raw = sum(r for r in rises if r > 1.5) / secs
    # beats: how many clear attacks per second (a waltz ~1, rock ~3, drum and bass 4+)
    beats_raw = sum(1 for r in rises if r > 3) / secs
    # brightness: energy of the sample-to-sample change vs the energy itself (high frequencies change fast)
    e_tot = sum(e for _, e in hf) or 1
    bright_raw = math.log10(max(sum(d for d, _ in hf) / e_tot, 1e-6))
    # sustained: how much of the time it's near full volume (a wall of sound vs quiet passages)
    top = max(db)
    sustained = sum(1 for x in db if x > top - 12) / len(db)
    loud = _scale(level, -30.0, -8.0)
    punch = _scale(punch_raw, 5.0, 50.0)
    beats = _scale(beats_raw, 0.8, 4.5)
    bright = _scale(bright_raw, -2.2, -0.9)
    dense = _scale(sustained, 0.3, 1.0)
    energy = 0.25 * loud + 0.20 * punch + 0.25 * beats + 0.18 * bright + 0.12 * dense
    return {"loud": round(loud, 3), "punch": round(punch, 3), "beats": round(beats, 3), "bright": round(bright, 3),
            "dense": round(dense, 3), "energy": round(_clip(energy), 3)}


def blend(measured, prior):
    """The song's energy: mostly what was measured, with the style's usual energy as a light hint."""
    return round(_clip(0.85 * measured + 0.15 * prior), 3)
