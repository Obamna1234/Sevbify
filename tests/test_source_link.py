"""Change source link: which pasted text may become a playlist's new link. Hostile inputs are refused with a plain
reason, and every normal way of pasting a link still works. Phones: the same table in PlaylistLogicTest.kt /
PlaylistLogicTests.swift (the part that does not need the network)."""
import pytest

from core import import_sources as S

PL = "37i9dQZF1DXcBWIGoYBM5M"
NO_NET = lambda url: url          # a short link that can't be followed comes back unchanged


@pytest.mark.parametrize("pasted, link", [
    (f"https://open.spotify.com/playlist/{PL}", f"https://open.spotify.com/playlist/{PL}"),
    (f"https://open.spotify.com/playlist/{PL}?si=abcdef123456", f"https://open.spotify.com/playlist/{PL}"),
    (f"  https://open.spotify.com/intl-de/playlist/{PL}\n", f"https://open.spotify.com/playlist/{PL}"),
    (f"Listen to my playlist! https://open.spotify.com/playlist/{PL}?si=1 It is great.", f"https://open.spotify.com/playlist/{PL}"),
    (f"(https://open.spotify.com/playlist/{PL})", f"https://open.spotify.com/playlist/{PL}"),
    (f"open.spotify.com/playlist/{PL}", f"https://open.spotify.com/playlist/{PL}"),
    ("https://www.deezer.com/en/playlist/908622995", "https://www.deezer.com/playlist/908622995"),
    ("https://deezer.com/playlist/908622995?utm_source=x", "https://www.deezer.com/playlist/908622995"),
    ("https://soundcloud.com/some-dj/sets/summer-mix", "https://soundcloud.com/some-dj/sets/summer-mix"),
    ("https://m.soundcloud.com/some-dj/sets/summer-mix", "https://soundcloud.com/some-dj/sets/summer-mix"),
    ("https://www.youtube.com/playlist?list=PLabcdefghijklmnopqrstuvwxyz1234", "https://www.youtube.com/playlist?list=PLabcdefghijklmnopqrstuvwxyz1234"),
    ("https://music.youtube.com/playlist?list=PLabcdefghijklmnopqrstuvwxyz1234&si=1", "https://www.youtube.com/playlist?list=PLabcdefghijklmnopqrstuvwxyz1234"),
])
def test_normal_ways_of_pasting_a_playlist_link_work_and_only_the_clean_link_travels_on(pasted, link):
    got = S.pick_link(pasted, "playlist", expand=NO_NET)
    assert got["ok"], got
    assert got["info"]["link"] == link


HOSTILE = [
    # not a music site at all
    ("https://example.com/list.txt", "only"),
    ("http://open.spotify.com/playlist/" + PL, "https"),                      # plain http
    ("ftp://open.spotify.com/playlist/" + PL, "link in that text"),           # no https/http link found at all
    ("file:///etc/passwd", "link in that text"),
    ("javascript:alert(1)", "link in that text"),
    ("data:text/html;base64,PHNjcmlwdD4=", "link in that text"),
    ("C:\\Users\\me\\playlist.txt", "link in that text"),
    ("/etc/passwd", "link in that text"),
    ("", "link in that text"),
    ("   \n  ", "link in that text"),
    # lookalike or disguised addresses
    ("https://open.spotify.com.evil.com/playlist/" + PL, "only"),
    ("https://evil.com/open.spotify.com/playlist/" + PL, "only"),
    ("https://evil.com/?u=https://open.spotify.com/playlist/" + PL, "more than one link"),
    ("https://open-spotify.com/playlist/" + PL, "only"),
    ("https://\u043epen.spotify.com/playlist/" + PL, "only"),                    # Cyrillic o
    ("https://xn--pen-spotify-ghk.com/playlist/" + PL, "only"),
    ("https://user:pass@open.spotify.com/playlist/" + PL, "name or password"),
    ("https://open.spotify.com@evil.com/playlist/" + PL, "name or password"),
    ("https://open.spotify.com:8443/playlist/" + PL, "port"),
    ("https://open.spotify.com:99999/playlist/" + PL, "proper link"),
    ("https://127.0.0.1/playlist/" + PL, "numbers"),
    ("https://localhost/playlist/" + PL, "only"),
    ("https://192.168.1.1/x", "numbers"),
    ("https://[::1]/playlist", "numbers"),
    ("https://169.254.169.254/latest/meta-data/", "numbers"),
    ("https://2130706433/x", "only"),                                          # a number as a host: not a music site
    # the address says one site, something inside it names another
    ("https://open.spotify.com/?x=deezer.com/playlist/908622995", "isn't what it looks like"),
    # two links, or too much
    (f"https://open.spotify.com/playlist/{PL} https://www.deezer.com/playlist/908622995", "more than one"),
    (f"https://open.spotify.com/playlist/{PL} and https://evil.com/x", "more than one"),
    ("x" * 5000, "too much"),
    ("https://open.spotify.com/playlist/" + PL + "?" + "a" * 2500, "too long"),
    # characters a link never has
    ("https://open.spotify.com/playlist/" + PL + "\x00", "characters"),
    ("https://open.spotify.com/playlist/" + PL + "\x1b[31m", "characters"),
]


