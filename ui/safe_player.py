"""A VLC media player whose stop() can't freeze Sevbify.

libVLC's stop() waits for the player's network thread to finish. When a web stream has stalled (a slow or refused
connection), that wait can last minutes, and because stop() is called on the main thread the whole window froze.
SafePlayer runs stop() on a helper thread and waits a moment; if VLC still hasn't stopped, it gives up on that
player (it finishes stopping on its own, silently) and carries on with a fresh one. Everything else is passed
straight through to the real VLC player.
"""
import threading

STOP_WAIT = 2.0          # seconds to wait for VLC to stop before switching to a fresh player


class SafePlayer:
    def __init__(self, make, prepare=None, log=None):
        """make(): a new VLC media player. prepare(player): set it up like the others (output device,
        equalizer). log(text): where to say that a player got stuck."""
        object.__setattr__(self, "_make", make)
        object.__setattr__(self, "_prepare", prepare)
        object.__setattr__(self, "_log", log)
        object.__setattr__(self, "_stuck", [])          # players still stopping in the background
        object.__setattr__(self, "_p", make())

    def __getattr__(self, name):
        return getattr(object.__getattribute__(self, "_p"), name)

    def __setattr__(self, name, value):
        setattr(object.__getattribute__(self, "_p"), name, value)

    def __delattr__(self, name):
        delattr(object.__getattribute__(self, "_p"), name)

    @property
    def stuck(self):
        """True while a replaced player is still stopping in the background."""
        return bool(object.__getattribute__(self, "_stuck"))

    @property
    def real(self):
        return object.__getattribute__(self, "_p")

    def stop(self):
        p = self.real
        done = threading.Event()

        def run():
            try:
                p.stop()
            except Exception:
                pass
            done.set()

        threading.Thread(target=run, name="vlc-stop", daemon=True).start()
        if done.wait(STOP_WAIT):
            return
        # VLC is stuck stopping: keep it alive until it finishes (releasing it now could crash), use a fresh one.
        fresh = object.__getattribute__(self, "_make")()
        prepare = object.__getattribute__(self, "_prepare")
        if prepare is not None:
            try:
                prepare(fresh)
            except Exception:
                pass
        stuck = object.__getattribute__(self, "_stuck")
        stuck.append(p)

        def tidy():
            done.wait()
            try:
                p.release()
            except Exception:
                pass
            try:
                stuck.remove(p)
            except ValueError:
                pass

        threading.Thread(target=tidy, name="vlc-tidy", daemon=True).start()
        object.__setattr__(self, "_p", fresh)
        log = object.__getattribute__(self, "_log")
        if log is not None:
            try:
                log(f"VLC didn't stop within {STOP_WAIT:.0f} s (a stalled stream); switched to a fresh player")
            except Exception:
                pass
