"""A "difficult user" on the desktop app: hundreds of quick, odd and out-of-order actions (clicking everything,
typing junk, deleting what's playing, opening things on top of each other, shrinking the window to nothing...).
Nothing may raise an error, freeze, or lose the playlists the person didn't delete.

The actions come from a fixed seed, so a failure is the same every run (SEVBIFY_DIFFICULT_SEED explores others).
"""
import os
import random
import sys
import time

from PyQt6.QtCore import Qt, QPoint
from PyQt6.QtTest import QTest
from PyQt6.QtWidgets import QApplication

SEED = int(os.environ.get("SEVBIFY_DIFFICULT_SEED", "4122026"))
STEPS = int(os.environ.get("SEVBIFY_DIFFICULT_STEPS", "400"))
JUNK = ["", " ", "a", "💿💿💿", "日本語 タイトル", "<b>bold</b>", "' OR 1=1 --", "../../etc/passwd", "‮evil", "x" * 600,
        "https://soundcloud.com/a/sets/b", "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M", "sevbify://taste#v1.x",
        "Kevin MacLeod - Sneaky Snitch", "\t\n", "%s%s%s", "{}", "null"]


def _pump(n=3):
    for _ in range(n):
        QApplication.processEvents()


def test_a_difficult_user_cant_break_the_desktop_app(window, monkeypatch):
    errors = []
    old_hook = sys.excepthook
    sys.excepthook = lambda t, v, tb: errors.append(f"{t.__name__}: {v}")
    window._auto_answer_dialogs = False            # every "Are you sure?" gets Cancel; nothing waits for a person
    window.show()
    rng = random.Random(SEED)
    keep = window.create_playlist("Keep me", list(window.songs)[:3])

    def some_song():
        return rng.choice(window.songs) if window.songs else None

    def some_playlist():
        mine = [p for p in window.playlists if p is not keep]
        return rng.choice(mine) if mine else None

    def click_table_rows():
        from ui.track_table import TrackTable
        tables = [t for t in window.findChildren(TrackTable) if t.isVisible() and t.rowCount() > 0]
        if tables:
            t = rng.choice(tables)
            idx = t.model().index(rng.randrange(t.model().rowCount()), 0)
            r = t.visualRect(idx)
            if r.isValid():
                (QTest.mouseDClick if rng.random() < 0.5 else QTest.mouseClick)(t.viewport(), Qt.MouseButton.LeftButton,
                                                                                 Qt.KeyboardModifier.NoModifier, r.center())

    def wrapped_story():
        story, _st = window.show_wrapped(rng.choice(["4 weeks", "All time", "This year"]))
        for _ in range(rng.randint(0, 12)):
            QTest.keyClick(story, rng.choice([Qt.Key.Key_Right, Qt.Key.Key_Left, Qt.Key.Key_Space, Qt.Key.Key_P]))
        QTest.mouseClick(story, Qt.MouseButton.LeftButton, pos=QPoint(rng.randint(0, story.width()), rng.randint(0, story.height())))
        if rng.random() < 0.7 and not story.isHidden():
            QTest.keyClick(story, Qt.Key.Key_Escape)

    actions = [
        ("home", lambda: window.show_home()),
        ("library", lambda: window.show_library()),
        ("search junk", lambda: (window.show_search(), window.search_input.setText(rng.choice(JUNK)))),
        ("back", lambda: window.go_back()),
        ("forward", lambda: window.go_forward()),
        ("open playlist", lambda: some_playlist() and window.show_playlist(some_playlist())),
        ("new playlist", lambda: window.create_playlist(rng.choice(JUNK), [s for s in [some_song()] if s])),
        ("delete playlist", lambda: (lambda p: p and window.delete_playlist(p))(some_playlist())),
        ("play", lambda: some_song() and window.play_song(some_song(), queue=list(window.songs))),
        ("play/pause", lambda: window.play_pause_song()),
        ("next", lambda: window.next_song()),
        ("like", lambda: window.current_song and window.toggle_like(window.current_song)),
        ("shuffle", lambda: window.toggle_shuffle()),
        ("volume", lambda: window.volume_slider.setValue(rng.randint(-50, 200))),
        ("seek", lambda: window.progress_slider.setValue(rng.randint(-10, 10_000))),
        ("resize", lambda: window.resize(rng.choice([200, 640, 1024, 1600, 3000]), rng.choice([150, 480, 768, 1100]))),
        ("right panel", lambda: window.set_right_panel(rng.choice(["nowplaying", "queue", "devices", "nope", ""]))),
        ("origins", lambda: window.apply_settings({"show_playlist_origin": rng.random() < 0.5})),
        ("settings", lambda: window.open_settings()),
        ("wrapped", wrapped_story),
        ("preview feed", lambda: (lambda f: f and f.close_feed())(window.open_preview_feed(list(window.songs)[:5], "x"))),
        ("rows", click_table_rows),
        ("keys", lambda: QTest.keyClick(QApplication.focusWidget() or window,
                                        rng.choice([Qt.Key.Key_Escape, Qt.Key.Key_Space, Qt.Key.Key_Tab, Qt.Key.Key_Delete,
                                                    Qt.Key.Key_Return, Qt.Key.Key_Up, Qt.Key.Key_Down]))),
        ("import junk", lambda: window.import_from_link(rng.choice(JUNK))),
    ]
    done = []
    start = time.monotonic()
    try:
        for _ in range(STEPS):
            name, act = rng.choice(actions)
            done.append(name)
            try:
                act()
            except Exception as e:                       # an action raising is a failure, with the steps that led there
                errors.append(f"{name}: {type(e).__name__}: {e}  (after {done[-6:]})")
            _pump(rng.randint(1, 4))
        window.resize(1280, 800)
        _pump(10)
    finally:
        sys.excepthook = old_hook
    assert not errors, "\n".join(errors[:10])
    assert keep in window.playlists and len(keep.songs) >= 3         # what you didn't delete is still there
    assert time.monotonic() - start < 240                            # and it never got stuck
