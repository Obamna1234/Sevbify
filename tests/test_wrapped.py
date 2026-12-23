"""Your listening stats (Wrapped), worked out on the device."""
import time

from core import wrapped


def test_stats_count_minutes_tops_and_periods():
    now = time.time()
    old = now - 400 * 86400
    listens = ([["Kevin MacLeod", "Monkeys Spinning Monkeys", now - 3600]] * 4 + [["Jahzzar", "Siesta", now - 7200]]
               + [["Chris Zabriskie", "Candlepower", old]] + ["junk", [1, 2], ["a", "b", "not a time"]])
    st = wrapped.stats(listens, "4 weeks", {wrapped._key("Jahzzar", "Siesta"): 60_000}, now=now)
    assert st["plays"] == 5 and st["minutes"] == (4 * wrapped.AVERAGE_MS + 60_000) // 60_000
    assert st["top_artists"][0] == {"artist": "Kevin MacLeod", "plays": 4}
    assert st["top_songs"][0]["title"] == "Monkeys Spinning Monkeys" and len(st["top_50"]) == 2
    assert wrapped.stats(listens, "All time", now=now)["plays"] == 6       # the old one counts in All time only


def test_window_shows_wrapped_and_makes_top_songs(window):
    window._auto_answer_dialogs = True
    window.user_data.listens = [["Kevin MacLeod", "Sneaky Snitch", int(time.time())]] * 3
    d, state = window.show_wrapped("4 weeks")
    assert state["st"]["plays"] == 3
    window.user_data.listens = []
    d, state = window.show_wrapped("4 weeks")
    assert state["st"]["plays"] == 0


def test_streak_month_share_and_the_story_cards():
    now = time.mktime((2026, 12, 4, 12, 0, 0, 0, 0, -1))
    day = 86400
    listens = [["Ada Rowe", "Slow Bloom", now - k * day] for k in range(4)]           # 4 days in a row
    listens += [["Kiro Vale", "Low Tide", now - 40 * day], ["Kiro Vale", "Low Tide", now - 41 * day]]
    st = wrapped.stats(listens, "This year", now=now)
    assert st["streak"] == 4 and st["top_share"] == 67 and st["top_month"] == "December"
    cards = wrapped.story(st, now=now)
    names = [c["name"] for c in cards]
    assert names[0] == "intro" and cards[0]["big"] == "2026" and names[-1] == "summary"
    assert "minutes" in names and "artist" in names and "songs" in names
    assert next(c for c in cards if c["name"] == "artist")["big"] == "Ada Rowe"
    assert all(c["bg"].startswith("#") and len(c["bg"]) == 7 for c in cards)
    empty = wrapped.story(wrapped.stats([], "4 weeks", now=now), now=now)
    assert len(empty) == 1 and "Nothing played" in empty[0]["lines"][0]


def test_the_story_steps_through_its_cards_and_makes_the_playlist(window):
    from PyQt6.QtCore import Qt
    from PyQt6.QtTest import QTest
    now = int(time.time())
    window.user_data.listens = ([["Kevin MacLeod", "Sneaky Snitch", now - 60]] * 3
                                + [["Jahzzar", "Siesta", now - 120]] * 2)
    story, state = window.show_wrapped("4 weeks")
    assert story.card["name"] == "intro" and len(story.cards) >= 5
    QTest.keyClick(story, Qt.Key.Key_Right)
    assert story.card["name"] == "minutes"
    QTest.keyClick(story, Qt.Key.Key_Left)
    assert story.index == 0
    story.show_card(len(story.cards) - 1)
    assert story.card["kind"] == "summary" and not story.actions.isHidden()
    last = story.index                                   # back from the last card works, and it stays back
    QTest.keyClick(story, Qt.Key.Key_Left)
    story._tick()
    assert story.index == last - 1 and story.actions.isHidden()
    r = story.card_rect()                                # a click on the card's left third does the same
    story.show_card(last)
    QTest.mouseClick(story, Qt.MouseButton.LeftButton, pos=r.topLeft().toPoint() + __import__("PyQt6.QtCore").QtCore.QPoint(10, 200))
    story._tick()
    assert story.index == last - 1
    assert r.bottom() + 16 + story.actions.height() <= story.height()      # the button is inside the window, clear of its edge
    story.show_card(last)
    assert story.picture().width() == 1080
    before = len(window.playlists)
    story.make_btn.click()
    assert len(window.playlists) == before + 1 and window.playlists[-1].name.startswith("Your Top Songs")
    story, state = window.show_wrapped("4 weeks")
    story.set_period("All time")
    assert state["st"]["period"] == "All time"
    story.close_story()
