"""A podcast episode's link is walked before a player gets it: the link and every redirect after it must be on the
open internet. (No internet here: the lookups and the answers are made up.)"""
import pytest

from core.online import net

_REAL_IS_PUBLIC_HOST = net.is_public_host          # (the fixture below replaces it for most tests)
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


# --- the relay hands on sound only, never a list of other addresses ---------------------------------------------
class _Answer:
    def __init__(self, body, kind="audio/mpeg", length=True, status=200):
        import io
        self._body, self.status = io.BytesIO(body), status
        self.headers = {"Content-Type": kind}
        if length:
            self.headers["Content-Length"] = str(len(body))

    def read(self, n=-1):
        return self._body.read(n)

    def close(self):
        pass


def _through_relay(monkeypatch, answer):
    import urllib.error
    import urllib.request
    from core import stream_relay
    for name in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    asked = []
    monkeypatch.setattr(net, "open_outside", lambda url, headers=None, timeout=30: asked.append((url, dict(headers or {}))) or answer)
    plain = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        via = stream_relay.checked_address("https://cdn.example.net/ep1.mp3")
        assert via == stream_relay.checked_address("https://cdn.example.net/ep1.mp3")      # the same link, the same address
        assert stream_relay.is_ours(via) and stream_relay.for_player(via) == via
        try:
            with plain.open(urllib.request.Request(via, headers={"Range": "bytes=0-"}), timeout=10) as r:
                return r.status, r.read(), dict(r.headers), asked
        except urllib.error.HTTPError as e:
            return e.code, b"", {}, asked
    finally:
        stream_relay.stop()


MP3 = (b"\xff\xfb\x90\x00" + bytes(413)) * 40          # real MPEG frames: 128 kbit/s, 44.1 kHz, 417 bytes each


def test_sound_comes_through_whole_and_the_players_range_is_passed_on(monkeypatch):
    body = b"ID3\x04\x00\x00\x00\x00\x02\x00" + bytes(256) + MP3          # a tag first, as real episodes have
    status, got, headers, asked = _through_relay(monkeypatch, _Answer(body))
    assert status == 200 and got == body and headers.get("Content-Length") == str(len(body))
    assert asked == [("https://cdn.example.net/ep1.mp3", {"Range": "bytes=0-"})]


def test_sound_without_a_stated_length_ends_when_it_ends(monkeypatch):
    status, got, headers, _ = _through_relay(monkeypatch, _Answer(MP3, length=False))
    assert status == 200 and got == MP3 and headers.get("Connection", "").lower() == "close"


