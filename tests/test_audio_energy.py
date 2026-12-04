"""Sort by energy's sound measurement (core/audio_energy.py): calm sounds score low, loud busy ones high."""
import math
import random
from array import array

from core import audio_energy as ae

R = ae.RATE
N = R * 15


def pcm(samples):
    return array("h", [max(-32767, min(32767, int(x))) for x in samples]).tobytes()


def calm():
    return pcm(1500 * math.sin(2 * math.pi * 220 * i / R) * (0.6 + 0.4 * math.sin(2 * math.pi * 0.1 * i / R))
               for i in range(N))


def busy():
    rnd = random.Random(3)
    out = []
    for i in range(N):
        hit = math.exp(-((i % int(R * 0.18)) / R) * 30)          # a drum every 0.18 s (~5.5 a second)
        saw = ((i * 98 / R) % 1) * 2 - 1
        out.append(14000 * saw * (0.5 + 0.5 * hit) + 16000 * hit * rnd.uniform(-1, 1))
    return pcm(out)


def test_calm_is_calmer_than_busy():
    c, b = ae.analyse(calm()), ae.analyse(busy())
    assert c["energy"] < 0.25 < 0.55 < b["energy"]
    assert b["beats"] > c["beats"] and b["bright"] > c["bright"] and b["loud"] > c["loud"]


def test_silence_and_too_short_are_not_judged():
    assert ae.analyse(bytes(N * 2)) is None
    assert ae.analyse(busy()[: R]) is None                        # half a second


def test_measured_energy_wins_over_the_genre_guess(tmp_path):
    from core import flow_order
    store = flow_order.FeatureStore(str(tmp_path / "f.json"))
    t = {"artist": "A", "title": "Loud one", "genre": "ambient"}
    feat = flow_order.features(t, None, store, online=False)
    assert feat["energy"] < 0.2                                   # ambient: guessed calm
    m = flow_order.measured(t, feat, ae.analyse(busy()), store)
    assert m["measured"] and m["energy"] > 0.5                    # but it sounds intense
    assert flow_order.features(t, None, store, online=True)["measured"]   # remembered: not fetched again
