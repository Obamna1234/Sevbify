"""Search while the connection is down (or Online features are off): your own music, not Podcasts/Audiobooks tiles."""
from PyQt6.QtWidgets import QLabel, QPushButton

from ui.shows_page import TileGrid


def _page(window):
    return window.browse_scroll.widget()


def _texts(window):
    page = _page(window)
    return [b.text() for b in page.findChildren(QPushButton)] + [l.text() for l in page.findChildren(QLabel)]


def test_a_dropped_connection_turns_browse_all_into_your_own_music_and_back(window, monkeypatch):
    monkeypatch.setattr(type(window), "online_enabled", property(lambda self: True))
    window.net.online = None
    window.connection.connected = True
    window.refresh_browse()
    assert _page(window).findChildren(TileGrid)                      # online: Browse all as before
    assert "Try again" not in _texts(window)

    window.connection.connected = False                              # the system says the Wi-Fi dropped
    window._connection_changed(False)
    texts = _texts(window)
    assert not _page(window).findChildren(TileGrid)                  # no Podcasts / Audiobooks / genre tiles
    assert "Your Songs" in texts and "Try again" in texts
    assert "You're offline: showing your own music only." in texts
    assert window.search_input.placeholderText() == "Search your own music"

    window.connection.connected = True                               # and it comes back
    window._connection_changed(True)
    assert _page(window).findChildren(TileGrid)
    assert "Try again" not in _texts(window)
    assert window.net.online is None                                 # an old failed request doesn't keep it offline


def test_online_features_off_shows_your_own_music_without_a_try_again_button(window, monkeypatch):
    monkeypatch.setattr(type(window), "online_enabled", property(lambda self: False))
    window.connection.connected = True
    window.refresh_browse()
    texts = _texts(window)
    assert not _page(window).findChildren(TileGrid)
    assert "Online features are off: showing your own music only." in texts
    assert "Try again" not in texts                                  # the setting, not the connection, is what's off


def test_one_site_timing_out_is_not_offline_when_the_system_says_connected(window):
    class Sys:                                           # a system that can tell, and says "connected"
        connected, known = True, True
        def recheck(self): pass
    window.connection = Sys()
    window.net.online = False                            # one request to one site failed
    assert window._is_connected() and window._web_on() == window.online_enabled
    window.connection.connected = False
    assert not window._is_connected()
    class Blind:                                         # a system that can't tell: our own requests decide
        connected, known = True, False
        def recheck(self): pass
    window.connection = Blind()
    assert not window._is_connected()
    window.net.online = True
    assert window._is_connected()
