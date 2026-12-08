"""Spotify's Miniplayer and Full screen views. Both only show and steer the one player in the main window
(nothing plays twice, and switching views never stops or resets the music or the queue)."""
from PyQt6.QtWidgets import QWidget, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QSizePolicy
from PyQt6.QtCore import Qt, QSize, QTimer, QPoint
from PyQt6.QtGui import QPainter, QColor, QLinearGradient, QPixmap

from . import icons, theme
from .click_slider import ClickSlider
from core.models import format_time


def _round(icon, tip, slot, size=40, bg="transparent", icon_size=None):
    b = QPushButton()
    b.setIcon(icon)
    b.setIconSize(QSize(icon_size or int(size * 0.5), icon_size or int(size * 0.5)))
    b.setFixedSize(size, size)
    b.setToolTip(tip)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setStyleSheet(f"QPushButton {{ background: {bg}; border: none; border-radius: {size // 2}px; }}"
                    f" QPushButton:hover {{ background: {'#f0f0f0' if bg == 'white' else 'rgba(255,255,255,0.12)'}; }}")
    b.clicked.connect(slot)
    return b


class _Controls(QWidget):
    """Shuffle / previous / play / next / repeat and the progress bar, wired to the main window."""

    def __init__(self, win, big=False, parent=None):
        super().__init__(parent)
        self.win = win
        v = QVBoxLayout(self)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(18 if big else 10)
        row.addStretch()
        size = 56 if big else 36
        self.shuffle = _round(icons.shuffle(theme.SUBDUED, 24), "Shuffle", win.toggle_shuffle, 40)
        self.prev = _round(icons.skip("prev", theme.TEXT, 22), "Previous", win.prev_song, 40)
        self.play = _round(icons.play("#000000", 20), "Play", win.play_pause_song, size, "white")
        self.next = _round(icons.skip("next", theme.TEXT, 22), "Next", win.next_song, 40)
        self.repeat = _round(icons.repeat(theme.SUBDUED, 24), "Repeat", win.cycle_repeat, 40)
        for b in ((self.shuffle, self.prev, self.play, self.next, self.repeat) if big else
                  (self.prev, self.play, self.next)):
            row.addWidget(b)
        row.addStretch()
        v.addLayout(row)
        prog = QHBoxLayout()
        self.time = QLabel("0:00")
        self.length = QLabel("0:00")
        for lbl in (self.time, self.length):
            lbl.setStyleSheet(f"color: {theme.TEXT if big else theme.SUBDUED}; font-size: {13 if big else 11}px;"
                              " background: transparent;")
        self.seek = ClickSlider(Qt.Orientation.Horizontal)
        self.seek.setRange(0, 1000)
        from .main_window import SLIDER_STYLE
        self.seek.setStyleSheet(SLIDER_STYLE)
        self.seek.sliderReleased.connect(self._seek)
        prog.addWidget(self.time)
        prog.addWidget(self.seek, 1)
        prog.addWidget(self.length)
        v.addLayout(prog)

    def _seek(self):
        p = self.win.player
        length = p.get_length()
        if length > 0:
            p.set_time(int(self.seek.value() / 1000 * length))

    def refresh(self):
        w = self.win
        if getattr(w, "_shut_down", False):
            return                                   # the main window closed (VLC released)
        playing = bool(getattr(w, "is_playing", False))
        self.play.setIcon(icons.pause("#000000", 20) if playing else icons.play("#000000", 20))
        self.play.setToolTip("Pause" if playing else "Play")
        on = w.pq.shuffle
        self.shuffle.setIcon(icons.shuffle(theme.GREEN if on else theme.SUBDUED, 24, dot=on))
        mode = w.pq.repeat
        self.repeat.setIcon(icons.repeat(theme.SUBDUED if mode == "off" else theme.GREEN, 24, one=mode == "one",
                                         dot=mode != "off"))
        try:
            now, length = w.player.get_time(), w.player.get_length()
        except Exception:
            now, length = 0, 0
        if length > 0 and now >= 0 and not self.seek.isSliderDown():
            self.seek.setValue(int(now / length * 1000))
            self.time.setText(format_time(now))
            self.length.setText(format_time(length))


