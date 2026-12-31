"""Owner's beta.55 log (31 Dec): downloading "Cold View" failed with "HTTP Error 403: Forbidden", and pages showed
"points to a device on your own network" (and "YouTube doesn't seem to be working") when there was no connection."""
import socket

import pytest

from core import downloader, source_status, streamer
from core.online import net


class _Engine:
    SONG_EXTRACTORS = ["youtube"]
    _QuietLogger = object

    def __init__(self, behaviour, clients=("android_vr", "tv", "mweb", "ios")):
        self.asked, self.clients = [], list(clients)
        outer = self

        class YoutubeDL:
            def __init__(self, opts):
                self.opts = opts

            def __enter__(self):
                return self

            def __exit__(self, *a):
                return False

            def extract_info(self, page, download):
                name = "/".join(self.opts["extractor_args"]["youtube"]["player_client"])
                outer.asked.append(name)
                base = self.opts["outtmpl"].replace("%(ext)s", "m4a").replace("%%", "%")
                return behaviour(name, base)

        self.yt_dlp = type("Y", (), {"YoutubeDL": YoutubeDL})

    def yt_extractor_args(self):
        return {"youtube": {"player_client": self.clients}}


@pytest.fixture
def clean(monkeypatch):
    monkeypatch.setattr(streamer, "_preferred_attempt", 0)
    monkeypatch.setattr(streamer, "_store_path", "")


def _save(path):
    with open(path, "wb") as f:
        f.write(b"sound")
    return {"requested_downloads": [{"filepath": path}]}


def test_cold_view_refused_download_asks_the_next_youtube_client(monkeypatch, tmp_path, clean):
    def behaviour(name, path):
        if name == "android_vr":
            open(path + ".part", "wb").close()
            raise RuntimeError("unable to download video data: HTTP Error 403: Forbidden")
        assert not (tmp_path / "song.m4a.part").exists()
        return _save(path)
    e = _Engine(behaviour)
    monkeypatch.setattr(downloader, "engine", lambda: e)
    got = streamer.download_original_audio("https://www.youtube.com/watch?v=x", str(tmp_path / "song"))
    assert got == str(tmp_path / "song.m4a") and e.asked == ["android_vr", "tv"]


def test_when_every_client_is_refused_the_reason_is_still_given(monkeypatch, tmp_path, clean):
    def behaviour(name, path):
        raise RuntimeError("HTTP Error 403: Forbidden")
    e = _Engine(behaviour)
    monkeypatch.setattr(downloader, "engine", lambda: e)
    with pytest.raises(RuntimeError, match="403"):
        streamer.download_original_audio("https://www.youtube.com/watch?v=x", str(tmp_path / "song"))
    assert len(e.asked) == 5          # the four single clients, then the full list


def test_no_connection_is_not_retried_with_every_client(monkeypatch, tmp_path, clean):
    def behaviour(name, path):
        raise OSError("[Errno 7] No address associated with hostname")
    e = _Engine(behaviour)
    monkeypatch.setattr(downloader, "engine", lambda: e)
    with pytest.raises(OSError):
        streamer.download_original_audio("https://www.youtube.com/watch?v=x", str(tmp_path / "song"))
    assert len(e.asked) == 1


def test_a_name_that_cannot_be_looked_up_is_not_called_a_device_at_home(monkeypatch):
    def offline(*a, **k):
        raise socket.gaierror("No address associated with hostname")
    monkeypatch.setattr(socket, "getaddrinfo", offline)
    monkeypatch.setattr(net, "_using_proxy", lambda scheme=None: False)
    net._HOST_OK.clear()
    with pytest.raises(net.OfflineError, match="no internet connection") as got:
        net.check_public_url("https://api.deezer.com/genre")
    assert "own network" not in str(got.value)
    assert not net.is_public_host("api.deezer.com")          # still not opened


def test_a_home_address_is_still_refused_as_one():
    net._HOST_OK.clear()
    with pytest.raises(net.ServiceError, match="own network"):
        net.check_public_url("http://192.168.1.1/")


def test_being_offline_is_not_blamed_on_youtube():
    source_status.reset()
    for _ in range(5):
        assert source_status.failed("youtube Unable to download API page: [Errno 7] No address associated with hostname") == ""


def test_the_client_that_worked_is_asked_first_next_time(monkeypatch, tmp_path, clean):
    def behaviour(name, path):
        if name == "android_vr":
            raise RuntimeError("HTTP Error 403: Forbidden")
        return _save(path)
    e = _Engine(behaviour)
    monkeypatch.setattr(downloader, "engine", lambda: e)
    streamer.download_original_audio("https://www.youtube.com/watch?v=x", str(tmp_path / "one"))
    streamer.download_original_audio("https://www.youtube.com/watch?v=y", str(tmp_path / "two"))
    assert e.asked == ["android_vr", "tv", "tv"]


def test_one_clients_odd_answer_does_not_end_the_tries(monkeypatch, tmp_path, clean):
    def behaviour(name, path):
        if name == "android_vr":
            raise RuntimeError("HTTP Error 403: Forbidden")
        if name == "tv":
            raise RuntimeError("Sign in to confirm you're not a bot")
        return _save(path)
    e = _Engine(behaviour)
    monkeypatch.setattr(downloader, "engine", lambda: e)
    streamer.download_original_audio("https://www.youtube.com/watch?v=x", str(tmp_path / "song"))
    assert e.asked == ["android_vr", "tv", "mweb"]


def test_offline_still_shows_a_page_already_read(monkeypatch, tmp_path):
    client = net.NetClient(str(tmp_path))
    url = "https://api.deezer.com/genre"
    path = client._cache_path("json", client.build_url(url, None), ".json")
    with open(path, "w", encoding="utf-8") as f:
        f.write('{"t": 0, "data": {"ok": 1}}')

    def offline(*a, **k):
        raise socket.gaierror("No address associated with hostname")
    monkeypatch.setattr(socket, "getaddrinfo", offline)
    monkeypatch.setattr(net, "_using_proxy", lambda scheme=None: False)
    net._HOST_OK.clear()
    assert client.get_json(url) == {"ok": 1}
