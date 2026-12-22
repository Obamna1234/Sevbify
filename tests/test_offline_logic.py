"""The offline Search page's rule. Android has the same cases in OfflineLogicTest.kt and the iPhone in
OfflineLogicTests.swift, so the three apps can't drift apart."""
from core import offline_logic as o


def test_the_web_parts_need_both_the_setting_and_a_real_connection():
    assert o.web_on(True, True)
    assert not o.web_on(True, False)          # Wi-Fi dropped with the app open
    assert not o.web_on(False, True)
    assert not o.web_on(False, False)


def test_the_page_says_why_the_web_parts_are_off():
    assert o.reason(True, True) == ""
    assert o.reason(True, False) == "You're offline: showing your own music only."
    assert o.reason(False, True) == "Online features are off: showing your own music only."
    assert o.reason(False, False) == "Online features are off: showing your own music only."


def test_try_again_is_only_for_a_missing_connection_not_for_the_setting():
    assert o.can_try_again(True, False)
    assert not o.can_try_again(True, True)
    assert not o.can_try_again(False, False)


def test_the_search_box_says_what_it_searches():
    assert o.search_hint(True) == "What do you want to play?"
    assert o.search_hint(False) == "Search your own music"
