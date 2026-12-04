"""Spotify-style dialogs keep their shapes under the app's own style: the Edit details cover stays a 180 px square
(beta.48-50 squashed it to a strip), the close X and the pill buttons keep their sizes, and dialog pills stay round
(a button lower than twice its corner radius is drawn square by Qt)."""
import pytest
from PyQt6.QtWidgets import QPushButton, QWidget

from ui import dialogs, theme


@pytest.fixture
def shown(qapp, monkeypatch):
    """Run a dialog function, catching each dialog the moment it would wait for the person."""
    seen = []

    def fake_exec(self):
        self.show()
        for _ in range(5):
            qapp.processEvents()
        seen.append({b.text() or b.toolTip(): (b.width(), b.height()) for b in self.findChildren(QPushButton)})
        self.close()
        return 0
    monkeypatch.setattr(dialogs._Card, "exec", fake_exec)
    return seen


_KEEP = []          # windows stay alive until their test ends (Qt crashes if a parent goes while its dialog closes)


@pytest.fixture(autouse=True)
def _tidy(qapp):
    yield
    while _KEEP:
        w = _KEEP.pop()
        for d in w.findChildren(QWidget):
            if d.isWindow():
                d.close()
        w.close()
        w.deleteLater()
    for _ in range(3):
        qapp.processEvents()


def _window(qapp):
    w = QWidget()
    _KEEP.append(w)
    w.setStyleSheet(theme.base_stylesheet())
    w.resize(1200, 800)
    w.show()
    return w


def test_edit_details_keeps_its_cover_square_and_buttons_whole(qapp, shown):
    w = _window(qapp)
    dialogs.edit_details(w, "Edit details", "Road Trip", None, description="")
    sizes = shown[-1]
    assert sizes["Choose photo"] == (180, 180)
    assert sizes["✕"] == (32, 32)
    assert sizes["Save"][1] == 48
    dialogs.edit_details(w, "Edit details", "Folder", None, can_change_cover=False)
    assert shown[-1]["Save"][1] == 48


def test_confirm_button_is_a_full_pill(qapp, shown):
    w = _window(qapp)
    dialogs.confirm(w, "Delete from Your Library?", "This will delete Road Trip.")
    assert shown[-1]["Delete"][1] == 48


def test_ordinary_dialog_pills_are_tall_enough_to_be_round(qapp):
    """A plain QPushButton in any dialog gets the dialogs' pill style; it must be at least 32 px high."""
    from PyQt6.QtWidgets import QDialog, QVBoxLayout
    w = _window(qapp)
    d = QDialog(w)
    lay = QVBoxLayout(d)
    b = QPushButton("Choose a file…")
    b.setStyleSheet("QPushButton { border: 1px solid #727272; padding: 6px 16px; border-radius: 16px; }")
    lay.addWidget(b)
    d.show()
    for _ in range(5):
        qapp.processEvents()
    assert b.height() >= 32, f"{b.height()}px high: Qt would draw its 16px corners square"
    d.close()