class MiniPlayer(QWidget):
    """Always-on-top small window: the cover, and the song + controls when the mouse is over it."""

    def __init__(self, win):
        super().__init__(None, Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint |
                         Qt.WindowType.WindowStaysOnTopHint)
        self.win = win
        self.setWindowTitle("Sevbify Miniplayer")
        self.resize(320, 320)
        self.setMinimumSize(220, 220)
        self.setStyleSheet(f"background: {theme.PANEL};")
        self.art = QPixmap()
        self._drag = None
        self.overlay = QWidget(self)
        self.overlay.setStyleSheet("background: rgba(0,0,0,0.55);")
        ov = QVBoxLayout(self.overlay)
        ov.setContentsMargins(14, 10, 14, 12)
        top = QHBoxLayout()
        top.addStretch()
        back = _round(icons.expand(theme.TEXT, 18), "Back to Sevbify", self.back, 32)
        close = QPushButton("✕")
        close.setFixedSize(32, 32)
        close.setCursor(Qt.CursorShape.PointingHandCursor)
        close.setToolTip("Close the Miniplayer (the music keeps playing)")
        close.setStyleSheet("QPushButton { color: white; background: transparent; border: none; font-size: 15px;"
                            " border-radius: 16px; } QPushButton:hover { background: rgba(255,255,255,0.15); }")
        close.clicked.connect(self.close)
        top.addWidget(back)
        top.addWidget(close)
        ov.addLayout(top)
        ov.addStretch()
        self.title = QLabel("")
        self.title.setStyleSheet("color: white; font-size: 15px; font-weight: 700; background: transparent;")
        self.artist = QLabel("")
        self.artist.setStyleSheet(f"color: {theme.SUBDUED}; font-size: 12px; background: transparent;")
        for lbl in (self.title, self.artist):
            lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            ov.addWidget(lbl)
        self.controls = _Controls(win, big=False)
        self.controls.setStyleSheet("background: transparent;")
        ov.addWidget(self.controls)
        self.overlay.hide()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(300)
        self.refresh()

    def back(self):
        self.close()
        self.win.showNormal()
        self.win.raise_()
        self.win.activateWindow()

    def refresh(self):
        from .main_window import load_pixmap
        if getattr(self.win, "_shut_down", False):
            self.close()
            return
        song = self.win.current_song
        self.title.setText(song.title if song else "Nothing playing")
        self.artist.setText(song.artist if song else "")
        path = song.album_cover_path if song else ""
        if path != getattr(self, "_art_path", None):
            self._art_path = path
            self.art = load_pixmap(path)
            self.update()
        self.controls.refresh()

    def paintEvent(self, e):
        p = QPainter(self)
        if not self.art.isNull():
            scaled = self.art.scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                     Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap((self.width() - scaled.width()) // 2, (self.height() - scaled.height()) // 2, scaled)
        else:
            p.fillRect(self.rect(), QColor(theme.ELEVATED))
        p.end()

    def resizeEvent(self, e):
        self.overlay.setGeometry(self.rect())
        super().resizeEvent(e)

    def enterEvent(self, e):
        self.overlay.show()
        super().enterEvent(e)

    def leaveEvent(self, e):
        self.overlay.hide()
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self._drag = e.globalPosition().toPoint() - self.frameGeometry().topLeft()

    def mouseMoveEvent(self, e):
        if self._drag is not None and e.buttons() & Qt.MouseButton.LeftButton:
            self.move(e.globalPosition().toPoint() - self._drag)

    def mouseReleaseEvent(self, e):
        self._drag = None

    def mouseDoubleClickEvent(self, e):
        self.back()

    def closeEvent(self, e):
        self.timer.stop()
        if getattr(self.win, "mini_player", None) is self:
            self.win.mini_player = None
        super().closeEvent(e)


class FullScreenView(QWidget):
    """Spotify's Full screen: the big cover (or the Canvas loop), the song and the controls. Esc to leave."""

    def __init__(self, win):
        super().__init__(None, Qt.WindowType.Window | Qt.WindowType.FramelessWindowHint)
        self.win = win
        self.setWindowTitle("Sevbify")
        self.colour = QColor("#333333")
        self.art = QPixmap()
        v = QVBoxLayout(self)
        v.setContentsMargins(48, 32, 48, 32)
        # The top bar (what's playing + Exit) drops down when the mouse moves and slides away after a few still
        # seconds, like Spotify's full screen.
        self.topbar = QWidget()
        self.topbar.setStyleSheet("background: transparent;")
        top = QHBoxLayout(self.topbar)
        top.setContentsMargins(0, 0, 0, 0)
        self.context = QLabel("")
        self.context.setStyleSheet("color: white; font-size: 14px; font-weight: 700; background: transparent;")
        top.addWidget(self.context)
        top.addStretch()
        self.exit_btn = _round(icons.fullscreen(theme.TEXT, 22, exit_=True), "Exit full screen (Esc)", self.close, 44)
        top.addWidget(self.exit_btn)
        v.addWidget(self.topbar)
        from PyQt6.QtWidgets import QGraphicsOpacityEffect
        from PyQt6.QtCore import QVariantAnimation, QEasingCurve
        self._bar_fx = QGraphicsOpacityEffect(self.topbar)
        self._bar_fx.setOpacity(1.0)
        self.topbar.setGraphicsEffect(self._bar_fx)
        self._bar_shown = 1.0
        self._bar_anim = QVariantAnimation(self)
        self._bar_anim.setDuration(220)
        self._bar_anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._bar_anim.valueChanged.connect(self._set_bar)
        self._bar_idle = QTimer(self)
        self._bar_idle.setSingleShot(True)
        self._bar_idle.setInterval(3000)
        self._bar_idle.timeout.connect(lambda: self._show_bar(False))
        self._bar_idle.start()
        v.addStretch()
        bottom = QHBoxLayout()
        bottom.setSpacing(28)
        self.cover = QLabel()
        self.cover.setFixedSize(280, 280)
        bottom.addWidget(self.cover, 0, Qt.AlignmentFlag.AlignBottom)
        text = QVBoxLayout()
        text.addStretch()
        self.title = QLabel("")
        self.title.setWordWrap(True)
        self.title.setStyleSheet("color: white; font-size: 56px; font-weight: 800; background: transparent;")
        self.artist = QLabel("")
        self.artist.setStyleSheet("color: rgba(255,255,255,0.8); font-size: 22px; font-weight: 600;"
                                  " background: transparent;")
        text.addWidget(self.title)
        text.addWidget(self.artist)
        bottom.addLayout(text, 1)
        v.addLayout(bottom)
        v.addSpacing(24)
        self.controls = _Controls(win, big=True)
        self.controls.setStyleSheet("background: transparent;")
        v.addWidget(self.controls)
        # The Canvas loop fills the whole screen behind everything, whole and wide (frames are painted here, so the
        # text and controls sit on top of it on every system).
        self.frame = None
        self._canvas = None
        self.canvas_player = None
        try:
            from PyQt6.QtMultimedia import QMediaPlayer, QVideoSink
            self.canvas_player = QMediaPlayer(self)
            self._sink = QVideoSink(self)
            self.canvas_player.setVideoSink(self._sink)               # no audio output: silent
            self.canvas_player.setLoops(QMediaPlayer.Loops.Infinite)
            self._sink.videoFrameChanged.connect(self._new_frame)
        except Exception:
            self.canvas_player = None
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.refresh)
        self.timer.start(250)
        self.refresh()

    def _set_bar(self, t):
        """t = 1: the bar is down and visible; 0: slid up out of sight."""
        t = float(t)
        self._bar_shown = t
        self._bar_fx.setOpacity(t)
        m = self.layout().contentsMargins()
        self.layout().setContentsMargins(m.left(), int(8 + 24 * t), m.right(), m.bottom())
        self.exit_btn.setEnabled(t > 0.5)
        if t < 0.05:
            self.setCursor(Qt.CursorShape.BlankCursor)
        else:
            self.unsetCursor()

    def _show_bar(self, show):
        target = 1.0 if show else 0.0
        if show:
            self._bar_idle.start()
        if abs(self._bar_shown - target) < 1e-3 or (self._bar_anim.state() == self._bar_anim.State.Running
                                                     and self._bar_anim.endValue() == target):
            return
        self._bar_anim.stop()
        self._bar_anim.setStartValue(self._bar_shown)
        self._bar_anim.setEndValue(target)
        self._bar_anim.start()

    def showEvent(self, e):
        from PyQt6.QtWidgets import QApplication
        QApplication.instance().installEventFilter(self)
        self._show_bar(True)
        super().showEvent(e)

    def eventFilter(self, obj, e):
        from PyQt6.QtCore import QEvent
        if e.type() in (QEvent.Type.MouseMove, QEvent.Type.HoverMove, QEvent.Type.MouseButtonPress) and self.isVisible():
            self._show_bar(True)
        return False

    def _new_frame(self, f):
        img = f.toImage() if f is not None and f.isValid() else None
        if img is not None and not img.isNull():
            self.frame = img
            self.update()

    def _set_canvas(self, path):
        if path == self._canvas or self.canvas_player is None:
            return
        self._canvas = path
        self.frame = None
        if path:
            from PyQt6.QtCore import QUrl
            import os as _os
            self.canvas_player.setSource(QUrl.fromLocalFile(_os.path.abspath(path)))
            self.canvas_player.play()
        else:
            self.canvas_player.stop()
        self.update()

    def refresh(self):
        from .main_window import load_pixmap
        from .now_playing_panel import dominant_colour
        from .library_panel import rounded
        w = self.win
        if getattr(w, "_shut_down", False):
            self.close()
            return
        song = w.current_song
        self.title.setText(song.title if song else "Nothing playing")
        self.artist.setText(song.artist if song else "")
        self.context.setText(f"Playing from {w.pq.source_name}" if song and w.pq.source_name else "")
        path = song.album_cover_path if song else ""
        if path != getattr(self, "_art_path", None):
            self._art_path = path
            self.art = load_pixmap(path)
            self.cover.setPixmap(rounded(self.art, 280, 6))
            self.colour = dominant_colour(self.art)
            self.update()
        canvas = getattr(w, "_canvas_now", None) if song is not None and w.user_data.canvas_enabled else None
        self._set_canvas(canvas)
        self.controls.refresh()

    def paintEvent(self, e):
        p = QPainter(self)
        if self.frame is not None:
            from PyQt6.QtGui import QPixmap as _Pm
            pm = _Pm.fromImage(self.frame).scaled(self.size(), Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                 Qt.TransformationMode.SmoothTransformation)
            p.drawPixmap((self.width() - pm.width()) // 2, (self.height() - pm.height()) // 2, pm)
            g = QLinearGradient(0, 0, 0, self.height())
            g.setColorAt(0, QColor(0, 0, 0, 40))
            g.setColorAt(0.45, QColor(0, 0, 0, 70))
            g.setColorAt(0.75, QColor(0, 0, 0, 165))
            g.setColorAt(1, QColor(0, 0, 0, 230))                  # dark at the bottom so the words stay readable
            p.fillRect(self.rect(), g)
        else:
            g = QLinearGradient(0, 0, 0, self.height())
            g.setColorAt(0, self.colour.lighter(120))
            g.setColorAt(1, QColor("#000000"))
            p.fillRect(self.rect(), g)
        p.end()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Escape:
            self.close()
            return
        if e.key() == Qt.Key.Key_Space:
            self.win.play_pause_song()
            return
        super().keyPressEvent(e)

    def closeEvent(self, e):
        self.timer.stop()
        from PyQt6.QtWidgets import QApplication
        QApplication.instance().removeEventFilter(self)
        self.unsetCursor()
        if self.canvas_player is not None:
            self.canvas_player.stop()
        if getattr(self.win, "full_screen_view", None) is self:
            self.win.full_screen_view = None
        super().closeEvent(e)


class PreviewPage(QWidget):
    """Spotify's playlist Preview: one song at a time with its big cover; Next ↓ / ↑ (or the arrow keys and
    the mouse wheel) move through the playlist, each song starting a third of the way in."""

    def __init__(self, win):
        super().__init__()
        self.win = win
        self.playlist = None
        self.index = 0
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        v = QVBoxLayout(self)
        v.setContentsMargins(28, 20, 28, 24)
        top = QHBoxLayout()
        self.head = QLabel("")
        self.head.setStyleSheet("color: white; font-size: 15px; font-weight: 700; background: transparent;")
        top.addWidget(self.head)
        top.addStretch()
        close = _round(icons.close(theme.TEXT, 18), "Close preview", self.leave, 36)
        top.addWidget(close)
        v.addLayout(top)
        mid = QHBoxLayout()
        left = QVBoxLayout()
        left.addStretch()
        self.title = QLabel("")
        self.title.setWordWrap(True)
        self.title.setStyleSheet("color: white; font-size: 34px; font-weight: 800; background: transparent;")
        self.artist = QLabel("")
        self.artist.setStyleSheet(f"color: {theme.SUBDUED}; font-size: 16px; background: transparent;")
        left.addWidget(self.title)
        left.addWidget(self.artist)
        left.addStretch()
        mid.addLayout(left, 1)
        self.cover = QLabel()
        self.cover.setFixedSize(360, 360)
        mid.addWidget(self.cover, 0, Qt.AlignmentFlag.AlignCenter)
        right = QVBoxLayout()
        right.addStretch()
        self.more = _round(icons.more(theme.TEXT, 24), "More options", self._menu, 40)
        self.add = _round(icons.plus(theme.TEXT, 20), "Add to playlist", self._menu, 40)
        self.dl = _round(icons.download(theme.TEXT, 22), "Download", self._download, 40)
        for b in (self.more, self.add, self.dl):
            right.addWidget(b, 0, Qt.AlignmentFlag.AlignRight)
        right.addStretch()
        mid.addLayout(right, 1)
        v.addLayout(mid, 1)
        bottom = QHBoxLayout()
        self.position = QLabel("")
        self.position.setStyleSheet(f"color: {theme.SUBDUED}; font-size: 13px; background: transparent;")
        bottom.addWidget(self.position)
        bottom.addStretch()
        self.prev_btn = _round(icons.chevron("up", theme.TEXT, 18), "Previous song (↑)", lambda: self.step(-1), 40)
        self.next_btn = QPushButton("Next  ↓")
        self.next_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.next_btn.setFixedHeight(40)
        self.next_btn.setStyleSheet("QPushButton { color: black; background: white; border: none; border-radius: 20px;"
                                    " padding: 0 22px; font-size: 14px; font-weight: 700; }"
                                    " QPushButton:hover { background: #f0f0f0; }")
        self.next_btn.clicked.connect(lambda: self.step(1))
        bottom.addWidget(self.prev_btn)
        bottom.addWidget(self.next_btn)
        v.addLayout(bottom)

    def open(self, playlist, start=0):
        self.playlist = playlist
        self.index = max(0, min(start, len(playlist.songs) - 1))
        self.head.setText(playlist.name)
        self._show(play=True)
        self.setFocus()

    def _show(self, play):
        from .main_window import load_pixmap
        from .library_panel import rounded
        songs = self.playlist.songs if self.playlist else []
        if not songs:
            return
        song = songs[self.index]
        self.title.setText(song.title)
        self.artist.setText(song.artist)
        self.cover.setPixmap(rounded(load_pixmap(song.album_cover_path), 360, 8))
        self.position.setText(f"{self.index + 1} of {len(songs)}")
        self.dl.setVisible(bool(getattr(song, "is_remote", False)))
        self.next_btn.setEnabled(self.index < len(songs) - 1)
        if play:
            self.win.play_song(song, queue=songs, source=self.playlist.name)
            self._seek_later = song
            self._seek_tries = 0
            QTimer.singleShot(600, self._seek_in)

    def _seek_in(self):
        """Start a third of the way in, like Spotify's preview (only once the song is really playing)."""
        w = self.win
        if getattr(w, "_shut_down", False) or getattr(self, "_seek_later", None) is not w.current_song:
            return
        length = w.player.get_length()
        if length > 30_000 and w.player.get_time() < 5_000:
            w.player.set_time(int(length / 3))
        elif length <= 0 and getattr(self, "_seek_tries", 0) < 15:      # still opening: look again shortly
            self._seek_tries = getattr(self, "_seek_tries", 0) + 1
            QTimer.singleShot(400, self._seek_in)

    def step(self, delta):
        if not self.playlist:
            return
        new = max(0, min(len(self.playlist.songs) - 1, self.index + delta))
        if new != self.index:
            self.index = new
            self._show(play=True)

    def current(self):
        return self.playlist.songs[self.index] if self.playlist and self.playlist.songs else None

    def _menu(self):
        song = self.current()
        if song is not None:
            self.win._show_song_menu(song, self.more.mapToGlobal(self.more.rect().bottomLeft()),
                                     queue=self.playlist.songs, playlist=self.playlist, row=self.index,
                                     source=self.playlist.name)

    def _download(self):
        song = self.current()
        if song is not None:
            self.win.download_songs([song])

    def leave(self):
        if self.playlist is not None and self.playlist in self.win.playlists:
            self.win.show_playlist(self.playlist)
        else:
            self.win.show_home()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Down:
            self.step(1)
        elif e.key() == Qt.Key.Key_Up:
            self.step(-1)
        elif e.key() == Qt.Key.Key_Escape:
            self.leave()
        else:
            super().keyPressEvent(e)

    def wheelEvent(self, e):
        import time
        if time.monotonic() - getattr(self, "_last_wheel", 0) < 0.45:      # one song per flick of the wheel
            return
        self._last_wheel = time.monotonic()
        self.step(1 if e.angleDelta().y() < 0 else -1)
