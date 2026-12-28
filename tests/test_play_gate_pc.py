"""The computer's player is never handed a web link as it is: a podcast episode, an audiobook chapter, a preview or
a link from an imported file is played through Sevbify's checked relay (a 127.0.0.1 address), and a link that isn't
on the open internet is not opened at all. Only a stream Sevbify itself just worked out goes straight to the player."""
import pytest

from core import stream_relay
from core.online.models import OnlineTrack
from core.online.remote_song import RemoteSong


@pytest.fixture
def opened(window, monkeypatch):
    seen = []
    real = window.vlc_instance.media_new
    monkeypatch.setattr(window.vlc_instance, "media_new", lambda location, *a: seen.append(str(location)) or real(location, *a))
    monkeypatch.setattr(window, "_start_levelling", lambda location, headers=None: seen.append("level:" + str(location)))
    yield seen
    stream_relay.stop()


def test_a_web_link_reaches_the_player_only_through_the_relay(window, opened):
    assert window._play_media("https://cdn.example.net/ep1.mp3")
    assert len(opened) == 2 and all("cdn.example.net" not in x for x in opened)
    assert opened[0].startswith("http://127.0.0.1:") and opened[1] == "level:" + opened[0]     # the loudness check too
    assert stream_relay.is_ours(opened[0])


@pytest.mark.parametrize("link", ["http://192.168.1.1/a.mp3", "http://router.lan/a.mp3", "http://127.0.0.1:8080/a.mp3",
                                  "http://fritz.box/a.mp3", "file:///etc/passwd", "smb://nas/a.mp3", "http://user@10.0.0.2/a"])
def test_a_link_into_the_home_network_is_not_opened(window, opened, link):
    assert window._play_media(link) is False
    assert opened == []


def test_a_file_and_a_stream_sevbify_worked_out_itself_are_opened_as_they_are(window, opened):
    song = list(window.songs)[0]
    assert window._play_media(song.file_path)
    assert opened[0] == song.file_path
    del opened[:]
    window._play_media("https://rr1---sn-abc.googlevideo.com/videoplayback?x=1", {"User-Agent": "x"}, resolved=True)
    assert opened[0].startswith("https://rr1---sn-abc.googlevideo.com/")


@pytest.mark.parametrize("source", ["podcast", "audiobook"])
def test_an_episode_or_chapter_started_the_usual_way_goes_through_the_relay(window, opened, monkeypatch, source):
    track = OnlineTrack(title="Episode One", artist="Sevbify Test Show", album="Sevbify Test Show", source=source,
                        stream_url="https://feeds.example.org/ep1.mp3", download_url="https://feeds.example.org/ep1.mp3",
                        source_id="ep-1")
    monkeypatch.setattr(window, "_ad_free_wanted", lambda *a, **k: False, raising=False)
    window.user_data.ad_free_podcasts = False
    song = RemoteSong(track)
    window.start_item(song)
    web = [x for x in opened if "://" in x and not x.startswith("level:")]
    assert web and all(x.startswith("http://127.0.0.1:") for x in web), opened
