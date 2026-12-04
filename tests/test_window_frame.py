"""Spotify's window on Windows (ui/window_frame.py): Sevbify's own top bar is the title bar."""
from PyQt6.QtCore import Qt, QPoint


def test_the_window_gets_its_own_title_bar(monkeypatch, open_window, audio_dir, data_dir):
    monkeypatch.setenv("SEVBIFY_CUSTOM_FRAME", "1")
    w = open_window(audio_folder=str(audio_dir), data_dir=str(data_dir))
    w.show()
    assert w.windowFlags() & Qt.WindowType.FramelessWindowHint
    b = w._caption_buttons
    assert [x.toolTip() for x in (b.min_btn, b.max_btn, b.close_btn)] == ["Minimise", "Maximise", "Close"]
    w.resize(1200, 800)
    from PyQt6.QtWidgets import QApplication
    for _ in range(5):
        QApplication.processEvents()
    assert b.geometry().right() == w.centralWidget().width() - 1 and b.y() == 0      # flush in the top-right corner
    edges = w._frame_edges
    assert edges._edges_at(QPoint(2, 400)) == Qt.Edge.LeftEdge
    assert edges._edges_at(QPoint(1198, 798)) == Qt.Edge.RightEdge | Qt.Edge.BottomEdge
    assert edges._edges_at(QPoint(600, 400)) == Qt.Edge(0)
    assert edges._cursor(Qt.Edge.LeftEdge | Qt.Edge.TopEdge) == Qt.CursorShape.SizeFDiagCursor


def test_windows_own_title_bar_can_be_kept(monkeypatch, open_window, audio_dir, data_dir):
    monkeypatch.setenv("SEVBIFY_CUSTOM_FRAME", "1")
    monkeypatch.setenv("SEVBIFY_NATIVE_TITLE_BAR", "1")
    w = open_window(audio_folder=str(audio_dir), data_dir=str(data_dir))
    assert not (w.windowFlags() & Qt.WindowType.FramelessWindowHint)
    assert getattr(w, "_caption_buttons", None) is None


def test_not_on_other_systems_by_default(window):
    import sys
    if sys.platform != "win32":
        assert getattr(window, "_caption_buttons", None) is None