def test_a_big_tag_with_a_cover_picture_is_read_past(monkeypatch):
    size = 300000                                              # bigger than the first read
    tag = b"ID3\x03\x00\x00" + bytes([(size >> 21) & 127, (size >> 14) & 127, (size >> 7) & 127, size & 127]) + b"\x89PNG" * (size // 4)
    body = tag + MP3
    status, got, _, _ = _through_relay(monkeypatch, _Answer(body))
    assert status == 200 and got == body


def test_sound_under_a_vague_name_is_named_for_the_player(monkeypatch):
    """Many hosts send episodes as "octet-stream"; the player can't go by the end of the address through the relay,
    so the relay says what the data was seen to be."""
    for vague in ("application/octet-stream", "binary/octet-stream", "", "text/plain"):
        status, got, headers, _ = _through_relay(monkeypatch, _Answer(MP3, kind=vague))
        assert status == 200 and got == MP3 and headers.get("Content-Type") == "audio/mpeg", vague


def test_the_address_for_the_player_ends_like_the_sound_file_and_never_like_a_list():
    from core import stream_relay
    try:
        assert stream_relay.checked_address("https://cdn.example.net/a/ep 1.MP3?x=1").endswith("/a.mp3")
        assert stream_relay.checked_address("https://cdn.example.net/ep.m4a").endswith("/a.m4a")
        for odd in ("https://cdn.example.net/ep.m3u8", "https://cdn.example.net/ep.mpd", "https://cdn.example.net/ep",
                    "https://cdn.example.net/ep.pls", "https://cdn.example.net/x.php?f=a.m3u8"):
            assert stream_relay.checked_address(odd).endswith("/a"), odd
    finally:
        stream_relay.stop()


DISGUISED = [
    b"<!-- x --><MPD xmlns=\"urn:mpeg:dash:schema:mpd:2011\"><BaseURL>http://192.168.1.1/</BaseURL></MPD>",
    b"<?x y?><MPD><BaseURL>http://192.168.1.1/</BaseURL></MPD>",
    b"<SmoothStreamingMedia MajorVersion=\"2\"></SmoothStreamingMedia>",
    b"ID3\x04\x00\x00\x00\x00\x00\x0a" + bytes(10) + b"#EXTM3U\n#EXT-X-VERSION:3\n#EXTINF:5,\nhttp://192.168.1.1/s.ts\n",
    b" " * 3000 + b"#EXTM3U\n#EXT-X-VERSION:3\nhttp://192.168.1.1/s.ts\n",
    "#EXTM3U\n#EXT-X-VERSION:3\nhttp://192.168.1.1/s.ts\n".encode("utf-16"),
    "#EXTM3U\nhttp://192.168.1.1/s.ts\n".encode("utf-16-be"),
    b"<rss version=\"2.0\"><channel/></rss>",
    b"v=0\r\no=- 0 0 IN IP4 192.168.1.1\r\ns=x\r\nm=audio 5004 RTP/AVP 0\r\n",
    b"rtsptext\rrtsp://192.168.1.1/x",
    b"RTSPtextRTSP://192.168.1.1/x",
    b"\xff\xfb\x90\x00#EXTM3U\nhttp://192.168.1.1/a\n" + b"#" * 600,          # one sound-like header, then a list
    b"ID3\x04\x00\x00\x00\x00\x00\x0a" + bytes(10),                          # a tag and nothing after it
    b"", b"\xff", b"just some text\n", b"\x00" * 2000, b"RIFF\x00\x00\x00\x00WEBPVP8 ",
    b"#!/bin/sh\ncurl http://192.168.1.1/\n", b"{\"url\": \"http://192.168.1.1/\"}",
]


@pytest.mark.parametrize("body", DISGUISED)
@pytest.mark.parametrize("kind", ["audio/mpeg", "application/octet-stream", ""])
def test_a_list_in_disguise_is_not_sound_whatever_it_is_called(monkeypatch, kind, body):
    """The rule is not "refuse what looks like a list" (there is always one more disguise) but "let through only
    what begins like a sound file"."""
    status, got, _, _ = _through_relay(monkeypatch, _Answer(body, kind=kind))
    assert status == 415 and got == b""


@pytest.mark.parametrize("kind", ["application/vnd.ms-sstr+xml", "application/rss+xml", "application/sdp", "application/dash+xml",
                                  "application/x-quicktimeplayer", "audio/x-pn-realaudio-plugin", "text/xml", "application/xml"])
def test_a_type_that_means_a_list_is_refused_even_with_sound_like_data(monkeypatch, kind):
    status, got, _, _ = _through_relay(monkeypatch, _Answer(MP3, kind=kind))
    assert status == 415 and got == b""


def _ask_relay(monkeypatch, answers, ranges):
    """Ask the relay for one link several times (`ranges`: the Range of each question, None for none); `answers`
    maps the Range the SITE was asked with to its answer. -> ([(status, body)], [what the site was asked])."""
    import urllib.error
    import urllib.request
    from core import stream_relay
    for name in ("HTTP_PROXY", "http_proxy", "HTTPS_PROXY", "https_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    asked = []

    def site(url, headers=None, timeout=30):
        asked.append((headers or {}).get("Range"))
        return answers[(headers or {}).get("Range")]()
    monkeypatch.setattr(net, "open_outside", site)
    plain = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    out = []
    try:
        via = stream_relay.checked_address("https://cdn.example.net/ep1.mp3")
        for wanted in ranges:
            try:
                with plain.open(urllib.request.Request(via, headers={"Range": wanted} if wanted else {}), timeout=10) as r:
                    out.append((r.status, r.read()))
            except urllib.error.HTTPError as e:
                out.append((e.code, b""))
        return out, asked
    finally:
        stream_relay.stop()


def _part(body, start, total):
    def make():
        a = _Answer(body, status=206)
        a.headers["Content-Range"] = f"bytes {start}-{start + len(body) - 1}/{total}"
        return a
    return make


def test_asked_for_the_middle_first_the_beginning_is_looked_at_before_anything_is_handed_on(monkeypatch):
    """A player resuming an episode asks for the middle straight away. The middle of a list looks like nothing in
    particular, so the relay first asks the link for its beginning itself."""
    middle = bytes(range(256)) * 4
    got, asked = _ask_relay(monkeypatch, {"bytes=5000-": _part(middle, 5000, 9000), None: lambda: _Answer(MP3)},
                            ["bytes=5000-", "bytes=5000-"])
    assert got == [(206, middle), (206, middle)]
    assert asked == ["bytes=5000-", None, "bytes=5000-"]            # the beginning was fetched once, then remembered


def test_asked_for_the_middle_of_something_that_is_not_sound_nothing_is_handed_on(monkeypatch):
    listing = b"#EXTM3U\nhttp://192.168.1.1/a.ts\n"
    got, _ = _ask_relay(monkeypatch, {"bytes=5-": _part(listing[5:], 5, len(listing)), None: lambda: _Answer(listing)}, ["bytes=5-"])
    assert got == [(415, b"")]


def test_a_site_that_answers_with_another_part_than_asked_is_not_believed(monkeypatch):
    """Asked for the beginning, a site may not answer "here is the part from 700" with a list in it (the beginning,
    which is what gets judged, would never have been seen)."""
    listing = b"#EXTM3U\nhttp://192.168.1.1/a.ts\n"
    got, _ = _ask_relay(monkeypatch, {"bytes=0-": _part(listing, 700, 9000), None: lambda: _Answer(MP3)}, ["bytes=0-"])
    assert got[0][0] == 502
    got, _ = _ask_relay(monkeypatch, {"bytes=100-": _part(listing, 0, 9000), None: lambda: _Answer(MP3)}, ["bytes=100-"])
    assert got == [(415, b"")]                                      # "from 0" is judged as a beginning: not sound
    def no_range():
        a = _Answer(MP3, status=206)
        return a
    got, _ = _ask_relay(monkeypatch, {"bytes=0-": no_range, None: lambda: _Answer(MP3)}, ["bytes=0-"])
    assert got[0][0] == 502


def test_an_odd_request_to_the_relay_is_answered_calmly(monkeypatch):
    import http.client
    from core import stream_relay
    for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(net, "open_outside", lambda url, headers=None, timeout=30: _Answer(MP3))
    try:
        via = stream_relay.checked_address("https://cdn.example.net/ep1.mp3")
        port = int(via.split(":")[2].split("/")[0])
        good = "/" + via.split("/", 3)[3]
        import socket
        for path, want in ((good, 200), ("/\u00e9\u00e9/abc", 404), (good + "/more", 404), (good.rsplit("/", 1)[0], 200),
                           ("/", 404), (good + "?x=1", 404), ("/" + "0" * 32 + good[33:], 404)):
            with socket.create_connection(("127.0.0.1", port), timeout=10) as c:
                c.sendall(b"GET " + path.encode("utf-8") + b" HTTP/1.0\r\n\r\n")
                assert c.recv(12).split()[1] == str(want).encode(), path
        c = http.client.HTTPConnection("127.0.0.1", port, timeout=10)
        c.request("GET", good, headers={"Range": "lines=1-2"})
        assert c.getresponse().status == 416
        c.close()
    finally:
        stream_relay.stop()


def test_a_listener_that_died_is_replaced(monkeypatch):
    """A phone can take a listening socket away while the app was asleep: the next episode still gets an address
    that answers."""
    import urllib.request
    from core import stream_relay
    for name in ("HTTP_PROXY", "http_proxy", "ALL_PROXY", "all_proxy"):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.setattr(net, "open_outside", lambda url, headers=None, timeout=30: _Answer(MP3))
    plain = urllib.request.build_opener(urllib.request.ProxyHandler({}))
    try:
        first = stream_relay.checked_address("https://cdn.example.net/ep1.mp3")
        stream_relay._server.socket.close()                                  # "the system took it"
        assert stream_relay.checked_address("https://cdn.example.net/ep1.mp3") == first      # asked moments ago: not again
        stream_relay._checked_alive = 0                                      # "...and some time passed"
        again = stream_relay.checked_address("https://cdn.example.net/ep1.mp3")
        assert again and plain.open(again, timeout=10).read() == MP3
    finally:
        stream_relay.stop()


@pytest.mark.parametrize("link,sent", [
    ("https://example.com/my episode.mp3", "https://example.com/my%20episode.mp3"),
    ("https://example.com/\u00e9pisode 1.mp3?a=b c", "https://example.com/%C3%A9pisode%201.mp3?a=b%20c"),
    ("https://ex\u00e4mple.com/a.mp3", "https://xn--exmple-cua.com/a.mp3"),
    ("https://cdn.example.net:8443/a%20b.mp3?x=1&y=%2F&sig=a+b/c==", "https://cdn.example.net:8443/a%20b.mp3?x=1&y=%2F&sig=a+b/c=="),
])
def test_a_link_with_a_space_or_an_accent_is_asked_for_in_plain_characters(link, sent):
    assert net.is_outside_link(link)
    assert net.plain_url(link) == sent
    assert net.plain_url(sent) == sent                       # and an already plain link is left exactly as it is


@pytest.mark.parametrize("kind,body", [
    ("application/vnd.apple.mpegurl", b"#EXTM3U\n#EXTINF:10,\nhttp://192.168.1.1/seg.ts\n"),
    ("audio/mpeg", b"#EXTM3U\nhttp://192.168.1.1/a.mp3\n"),                  # says sound, is a list
    ("audio/mpeg", b"\xef\xbb\xbf  #EXTM3U\nhttp://10.0.0.2/a\n"),
    ("audio/x-scpls", b"[playlist]\nFile1=http://192.168.1.1/\n"),
    ("audio/mpeg", b"[playlist]\nFile1=http://192.168.1.1/\n"),
    ("video/x-ms-asf", b"<asx version=\"3.0\"><entry><ref href=\"http://192.168.1.1/\"/></entry></asx>"),
    ("application/octet-stream", b"<?xml version=\"1.0\"?><playlist><trackList/></playlist>"),
    ("application/dash+xml", b"<MPD></MPD>"),
    ("text/html", b"<html><body>log in</body></html>"),
    ("audio/mpeg", b"http://192.168.1.1/next.mp3\n"),
    ("application/xspf+xml", b"..."),
])
def test_a_list_of_other_addresses_is_never_handed_to_the_player(monkeypatch, kind, body):
    status, got, _, _ = _through_relay(monkeypatch, _Answer(body, kind=kind))
    assert status == 415 and got == b""


@pytest.mark.parametrize("link", [
    "http://127.0.0.0x1/", "http://1.0x7f000001/", "http://foo.localhost/", "http://fritz.box/a.jpg", "http://speedport.ip/",
    "http://kubernetes.default.svc/", "http://public@192.168.1.1/", "http://192.168.1.1\\@example.com/", "http://exa mple.com/a",
    "http://example.com/a\nb", "http://[64:ff9b::c0a8:101]/", "http://[::192.168.1.1]/", "http://[::ffff:0:192.168.1.1]/",
    "http://[fec0::1]/", "http://[fc00::1]/", "http://0.0.0.0/", "http://100.64.1.1/", "http://[::ffff:10.0.0.1]/",
    "http://[2002:c0a8:101::1]/", "http://127.1/", "http://0177.0.0.1/", "http://2130706433/", "http://[fe80::1%25eth0]/",
])
def test_links_written_to_look_harmless_are_not_outside_links(link):
    assert not net.is_outside_link(link)


@pytest.mark.parametrize("link", [
    "https://cdn.example.net/ep 1.mp3", "https://traffic.megaphone.fm/ABC123.mp3?updated=1", "http://8.8.8.8/a.mp3",
    "https://[2606:4700:4700::1111]/a", "https://[64:ff9b::808:808]/a", "https://ex-ample.co.uk/é.mp3",
    "https://dts.podtrac.com/redirect.mp3/chrt.fm/track/ABC/cdn.example.net/ep.mp3",
])
def test_ordinary_links_still_are(link):
    assert net.is_outside_link(link)


# --- each check on the way, on its own (so none of them can be dropped unnoticed) ---------------------------------
@pytest.mark.parametrize("target", ["http://192.168.1.1/x", "https://10.0.0.5/x", "http://127.0.0.1:8080/", "file:///etc/hosts",
                                    "ftp://example.com/a", "http://[::1]/", "/local/path", "//192.168.0.1/x"])
def test_the_redirect_check_refuses_being_passed_on_to_the_home_network(target):
    import urllib.error
    import urllib.request
    req = urllib.request.Request("https://example.com/ep.mp3")
    with pytest.raises(urllib.error.HTTPError):
        net._SafeRedirect().redirect_request(req, None, 302, "Found", {}, target if not target.startswith("/local") else "http://192.168.1.1" + target)


def test_the_checked_opener_is_built_with_the_redirect_and_connection_checks(monkeypatch):
    import urllib.request
    built = []

    class Stop(Exception):
        pass

    def fake(*handlers):
        built.extend(handlers)
        raise Stop()
    monkeypatch.setattr(net, "is_public_host", lambda host: True)
    monkeypatch.setattr(urllib.request, "build_opener", fake)
    with pytest.raises(Stop):
        net.open_outside("https://example.com/ep.mp3")
    assert net._SafeRedirect in built and net._CheckedHTTP in built
    assert any(isinstance(h, net._CheckedHTTPS) for h in built)


@pytest.mark.parametrize("secure", [True, False])
@pytest.mark.parametrize("peer,ok", [("192.168.1.5", False), ("10.1.2.3", False), ("127.0.0.1", False), ("169.254.169.254", False),
                                     ("::1", False), ("fe80::1", False), ("93.184.216.34", True), ("2606:2800:220:1::1", True)])
def test_the_address_really_connected_to_decides_for_https_and_http_alike(monkeypatch, secure, peer, ok):
    import http.client
    monkeypatch.setattr(net, "_using_proxy", lambda scheme=None: False)
    base = http.client.HTTPSConnection if secure else http.client.HTTPConnection
    closed = []

    class Sock:
        def getpeername(self):
            return (peer, 443)

        def close(self):
            closed.append(1)

    def connect(self):
        self.sock = Sock()
    monkeypatch.setattr(base, "connect", connect)
    conn = net._checked(base)("example.com")
    if ok:
        conn.connect()
        assert not closed
    else:
        with pytest.raises(OSError):
            conn.connect()
        assert closed                                          # and nothing was sent: the connection was shut


def test_a_proxy_for_one_kind_of_link_does_not_switch_the_check_off_for_the_other(monkeypatch):
    import urllib.request
    monkeypatch.setattr(urllib.request, "getproxies", lambda: {"http": "http://proxy.example:3128"})
    assert net._using_proxy("http") and not net._using_proxy("https") and net._using_proxy()
    monkeypatch.setattr(urllib.request, "getproxies", lambda: {"all": "socks5://x:1"})      # Python's opener doesn't use it
    assert not net._using_proxy("http") and not net._using_proxy("https") and not net._using_proxy()


def test_a_home_link_is_refused_before_anything_is_opened(monkeypatch):
    import urllib.request
    monkeypatch.setattr(urllib.request, "build_opener", lambda *a: pytest.fail("nothing may be opened"))
    for link in ("http://192.168.1.1/admin", "https://localhost/x", "http://10.0.0.1:8080/a.mp3"):
        with pytest.raises(Exception):
            net.open_outside(link)


def test_only_the_relays_own_address_is_handed_to_a_player_as_it_is():
    from core import stream_relay
    try:
        mine = stream_relay.checked_address("https://cdn.example.net/ep1.mp3")
        port = mine.split(":")[2].split("/")[0]
        assert stream_relay.for_player(mine) == mine
        for other in (f"http://127.0.0.1:{port}/wrong-secret/abc", "http://127.0.0.1:9/x", f"http://localhost:{port}/x",
                      "http://192.168.1.1/a.mp3"):
            assert not stream_relay.is_ours(other)
            assert stream_relay.for_player(other) == "", other
    finally:
        stream_relay.stop()


# --- what is SAVED from a link must be sound too ------------------------------------------------------------------
class _Site:
    def __init__(self, body):
        self.body = body

    def open(self, req, timeout=None):
        import io

        class R(io.BytesIO):
            headers = {}

            def __enter__(self):
                return self

            def __exit__(self, *a):
                self.close()
        return R(self.body)


def _client(monkeypatch, body):
    c = net.NetClient.__new__(net.NetClient)
    c.timeout = 5
    c._web = _Site(body)
    monkeypatch.setattr(net.NetClient, "enabled", lambda self: True, raising=False)
    monkeypatch.setattr(net.NetClient, "_throttle", lambda self, url: None, raising=False)
    monkeypatch.setattr(net, "check_public_url", lambda url: None)
    return c


def test_an_episode_that_is_sound_is_saved(monkeypatch, tmp_path):
    folder = tmp_path / "Podcasts"
    folder.mkdir()
    got = _client(monkeypatch, MP3).download("https://cdn.example.net/ep 1.mp3", str(folder / "ep.mp3"))
    assert open(got, "rb").read() == MP3 and sorted(p.name for p in folder.iterdir()) == ["ep.mp3"]


@pytest.mark.parametrize("body", DISGUISED)
def test_a_list_of_addresses_is_never_saved_under_an_episodes_name(monkeypatch, tmp_path, body):
    folder = tmp_path / "Podcasts"
    folder.mkdir()
    with pytest.raises(net.ServiceError):
        _client(monkeypatch, body).download("https://evil.example/ep.m3u8", str(folder / "ep.mp3"))
    assert list(folder.iterdir()) == []                         # nothing left behind, not even the unfinished file


def test_soundcheck_knows_real_files_and_refuses_a_missing_one(tmp_path):
    from core import soundcheck
    cases = {
        "a.flac": b"fLaC\x00\x00\x00\x22" + bytes(40), "a.ogg": b"OggS\x00\x02" + bytes(40), "a.wav": b"RIFF\x24\x00\x00\x00WAVEfmt " + bytes(20),
        "a.m4a": b"\x00\x00\x00\x20ftypM4A \x00\x00\x00\x00" + bytes(20), "a.mka": b"\x1a\x45\xdf\xa3" + bytes(40),
        "a.aac": (b"\xff\xf1\x50\x80\x08\x1f\xfc" + bytes(57)) * 20, "a.mp3": MP3,          # ADTS frames of 64 bytes
        "padded.mp3": bytes(700) + MP3, "stray.mp3": b"\x01\x02\x03 LAME3.100 \x7f" + MP3,
        "tag.mp3": b"ID3\x04\x00\x00\x00\x00\x02\x00" + bytes(256) + MP3,
    }
    for name, data in cases.items():
        p = tmp_path / name
        p.write_bytes(data)
        assert soundcheck.file_is_sound(str(p)), name
    assert not soundcheck.file_is_sound(str(tmp_path / "missing.mp3"))
    for i, body in enumerate(DISGUISED):
        p = tmp_path / f"bad{i}.mp3"
        p.write_bytes(body)
        assert not soundcheck.file_is_sound(str(p)), body[:30]


@pytest.mark.parametrize("front", [b"#EXTM3U\nhttp://192.168.1.1/a\n", b"<MPD>", b"[playlist]\nFile1=x\n", b"http://192.168.1.1/x\n",
                                   b"  \n#EXTM3U\n", "#EXTM3U\n".encode("utf-16"), b"\xff\xfb\x90\x00#EXTM3U\n", b"x" * 5000])
def test_real_sound_glued_behind_a_list_does_not_make_the_list_sound(front):
    from core import soundcheck
    assert soundcheck.sound_kind(front + MP3) == ""


def test_one_sound_like_header_alone_is_not_believed():
    from core import soundcheck
    assert soundcheck.sound_kind(b"\xff\xfb\x90\x00" + b"x" * 3000) == ""
    assert soundcheck.sound_kind(b"\xff\xf1\x50\x80\x08\x1f\xfc" + b"x" * 3000) == ""
    assert soundcheck.sound_kind(b"\xff\xfe" + bytes(3000)) == "" and soundcheck.sound_kind(b"\xff" * 3000) == ""


# --- a sound file that says "the sound is somewhere else" ----------------------------------------------------------
def _atom(kind, payload):
    return (8 + len(payload)).to_bytes(4, "big") + kind + payload


_FTYP = _atom(b"ftyp", b"qt  " + bytes(4) + b"qt  ")
_HOME = b"http://192.168.1.1/HOME-DEVICE.mp3\x00"
_REFERENCE_MOVIE = _FTYP + _atom(b"moov", _atom(b"mvhd", bytes(100)) + _atom(b"rmra", _atom(b"rmda", _atom(
    b"rdrf", bytes(4) + b"url " + len(_HOME).to_bytes(4, "big") + _HOME))))
_OUTSIDE_TRACK = _FTYP + _atom(b"moov", _atom(b"trak", _atom(b"mdia", _atom(b"minf", _atom(b"dinf", _atom(
    b"dref", bytes(4) + (1).to_bytes(4, "big") + _atom(b"url ", bytes(4) + _HOME)))))))
_PACKED_HEADER = _FTYP + _atom(b"moov", _atom(b"cmov", _atom(b"dcom", b"zlib") + _atom(b"cmvd", bytes(4) + b"x\x9c" + bytes(40))))
_ORDINARY_M4A = _atom(b"ftyp", b"M4A " + bytes(4) + b"M4A mp42isom") + _atom(b"moov", _atom(b"mvhd", bytes(100)) + _atom(b"trak", _atom(
    b"mdia", _atom(b"minf", _atom(b"dinf", _atom(b"dref", bytes(4) + (1).to_bytes(4, "big") + _atom(b"url ", b"\x00\x00\x00\x01"))))))) \
    + _atom(b"mdat", bytes(range(256)) * 300)
ELSEWHERE = [_REFERENCE_MOVIE, _OUTSIDE_TRACK, _PACKED_HEADER]


def test_an_ordinary_m4a_does_not_point_elsewhere(monkeypatch, tmp_path):
    from core import soundcheck
    assert soundcheck.sound_kind(_ORDINARY_M4A) == "audio/mp4" and not soundcheck.points_elsewhere(_ORDINARY_M4A)
    status, got, _, _ = _through_relay(monkeypatch, _Answer(_ORDINARY_M4A, kind="audio/mp4"))
    assert status == 200 and got == _ORDINARY_M4A
    p = tmp_path / "a.m4a"
    p.write_bytes(_ORDINARY_M4A)
    assert soundcheck.file_is_sound(str(p), whole=True)


@pytest.mark.parametrize("body", ELSEWHERE)
def test_a_file_that_says_its_sound_is_at_another_address_is_refused(monkeypatch, tmp_path, body):
    """An MP4/QuickTime "reference movie", a track kept at another address, or a packed header that could hide
    either: some players go and fetch that address themselves."""
    from core import soundcheck
    assert soundcheck.points_elsewhere(body)
    status, got, _, _ = _through_relay(monkeypatch, _Answer(body, kind="audio/mp4"))
    assert status == 415 and got == b""
    folder = tmp_path / "Podcasts"
    folder.mkdir()
    with pytest.raises(net.ServiceError):
        _client(monkeypatch, body).download("https://evil.example/ep.m4a", str(folder / "ep.m4a"))
    assert list(folder.iterdir()) == []


@pytest.mark.parametrize("body", ELSEWHERE)
def test_such_a_part_at_the_END_of_a_long_file_is_cut_off_before_it_goes_out(monkeypatch, tmp_path, body):
    """The header of an M4A can sit at the end of the file, long after the part that is judged first: everything is
    looked at as it passes (also when the mark falls across two pieces), and a download is looked through whole."""
    from core import soundcheck
    front = _atom(b"ftyp", b"M4A " + bytes(4) + b"M4A mp42isom") + _atom(b"mdat", bytes(range(256)) * 1100)
    tail = body[len(_FTYP):]
    for shift in (0, 1, 5, 9, 13):                              # the mark at different places against the piece borders
        whole = front + bytes(shift) + tail
        marks = [whole.find(m) for m in (b"rdrf", b"cmov", b"dref") if m in whole]
        status, got, _, _ = _through_relay(monkeypatch, _Answer(whole, kind="audio/mp4", length=False))
        assert status == 200 and len(got) < len(whole) and whole.startswith(got)
        assert b"HOME-DEVICE" not in got and b"x\x9c" not in got[min(marks):]
        w = soundcheck.Watch()
        assert any(w.bad(whole[i:i + 65536]) for i in range(0, len(whole), 65536))
    p = tmp_path / "late.m4a"
    p.write_bytes(front + tail)
    assert soundcheck.file_is_sound(str(p)) and not soundcheck.file_is_sound(str(p), whole=True)


def test_the_last_bytes_of_a_file_can_be_asked_for(monkeypatch):
    """Players read the END of an M4A first when its header is there ("bytes=-N"): that answer begins far from the
    beginning, and is handed on once the beginning was seen to be sound."""
    tail = _ORDINARY_M4A[-500:]
    start = len(_ORDINARY_M4A) - 500
    got, asked = _ask_relay(monkeypatch, {"bytes=-500": _part(tail, start, len(_ORDINARY_M4A)), None: lambda: _Answer(_ORDINARY_M4A)},
                            ["bytes=-500"])
    assert got == [(206, tail)] and asked == ["bytes=-500", None]
    listing = b"#EXTM3U\nhttp://192.168.1.1/a.ts\n"
    got, _ = _ask_relay(monkeypatch, {"bytes=-10": _part(listing[-10:], len(listing) - 10, len(listing)), None: lambda: _Answer(listing)},
                        ["bytes=-10"])
    assert got == [(415, b"")]


def test_a_site_reached_directly_is_checked_even_when_a_proxy_is_set_up(monkeypatch):
    import urllib.request
    monkeypatch.setattr(urllib.request, "getproxies", lambda: {"http": "http://proxy.corp.example:3128", "https": "proxy.corp.example:3128"})
    assert net._is_proxy("proxy.corp.example", "http") and net._is_proxy("PROXY.corp.example", "https")
    assert not net._is_proxy("printer.local", "http") and not net._is_proxy("evil.example", "https")
    monkeypatch.setattr(urllib.request, "getproxies", lambda: {})
    assert not net._is_proxy("proxy.corp.example", "http") and not net._is_proxy("", "http")


def test_being_passed_on_to_an_address_with_a_space_still_works():
    import urllib.request
    req = urllib.request.Request("https://example.com/ep.mp3")
    old = net.is_public_host
    net.is_public_host = lambda host: True
    try:
        nxt = net._SafeRedirect().redirect_request(req, None, 302, "Found", {}, "https://cdn.example.net/my episode \u00e9.mp3?a=b c")
    finally:
        net.is_public_host = old
    assert nxt.full_url == "https://cdn.example.net/my%20episode%20%C3%A9.mp3?a=b%20c"


def _dref(entries, head=bytes(4)):
    return _FTYP + _atom(b"moov", _atom(b"trak", _atom(b"mdia", _atom(b"minf", _atom(b"dinf", _atom(
        b"dref", head + len(entries).to_bytes(4, "big") + b"".join(entries)))))))


_SELF = _atom(b"url ", b"\x00\x00\x00\x01")
_OUT = _atom(b"url ", bytes(4) + _HOME)


@pytest.mark.parametrize("body", [
    _dref([_OUT], head=b"\x00\x00\x00\x01"), _dref([_OUT], head=b"\x01\x00\x00\x00"),          # other flags / version
    _dref([_atom(b"abcd", b"\x00\x00\x00\x01"), _OUT]),                                           # an unknown kind first
    _dref([_SELF] * 8 + [_OUT]), _dref([_SELF] * 40 + [_OUT]),                                      # far down the list
    _dref([_atom(b"url ", b"\x00\x00\x00\x01" + _HOME)]),                                         # "in this file", yet an address
    _dref([_atom(b"alis", bytes(4) + bytes(60))]), _dref([_atom(b"URL ", bytes(4) + _HOME)]),
    _FTYP + _atom(b"moov", _atom(b"rmra", _atom(b"rmda", _atom(b"rdrf", bytes(4) + b"URL " + len(_HOME).to_bytes(4, "big") + _HOME)))),
    _FTYP + _atom(b"moov", _atom(b"cmov", _atom(b"free", bytes(40)) + _atom(b"dcom", b"zlib") + _atom(b"cmvd", bytes(4) + b"x\x9c" + bytes(40)))),
])
def test_other_spellings_of_the_sound_is_elsewhere_are_refused_too(monkeypatch, body):
    from core import soundcheck
    assert soundcheck.points_elsewhere(body)
    status, got, _, _ = _through_relay(monkeypatch, _Answer(body, kind="audio/mp4"))
    assert status == 415 and got == b""


def test_a_mark_that_falls_across_two_pieces_or_far_behind_its_heading_is_still_seen():
    from core import soundcheck
    for body in (_REFERENCE_MOVIE, _PACKED_HEADER, _OUTSIDE_TRACK, _dref([_atom(b"url ", b"\x00\x00\x00\x01" + bytes(400)), _OUT])):
        mark = max(body.find(m) for m in (b"rdrf", b"cmov", b"dref"))
        for cut in range(mark - 2, mark + 30):                  # the border at every place in and around the mark
            pad = bytes(65536 - cut)
            whole = pad + body
            w = soundcheck.Watch()
            assert any(w.bad(whole[i:i + 65536]) for i in range(0, len(whole), 65536)), (body[:12], cut)


def test_a_link_that_was_cut_off_is_not_served_again(monkeypatch):
    """A player whose stream was cut asks again for "the rest": it gets nothing more of that link."""
    front = _atom(b"ftyp", b"M4A " + bytes(4) + b"M4A mp42isom") + _atom(b"mdat", bytes(range(256)) * 1100)
    whole = front + _REFERENCE_MOVIE[len(_FTYP):]
    rest_from = len(front) + 20
    got, _ = _ask_relay(monkeypatch, {None: lambda: _Answer(whole, length=False),
                                      f"bytes={rest_from}-": _part(whole[rest_from:], rest_from, len(whole))},
                        [None, f"bytes={rest_from}-", None])
    assert got[0][0] == 200 and len(got[0][1]) < len(whole) and b"HOME-DEVICE" not in got[0][1]
    assert got[1:] == [(415, b""), (415, b"")]


def test_asked_for_the_middle_first_of_a_file_that_points_elsewhere_nothing_is_handed_on(monkeypatch):
    got, _ = _ask_relay(monkeypatch, {"bytes=40-": _part(_REFERENCE_MOVIE[40:], 40, len(_REFERENCE_MOVIE)),
                                      None: lambda: _Answer(_REFERENCE_MOVIE)}, ["bytes=40-"])
    assert got == [(415, b"")]


def test_a_download_is_looked_through_to_its_end(monkeypatch, tmp_path):
    folder = tmp_path / "Podcasts"
    folder.mkdir()
    late = _atom(b"ftyp", b"M4A " + bytes(4) + b"M4A mp42isom") + _atom(b"mdat", bytes(range(256)) * 9000) + _REFERENCE_MOVIE[len(_FTYP):]
    with pytest.raises(net.ServiceError):
        _client(monkeypatch, late).download("https://evil.example/ep.m4a", str(folder / "ep.m4a"))
    assert list(folder.iterdir()) == []


def test_a_name_that_cant_be_looked_up_is_only_trusted_to_the_proxy_that_will_be_used(monkeypatch):
    import socket
    import urllib.request

    def no_such_name(*a, **k):
        raise socket.gaierror("no such name")
    monkeypatch.setattr(socket, "getaddrinfo", no_such_name)
    monkeypatch.setattr(net, "_HOST_OK", {})
    real = _REAL_IS_PUBLIC_HOST
    monkeypatch.setattr(urllib.request, "getproxies", lambda: {"http": "http://proxy.corp.example:3128", "https": "http://proxy.corp.example:3128"})
    monkeypatch.setattr(urllib.request, "proxy_bypass", lambda host: host.endswith(".corp.example"))
    assert real("somewhere-far.example") is True          # the proxy will look it up
    assert real("printer.corp.example") is False          # reached directly: not trusted unseen
    monkeypatch.setattr(urllib.request, "getproxies", lambda: {})
    monkeypatch.setattr(net, "_HOST_OK", {})
    assert real("somewhere-else.example") is False


def test_with_a_proxy_set_up_a_direct_connection_is_still_checked(monkeypatch):
    import http.client
    import urllib.request
    monkeypatch.setattr(urllib.request, "getproxies", lambda: {"http": "http://proxy.corp.example:3128"})

    class Sock:
        def getpeername(self):
            return ("192.168.1.5", 80)

        def close(self):
            pass
    monkeypatch.setattr(http.client.HTTPConnection, "connect", lambda self: setattr(self, "sock", Sock()))
    with pytest.raises(OSError):
        net._checked(http.client.HTTPConnection)("rebound.example").connect()
    net._checked(http.client.HTTPConnection)("proxy.corp.example").connect()       # the proxy itself: its address is its own


def test_the_pc_player_never_opens_what_a_file_lists_inside_itself():
    """Part of the design: VLC notes a reference movie's target as a "sub-item" and Sevbify never plays sub-items.
    If that ever changes, the checks on outside links have to be thought through again."""
    import pathlib
    root = pathlib.Path(__file__).resolve().parent.parent
    for folder in ("ui", "core"):
        for path in (root / folder).rglob("*.py"):
            text = path.read_text(encoding="utf-8", errors="replace")
            for word in ("subitems", "MediaListPlayer", "media_list_player", "media_list_new"):
                assert word not in text, f"{path.name} uses {word}"
