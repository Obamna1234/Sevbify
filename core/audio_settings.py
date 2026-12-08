"""Equaliser and fade helpers for VLC playback (no UI code)."""
# The 10 bands VLC's equaliser really uses (libvlc_audio_equalizer_get_band_frequency). The labels used to be an
# older VLC band list (60 Hz, 170 Hz, ...), so a dot labelled "1 kHz" moved the 500 Hz band and seemed to do nothing.
BAND_LABELS = ("31 Hz", "62 Hz", "125 Hz", "250 Hz", "500 Hz", "1 kHz", "2 kHz", "4 kHz", "8 kHz", "16 kHz")


def band_labels(vlc):
    """Labels for the bands this VLC uses (its own frequencies), or the usual ones."""
    try:
        out = []
        for i in range(vlc.libvlc_audio_equalizer_get_band_count()):
            f = float(vlc.libvlc_audio_equalizer_get_band_frequency(i))
            out.append(f"{f / 1000:g} kHz" if f >= 1000 else f"{int(round(f))} Hz")
        return tuple(out) if len(out) == 10 else BAND_LABELS
    except Exception:
        return BAND_LABELS


# Spotify's equaliser: six dots (60 Hz to 15 kHz) and its list of presets. VLC works with ten bands, so the six
# values are spread over VLC's ten (straight lines between the dots on a log-frequency scale), and saved as ten.
SPOTIFY_FREQS = (60, 150, 400, 1000, 2400, 15000)
SPOTIFY_LABELS = ("60Hz", "150Hz", "400Hz", "1KHz", "2.4KHz", "15KHz")
VLC_FREQS = (31.25, 62.5, 125, 250, 500, 1000, 2000, 4000, 8000, 16000)
SPOTIFY_PRESETS = {
    "Flat": (0, 0, 0, 0, 0, 0),
    "Acoustic": (4.5, 4.5, 3.5, 1, 1.5, 2.5),
    "Bass booster": (5.5, 4.5, 2.5, 0, 0, 0),
    "Bass reducer": (-5.5, -4.5, -2.5, 0, 0, 0),
    "Classical": (4.5, 3.5, -1.5, -1.5, 0, 3.5),
    "Dance": (3.5, 6, 2, 0, 1.5, 4),
    "Deep": (4.5, 3, 1.5, -1, -3, -4.5),
    "Electronic": (4, 3.5, -1, 1, 1.5, 4.5),
    "HipHop": (5, 4, 1, -1, 1, 3),
    "Jazz": (4, 3, -1.5, -1.5, 1.5, 4),
    "Latin": (4.5, 3, 0, -1.5, -1.5, 3.5),
    "Loudness": (6, 4, 0, -2, 1, 1),
    "Lounge": (-3, -1.5, 0, 3, 2.5, 1),
    "Piano": (3, 2, 0, 2.5, 3, 1.5),
    "Pop": (-1.5, -1, 2.5, 4.5, 1, -1.5),
    "RnB": (2.5, 7, 4.5, -2, 2, 3),
    "Rock": (5, 4, -0.5, -1, 1.5, 4.5),
    "Small speakers": (5.5, 4, 2.5, 1, -0.5, -3.5),
    "Spoken word": (-3.5, -1, 0, 3.5, 4, 1.5),
    "Treble booster": (0, 0, 0, 1.5, 3.5, 5.5),
    "Treble reducer": (0, 0, 0, -1.5, -3.5, -5.5),
    "Vocal booster": (-1.5, -3, -3, 3, 4, 1.5),
}


def _interp(xs, ys, x):
    import math
    lx = [math.log(v) for v in xs]
    t = math.log(x)
    if t <= lx[0]:
        return float(ys[0])
    if t >= lx[-1]:
        return float(ys[-1])
    for i in range(len(lx) - 1):
        if lx[i] <= t <= lx[i + 1]:
            k = (t - lx[i]) / (lx[i + 1] - lx[i])
            return float(ys[i]) + (float(ys[i + 1]) - float(ys[i])) * k
    return float(ys[-1])


def ten_from_six(points):
    """VLC's ten band values for Spotify's six dots."""
    return [round(_interp(SPOTIFY_FREQS, points, f), 1) for f in VLC_FREQS]


def six_from_ten(bands):
    """Spotify's six dots for ten saved band values (what the curve shows for an older setting)."""
    bands = (list(bands) + [0.0] * 10)[:10]
    return [round(_interp(VLC_FREQS, bands, f), 1) for f in SPOTIFY_FREQS]


def spotify_presets():
    """Spotify's presets as {name: [ten band values]} for VLC."""
    return {name: ten_from_six(pts) for name, pts in SPOTIFY_PRESETS.items()}


def presets(vlc):
    """VLC's built-in equaliser presets as {name: [10 band values]} (Flat, Rock, Pop, Classical, ...)."""
    out = {}
    try:
        for i in range(vlc.libvlc_audio_equalizer_get_preset_count()):
            name = vlc.libvlc_audio_equalizer_get_preset_name(i)
            name = name.decode() if isinstance(name, bytes) else str(name)
            eq = vlc.libvlc_audio_equalizer_new_from_preset(i)
            out[name] = [round(vlc.libvlc_audio_equalizer_get_amp_at_index(eq, b), 1) for b in range(10)]
            vlc.libvlc_audio_equalizer_release(eq)
    except Exception:
        pass
    return out or {"Flat": [0.0] * 10}


def make_equalizer(vlc, bands, preamp=None):
    """A VLC equaliser with these 10 band values (dB). The pre-amp is lowered a little when bands are boosted,
    so loud settings don't distort."""
    eq = vlc.AudioEqualizer()
    for i, value in enumerate(list(bands)[:10]):
        eq.set_amp_at_index(float(value), i)
    if preamp is None:
        preamp = 12.0 - max([0.0] + [float(v) for v in bands]) * 0.5
    eq.set_preamp(float(preamp))
    return eq


def fade_factor(time_ms, length_ms, fade_ms):
    """Volume multiplier (0..1) for a short fade in at the start and fade out at the end of a song."""
    if fade_ms <= 0 or length_ms <= 0 or time_ms < 0 or length_ms < fade_ms * 3:
        return 1.0
    if time_ms < fade_ms:
        return max(0.0, time_ms / fade_ms)
    remaining = length_ms - time_ms
    if remaining < fade_ms:
        return max(0.0, remaining / fade_ms)
    return 1.0
