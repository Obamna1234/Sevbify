"""Support the artist: the links arrive after the window opens, and it grows to fit them (letters aren't cut off)."""
from ui.support_dialog import SupportDialog


def test_the_window_grows_for_the_links_so_no_text_is_cut_off(window, qapp):
    from PyQt6.QtWidgets import QLabel, QPushButton
    window.show()
    d = SupportDialog(window, "Support Neon Harbor", "Buy their music straight from them.")
    d.show()
    qapp.processEvents()
    before = d.height()
    d.show_links([{"label": "Buy downloads", "site": "shop.example.org", "url": "https://shop.example.org"},
                  {"label": "Buy CDs, vinyl or merch", "site": "merch.example.org", "url": "https://merch.example.org"},
                  {"label": "Official website", "site": "example.org", "url": "https://example.org"}], "")
    for _ in range(5):
        qapp.processEvents()
    rows = [b for b in d.findChildren(QPushButton) if b.text() == "" and b.toolTip().startswith("https://")]
    assert len(rows) == 3 and d.height() > before
    for r in rows:
        labels = r.findChildren(QLabel)
        assert r.height() >= 58
        # both lines of text fit inside the row, with room for the tails of letters like "y"
        assert all(l.geometry().bottom() <= r.height() and l.height() >= l.fontMetrics().height() for l in labels)
        assert labels[0].geometry().bottom() < labels[1].geometry().top() + 1
    d.reject()
