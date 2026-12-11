"""Every label Sevbify makes shows plain text unless it says otherwise (ui/__init__.py) — and that rule must only
touch labels being made, never ones that already exist."""
import gc
import subprocess
import sys
import textwrap

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QLabel, QMessageBox, QVBoxLayout, QWidget

import ui  # noqa: F401  (the rule is put in place when the package is loaded)


def test_new_labels_are_plain_and_rich_ones_say_so(qapp):
    assert QLabel("<b>not bold</b>").textFormat() == Qt.TextFormat.PlainText
    assert QLabel().textFormat() == Qt.TextFormat.PlainText
    rich = QLabel("<b>bold</b>")
    rich.setTextFormat(Qt.TextFormat.RichText)
    assert rich.textFormat() == Qt.TextFormat.RichText
    assert QMessageBox().textFormat() == Qt.TextFormat.PlainText


def test_a_rich_label_stays_rich_when_python_meets_it_again(qapp):
    """Python's side of a label can be dropped while the label lives on in its window. Meeting it again (here
    through findChild) used to run the plain-text rule a second time and strip our own formatting."""
    host = QWidget()
    lay = QVBoxLayout(host)
    label = QLabel("Press <b>Save</b>")
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setObjectName("rich-one")
    lay.addWidget(label)
    del label
    gc.collect()
    again = host.findChild(QLabel, "rich-one")
    assert again is not None and again.textFormat() == Qt.TextFormat.RichText
    host.deleteLater()


def test_destroying_a_rich_label_with_an_app_wide_filter_does_not_crash():
    """The crash this rule once caused (seen once in a Mac test run): a rich-text label destroyed while an
    app-wide event filter is installed. Run in its own process, because the failure is a crash, not an error."""
    code = textwrap.dedent("""
        import os, sys
        os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
        import ui
        from PyQt6.QtCore import QCoreApplication, QEvent, QObject, Qt
        from PyQt6.QtWidgets import QApplication, QLabel, QVBoxLayout, QWidget

        class Filter(QObject):
            def eventFilter(self, obj, e):
                return False

        app = QApplication([])
        f = Filter()
        app.installEventFilter(f)
        for parented in (False, True):
            host = QWidget()
            lay = QVBoxLayout(host)
            t = QLabel("Every <b>setting</b> goes back.")
            t.setTextFormat(Qt.TextFormat.RichText)
            if parented:
                lay.addWidget(t)
                del t
                host.deleteLater()
            else:
                t.deleteLater()
            QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
        print("survived")
    """)
    import os
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    done = subprocess.run([sys.executable, "-c", code], cwd=root, capture_output=True, text=True, timeout=120)
    assert done.returncode == 0 and "survived" in done.stdout, (done.returncode, done.stderr[-600:])


def test_reopening_settings_with_a_restart_pending_flashes_no_little_window(window, qapp):
    """The "Restart Sevbify to apply your changes" bar was made visible before it had a place on the page, so
    opening Settings again while a restart was pending popped it up as a tiny window of its own for a moment
    (the "QFrame 321x43" the tests' watcher caught now and then)."""
    window.open_settings()
    window.settings_page.needs_restart = True
    window.open_settings()
    for _ in range(5):
        qapp.processEvents()
    bar = window.settings_page.restart_bar
    assert not bar.isWindow() and bar.isVisibleTo(window.settings_page)
    # (the autouse no_stray_windows check fails this test if anything popped up as its own window)
