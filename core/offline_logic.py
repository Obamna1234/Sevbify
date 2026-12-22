"""When the web parts of the app (Browse all, web search, Podcasts, Audiobooks) may be used.

The same rule as on Android (OfflineLogic.kt) and the iPhone (ios/Logic/OfflineLogic.swift), with the same tests
(tests/test_offline_logic.py), so the three apps can't drift apart."""


def web_on(setting_online, connected):
    """The web parts work only when "Online features" is on AND the computer can really reach the internet."""
    return bool(setting_online) and bool(connected)


def reason(setting_online, connected):
    """Why the web parts are off, in words for the Search page; empty when they're on."""
    if not setting_online:
        return "Online features are off: showing your own music only."
    if not connected:
        return "You're offline: showing your own music only."
    return ""


def can_try_again(setting_online, connected):
    """"Try again" only makes sense when the connection (not the setting) is what's missing."""
    return bool(setting_online) and not connected


def search_hint(web):
    """The search box's hint: it says what it will search."""
    return "What do you want to play?" if web else "Search your own music"       # the PC's own wording while online
