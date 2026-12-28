"""A podcast episode's link is walked before a player gets it: the link and every redirect after it must be on the
open internet. (No internet here: the lookups and the answers are made up.)"""
import pytest

from core.online import net

PUBLIC = {"feeds.example.org", "cdn.example.net", "tracker.example.com"}


@pytest.fixture(autouse=True)
def lookups(monkeypatch):
    # names "resolve" by this table: anything else is on the home network
    monkeypatch.setattr(net, "is_public_host", lambda host: (host or "").lower() in PUBLIC)


def walk(answers, url, **kw):
    asked = []

    def probe(u, timeout):
        asked.append(u)
        got = answers.get(u, (200, ""))
        if isinstance(got, Exception):
            raise got
        return got
    return net.settle_link(url, probe=probe, **kw), asked


def test_a_plain_link_is_returned_as_it_is():
    assert walk({}, "https://cdn.example.net/ep1.mp3") == ("https://cdn.example.net/ep1.mp3", ["https://cdn.example.net/ep1.mp3"])


def test_redirects_are_followed_and_the_last_address_is_what_the_player_gets():
    answers = {"https://tracker.example.com/r/ep1": (302, "https://feeds.example.org/go?x=1"),
               "https://feeds.example.org/go?x=1": (301, "/files/ep1.mp3"),          # a relative redirect
               "https://feeds.example.org/files/ep1.mp3": (307, "https://cdn.example.net/ep1.mp3")}
    final, asked = walk(answers, "https://tracker.example.com/r/ep1")
    assert final == "https://cdn.example.net/ep1.mp3" and len(asked) == 4


@pytest.mark.parametrize("target", [
    "http://192.168.1.1/cgi-bin/reboot", "http://10.0.0.5:8080/", "http://127.0.0.1:9000/x", "http://[::1]/x",
    "http://169.254.169.254/latest/meta-data", "http://router.lan/", "http://printer.local/print",
    "http://localhost/x", "https://looks-fine.example.io/a.mp3",      # a name that stands for a home address
    "http://2130706433/", "http://0x7f000001/",                        # 127.0.0.1 written as a number
])
def test_a_redirect_into_the_home_network_is_refused(target):
    answers = {"https://tracker.example.com/r/ep1": (302, target)}
    with pytest.raises(net.OwnNetworkError):
        walk(answers, "https://tracker.example.com/r/ep1")


def test_a_link_that_itself_stands_for_a_home_address_is_refused_without_asking_it_anything():
    asked = []
    with pytest.raises(net.OwnNetworkError):
        net.settle_link("https://looks-fine.example.io/ep.mp3", probe=lambda u, t: asked.append(u) or (200, ""))
    assert asked == []


@pytest.mark.parametrize("target", ["file:///etc/passwd", "ftp://cdn.example.net/a.mp3", "javascript:alert(1)", "smb://nas/music"])
def test_a_redirect_to_something_that_is_not_a_web_address_is_refused(target):
    with pytest.raises(net.ServiceError):
        walk({"https://tracker.example.com/r": (302, target)}, "https://tracker.example.com/r")


def test_being_passed_on_for_ever_stops():
    answers = {f"https://cdn.example.net/{i}": (302, f"https://cdn.example.net/{i + 1}") for i in range(50)}
    with pytest.raises(net.ServiceError, match="too many"):
        walk(answers, "https://cdn.example.net/0")
    final, asked = walk(answers, "https://cdn.example.net/45")          # a long but finite chain is fine
    assert final == "https://cdn.example.net/50"


def test_a_site_that_cannot_be_asked_is_not_opened_and_the_connection_check_counts():
    with pytest.raises(net.ServiceError, match="couldn't check"):
        walk({"https://cdn.example.net/a": TimeoutError("timed out")}, "https://cdn.example.net/a")
    # the address really connected to was a home one (the name changed its answer): refused as such
    rebind = OSError("That link points to a device on your own network, so Sevbify didn't open it.")
    with pytest.raises(net.OwnNetworkError):
        walk({"https://cdn.example.net/a": rebind}, "https://cdn.example.net/a")


def test_an_error_page_is_left_to_the_player():
    # 403/404/416 are not redirects: the address passed its checks, the player shows its own error
    for code in (200, 206, 403, 404, 416, 500):
        assert walk({"https://cdn.example.net/a": (code, "")}, "https://cdn.example.net/a")[0] == "https://cdn.example.net/a"
    # a 302 without a Location is not a redirect either
    assert walk({"https://cdn.example.net/a": (302, "")}, "https://cdn.example.net/a")[0] == "https://cdn.example.net/a"


# --- the computer: the player is fed through Sevbify's relay, which does the checking on every connection ---------
def test_the_relay_only_takes_links_on_the_open_internet():
    from core import stream_relay
    for bad in ("http://192.168.1.1/a.mp3", "http://localhost:8080/a", "file:///etc/passwd", "http://nas.local/a.mp3", ""):
        assert stream_relay.checked_address(bad) == ""
    try:
        got = stream_relay.checked_address("https://cdn.example.net/ep1.mp3")
        assert got.startswith("http://127.0.0.1:") and "cdn.example.net" not in got
    finally:
        stream_relay.stop()


def test_through_the_relay_a_name_that_turns_out_to_be_a_home_device_is_never_talked_to(monkeypatch):
    """The link looked public when it was looked up, but the address really connected to is on this computer / the
    home network (the name changed its answer, or a redirect led there): the relay answers with an error and the
    device never receives a request."""
    import http.server
    import threading
    import urllib.error
    import urllib.request
    from core import stream_relay
    for name in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy", "NO_PROXY", "no_proxy"):
        monkeypatch.delenv(name, raising=False)
    hits = []

    class Device(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            hits.append(self.path)
            self.send_response(200)
            self.send_header("Content-Length", "2")
            self.end_headers()
            self.wfile.write(b"ok")

        def log_message(self, *a):
            pass
    device = http.server.HTTPServer(("127.0.0.1", 0), Device)
    threading.Thread(target=device.serve_forever, daemon=True).start()
    target = f"http://127.0.0.1:{device.server_address[1]}/admin/reboot"
    monkeypatch.setattr(net, "is_outside_link", lambda url: True)          # "it looked like an ordinary link..."
    monkeypatch.setattr(net, "is_public_host", lambda host: True)          # "...and its name looked public"
    plain = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        via = stream_relay.checked_address(target)
        assert via
        with pytest.raises(urllib.error.HTTPError) as err:
            plain.open(via, timeout=10)
        assert err.value.code >= 500
        # the "device" answers fine when asked directly: the relay refused, the device was not unreachable
        assert plain.open(target, timeout=10).read() == b"ok"
        assert hits == ["/admin/reboot"]                                   # only our own direct question reached it
    finally:
        stream_relay.stop()
        device.shutdown()
        device.server_close()