@pytest.mark.parametrize("pasted, why", HOSTILE)
def test_hostile_or_wrong_text_is_refused_with_a_plain_reason(pasted, why):
    got = S.pick_link(pasted, "playlist", expand=NO_NET)
    assert not got["ok"], got
    assert why.lower() in got["reason"].lower(), got["reason"]


def test_a_link_to_another_kind_of_thing_says_what_it_is():
    assert S.pick_link(f"https://open.spotify.com/album/{PL}", "playlist", expand=NO_NET)["reason"] == "That link is an album, not a playlist"
    assert S.pick_link("https://www.deezer.com/playlist/1", "album", expand=NO_NET)["reason"] == "That link is a playlist, not an album"
    assert "profile" in S.pick_link("https://open.spotify.com/user/someone", "playlist", expand=NO_NET)["reason"]


def test_a_short_link_is_followed_only_to_a_music_site_and_a_dead_end_is_refused():
    good = S.pick_link("https://spotify.link/AbCdEf", "playlist", expand=lambda u: f"https://open.spotify.com/playlist/{PL}")
    assert good["ok"] and good["info"]["link"] == f"https://open.spotify.com/playlist/{PL}"
    for led_to in ("https://evil.com/x", "https://spotify.link/again", "http://open.spotify.com/playlist/" + PL, "https://127.0.0.1/x"):
        got = S.pick_link("https://spotify.link/AbCdEf", "playlist", expand=lambda u, led_to=led_to: led_to)
        assert not got["ok"] and "short link" in got["reason"], (led_to, got)
    stuck = S.pick_link("https://on.soundcloud.com/abc", "playlist", expand=NO_NET)      # could not be followed
    assert not stuck["ok"]


def test_the_hosts_are_matched_exactly():
    assert S.service_of_host("open.spotify.com") == "spotify"
    assert S.service_of_host("OPEN.SPOTIFY.COM") == "spotify"
    assert S.service_of_host("artist.bandcamp.com") == "bandcamp"
    for bad in ("", "spotify.com", "open.spotify.com.evil.com", "evil.com", "bandcamp.com", "a.b.bandcamp.com",
                "x.bandcamp.com.evil.com", "-x.bandcamp.com", "open.spotify.com:80"):
        assert S.service_of_host(bad) is None, bad


def test_nothing_that_was_pasted_travels_on_except_the_rebuilt_link():
    got = S.pick_link(f"https://open.spotify.com/playlist/{PL}?si=secret&utm_medium=copy_link#frag", "playlist", expand=NO_NET)
    assert "secret" not in got["info"]["link"] and "utm" not in got["info"]["link"] and "#" not in got["info"]["link"]


@pytest.mark.parametrize("current, new, others, said", [
    ("https://a/1", "https://a/1", [], "already"),
    ("https://a/1", "https://a/2", ["https://a/2"], "Another playlist"),
    ("https://a/1", "https://a/2", ["https://a/3"], ""),
    ("https://a/1", "https://b/9", [], ""),
])
def test_a_playlist_can_not_take_its_own_link_or_one_another_playlist_already_uses(current, new, others, said):
    got = S.source_change_problem(current, new, others)
    assert (said in got) if said else got == ""


