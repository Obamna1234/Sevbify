"""How to use Sevbify: a small welcome card on the first start; the guide (video or quick tour) inside the window."""
import os

from ui import feature_tour


def test_every_page_has_its_picture_and_text():
    for pic, title, text in feature_tour.PAGES:
        assert os.path.isfile(os.path.join(feature_tour.HERE, pic)), pic
        assert title and len(text) > 40
        assert os.path.getsize(os.path.join(feature_tour.HERE, pic)) < 250_000      # small pictures: the app stays small


def test_the_how_to_video_for_each_system_is_small_and_there():
    for name in ("windows", "macos", "linux"):
        path = os.path.join(feature_tour.HERE, f"howto_{name}.mp4")
        assert os.path.isfile(path) and os.path.getsize(path) < 7_000_000, name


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
