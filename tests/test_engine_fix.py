"""When YouTube or SoundCloud stop working: a fix is looked for at once, and you're told what's happening."""
from core import engine_fix, source_status


def setup_function(_):
    engine_fix.reset()
    source_status.reset()


NEWER = {"current": "2026.10.26", "latest": "2026.11.20", "newer": True}
SAME = {"current": "2026.11.20", "latest": "2026.11.20", "newer": False}
OFFLINE = {"current": "2026.11.20", "latest": None, "newer": False}


def test_a_newer_engine_is_offered_and_nothing_is_downloaded_without_asking():
    downloads = []
    import core.updates as updates
    real = updates.update_ytdlp
    updates.update_ytdlp = lambda *a, **k: downloads.append(1) or (True, "")
    try:
        assert engine_fix.start_if_due("SoundCloud", check=lambda: NEWER)
        r = engine_fix.wait(5)
    finally:
        updates.update_ytdlp = real
    assert r["offer"] and not r["fixed"] and r["source"] == "SoundCloud" and "2026.11.20" in r["text"]
    assert "Download it now?" in r["text"] and "downloaded songs play as normal" in r["text"]
    assert downloads == []                                              # only looked up, never downloaded


def test_saying_yes_downloads_and_says_restart():
    r = engine_fix.download("YouTube", update=lambda: (True, "yt-dlp 2026.11.20 downloaded."))
    assert r["fixed"] and not r["offer"] and "Restart Sevbify" in r["text"]


def test_a_failed_download_says_so():
    r = engine_fix.download("YouTube", update=lambda: (False, "The downloaded yt-dlp didn't match its checksum"))
    assert not r["fixed"] and "couldn't get a fix" in r["text"]


def test_already_newest_says_an_update_usually_follows():
    assert engine_fix.start_if_due("YouTube", check=lambda: SAME)
    r = engine_fix.wait(5)
    assert not r["fixed"] and not r["offer"] and "already has the newest" in r["text"] and "Bandcamp" in r["text"]


def test_offline_check_says_try_later():
    assert engine_fix.start_if_due("YouTube", check=lambda: OFFLINE)
    assert "couldn't get a fix" in engine_fix.wait(5)["text"]


def test_only_youtube_and_soundcloud_and_at_most_every_six_hours():
    assert not engine_fix.start_if_due("Deezer", check=lambda: NEWER)
    assert engine_fix.start_if_due("YouTube", check=lambda: SAME, now=1000)
    engine_fix.wait(5)
    assert not engine_fix.start_if_due("SoundCloud", check=lambda: SAME, now=1000 + 3600)
    assert engine_fix.start_if_due("SoundCloud", check=lambda: SAME, now=1000 + 7 * 3600)
    engine_fix.wait(5)


def test_bridge_failure_starts_the_check_and_reports_it(monkeypatch):
    import json, sys, os
    sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "android", "app", "src", "main", "python"))
    import sevbify_bridge as b
    calls = []
    monkeypatch.setattr(engine_fix, "start_if_due",
                        lambda src, check=None, now=None: calls.append(src) or True)
    monkeypatch.setattr(engine_fix, "wait", lambda timeout=120: engine_fix.explain("YouTube", True, ""))
    out = None
    for _ in range(source_status.THRESHOLD):
        out = json.loads(b._fail(RuntimeError("ERROR: [youtube] abc: Sign in to confirm you're not a bot"), "resolve"))
    assert out["engine_check"] is True and calls == ["YouTube"]
    res = json.loads(b.engine_fix_result())
    assert res["ok"] and res["value"]["fixed"]
    monkeypatch.setattr(engine_fix, "download", lambda src, update=None: {"source": src, "fixed": True})
    res = json.loads(b.engine_fix_download("YouTube"))
    assert res["ok"] and res["value"] == {"source": "YouTube", "fixed": True}


def test_computer_shows_what_was_found(window, qapp, monkeypatch):
    from conftest import wait_until
    from PyQt6.QtWidgets import QMessageBox
    shown = []
    monkeypatch.setattr(QMessageBox, "exec", lambda self: shown.append((self.text(), self.informativeText())) or 0)
    monkeypatch.setattr(engine_fix, "start_if_due", lambda src, check=None, now=None: src == "YouTube")
    monkeypatch.setattr(engine_fix, "wait", lambda timeout=120: engine_fix.explain("YouTube", False, "newest"))
    window._check_engine_fix("Deezer")
    window._check_engine_fix("YouTube")
    assert wait_until(qapp, lambda: shown)
    assert shown[0][0] == "YouTube isn't working right now" and "downloaded songs play as normal" in shown[0][1]


def test_computer_downloads_only_after_you_say_yes(window, qapp, monkeypatch):
    from conftest import wait_until
    from PyQt6.QtWidgets import QMessageBox
    shown, downloads = [], []

    def click(self):
        shown.append(self.text())
        for b in self.buttons():
            if b.text() == "Download fix":
                self.clickedButton = lambda b=b: b
        return 0
    monkeypatch.setattr(QMessageBox, "exec", click)
    monkeypatch.setattr(engine_fix, "start_if_due", lambda src, check=None, now=None: True)
    monkeypatch.setattr(engine_fix, "wait", lambda timeout=120: engine_fix.explain_check("YouTube", NEWER))
    monkeypatch.setattr(engine_fix, "download",
                        lambda src, update=None: downloads.append(src) or engine_fix.explain(src, True, ""))
    window._check_engine_fix("YouTube")
    assert wait_until(qapp, lambda: len(shown) >= 2)
    assert shown[0] == "A fix for YouTube may be available" and downloads == ["YouTube"]
    assert shown[1] == "The fix for YouTube is ready"
