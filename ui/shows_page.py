"""Pages for podcasts, audiobooks and Browse (Spotify layout): card grids, a show / book page with its episode or
chapter list, and coloured Browse tiles. The main window fills them with data and reacts to their signals."""
from PyQt6.QtWidgets import (
    QWidget, QFrame, QVBoxLayout, QHBoxLayout, QGridLayout, QLabel, QPushButton, QLineEdit, QScrollArea,
    QSizePolicy
)
from PyQt6.QtGui import QPixmap, QPainter, QColor, QPainterPath, QTransform, QFont
from PyQt6.QtCore import Qt, QSize, QRectF, pyqtSignal, QTimer

from . import icons, theme
from .library_panel import rounded

TILE_COLOURS = ["#e8115b", "#006450", "#1e3264", "#8400e7", "#477d95", "#e13300", "#ba5d07", "#148a08", "#503750",
                "#dc148c", "#0d73ec", "#af2896", "#509bf5", "#7d4b32", "#e91429", "#8d67ab", "#27856a", "#1e3264"]


def section_title(text):
    from core.i18n import tr
    lbl = QLabel(tr(text))
    lbl.setStyleSheet(f"color: {theme.TEXT}; font-size: 22px; font-weight: 700; background: transparent;")
    return lbl


def muted(text):
    lbl = QLabel(text)
    lbl.setWordWrap(True)
    lbl.setStyleSheet(f"color: {theme.SUBDUED}; font-size: 13px; background: transparent;")
    return lbl


