"""Your Wrapped as a story, like Spotify's: full-height cards one after another (minutes, top artist, top songs, what
kind of listener you are, then a summary), each in its own bold colour, with progress bars along the top.

Click the right of a card (or →, Space) for the next one, the left (or ←) to go back; each moves on by itself after
a few seconds. The period chips at the top pick 4 weeks / 6 months / this year / all time. The last card can make a
"Your Top Songs" playlist or be saved as a picture. Everything is worked out on this computer (core/wrapped.py).
"""
import math
import time

from PyQt6.QtCore import Qt, QTimer, QRectF, QPointF
from PyQt6.QtGui import QColor, QPainter, QFont, QPainterPath, QFontMetrics
from PyQt6.QtWidgets import QFrame, QPushButton, QHBoxLayout, QWidget, QFileDialog

from . import theme

CARD_SECONDS = 6.5


def _font(px, weight=QFont.Weight.Bold):
    f = QFont(theme.FONT_FAMILY)
    f.setPixelSize(max(8, int(px)))
    f.setWeight(weight)
    return f


def _fit(text, px, width, lines, weight=QFont.Weight.Black):
    """The biggest size (from px down) at which text wraps into at most `lines` lines within width."""
    while px > 14:
        fm = QFontMetrics(_font(px, weight))
        r = fm.boundingRect(0, 0, int(width), 10_000, int(Qt.TextFlag.TextWordWrap), text)
        if r.height() <= fm.lineSpacing() * lines + 2 and r.width() <= width:
            return px
        px -= 2
    return px


