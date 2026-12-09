"""How to use Sevbify: a small welcome card on the first start; the guide (video or quick tour) inside the window."""
import os

from ui import feature_tour


def test_every_page_has_its_picture_and_text():
    for pic, title, text in feature_tour.PAGES:
        assert os.path.isfile(os.path.join(feature_tour.HERE, pic)), pic
        assert title and len(text) > 40
        assert os.path.getsize(os.path.join(feature_tour.HERE, pic)) < 250_000      # small pictures: the app stays small


def test_the_how_to_video_is_downloaded_once_and_checked(tmp_path, monkeypatch):
    """The video isn't packed into the app: it's fetched from Sevbify's GitHub the first time, kept, and only a
    file with the size and SHA-256 written in howto.json is played."""
    import hashlib
    import io
    import json
    for name in ("windows", "macos", "linux"):
        info = json.load(open(os.path.join(feature_tour.HERE, "howto.json")))[name]
        assert info["url"].startswith(feature_tour.VIDEO_HOST) and len(info["sha256"]) == 64 and info["bytes"] > 0
    data = b"pretend video" * 1000
    fake = {"url": feature_tour.VIDEO_HOST + "abc/howto.mp4", "bytes": len(data),
            "sha256": hashlib.sha256(data).hexdigest()}
    monkeypatch.setattr(feature_tour, "video_info", lambda: fake)
    monkeypatch.setattr(feature_tour, "HERE", str(tmp_path / "app"))
    feature_tour.set_data_dir(str(tmp_path))

    class _Resp(io.BytesIO):
        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=0: _Resp(data))
    assert feature_tour.video_path() == ""
    os.makedirs(os.path.dirname(feature_tour._cached_path()), exist_ok=True)
    left = os.path.join(os.path.dirname(feature_tour._cached_path()), "howto.abc123.part")
    open(left, "wb").write(b"half a download from last time")
    path = feature_tour.download_video()
    assert not os.path.exists(left)                           # a stopped download's leftovers are cleared
    assert open(path, "rb").read() == data and feature_tour.video_path() == path
    os.remove(path)
    monkeypatch.setattr("urllib.request.urlopen", lambda req, timeout=0: _Resp(b"tampered" * 1000))
    import pytest
    with pytest.raises(OSError):
        feature_tour.download_video()
    assert feature_tour.video_path() == "" and not os.listdir(os.path.dirname(path))
    # a file of the right size but the wrong contents (swapped or damaged later) is never played
    with open(path, "wb") as f:
        f.write(b"x" * len(data))
    assert feature_tour.video_path() == ""
    feature_tour.set_data_dir(None)


def test_first_start_shows_only_a_small_welcome_card(window):
    window.show()
    card = window.show_feature_tour()
    assert isinstance(card, feature_tour.WelcomeCard) and card.isVisible()
    assert card.width() < window.width() / 2                      # in the corner, not over everything
    assert [card.watch.text(), card.tour.text(), card.later.text()] == ["▶  Watch the video", "Quick tour", "Maybe later"]
    card.later.click()
    assert window.user_data.tour_seen and getattr(window, "_guide", None) is None
    assert window.show_feature_tour() is None                     # answered: it doesn't come back on start-up


def test_welcome_card_opens_the_quick_tour(window):
    window.show()
    card = window.show_feature_tour()
    card.tour.click()
    g = window._guide
    assert g.mode == "tour" and g.isVisible() and g.tour_chip.isChecked()
    assert g.title.text() == feature_tour.PAGES[0][1] and not g.back.isEnabled() and g.next.text() == "Next"
    for _ in range(len(g.pages) - 1):
        g.next.click()
    assert g.next.text() == "Start listening"
    g.next.click()
    assert not g.isVisible()


def test_the_guide_sits_inside_the_window_and_grows_with_it(window, qapp):
    from PyQt6.QtCore import Qt
    window.show()
    window.resize(1200, 800)
    g = window.show_feature_tour(again=True)
    assert g.parent() is window and not g.isWindow()            # not a separate box: the window can still move/resize
    window.resize(1500, 950)
    qapp.processEvents()
    assert g.geometry() == window.rect() and g.panel.width() > 900
    if g.video is None:                                           # no Qt video player on this test computer
        assert g.mode == "tour" and not g.video_chip.isVisible()
        g.close_guide()
        return
    if isinstance(g.video, feature_tour._VideoDownload):          # not downloaded yet: the Download page
        assert g.mode == "video" and g.stack.currentWidget() is g.video and g.video.button.isEnabled()
        g.close_btn.click()
        assert not g.isVisible()
        return
    assert g.mode == "video" and g.video_chip.isChecked() and g.stack.currentWidget() is g.video
    g.video.volume.setValue(30)
    assert abs(g.video.audio.volume() - 0.3) < 0.01               # its own volume
    g.video.mute_btn.click()
    assert g.video.audio.volume() == 0 and g.video.volume.value() == 0
    g.video.mute_btn.click()
    assert abs(g.video.audio.volume() - 0.3) < 0.01
    paused = []
    g.video.pause = lambda: paused.append(1)
    g._app_state(Qt.ApplicationState.ApplicationInactive)         # leaving the app pauses it
    assert paused
    g.tour_chip.click()
    assert g.mode == "tour" and g.stack.currentWidget() is g.tour_page
    g.close_btn.click()
    assert not g.isVisible()


def test_tour_seen_is_saved(window):
    window.user_data.tour_seen = True
    window.storage.save(window.user_data)
    assert window.storage.load().tour_seen is True


def test_app_startup_code_has_no_local_name_clash():
    """Regression: a `from ... import QTimer` inside app.main() made QTimer local there and crashed the packaged app
    at start ("cannot access local variable 'QTimer'"). pyflakes finds such clashes."""
    import ast
    src = open(os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "app.py"), encoding="utf-8").read()
    main = next(n for n in ast.walk(ast.parse(src)) if isinstance(n, ast.FunctionDef) and n.name == "main")
    module_names = {a.asname or a.name for n in ast.parse(src).body if isinstance(n, (ast.Import, ast.ImportFrom))
                    for a in n.names}
    local = {a.asname or a.name for n in ast.walk(main) if isinstance(n, (ast.Import, ast.ImportFrom)) for a in n.names}
    assert not (module_names & local), module_names & local