class CardGrid(QWidget):
    """Cards in as many columns as fit; re-flows when resized. rows=1 shows a single row (a shelf)."""

    def __init__(self, cards, card_width=184, rows=0, parent=None):
        super().__init__(parent)
        self.cards, self.card_width, self.rows = list(cards), card_width, rows
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(4)
        self.grid.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
        self._cols = 0
        for c in self.cards:
            c.hide()
            c.setParent(self)          # inside the window from the start, never a little window of its own
        self._place(4)

    def _place(self, cols):
        self._cols = cols
        for c in self.cards:
            self.grid.removeWidget(c)
            c.hide()
        shown = self.cards if not self.rows else self.cards[:cols * self.rows]
        for i, c in enumerate(shown):
            self.grid.addWidget(c, i // cols, i % cols)
            c.show()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        cols = max(1, (self.width() + 4) // (self.card_width + 4))
        if cols != self._cols:
            self._place(cols)


class Shelf(QWidget):
    """A row of cards that scrolls sideways, like Spotify's: every card is there, and round ‹ › buttons appear at
    the ends (and Shift + mouse wheel or a touchpad swipe moves it)."""

    def __init__(self, cards, card_width=184, parent=None):
        super().__init__(parent)
        from PyQt6.QtWidgets import QScrollArea, QHBoxLayout, QToolButton
        from PyQt6.QtCore import QVariantAnimation, QEasingCurve
        self.cards, self.card_width = list(cards), card_width
        self.area = QScrollArea(self)
        self.area.setWidgetResizable(True)
        self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.area.setFrameShape(QFrame.Shape.NoFrame)
        self.area.setStyleSheet("QScrollArea { background: transparent; border: none; }")
        self.area.viewport().setAutoFillBackground(False)
        inner = QWidget()
        inner.setStyleSheet("background: transparent;")
        row = QHBoxLayout(inner)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(4)
        for c in self.cards:
            c.setParent(inner)
            row.addWidget(c)
            c.show()
        row.addStretch(1)
        self.area.setWidget(inner)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.addWidget(self.area)
        self._anim = QVariantAnimation(self)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.setDuration(360)
        self._anim.valueChanged.connect(lambda v: self.area.horizontalScrollBar().setValue(int(v)))
        self.left = self._arrow("‹", -1)
        self.right = self._arrow("›", +1)
        self.area.horizontalScrollBar().valueChanged.connect(self._arrows)
        self.area.horizontalScrollBar().rangeChanged.connect(lambda *_a: self._arrows())
        self.setMouseTracking(True)
        h = max((c.sizeHint().height() for c in self.cards), default=200)
        self.setFixedHeight(h + 6)

    def _arrow(self, text, step):
        from PyQt6.QtWidgets import QToolButton
        b = QToolButton(self)
        b.setText(text)
        b.setFixedSize(34, 34)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setToolTip("Scroll" + (" left" if step < 0 else " right"))
        b.setStyleSheet("QToolButton { color: white; background: rgba(0,0,0,0.72); border: none; border-radius: 17px;"
                        " font-size: 22px; font-weight: 700; padding-bottom: 3px; }"
                        " QToolButton:hover { background: rgba(40,40,40,0.95); }")
        b.clicked.connect(lambda: self.scroll_by(step))
        b.hide()
        return b

    def scroll_by(self, step):
        bar = self.area.horizontalScrollBar()
        page = max(self.card_width, self.area.viewport().width() - self.card_width // 2)
        target = max(bar.minimum(), min(bar.maximum(), bar.value() + step * page))
        self._anim.stop()
        self._anim.setStartValue(bar.value())
        self._anim.setEndValue(target)
        self._anim.start()

    def _arrows(self, *_a):
        bar = self.area.horizontalScrollBar()
        hover = self.underMouse()
        self.left.setVisible(hover and bar.value() > bar.minimum())
        self.right.setVisible(hover and bar.value() < bar.maximum())

    def enterEvent(self, e):
        self._arrows()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.left.hide()
        self.right.hide()
        super().leaveEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        y = (self.height() - 34) // 2 - 20
        self.left.move(4, max(0, y))
        self.right.move(self.width() - 38, max(0, y))
        self.left.raise_()
        self.right.raise_()


class BrowseTile(QFrame):
    """Spotify's Browse tile: coloured box, name top-left, picture tilted in the bottom-right corner."""
    clicked = pyqtSignal()

    def __init__(self, title, colour, pixmap=None, parent=None):
        super().__init__(parent)
        self.title, self.colour, self.pixmap = title, QColor(colour), pixmap
        self.setMinimumSize(200, 110)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.setFixedHeight(130)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(title)

    def set_pixmap(self, pm):
        self.pixmap = pm
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        r = QRectF(self.rect())
        path = QPainterPath()
        path.addRoundedRect(r, 8, 8)
        p.setClipPath(path)
        p.fillPath(path, self.colour.lighter(115) if self.underMouse() else self.colour)
        if self.pixmap is not None and not self.pixmap.isNull():
            side = int(r.height() * 0.68)
            p.save()
            p.translate(r.width() - side * 0.55, r.height() - side * 0.48)
            p.rotate(25)
            p.drawPixmap(-side // 2, -side // 2, rounded(self.pixmap, side, 4))
            p.restore()
        f = QFont(theme.FONT_FAMILY)
        f.setPixelSize(22)
        f.setWeight(QFont.Weight.Bold)
        p.setFont(f)
        p.setPen(QColor("white"))
        p.drawText(QRectF(16, 14, r.width() * 0.62, r.height() - 20),
                   Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop | Qt.TextFlag.TextWordWrap, self.title)
        p.end()

    def enterEvent(self, e):
        self.update()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.update()
        super().leaveEvent(e)

    def mouseReleaseEvent(self, e):
        left = e.button() == Qt.MouseButton.LeftButton
        super().mouseReleaseEvent(e)
        if left:
            self.clicked.emit()


class TileGrid(QWidget):
    """Browse tiles, 2–5 per row depending on the width."""

    def __init__(self, tiles, parent=None):
        super().__init__(parent)
        self.tiles = list(tiles)
        self.grid = QGridLayout(self)
        self.grid.setContentsMargins(0, 0, 0, 0)
        self.grid.setSpacing(16)
        self._cols = 0
        for t in self.tiles:
            t.setParent(self)
        self._place(4)

    def _place(self, cols):
        self._cols = cols
        for t in self.tiles:
            self.grid.removeWidget(t)
        for i, t in enumerate(self.tiles):
            self.grid.addWidget(t, i // cols, i % cols)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        cols = max(2, min(5, self.width() // 230))
        if cols != self._cols:
            self._place(cols)


class ElidedLabel(QLabel):
    """Text cut to whole lines with "…" (a plain word-wrapped label with a height limit cut a line in half)."""

    def __init__(self, text, lines=2, parent=None):
        super().__init__(parent)
        self.full_text, self.lines = " ".join((text or "").split()), lines
        self.setWordWrap(True)
        self.setToolTip(self.full_text if len(self.full_text) > 80 else "")
        self.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        self._width = 0

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.width() != self._width:
            self._width = self.width()
            self._relayout()

    def showEvent(self, e):
        super().showEvent(e)
        self._relayout()

    def _relayout(self):
        fm = self.fontMetrics()
        width = max(50, self.width())
        words, out, line = self.full_text.split(" "), [], ""
        for i, w in enumerate(words):
            trial = (line + " " + w).strip()
            if fm.horizontalAdvance(trial) <= width or not line:
                line = trial
                continue
            out.append(line)
            line = w
            if len(out) == self.lines - 1:
                line = " ".join([line] + words[i + 1:])
                break
        if line:
            out.append(fm.elidedText(line, Qt.TextElideMode.ElideRight, width) if len(out) == self.lines - 1
                       else line)
        self.setText("\n".join(out[:self.lines]))
        self.setFixedHeight(fm.lineSpacing() * max(1, min(self.lines, len(out))) + 2)


class EpisodeRow(QFrame):
    """One podcast episode or audiobook chapter: cover, title, date • length • progress, description, buttons."""
    play_clicked = pyqtSignal()
    download_clicked = pyqtSignal()
    watch_clicked = pyqtSignal()
    context_requested = pyqtSignal(object)

    def __init__(self, title, meta, description="", playing=False, downloaded=False, downloading=False,
                 can_watch=False, finished=False, show_cover=True, parent=None):
        super().__init__(parent)
        self.setObjectName("epRow")
        self.setStyleSheet(f"#epRow {{ background: transparent; border-radius: 6px; }}"
                           f" #epRow:hover {{ background: {theme.ROW_HOVER}; }}")
        h = QHBoxLayout(self)
        h.setContentsMargins(16, 16, 16, 16)
        h.setSpacing(20)
        self.cover = QLabel(self)            # a parent from the start: a loose label flashed up as its own window
        self.cover.setFixedSize(96, 96)
        self.cover.setStyleSheet(f"background: {theme.ELEVATED}; border-radius: 6px;")
        h.addWidget(self.cover, 0, Qt.AlignmentFlag.AlignTop)
        self.cover.setVisible(show_cover)
        v = QVBoxLayout()
        v.setSpacing(4)
        t = ElidedLabel(title, 2)
        t.setStyleSheet(f"color: {theme.GREEN if playing else theme.TEXT}; font-size: 15px; font-weight: 700;"
                        f" background: transparent;")
        t.setToolTip(title)
        v.addWidget(t)
        if description:
            d = ElidedLabel(description, 2)
            d.setStyleSheet(f"color: {theme.SUBDUED}; font-size: 13px; background: transparent;")
            v.addWidget(d)
        v.addSpacing(4)
        row = QHBoxLayout()
        row.setSpacing(12)
        self.play_btn = QPushButton()
        self.play_btn.setIcon(icons.play("#000000", 14))
        self.play_btn.setIconSize(QSize(14, 14))
        self.play_btn.setFixedSize(32, 32)
        self.play_btn.setToolTip("Play")
        self.play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_btn.setStyleSheet("QPushButton { background: white; border: none; border-radius: 16px; }"
                                    " QPushButton:hover { background: #f0f0f0; }")
        self.play_btn.clicked.connect(self.play_clicked.emit)
        row.addWidget(self.play_btn)
        m = QLabel(("✓ Played  •  " if finished else "") + meta)
        m.setStyleSheet(f"color: {theme.SUBDUED}; font-size: 13px; background: transparent;")
        row.addWidget(m)
        row.addStretch()
        if can_watch:
            self.watch_btn = QPushButton("Watch")
            self.watch_btn.setStyleSheet(theme.PILL)
            self.watch_btn.setFixedHeight(32)
            self.watch_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.watch_btn.setToolTip("Watch the video (audio-only is the play button)")
            self.watch_btn.clicked.connect(self.watch_clicked.emit)
            row.addWidget(self.watch_btn)
        self.dl_btn = QPushButton()
        self.dl_btn.setFixedSize(32, 32)
        self.dl_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        if downloaded:
            self.dl_btn.setIcon(icons.download(theme.GREEN, 22))
            self.dl_btn.setToolTip("Downloaded: plays without internet")
        elif downloading:
            self.dl_btn.setText("…")
            self.dl_btn.setToolTip("Downloading…")
        else:
            self.dl_btn.setIcon(icons.download(theme.SUBDUED, 22))
            self.dl_btn.setToolTip("Download")
        self.dl_btn.setIconSize(QSize(22, 22))
        self.dl_btn.setStyleSheet(f"QPushButton {{ background: transparent; border: none; color: {theme.SUBDUED};"
                                  f" font-size: 16px; }} QPushButton:hover {{ background: {theme.HOVER}; border-radius: 16px; }}")
        self.dl_btn.clicked.connect(self.download_clicked.emit)
        row.addWidget(self.dl_btn)
        v.addLayout(row)
        h.addLayout(v, 1)

    def set_cover(self, pixmap):
        self.cover.setPixmap(rounded(pixmap, 96, 6))

    def contextMenuEvent(self, e):
        self.context_requested.emit(e.globalPos())


class ShowsHome(QWidget):
    """The Podcasts or Audiobooks page: a search box, (for podcasts) a box for a feed / YouTube link, and
    sections of cards filled in by the main window."""
    search_requested = pyqtSignal(str)
    link_added = pyqtSignal(str)

    def __init__(self, title, intro, search_hint, link_hint="", parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        outer.addWidget(self.scroll)
        self.title, self.intro, self.search_hint, self.link_hint = title, intro, search_hint, link_hint
        self.search_edit = None
        self.set_sections([])

    def set_sections(self, sections, message=""):
        """sections: [(title, [cards] or widget, rows)] — rows 0 = all, 1 = one shelf row."""
        content = QWidget()
        content.setObjectName("showsHome")
        content.setStyleSheet("#showsHome { background: transparent; }")
        v = QVBoxLayout(content)
        v.setContentsMargins(24, 20, 24, 24)
        v.setSpacing(10)
        head = QLabel(self.title)
        head.setStyleSheet(f"color: {theme.TEXT}; font-size: 32px; font-weight: 800; background: transparent;")
        v.addWidget(head)
        v.addWidget(muted(self.intro))
        text = self.search_edit.text() if self.search_edit is not None else ""
        self.search_edit = QLineEdit(text)
        self.search_edit.setPlaceholderText(self.search_hint)
        self.search_edit.addAction(icons.search(theme.SUBDUED, 20), QLineEdit.ActionPosition.LeadingPosition)
        self.search_edit.setClearButtonEnabled(True)
        self.search_edit.setFixedHeight(44)
        self.search_edit.setMaximumWidth(520)
        self.search_edit.setStyleSheet(f"QLineEdit {{ background: {theme.ELEVATED}; color: {theme.TEXT}; border: 1px solid"
                                       f" {theme.ELEVATED}; border-radius: 22px; padding: 0 14px 0 6px; font-size: 14px; }}"
                                       f" QLineEdit:focus {{ border: 2px solid {theme.TEXT}; }}")
        self.search_edit.returnPressed.connect(lambda: self.search_requested.emit(self.search_edit.text().strip()))
        v.addWidget(self.search_edit)
        if self.link_hint:
            row = QHBoxLayout()
            self.link_edit = QLineEdit()
            self.link_edit.setPlaceholderText(self.link_hint)
            self.link_edit.setMaximumWidth(420)
            self.link_edit.setFixedHeight(34)
            self.link_edit.setStyleSheet(f"QLineEdit {{ background: {theme.HOVER}; color: {theme.TEXT}; border: none;"
                                         f" border-radius: 4px; padding: 0 8px; font-size: 13px; }}")
            add = QPushButton("Follow")
            add.setStyleSheet(theme.PILL)
            add.setFixedHeight(32)
            add.setCursor(Qt.CursorShape.PointingHandCursor)
            go = lambda: self.link_added.emit(self.link_edit.text().strip())
            add.clicked.connect(go)
            self.link_edit.returnPressed.connect(go)
            row.addWidget(self.link_edit)
            row.addWidget(add)
            row.addStretch()
            v.addLayout(row)
        if message:
            v.addWidget(muted(message))
        for title, cards, rows in sections:
            if not cards:
                continue
            v.addSpacing(14)
            v.addWidget(section_title(title))
            v.addWidget(cards if isinstance(cards, QWidget) else CardGrid(cards, rows=rows))
        v.addStretch()
        theme.replace_scroll_widget(self.scroll, content)


class ShowPage(QWidget):
    """A podcast, YouTube channel or audiobook: big header and its episodes / chapters."""
    play_clicked = pyqtSignal()
    follow_clicked = pyqtSignal()
    download_all_clicked = pyqtSignal()
    sort_changed = pyqtSignal(str)          # "newest" / "oldest"
    filter_changed = pyqtSignal(str)        # "all" / "unplayed" / "in_progress"
    search_changed = pyqtSignal(str)        # "Find in this show"
    video_clicked = pyqtSignal()            # "Watch video": the show's video version, played inside Sevbify
    support_clicked = pyqtSignal()          # "Support": the show's own support link

    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        outer.addWidget(self.scroll)
        self.cover_label = None
        self.rows = []

    def build(self, kind, title, author, description, followed, rows, top_colour="#3a3a3a", can_download_all=False,
              follow_text=("Follow", "Following"), message="", sort=None, count_text="", video_button=False, support_button=False,
              filter_mode="all", query=""):
        content = QWidget()
        content.setObjectName("showPage")
        content.setStyleSheet("#showPage { background: transparent; }")
        v = QVBoxLayout(content)
        v.setContentsMargins(0, 0, 0, 16)
        v.setSpacing(0)
        header = QFrame()
        header.setObjectName("showHeader")
        header.setStyleSheet(f"#showHeader {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {top_colour},"
                             f" stop:1 {theme.PANEL}); border-top-left-radius: {theme.RADIUS}px;"
                             f" border-top-right-radius: {theme.RADIUS}px; }}")
        hv = QVBoxLayout(header)
        hv.setContentsMargins(24, 24, 24, 16)
        hv.setSpacing(16)
        top = QHBoxLayout()
        top.setSpacing(24)
        self.cover_label = QLabel()
        self.cover_label.setFixedSize(200, 200)
        self.cover_label.setStyleSheet(f"background: {theme.ELEVATED}; border-radius: 8px;")
        top.addWidget(self.cover_label, 0, Qt.AlignmentFlag.AlignBottom)
        info = QVBoxLayout()
        info.addStretch()
        k = QLabel(kind)
        k.setStyleSheet("color: white; font-size: 14px; font-weight: 600; background: transparent;")
        t = QLabel(title)
        t.setWordWrap(True)
        t.setMinimumWidth(10)
        t.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        t.setStyleSheet(f"color: white; font-size: {48 if len(title) < 24 else (36 if len(title) < 48 else 26)}px;"
                        f" font-weight: 800; background: transparent;")
        a = QLabel(author)
        a.setStyleSheet("color: white; font-size: 16px; font-weight: 700; background: transparent;")
        for w in (k, t, a):
            info.addWidget(w)
        top.addLayout(info, 1)
        hv.addLayout(top)
        hv.addSpacing(8)                    # clear gap between the picture and the green play button
        actions = QHBoxLayout()
        actions.setSpacing(16)
        play = QPushButton()
        play.setIcon(icons.play("#000000", 22))
        play.setIconSize(QSize(22, 22))
        play.setFixedSize(56, 56)
        play.setToolTip("Play")
        play.setCursor(Qt.CursorShape.PointingHandCursor)
        play.setStyleSheet(f"QPushButton {{ border: none; background: {theme.GREEN}; border-radius: 28px; }}"
                           "QPushButton:hover { background: #3be477; }")
        play.clicked.connect(self.play_clicked.emit)
        actions.addWidget(play)
        self.follow_btn = QPushButton(follow_text[1] if followed else follow_text[0])
        self.follow_btn.setStyleSheet(theme.PILL)
        self.follow_btn.setFixedHeight(32)
        self.follow_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.follow_btn.clicked.connect(self.follow_clicked.emit)
        actions.addWidget(self.follow_btn)
        if can_download_all:
            dl = QPushButton("Download")
            dl.setIcon(icons.download(theme.TEXT, 18))
            dl.setIconSize(QSize(18, 18))
            dl.setStyleSheet(theme.PILL)
            dl.setFixedHeight(32)
            dl.setCursor(Qt.CursorShape.PointingHandCursor)
            dl.clicked.connect(self.download_all_clicked.emit)
            actions.addWidget(dl)
        if video_button:
            vid = QPushButton("Watch video")
            vid.setToolTip("Watch this show's episodes as videos inside Sevbify (from the show's own YouTube channel)")
            vid.setStyleSheet(theme.PILL)
            vid.setFixedHeight(32)
            vid.setCursor(Qt.CursorShape.PointingHandCursor)
            vid.clicked.connect(self.video_clicked.emit)
            actions.addWidget(vid)
        if support_button:
            sup = QPushButton("Support")
            sup.setToolTip("Back this show directly (its own link)")
            sup.setStyleSheet(theme.PILL)
            sup.setFixedHeight(32)
            sup.setCursor(Qt.CursorShape.PointingHandCursor)
            sup.clicked.connect(self.support_clicked.emit)
            actions.addWidget(sup)
        actions.addStretch()
        hv.addLayout(actions)
        if count_text:
            hv.addWidget(muted(count_text))
        if description:
            d = muted(description)
            d.setMaximumWidth(900)
            hv.addWidget(d)
        v.addWidget(header)
        self.search_box = None
        if sort is not None:
            v.addWidget(self._episode_bar(sort, filter_mode, query))
        body = QVBoxLayout()
        body.setContentsMargins(12, 8, 12, 0)
        body.setSpacing(0)
        if message:
            m = muted(message)
            m.setContentsMargins(12, 8, 12, 8)
            body.addWidget(m)
        self.rows = list(rows)
        for r in self.rows:
            body.addWidget(r)
            line = QFrame()
            line.setFixedHeight(1)
            line.setStyleSheet("background: rgba(255,255,255,0.08);")
            body.addWidget(line)
        v.addLayout(body)
        v.addStretch()
        theme.replace_scroll_widget(self.scroll, content)

    FILTERS = (("all", "All Episodes"), ("unplayed", "Unplayed"), ("in_progress", "In Progress"))
    SORTS = (("newest", "Newest to Oldest"), ("oldest", "Oldest to Newest"))

    def _episode_bar(self, sort, filter_mode, query):
        """Like Spotify's: "All Episodes ▾" (filter) on the left; a search and "Newest to Oldest ▾" on the right."""
        from PyQt6.QtWidgets import QLineEdit, QMenu
        bar = QWidget()
        bar.setStyleSheet("background: transparent;")
        h = QHBoxLayout(bar)
        h.setContentsMargins(24, 12, 24, 4)
        h.setSpacing(12)
        menu_style = ("QMenu { background: #282828; color: white; border: none; border-radius: 4px; padding: 4px; }"
                      " QMenu::item { padding: 8px 28px 8px 12px; border-radius: 2px; font-size: 14px; }"
                      " QMenu::item:selected { background: #3e3e3e; }"
                      " QMenu::item:disabled { color: #b3b3b3; font-size: 12px; font-weight: 700; }")

        def dropdown(label, title, options, current, signal, bold):
            b = QPushButton(f"{dict(options)[current]}  ▾")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(f"QPushButton {{ background: transparent; border: none; color: {theme.TEXT};"
                            f" font-size: {16 if bold else 14}px; font-weight: {700 if bold else 400}; padding: 4px; }}"
                            f" QPushButton:hover {{ color: white; text-decoration: none; }}")
            b.setToolTip(title)
            m = QMenu(b)
            m.setStyleSheet(menu_style)
            head = m.addAction(title)
            head.setEnabled(False)
            for key, text in options:
                act = m.addAction(("✓  " if key == current else "     ") + text)
                act.triggered.connect(lambda _=False, k=key: signal.emit(k))
            b.clicked.connect(lambda: m.exec(b.mapToGlobal(b.rect().bottomLeft())))
            setattr(self, label, b)
            return b

        h.addWidget(dropdown("filter_btn", "Filter by", self.FILTERS, filter_mode, self.filter_changed, True))
        h.addStretch()
        find = QLineEdit(query)
        find.setPlaceholderText("Find in this show")
        find.setClearButtonEnabled(True)
        find.setFixedWidth(220)
        find.setStyleSheet(f"QLineEdit {{ background: rgba(255,255,255,0.1); color: {theme.TEXT}; border: none;"
                           f" border-radius: 4px; padding: 6px 8px; font-size: 14px; }}")
        find.textChanged.connect(self.search_changed.emit)
        search_btn = QPushButton()
        search_btn.setIcon(icons.search(theme.SUBDUED, 18))
        search_btn.setIconSize(QSize(18, 18))
        search_btn.setFixedSize(32, 32)
        search_btn.setToolTip("Search in this show")
        search_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        search_btn.setStyleSheet("QPushButton { border: none; background: transparent; color: #b3b3b3;"
                                 " font-size: 18px; border-radius: 16px; } QPushButton:hover { color: white; }")

        def open_find():
            find.setVisible(True)
            search_btn.setVisible(False)
            find.setFocus()
        search_btn.clicked.connect(open_find)
        h.addWidget(search_btn)
        h.addWidget(find)
        search_btn.setVisible(not query)       # only once they're in the bar (else they flash up as windows)
        find.setVisible(bool(query))
        h.addWidget(dropdown("sort_btn", "Sort by", self.SORTS, sort, self.sort_changed, False))
        self.search_box = find
        return bar

    def set_cover(self, pixmap):
        if self.cover_label is not None:
            self.cover_label.setPixmap(rounded(pixmap, 200, 8))


class _PhotoHeader(QFrame):
    """The header of an artist page: the artist's photo filling the width (like Spotify's), darkened towards the
    bottom so the big name stays readable. Without a photo it's the coloured gradient."""

    def __init__(self, colour):
        super().__init__()
        self.colour, self.photo = QColor(colour), None

    def set_photo(self, pixmap):
        self.photo = pixmap if pixmap is not None and not pixmap.isNull() else None
        self.update()

    def paintEvent(self, e):
        from PyQt6.QtGui import QPainter, QLinearGradient, QPainterPath
        from PyQt6.QtCore import QRectF
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        path = QPainterPath()
        rad = float(theme.RADIUS)
        path.moveTo(r.left(), r.bottom())
        path.lineTo(r.left(), r.top() + rad)
        path.quadTo(r.left(), r.top(), r.left() + rad, r.top())
        path.lineTo(r.right() - rad, r.top())
        path.quadTo(r.right(), r.top(), r.right(), r.top() + rad)
        path.lineTo(r.right(), r.bottom())
        path.closeSubpath()
        p.setClipPath(path)
        if self.photo is not None:
            scaled = self.photo.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                       Qt.TransformationMode.SmoothTransformation)
            # Spotify shows the upper-middle of the photo (faces), not the very centre.
            x = (scaled.width() - self.width()) // 2
            y = int((scaled.height() - self.height()) * 0.3)
            p.drawPixmap(0, 0, scaled, x, y, self.width(), self.height())
            shade = QLinearGradient(0, 0, 0, self.height())
            shade.setColorAt(0.0, QColor(0, 0, 0, 0))
            shade.setColorAt(0.55, QColor(0, 0, 0, 60))
            shade.setColorAt(1.0, QColor(0, 0, 0, 170))
            p.fillRect(self.rect(), shade)
        else:
            g = QLinearGradient(0, 0, self.width(), self.height())
            g.setColorAt(0.0, self.colour)
            g.setColorAt(1.0, self.colour.darker(170))
            p.fillRect(self.rect(), g)
        p.end()


class GenrePage(QWidget):
    """A Browse genre: a big coloured header with the genre's name (like Spotify's), then shelves."""

    def __init__(self, parent=None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        outer.addWidget(self.scroll)
        self.title, self.colour = "", "#8d67ab"
        self.photo, self._header = None, None

    def set_photo(self, pixmap):
        """An artist's photo for the header (kept until another page is shown)."""
        self.photo = pixmap
        if self._header is not None:
            try:
                self._header.set_photo(pixmap)
            except RuntimeError:
                self._header = None

    def _base(self):
        content = QWidget()
        content.setObjectName("genrePage")
        content.setStyleSheet("#genrePage { background: transparent; }")
        v = QVBoxLayout(content)
        v.setContentsMargins(0, 0, 0, 24)
        v.setSpacing(10)
        header = _PhotoHeader(self.colour)
        header.setObjectName("genreHeader")
        header.setFixedHeight(300 if self.photo is not None else 260)
        header.set_photo(self.photo)
        self._header = header
        hv = QVBoxLayout(header)
        hv.setContentsMargins(28, 20, 28, 24)
        hv.addStretch()
        t = QLabel(self.title)
        t.setStyleSheet(f"color: white; font-size: {84 if len(self.title) < 12 else 56}px; font-weight: 900;"
                        " background: transparent;")
        hv.addWidget(t)
        v.addWidget(header)
        return content, v

    def show_loading(self, title, colour):
        self.title, self.colour, self.photo = title, colour, None
        self.show_message("Loading…")

    def show_message(self, text):
        content, v = self._base()
        m = muted(text)
        m.setContentsMargins(28, 8, 28, 8)
        v.addWidget(m)
        v.addStretch()
        theme.replace_scroll_widget(self.scroll, content)

    def set_sections(self, sections, note=""):
        """sections: [(title, [cards] or widget, rows)]."""
        content, v = self._base()
        body = QVBoxLayout()
        body.setContentsMargins(24, 0, 24, 0)
        body.setSpacing(10)
        if note:
            body.addWidget(muted(note))
        for title, cards, rows in sections:
            if not cards:
                continue
            body.addSpacing(10)
            body.addWidget(section_title(title))
            body.addWidget(cards if isinstance(cards, QWidget) else
                           (Shelf(cards) if rows == 1 else CardGrid(cards, rows=rows)))
        v.addLayout(body)
        v.addStretch()
        theme.replace_scroll_widget(self.scroll, content)
