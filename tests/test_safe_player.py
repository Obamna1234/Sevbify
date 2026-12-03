"""SafePlayer: a VLC stop() that hangs (a stalled web stream) mustn't freeze Sevbify."""
import threading
import time

from ui import safe_player
from ui.safe_player import SafePlayer


class FakePlayer:
    def __init__(self, hang=None):
        self.hang = hang                 # an Event stop() waits for, or None
        self.stopped = self.released = False
        self.device = self.eq = None
        self.volume = 0

    def stop(self):
        if self.hang is not None:
            self.hang.wait()
        self.stopped = True

    def release(self):
        self.released = True

    def audio_set_volume(self, v):
        self.volume = v


def test_normal_stop_keeps_the_same_player(monkeypatch):
    made = []
    sp = SafePlayer(lambda: made.append(FakePlayer()) or made[-1])
    sp.stop()
    assert len(made) == 1 and made[0].stopped and not sp.stuck
    sp.audio_set_volume(70)
    assert made[0].volume == 70


def test_hanging_stop_switches_to_a_fresh_player(monkeypatch):
    monkeypatch.setattr(safe_player, "STOP_WAIT", 0.2)
    hang = threading.Event()
    made, prepared, logs = [], [], []

    def make():
        made.append(FakePlayer(hang if not made else None))
        return made[-1]

    sp = SafePlayer(make, prepared.append, logs.append)
    t = time.monotonic()
    sp.stop()
    assert time.monotonic() - t < 2                   # didn't wait for VLC
    assert len(made) == 2 and sp.real is made[1]
    assert prepared == [made[1]] and logs and sp.stuck
    sp.audio_set_volume(50)
    assert made[1].volume == 50 and made[0].volume == 0
    hang.set()                                        # the stuck one finishes stopping later and is released
    for _ in range(50):
        if made[0].released:
            break
        time.sleep(0.02)
    assert made[0].released and not sp.stuck