def test_titles_from_a_website_are_only_text():
    assert S.clean_text("Song\x00 name\x07\n") == "Song  name"
    assert S.clean_text("a\u202eb\u200bc\ufeff") == "abc"                          # direction flip, zero-width space, BOM
    assert S.clean_text("Ласточка — 日本語 — café 🏳️‍🌈") == "Ласточка — 日本語 — café 🏳️‍🌈"   # real text, emoji joiner kept
    assert len(S.clean_text("x" * 1000)) == S.MAX_TEXT
    assert len(S.clean_text("y" * 1000, S.MAX_NAME)) == S.MAX_NAME
    assert S.clean_text(None) == ""


def test_a_hostile_playlist_is_cleaned_when_it_is_read(monkeypatch):
    from core.online.models import OnlineTrack
    head = dict(name="List\u202e\x00" + "n" * 500, tracks=[OnlineTrack(title="T\x1b[31m\u200b", artist="A\u202e", album="B" * 900)])
    monkeypatch.setattr(S.importers, "fetch_from_link", lambda *a, **k: head)
    got = S.fetch_collection(None, S.classify(f"https://open.spotify.com/playlist/{PL}"))
    t = got["tracks"][0]
    assert got["name"].startswith("List ") and len(got["name"]) == S.MAX_NAME and "\u202e" not in got["name"]
    assert (t.title, t.artist, len(t.album)) == ("T [31m", "A", S.MAX_TEXT)


def test_nothing_is_requested_for_text_that_is_refused_and_a_failed_read_says_why(monkeypatch):
    asked = []
    monkeypatch.setattr(S, "import_one", lambda net, link, *a, **k: (asked.append(link) or
                        {"ok": False, "reason": "It isn't there any more, or it isn't public", "tries": 1}))
    bad = S.read_new_source(None, "https://example.com/x", "playlist", expand=NO_NET)
    assert not bad["ok"] and asked == []                                          # refused before any request
    gone = S.read_new_source(None, f"https://open.spotify.com/playlist/{PL}?si=1", "playlist", expand=NO_NET)
    assert gone == {"ok": False, "reason": "It isn't there any more, or it isn't public", "tries": 1}
    assert asked == [f"https://open.spotify.com/playlist/{PL}"]                   # only the clean link was asked for


def test_a_good_read_hands_back_the_link_info_with_the_playlist(monkeypatch):
    monkeypatch.setattr(S, "import_one", lambda net, link, *a, **k: {"ok": True, "playlist": {"name": "P"}, "tries": 1})
    got = S.read_new_source(None, "https://www.deezer.com/en/playlist/908622995", "playlist", expand=NO_NET)
    assert got["ok"] and got["info"]["link"] == "https://www.deezer.com/playlist/908622995" and got["playlist"]["name"] == "P"


# --- found by the independent review (23 Dec) ------------------------------------------------------------------
def _pick(text, kind="playlist", expand=None):
    return S.pick_link(text, kind, expand or (lambda u: u))


def test_review_capital_letters_in_an_ordinary_link_are_fine():
    got = _pick("HTTPS://OPEN.SPOTIFY.COM/playlist/37i9dQZF1DXcBWIGoYBM5M")
    assert got["ok"] and got["info"]["link"] == "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"


def test_review_a_link_inside_a_link_is_refused():
    for text in ("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M,https://open.spotify.com/playlist/37i9dQZF1DX0XUsuxWHRQd",
                 "https://open.spotify.com/x?u=https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M",
                 "https://open.spotify.com/x?u=https%3A%2F%2Fopen.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"):
        got = _pick(text)
        assert not got["ok"] and "more than one link" in got["reason"], text