class WrappedStory(QFrame):
    def __init__(self, win, period="This year", stats_for=None, on_make_playlist=None):
        super().__init__(win)
        self.win, self.period = win, period
        self.stats_for, self.on_make_playlist = stats_for, on_make_playlist
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setMouseTracking(True)
        self.st, self.cards, self.index = {}, [], 0
        self.started = time.monotonic()
        self.paused = False
        self.tick = QTimer(self)
        self.tick.timeout.connect(self._tick)

        # period chips and ✕ along the top
        self.top = QWidget(self)
        row = QHBoxLayout(self.top)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        self.chips = {}
        from core import wrapped
        for p in wrapped.PERIODS:
            b = QPushButton(p)
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet("QPushButton { color: white; background: rgba(255,255,255,0.12); border: none; border-radius: 15px;"
                            " padding: 6px 14px; font-size: 13px; font-weight: 700; }"
                            " QPushButton:checked { background: white; color: black; }")
            b.clicked.connect(lambda _=False, p=p: self.set_period(p))
            row.addWidget(b)
            self.chips[p] = b
        row.addStretch()
        self.close_btn = QPushButton("✕")
        self.close_btn.setToolTip("Close (Esc)")
        self.close_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.close_btn.setFixedSize(36, 36)
        self.close_btn.setStyleSheet("QPushButton { color: white; background: rgba(255,255,255,0.12); border: none;"
                                     " border-radius: 18px; font-size: 16px; font-weight: 700; }"
                                     " QPushButton:hover { background: rgba(255,255,255,0.25); }")
        self.close_btn.clicked.connect(self.close_story)
        row.addWidget(self.close_btn)

        # the summary card's buttons
        self.actions = QWidget(self)
        arow = QHBoxLayout(self.actions)
        arow.setContentsMargins(0, 0, 0, 0)
        arow.setSpacing(10)
        self.make_btn = QPushButton("Make a “Your Top Songs” playlist")
        self.save_btn = QPushButton("Save picture")
        for b, green in ((self.make_btn, True), (self.save_btn, False)):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(("QPushButton { color: black; background: #1ed760; }" if green else
                             "QPushButton { color: white; background: transparent; border: 1px solid #8a8a8a; }")
                            .replace("}", " border-radius: 16px; padding: 8px 18px; font-size: 14px; font-weight: 700; }"))
            arow.addWidget(b)
        self.make_btn.clicked.connect(self._make_playlist)
        self.save_btn.clicked.connect(self.save_picture)
        self.actions.hide()
        self.set_period(period)

    # --- data ---------------------------------------------------------------------------------------------------
    def set_period(self, period):
        from core import wrapped
        self.period = period if period in wrapped.PERIODS else "This year"
        for p, b in self.chips.items():
            b.setChecked(p == self.period)
        self.st = self.stats_for(self.period) if self.stats_for else {"period": self.period, "plays": 0}
        self.cards = wrapped.story(self.st)
        self.show_card(0)

    def show_card(self, i):
        self.index = max(0, min(i, len(self.cards) - 1))
        self.started = time.monotonic()
        self.actions.setVisible(self.card.get("kind") == "summary")
        self.make_btn.setEnabled(bool(self.st.get("top_50")))
        self._place()
        self.update()

    @property
    def card(self):
        return self.cards[self.index] if self.cards else {}

    def go(self, step):
        if 0 <= self.index + step < len(self.cards):
            self.show_card(self.index + step)
        elif step < 0:
            self.show_card(0)                         # back on the first card: start it again

    # --- showing ------------------------------------------------------------------------------------------------
    def open(self):
        self.setGeometry(self.win.rect())
        self.show()
        self.raise_()
        self.setFocus()
        self.tick.start(33)
        self.show_card(0)

    def close_story(self):
        self.tick.stop()
        self.hide()
        self.deleteLater()

    def _tick(self):
        if self.parentWidget() is not None and self.geometry() != self.parentWidget().rect():
            self.setGeometry(self.parentWidget().rect())
        if not self.paused and self.card.get("kind") != "summary" and self._age() >= CARD_SECONDS:
            self.go(1)
        self.update()

    def _age(self):
        return time.monotonic() - self.started

    def card_rect(self):
        h = self.height() - 150
        w = min(self.width() - 80, h * 0.6)
        h = min(h, w / 0.6)
        return QRectF((self.width() - w) / 2, 70, w, h)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place()

    def _place(self):
        r = self.card_rect()
        self.top.setGeometry(int(r.left()), 18, int(r.width()), 36)
        self.actions.adjustSize()
        self.actions.move(int(r.center().x() - self.actions.width() / 2), int(r.bottom()) + 16)

    # --- input --------------------------------------------------------------------------------------------------
    def mousePressEvent(self, e):
        r = self.card_rect()
        x = e.position().x()
        if not r.contains(e.position()):
            if e.position().y() > 60:
                self.close_story()                   # a click on the dark around the card closes it, like a dialog
            return
        self.go(-1 if x < r.left() + r.width() / 3 else 1)

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key.Key_Escape:
            self.close_story()
        elif k in (Qt.Key.Key_Right, Qt.Key.Key_Space, Qt.Key.Key_Down):
            self.go(1)
        elif k in (Qt.Key.Key_Left, Qt.Key.Key_Up):
            self.go(-1)
        elif k == Qt.Key.Key_P:
            self.paused = not self.paused
        else:
            super().keyPressEvent(e)

    # --- the summary's buttons ----------------------------------------------------------------------------------
    def _make_playlist(self):
        if self.on_make_playlist and self.st.get("top_50"):
            self.on_make_playlist(self.st)
            self.close_story()

    def picture(self):
        """The current card on its own, as a picture (for Save picture)."""
        from PyQt6.QtGui import QPixmap
        r = self.card_rect()
        scale = 1080 / r.width()
        pm = QPixmap(1080, int(r.height() * scale))
        pm.fill(QColor("#000000"))
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.scale(scale, scale)
        self._paint_card(p, QRectF(0, 0, r.width(), r.height()), self.card, entrance=1.0, bars=False)
        p.end()
        return pm

    def save_picture(self):
        import os
        path, _ = QFileDialog.getSaveFileName(self, "Save your Wrapped", os.path.join(os.path.expanduser("~"),
                                              "Sevbify Wrapped.png"), "Pictures (*.png)")
        if path:
            self.picture().save(path, "PNG")
            self.win.show_status("Saved your Wrapped picture.", kind="info", timeout_ms=4000)

    # --- drawing ------------------------------------------------------------------------------------------------
    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.fillRect(self.rect(), QColor(0, 0, 0, 235))
        if not self.cards:
            p.end()
            return
        entrance = min(1.0, self._age() / 0.7)
        self._paint_card(p, self.card_rect(), self.card, entrance, bars=True)
        p.end()

    def _paint_card(self, p, r, c, entrance, bars):
        ease = 1 - (1 - entrance) ** 3
        bg, fg, accent = QColor(c["bg"]), QColor(c["fg"]), QColor(c["accent"])
        clip = QPainterPath()
        clip.addRoundedRect(r, 14, 14)
        p.save()
        p.setClipPath(clip)
        p.fillRect(r, bg)
        # big soft shapes drifting behind the words (a different layout on each card)
        t = time.monotonic()
        seed = sum(ord(ch) for ch in c.get("name", ""))
        p.setPen(Qt.PenStyle.NoPen)
        for k in range(3):
            a = seed * 0.7 + k * 2.1
            cx = r.left() + r.width() * (0.5 + 0.42 * math.sin(a + t * 0.25 * (k + 1) / 2))
            cy = r.top() + r.height() * (0.5 + 0.38 * math.cos(a * 1.3 + t * 0.2 * (k + 1) / 2))
            rad = r.width() * (0.55 - 0.13 * k) * (0.8 + 0.2 * ease)
            col = QColor(accent)
            col.setAlpha(46 if k == 0 else 30)
            p.setBrush(col)
            if (seed + k) % 2:
                p.drawEllipse(QPointF(cx, cy), rad, rad)
            else:
                p.save()
                p.translate(cx, cy)
                p.rotate((seed * 13 + k * 40 + t * 6) % 360)
                p.drawRoundedRect(QRectF(-rad, -rad * 0.6, rad * 2, rad * 1.2), rad * 0.2, rad * 0.2)
                p.restore()
        pad = r.width() * 0.08
        inner = QRectF(r.left() + pad, r.top() + pad * 1.6, r.width() - 2 * pad, r.height() - 3.2 * pad)
        if bars:                                     # one bar per card along the top, the current one filling up
            n = len(self.cards)
            gap, top = 4, r.top() + 12
            w = (r.width() - 24 - gap * (n - 1)) / n
            for i in range(n):
                x = r.left() + 12 + i * (w + gap)
                back = QColor(fg)
                back.setAlpha(70)
                p.setBrush(back)
                p.drawRoundedRect(QRectF(x, top, w, 3), 1.5, 1.5)
                done = 1.0 if i < self.index else 0.0 if i > self.index else (
                    1.0 if c.get("kind") == "summary" else min(1.0, self._age() / CARD_SECONDS))
                if done:
                    p.setBrush(fg)
                    p.drawRoundedRect(QRectF(x, top, w * done, 3), 1.5, 1.5)
        rise = (1 - ease) * 40
        p.setOpacity(ease)
        p.translate(0, rise)
        kind = c.get("kind")
        y = inner.top()
        p.setPen(fg)
        flags = int(Qt.TextFlag.TextWordWrap)

        def text(s, px, weight=QFont.Weight.Bold, colour=fg, lines=3, gap=0.25, fit=False):
            nonlocal y
            if not s:
                return
            if fit:
                px = _fit(s, px, inner.width(), lines)
            f = _font(px, weight)
            p.setFont(f)
            p.setPen(colour)
            fm = QFontMetrics(f)
            box = fm.boundingRect(0, 0, int(inner.width()), 10_000, flags, s)
            p.drawText(QRectF(inner.left(), y, inner.width(), box.height() + 4), flags, s)
            y += box.height() + px * gap

        u = r.width() / 100                          # sizes follow the card's width
        if kind in ("intro", "big"):
            y = inner.top() + inner.height() * (0.16 if kind == "big" else 0.3)
            text(c.get("kicker"), 5.2 * u, QFont.Weight.Bold, fg, gap=0.6)
            text(c.get("big"), 17 * u, QFont.Weight.Black, accent if kind == "big" else fg, lines=3, gap=0.1, fit=True)
            text(c.get("title"), 7 * u, QFont.Weight.Black, fg, gap=0.8)
            for line in c.get("lines") or []:
                text(line, 4.6 * u, QFont.Weight.DemiBold, fg, gap=0.5)
        elif kind == "list":
            text(c.get("title"), 8 * u, QFont.Weight.Black, fg, gap=0.9)
            for i, it in enumerate(c.get("items") or []):
                p.setFont(_font(9 * u, QFont.Weight.Black))
                p.setPen(accent)
                p.drawText(QRectF(inner.left(), y, 12 * u, 11 * u), int(Qt.AlignmentFlag.AlignLeft), str(i + 1))
                f1, f2 = _font(5.4 * u, QFont.Weight.Bold), _font(3.9 * u, QFont.Weight.Medium)
                fm1 = QFontMetrics(f1)
                p.setFont(f1)
                p.setPen(fg)
                p.drawText(QRectF(inner.left() + 12 * u, y + 0.6 * u, inner.width() - 12 * u, fm1.height()),
                           int(Qt.AlignmentFlag.AlignLeft), fm1.elidedText(it["title"], Qt.TextElideMode.ElideRight,
                                                                           int(inner.width() - 12 * u)))
                if it.get("sub"):
                    sub = QColor(fg)
                    sub.setAlpha(170)
                    p.setFont(f2)
                    p.setPen(sub)
                    p.drawText(QRectF(inner.left() + 12 * u, y + 0.6 * u + fm1.height(), inner.width() - 12 * u, 6 * u),
                               int(Qt.AlignmentFlag.AlignLeft), it["sub"])
                y += 14 * u
        elif kind == "summary":
            text(c.get("kicker"), 5 * u, QFont.Weight.Black, accent, gap=1.2)
            n_art = int(c.get("artists") or 0)
            items = c.get("items") or []
            col_w = inner.width() / 2
            for col, (head, rows) in enumerate((("Top artists", items[:n_art]), ("Top songs", items[n_art:]))):
                yy = y
                p.setFont(_font(4.2 * u, QFont.Weight.Bold))
                sub = QColor(fg)
                sub.setAlpha(170)
                p.setPen(sub)
                p.drawText(QRectF(inner.left() + col * col_w, yy, col_w, 7 * u), int(Qt.AlignmentFlag.AlignLeft), head)
                yy += 8 * u
                f = _font(5 * u, QFont.Weight.Bold)
                fm = QFontMetrics(f)
                p.setFont(f)
                p.setPen(fg)
                for i, it in enumerate(rows):
                    p.drawText(QRectF(inner.left() + col * col_w, yy, col_w - 2 * u, 6 * u), int(Qt.AlignmentFlag.AlignLeft),
                               fm.elidedText(f"{i + 1}  {it['title']}", Qt.TextElideMode.ElideRight, int(col_w - 3 * u)))
                    yy += 8 * u
            y += 8 * u + 8 * u * 5 + 9 * u
            p.setFont(_font(3.8 * u, QFont.Weight.Bold))
            sub = QColor(fg)
            sub.setAlpha(170)
            p.setPen(sub)
            p.setFont(_font(4.2 * u, QFont.Weight.Bold))
            p.drawText(QRectF(inner.left(), y, inner.width(), 7 * u), int(Qt.AlignmentFlag.AlignLeft), "Minutes listened")
            y += 7 * u
            text(c.get("big"), 18 * u, QFont.Weight.Black, accent, gap=0.3)
            for line in c.get("lines") or []:
                text(line, 6 * u, QFont.Weight.Black, fg, gap=0.4)
            p.setFont(_font(3.6 * u, QFont.Weight.Bold))
            p.setPen(sub)
            p.drawText(QRectF(inner.left(), r.bottom() - rise - 9 * u, inner.width(), 6 * u), int(Qt.AlignmentFlag.AlignLeft),
                       "SEVBIFY")
        p.restore()