def test_review_apple_names_keep_any_language_but_nothing_odd():
    ok = _pick("https://music.apple.com/jp/playlist/今日のヒット/pl.f4d106fed2bd41149aaacabb233eb5eb")
    assert ok["ok"]
    enc = _pick("https://music.apple.com/us/playlist/todays-hits/pl.f4d106fed2bd41149aaacabb233eb5eb")
    assert enc["ok"]
    flipped = _pick("https://music.apple.com/us/playlist/\u202eabc/pl.f4d106fed2bd41149aaacabb233eb5eb")
    assert flipped["ok"] and "\u202e" not in flipped["info"]["link"]            # the invisible character is simply gone
    for slug in ("..", "a@evil.com", "x;y|z`$(id)", "a,b", "a(b)", "a!b"):
        got = _pick(f"https://music.apple.com/us/playlist/{slug}/pl.f4d106fed2bd41149aaacabb233eb5eb")
        assert not got["ok"], slug


def test_review_deezer_numbers_are_ordinary_digits_of_a_sane_length():
    assert _pick("https://www.deezer.com/playlist/908622995")["ok"]
    assert not _pick("https://www.deezer.com/playlist/١٢٣٤٥")["ok"]
    assert not _pick("https://www.deezer.com/playlist/" + "9" * 400)["ok"]


def test_review_one_source_is_one_source_however_its_link_is_written():
    p = S.source_change_problem
    assert p("", "https://soundcloud.com/Some-DJ/sets/Summer-Mix", ["https://soundcloud.com/some-dj/sets/summer-mix"])
    assert p("https://soundcloud.com/some-dj/sets/summer-mix", "https://soundcloud.com/Some-DJ/sets/Summer-Mix", [])
    a = "https://music.apple.com/us/playlist/x/pl.abc123"
    assert p("", "https://music.apple.com/gb/playlist/-/pl.abc123", [a])
    assert p(a, "https://music.apple.com/us/playlist/other-name/pl.abc123", []) == "That is already this playlist's link"
    assert p("", "https://www.deezer.com/playlist/0123", ["https://www.deezer.com/playlist/123"])
    assert p("", "https://music.apple.com/us/playlist/x/pl.zzz999", [a]) == ""
    assert p("", "https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M", [a, "not a link", ""]) == ""


def test_review_a_short_link_stays_with_its_own_site_and_a_broken_one_is_a_dead_end():
    deezer = "https://www.deezer.com/playlist/908622995"
    assert not _pick("https://spotify.link/abc", expand=lambda u: deezer)["ok"]
    assert _pick("https://link.deezer.com/s/abc", expand=lambda u: deezer)["ok"]
    def boom(u):
        raise ValueError("Invalid IPv6 URL")
    got = _pick("https://spotify.link/abc", expand=boom)
    assert not got["ok"] and "short link" in got["reason"]
    assert not _pick("https://spotify.link/abc", expand=lambda u: None)["ok"]


def test_review_every_step_of_a_short_link_passes_the_whole_check():
    class R:
        def __init__(self, loc): self.status, self.headers = 302, {"Location": loc}
        def __enter__(self): return self
        def __exit__(self, *a): return False
    for loc in ("https://spotify.link:8443/y", "https://user:pw@spotify.link/y", "https://[bad", "http://open.spotify.com/playlist/x",
                "https://127.0.0.1/x", "https://evil.example/x"):
        seen = []
        class O:
            def open(self, req, timeout=0):
                seen.append(req.full_url)
                return R(loc)
        start = "https://spotify.link/abc"
        assert S.expand_short_link(start, opener=O()) == start, loc
        assert seen == [start], (loc, seen)                    # the bad address was never opened


def test_review_more_invisible_characters_go_and_a_blank_looking_name_is_not_kept():
    assert S.clean_text("a\u061cb\u180ec\U000e0041d\u3164") == "abcd"
    assert S.clean_text("\u3164\u115f\u1160") == ""


def test_review_too_much_text_is_said_not_cut():
    got = S.pick_link("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M" + " " * 4000 + "x")
    assert not got["ok"] and "too much" in got["reason"].lower()


def test_review_a_damaged_saved_link_never_breaks_the_check():
    huge = "https://www.deezer.com/playlist/" + "9" * 5000
    for odd in (huge, "", "C:\\music\\list.m3u", "https://[", "http://x", "\ud800"):
        assert S.source_change_problem(odd, "https://www.deezer.com/playlist/123", [odd, huge]) == ""
