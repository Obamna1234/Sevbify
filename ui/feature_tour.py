"""How to use Sevbify.

First start: a small welcome card in the corner (nothing in the way): Watch the video, Quick tour, or Maybe later.
The guide itself sits inside the window, not as a separate box, so the window can still be moved, resized or
maximised while it's open, and it grows with the window. Watch the short how-to video made for this system, or
take the Quick tour: a few pages with a picture each. The video's controls appear when you move the mouse and
fade away while it plays; it has its own volume, pauses when you leave the app, and stops when the guide closes.
Settings → About and Help → How to use Sevbify open it again. The pictures are screenshots of Sevbify itself,
playing openly licensed music (tools/tour_images.py)."""
import os
import sys
import threading
import time

from PyQt6.QtCore import Qt, QUrl, QTimer, QEvent, QRectF, QPointF, QSize
from PyQt6.QtGui import QPixmap, QPainter, QColor, QLinearGradient, QPainterPath, QImage, QPolygonF
from PyQt6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QSlider, QStackedWidget, QVBoxLayout,
                             QWidget, QGraphicsDropShadowEffect)

from . import theme
from .click_slider import ClickSlider

# In the built app the pictures and the video sit next to the code (PyInstaller's folder); from source, in ui/tour.
HERE = os.path.join(getattr(sys, "_MEIPASS", ""), "ui", "tour") if getattr(sys, "frozen", False) \
    else os.path.join(os.path.dirname(os.path.abspath(__file__)), "tour")


def _system():
    return {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")


# The how-to video isn't packed into the app (it would make every download bigger). The first time someone clicks
# "Watch the video", the full-HD video for their system is downloaded from Sevbify's GitHub (where the app itself
# comes from) and kept. Its size and SHA-256 are written in ui/tour/howto.json, which ships with the app, so only
# that exact file is ever played.
VIDEO_HOST = "https://raw.githubusercontent.com/Obamna1234/Sevbify/"
_data_dir = None


def set_data_dir(folder):
    global _data_dir
    _data_dir = folder


def video_info():
    """{"url", "sha256", "bytes"} for this system's video, or None."""
    import json
    try:
        with open(os.path.join(HERE, "howto.json"), encoding="utf-8") as f:
            info = (json.load(f) or {}).get(_system())
    except (OSError, ValueError):
        return None
    if not isinstance(info, dict) or not str(info.get("url", "")).startswith(VIDEO_HOST) \
            or len(str(info.get("sha256", ""))) != 64:
        return None
    try:
        size = int(info.get("bytes") or 0)
    except (TypeError, ValueError):
        return None
    if not 0 < size <= MAX_VIDEO_BYTES:              # always a known, sensible size: never an open-ended download
        return None
    return info


MAX_VIDEO_BYTES = 60_000_000
_checked = {}                                        # (path, size, modified) -> True once its SHA-256 matched
_download_lock = threading.Lock()                    # one download at a time, even if the guide is reopened


def _matches(path, info):
    """True when the file at `path` is exactly the video howto.json describes (size and SHA-256)."""
    import hashlib
    try:
        st = os.stat(path)
        if st.st_size != int(info["bytes"]):
            return False
        key = (path, st.st_size, st.st_mtime_ns)
        if key not in _checked:
            h = hashlib.sha256()
            with open(path, "rb") as f:
                for chunk in iter(lambda: f.read(1024 * 1024), b""):
                    h.update(chunk)
            if h.hexdigest() != str(info["sha256"]).lower():
                return False
            _checked.clear()
            _checked[key] = True
        return True
    except (OSError, KeyError, ValueError):
        return False


def _cached_path():
    return os.path.join(_data_dir, "tour", f"howto_{_system()}.mp4") if _data_dir else ""


def video_path():
    """The how-to video for this computer's system, if it's here (packed with a build from source, or downloaded
    before), or ""."""
    packed = os.path.join(HERE, f"howto_{_system()}.mp4")
    if os.path.isfile(packed):
        return packed
    cached = _cached_path()
    info = video_info()
    if cached and info and os.path.isfile(cached) and _matches(cached, info):
        return cached
    return ""


def download_video(progress=None, should_stop=None):
    """Download this system's how-to video into the data folder and check it against howto.json. Returns its path;
    raises OSError (offline, or the file didn't match, in which case it's thrown away)."""
    import hashlib
    import urllib.request
    info = video_info()
    cached = _cached_path()
    if not info or not cached:
        raise OSError("The how-to video isn't available for this version.")
    import tempfile
    os.makedirs(os.path.dirname(cached), exist_ok=True)
    with _download_lock:
        if os.path.isfile(cached) and _matches(cached, info):
            return cached                                  # another download finished while this one waited
        for old in os.listdir(os.path.dirname(cached)):     # left over from a download that was stopped half-way
            if old.startswith("howto.") and old.endswith(".part"):
                try:
                    os.remove(os.path.join(os.path.dirname(cached), old))
                except OSError:
                    pass
        return _download(info, cached, progress, should_stop, hashlib, urllib.request, tempfile)


def _download(info, cached, progress, should_stop, hashlib, request, tempfile):
    want = int(info["bytes"])
    h = hashlib.sha256()
    got = 0
    req = request.Request(info["url"], headers={"User-Agent": "Sevbify"})
    fd, tmp = tempfile.mkstemp(prefix="howto.", suffix=".part", dir=os.path.dirname(cached))   # its own file each time
    try:
        with os.fdopen(fd, "wb") as f, request.urlopen(req, timeout=30) as r:
            while True:
                if should_stop and should_stop():
                    raise OSError("stopped")
                chunk = r.read(256 * 1024)
                if not chunk:
                    break
                got += len(chunk)
                if got > want:
                    raise OSError("The video was bigger than expected.")
                h.update(chunk)
                f.write(chunk)
                if progress:
                    progress(got, want)
        if h.hexdigest() != info["sha256"].lower():
            raise OSError("The downloaded video didn't match, so it was thrown away.")
        os.replace(tmp, cached)
    except Exception:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
    return cached

# (picture, title, text). Short and practical: what it is and where to find it.
PAGES = [
    ("search.jpg", "Search everywhere at once",
     "One search box looks through YouTube, Bandcamp, SoundCloud, Deezer and your own music. Click any result and "
     "it plays in full. No account needed."),
    ("save.jpg", "Save with one click",
     "Click the [⊕] next to a song to save it to your [liked songs], or to any playlist. A green tick shows where it's "
     "saved."),
    ("expanded.jpg", "Now playing, bigger",
     "The [⤢] button next to what's playing opens it across the whole window. The cover tilts as your mouse moves, "
     "the Canvas video plays wide, and you'll see the credits and what's coming up next."),
    ("import.jpg", "Bring your Spotify playlists",
     "In [your library], click [+] and choose [import a playlist], then paste a link from Spotify, Apple Music or Deezer. "
     "Over 100 songs? In Spotify, click a song, press Ctrl+A and then Ctrl+C, and paste them into the second box. "
     "Your Spotify account is never signed in to."),
    ("radio.jpg", "Radio and previews",
     "Right-click any song and choose [song radio] for an endless mix of music like it. Or flick through quick "
     "previews and save the ones you like."),
    ("podcast.jpg", "Podcasts and audiobooks",
     "Follow podcasts (with the video version when there is one) and free audiobooks. Sevbify remembers where you "
     "stopped in each one."),
    ("pair.jpg", "Send music from your phone",
     "Open [settings] and click [pair a phone], then scan the code with Sevbify on your phone. Songs and folders go "
     "straight to this computer over your own Wi-Fi, encrypted, and never through the internet."),
    ("support.jpg", "Support the artist",
     "Right-click a song and choose [support the artist] to buy their music straight from them, on their own "
     "Bandcamp page or official shop. No ads and no middleman."),
    ("mini.jpg", "Mini player and full screen",
     "A small player that stays on top while you work, and a full-screen view with lyrics that follow the song."),
    ("private.jpg", "Private session",
     "Click the [lock] at the top and nothing you play is remembered. Either way, Sevbify never sends what you "
     "listen to anywhere."),
    ("settings.jpg", "Make it yours",
     "Ctrl and + or − zooms the whole app, and the [equalizer] shapes the sound. [Settings] also has crossfade, "
     "downloads, languages and more. You can watch this tour again from the [help] menu."),
]


def highlight(text):
    """The tour's text with the names of places and buttons ([like this]) in bright white bold, so they stand out
    from the grey sentence around them."""
    import html
    import re
    return re.sub(r"\[([^\]]+)\]", r'<b style="color:#ffffff;">\1</b>', html.escape(text, quote=False))


def plain(text):
    """The text without the [ ] marks (for anything that isn't shown as rich text)."""
    import re
    return re.sub(r"\[([^\]]+)\]", r"\1", text)


def available_pages():
    return [p for p in PAGES if os.path.isfile(os.path.join(HERE, p[0]))] or PAGES


GREEN_PILL = ("QPushButton { color: #000000; background: #1ed760; border: none; border-radius: 18px; padding: 0 20px;"
              " font-size: 14px; font-weight: 700; } QPushButton:hover { background: #3be477; }")
OUTLINE_PILL = ("QPushButton { color: #ffffff; background: transparent; border: 1px solid #727272; border-radius: 18px;"
                " padding: 0 18px; font-size: 14px; font-weight: 700; } QPushButton:hover { border-color: #ffffff; }")
TEXT_BUTTON = ("QPushButton { color: #b3b3b3; background: transparent; border: none; padding: 0 10px; font-size: 14px;"
               " font-weight: 700; } QPushButton:hover { color: #ffffff; }")
CHIP = ("QPushButton { color: #ffffff; background: rgba(255,255,255,0.08); border: none; border-radius: 16px;"
        " padding: 0 16px; font-size: 14px; font-weight: 600; } QPushButton:hover { background: rgba(255,255,255,0.14); }"
        " QPushButton:checked { background: #ffffff; color: #000000; }")
SLIDER = ("QSlider { min-height: 16px; background: transparent; }"
          "QSlider::groove:horizontal { border: none; height: 4px; background: rgba(255,255,255,0.3); border-radius: 2px; }"
          "QSlider::sub-page:horizontal { background: #ffffff; border-radius: 2px; }"
          "QSlider::sub-page:horizontal:hover { background: #1ed760; }"
          "QSlider::handle:horizontal { background: #ffffff; border: none; width: 12px; height: 12px; margin: -4px 0;"
          " border-radius: 6px; }")


def _button(text, style, height=36):
    b = QPushButton(text)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    b.setFixedHeight(height)
    b.setStyleSheet(style)
    return b


def _clock(ms):
    s = max(0, int(ms // 1000))
    return f"{s // 60}:{s % 60:02d}"


# --- the first start: a small card in the corner ---------------------------------------------------------------------
class WelcomeCard(QFrame):
    """Bottom-right of the window, above the player: says hello and offers the guide, without covering anything."""

    def __init__(self, win, on_choice):
        super().__init__(win)
        self.win, self.on_choice = win, on_choice
        self.setObjectName("welcomeCard")
        self.setStyleSheet("#welcomeCard { background: #282828; border-radius: 12px; }")
        self.setFixedWidth(440)
        shadow = QGraphicsDropShadowEffect(self)
        shadow.setBlurRadius(40)
        shadow.setOffset(0, 10)
        shadow.setColor(QColor(0, 0, 0, 180))
        self.setGraphicsEffect(shadow)
        v = QVBoxLayout(self)
        v.setContentsMargins(20, 18, 20, 18)
        v.setSpacing(6)
        top = QHBoxLayout()
        logo = QLabel()
        from core import paths
        pm = QPixmap(os.path.join(paths.ASSETS_FOLDER, "branding", "sevbify_icon_512.png"))
        if not pm.isNull():
            logo.setPixmap(pm.scaled(36, 36, Qt.AspectRatioMode.KeepAspectRatio, Qt.TransformationMode.SmoothTransformation))
            top.addWidget(logo)
        title = QLabel("Welcome to Sevbify")
        title.setStyleSheet("color: #ffffff; font-size: 18px; font-weight: 800; background: transparent;")
        top.addWidget(title, 1)
        x = _button("✕", "QPushButton { color: #b3b3b3; background: transparent; border: none; padding: 0;"
                         " font-size: 15px; border-radius: 14px; } QPushButton:hover { color: #ffffff;"
                         " background: rgba(255,255,255,0.08); }", 28)
        x.setFixedWidth(28)
        x.setToolTip("Maybe later")
        x.clicked.connect(lambda: self.choose("later"))
        top.addWidget(x, 0, Qt.AlignmentFlag.AlignTop)
        v.addLayout(top)
        text = QLabel("New here? See how it all works in about a minute.")
        text.setWordWrap(True)
        text.setStyleSheet("color: #b3b3b3; font-size: 14px; background: transparent;")
        v.addWidget(text)
        v.addSpacing(8)
        row = QHBoxLayout()
        row.setSpacing(8)
        self.watch = _button("▶  Watch the video", GREEN_PILL)
        self.tour = _button("Quick tour", OUTLINE_PILL)
        self.later = _button("Maybe later", TEXT_BUTTON)
        self.watch.clicked.connect(lambda: self.choose("video"))
        self.tour.clicked.connect(lambda: self.choose("tour"))
        self.later.clicked.connect(lambda: self.choose("later"))
        row.addWidget(self.watch)
        row.addWidget(self.tour)
        row.addStretch()
        row.addWidget(self.later)
        v.addLayout(row)
        win.installEventFilter(self)

    def open(self):
        self.adjustSize()
        self.place()
        self.show()
        self.raise_()

    def place(self):
        bottom = 110                                     # above the player bar
        self.move(self.win.width() - self.width() - 24, self.win.height() - self.height() - bottom)

    def eventFilter(self, obj, ev):
        if obj is self.win and ev.type() == QEvent.Type.Resize:
            self.place()
        return False

    def choose(self, what):
        self.win.removeEventFilter(self)
        self.hide()
        self.deleteLater()
        self.on_choice(what)


# --- the video, with controls drawn over it that fade away while it plays ---------------------------------------------
class _VideoDownload(QWidget):
    """Shown in the video's place until it's been downloaded: what it is, its size, and a Download button."""

    def __init__(self, guide):
        super().__init__()
        from PyQt6.QtWidgets import QProgressBar
        self.guide = guide
        v = QVBoxLayout(self)
        v.addStretch()
        mb = (int((video_info() or {}).get("bytes") or 0) + 999_999) // 1_000_000
        t = QLabel("Watch how Sevbify works in about two minutes.")
        t.setStyleSheet("color: #ffffff; font-size: 18px; font-weight: 700; background: transparent;")
        t.setAlignment(Qt.AlignmentFlag.AlignCenter)
        v.addWidget(t)
        self.note = QLabel(f"The video is downloaded the first time ({mb} MB) and kept for next time.")
        self.note.setStyleSheet("color: #b3b3b3; font-size: 14px; background: transparent;")
        self.note.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.note.setWordWrap(True)
        v.addWidget(self.note)
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.bar.setFixedHeight(4)
        self.bar.setStyleSheet("QProgressBar { background: #4d4d4d; border: none; border-radius: 2px; }"
                               " QProgressBar::chunk { background: #1ed760; border-radius: 2px; }")
        self.bar.hide()
        v.addWidget(self.bar)
        self.button = _button("Download the video", GREEN_PILL)
        self.button.clicked.connect(self.start)
        v.addWidget(self.button, alignment=Qt.AlignmentFlag.AlignCenter)
        v.addStretch()
        self._state = {"got": 0, "want": 0, "done": None, "error": None}

    def play(self):            # the guide calls these on its video page
        pass

    def pause(self):
        pass

    def toggle(self):
        pass

    def stop(self):
        pass

    def start(self):
        import threading
        from PyQt6.QtCore import QTimer
        self.button.setEnabled(False)
        self.button.setText("Downloading…")
        self.bar.setRange(0, 1000)
        self.bar.setValue(0)
        self.bar.show()
        st = self._state

        def work():
            try:
                st["done"] = download_video(progress=lambda g, w: st.update(got=g, want=w))
            except Exception as e:
                st["error"] = e
        threading.Thread(target=work, daemon=True).start()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(150)

    def _tick(self):
        st = self._state
        if st["want"]:
            self.bar.setValue(int(1000 * st["got"] / st["want"]))
        if st["done"]:
            self._timer.stop()
            self.guide._video_ready(st["done"])
        elif st["error"] is not None:
            self._timer.stop()
            self.bar.hide()
            self.button.setEnabled(True)
            self.button.setText("Try again")
            self.note.setText("Couldn't download the video (are you online?). The quick tour works without it.")
            st["error"] = None


class VideoView(QWidget):
    """Plays the how-to video into this widget (frames drawn here, so the controls can sit on top of the picture on
    every system). Click the picture to play or pause; move the mouse to see the controls."""

    IDLE_HIDE = 2.5

    def __init__(self, path, on_play=None):
        super().__init__()
        from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput, QVideoSink
        self.setMouseTracking(True)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(480, 270)
        self.on_play = on_play
        self.frame = QImage()
        self.player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.7)
        self.player.setAudioOutput(self.audio)
        self.sink = QVideoSink(self)
        self.sink.videoFrameChanged.connect(self._frame)
        self.player.setVideoOutput(self.sink)
        self.player.setSource(QUrl.fromLocalFile(path))
        self.last_move = time.monotonic()
        # the control bar at the bottom
        self.bar = QWidget(self)
        self.bar.setMouseTracking(True)
        self.bar.setStyleSheet("background: transparent;")
        h = QHBoxLayout(self.bar)
        h.setContentsMargins(16, 0, 16, 10)
        h.setSpacing(12)
        self.play_btn = QPushButton()
        self.play_btn.setFixedSize(36, 36)
        self.play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_btn.setToolTip("Play / pause (Space)")
        self.play_btn.setStyleSheet("QPushButton { background: #ffffff; border: none; border-radius: 18px; padding: 0; }"
                                    " QPushButton:hover { background: #f0f0f0; }")
        self.play_btn.clicked.connect(self.toggle)
        h.addWidget(self.play_btn)
        self.time = QLabel("0:00 / 0:00")
        self.time.setStyleSheet("color: #ffffff; font-size: 12px; background: transparent;")
        h.addWidget(self.time)
        self.seek = ClickSlider(Qt.Orientation.Horizontal)
        self.seek.setStyleSheet(SLIDER)
        self.seek.setCursor(Qt.CursorShape.PointingHandCursor)
        self.seek.sliderMoved.connect(self.player.setPosition)
        self.seek.sliderReleased.connect(lambda: self.player.setPosition(self.seek.value()))
        h.addWidget(self.seek, 1)
        self.mute_btn = QPushButton()
        self.mute_btn.setFixedSize(32, 32)
        self.mute_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.mute_btn.setToolTip("Mute")
        self.mute_btn.setStyleSheet("QPushButton { background: transparent; border: none; padding: 0; }")
        self.mute_btn.clicked.connect(lambda: self.set_volume(0 if self.audio.volume() > 0 else (self._last_vol or 0.7)))
        h.addWidget(self.mute_btn)
        self.volume = ClickSlider(Qt.Orientation.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(70)
        self.volume.setFixedWidth(96)
        self.volume.setStyleSheet(SLIDER)
        self.volume.setToolTip("Video volume")
        self.volume.valueChanged.connect(lambda x: self.set_volume(x / 100, from_slider=True))
        h.addWidget(self.volume)
        self._last_vol = 0.7
        self.player.durationChanged.connect(lambda d: self.seek.setRange(0, int(d)))
        self.player.positionChanged.connect(self._position)
        self.player.playbackStateChanged.connect(self._state)
        self._icons()
        self.tick = QTimer(self)
        self.tick.timeout.connect(self._check_idle)
        self.tick.start(250)
        self.bar_visible = True

    # playing
    def play(self):
        if self.on_play:
            self.on_play()
        self.player.play()

    def pause(self):
        self.player.pause()

    def stop(self):
        self.player.stop()

    def is_playing(self):
        from PyQt6.QtMultimedia import QMediaPlayer
        return self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState

    def toggle(self):
        self.pause() if self.is_playing() else self.play()
        self._show_bar()

    def set_volume(self, v, from_slider=False):
        v = max(0.0, min(1.0, v))
        if v > 0:
            self._last_vol = v
        self.audio.setVolume(v)
        if not from_slider:
            self.volume.blockSignals(True)
            self.volume.setValue(int(v * 100))
            self.volume.blockSignals(False)
        self._icons()

    def _icons(self):
        from . import icons
        self.play_btn.setIcon(icons.pause("#000000", 18) if self.is_playing() else icons.play("#000000", 18))
        self.play_btn.setIconSize(QSize(18, 18))
        quiet = self.audio.volume() <= 0
        self.mute_btn.setIcon(icons.volume(0 if quiet else 2, theme.TEXT, 20))
        self.mute_btn.setIconSize(QSize(20, 20))
        self.mute_btn.setToolTip("Unmute" if quiet else "Mute")

    def _state(self, _s):
        self._icons()
        if not self.is_playing():
            self._show_bar()                         # paused or finished: the controls stay
        self.update()

    def _position(self, p):
        if not self.seek.isSliderDown():
            self.seek.setValue(int(p))
        self.time.setText(f"{_clock(p)} / {_clock(self.player.duration())}")

    def _frame(self, f):
        img = f.toImage()
        if not img.isNull():
            self.frame = img
            self.update()

    # the controls come and go
    def _show_bar(self):
        self.last_move = time.monotonic()
        if not self.bar_visible:
            self.bar_visible = True
            self.bar.show()
            self.setCursor(Qt.CursorShape.PointingHandCursor)
            self.update()

    def _check_idle(self):
        idle = time.monotonic() - self.last_move > self.IDLE_HIDE
        if self.bar_visible and idle and self.is_playing() and not self.seek.isSliderDown() \
                and not self.bar.underMouse():
            self.bar_visible = False
            self.bar.hide()
            self.setCursor(Qt.CursorShape.BlankCursor)
            self.update()

    def mouseMoveEvent(self, e):
        self._show_bar()
        super().mouseMoveEvent(e)

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.toggle()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.bar.setGeometry(0, self.height() - 60, self.width(), 60)

    def picture_rect(self):
        if self.frame.isNull():
            w, h = 16, 9
        else:
            w, h = self.frame.width(), self.frame.height()
        scale = min(self.width() / w, self.height() / h)
        pw, ph = w * scale, h * scale
        return QRectF((self.width() - pw) / 2, (self.height() - ph) / 2, pw, ph)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        clip = QPainterPath()
        clip.addRoundedRect(QRectF(self.rect()), 10, 10)
        p.setClipPath(clip)
        p.fillRect(self.rect(), QColor("#000000"))
        if not self.frame.isNull():
            p.drawImage(self.picture_rect(), self.frame)
        if self.bar_visible:
            g = QLinearGradient(0, self.height() - 110, 0, self.height())
            g.setColorAt(0, QColor(0, 0, 0, 0))
            g.setColorAt(1, QColor(0, 0, 0, 190))
            p.fillRect(QRectF(0, self.height() - 110, self.width(), 110), g)
        if not self.is_playing():                     # a big play button in the middle while paused
            c = QPointF(self.width() / 2, self.height() / 2)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(QColor(0, 0, 0, 140))
            p.drawEllipse(c, 38, 38)
            p.setBrush(QColor("#ffffff"))
            p.drawPolygon(QPolygonF([QPointF(c.x() - 11, c.y() - 16), QPointF(c.x() - 11, c.y() + 16),
                                     QPointF(c.x() + 17, c.y())]))
        p.end()


# --- the guide: inside the window --------------------------------------------------------------------------------------
class FeatureTour(QFrame):
    """Over the window's content (the window itself stays movable and resizable): Video / Quick tour, and ✕."""

    def __init__(self, win, mode="video"):
        super().__init__(win)
        self.win = win
        self.pages = available_pages()
        self.index = 0
        self.setObjectName("guide")
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setStyleSheet("#guide { background: rgba(0,0,0,0.78); }")
        self.panel = QFrame(self)
        self.panel.setObjectName("guidePanel")
        self.panel.setStyleSheet("#guidePanel { background: #181818; border-radius: 14px; }")
        v = QVBoxLayout(self.panel)
        v.setContentsMargins(24, 18, 24, 22)
        v.setSpacing(14)
        head = QHBoxLayout()
        title = QLabel("How to use Sevbify")
        title.setStyleSheet("color: #ffffff; font-size: 20px; font-weight: 800; background: transparent;")
        head.addWidget(title)
        head.addSpacing(12)
        self.video_chip = _button("Video", CHIP, 32)
        self.tour_chip = _button("Quick tour", CHIP, 32)
        for b in (self.video_chip, self.tour_chip):
            b.setCheckable(True)
            head.addWidget(b)
        head.addStretch()
        self.close_btn = _button("✕", "QPushButton { color: #b3b3b3; background: transparent; border: none; padding: 0;"
                                       " font-size: 16px; border-radius: 16px; } QPushButton:hover { color: #ffffff;"
                                       " background: rgba(255,255,255,0.08); }", 32)
        self.close_btn.setFixedWidth(32)
        self.close_btn.setToolTip("Close (Esc)")
        self.close_btn.clicked.connect(self.close_guide)
        head.addWidget(self.close_btn)
        v.addLayout(head)
        self.stack = QStackedWidget()
        v.addWidget(self.stack, 1)
        # the video
        self.video = None
        path = video_path()
        if path:
            try:
                self.video = VideoView(path, on_play=self._pause_music)
                self.stack.addWidget(self.video)
            except Exception:
                self.video = None
        elif video_info() is not None:
            # Not downloaded yet: a "Download the video" page in its place (fetched once, then kept).
            self.video = _VideoDownload(self)
            self.stack.addWidget(self.video)
        # the quick tour
        self.tour_page = QWidget()
        tv = QVBoxLayout(self.tour_page)
        tv.setContentsMargins(0, 0, 0, 0)
        tv.setSpacing(10)
        self.picture = QLabel()
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.picture.setMinimumHeight(200)
        self.picture.setStyleSheet("background: #121212; border-radius: 10px;")
        tv.addWidget(self.picture, 1)
        self.title = QLabel()
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setStyleSheet("color: #ffffff; font-size: 22px; font-weight: 800; background: transparent;")
        tv.addWidget(self.title)
        self.text = QLabel()
        self.text.setTextFormat(Qt.TextFormat.RichText)
        self.text.setWordWrap(True)
        self.text.setMinimumHeight(44)
        self.text.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.text.setStyleSheet(f"color: {theme.SUBDUED}; font-size: 14px; background: transparent;")
        tv.addWidget(self.text)
        row = QHBoxLayout()
        self.dots = QLabel()
        self.dots.setTextFormat(Qt.TextFormat.RichText)
        self.dots.setToolTip("Which step you're on")
        self.dots.setStyleSheet("background: transparent;")
        row.addWidget(self.dots)
        row.addStretch()
        self.back = _button("Back", TEXT_BUTTON)
        self.next = _button("Next", GREEN_PILL)
        self.back.clicked.connect(lambda: self.go(self.index - 1))
        self.next.clicked.connect(lambda: self.close_guide() if self.index >= len(self.pages) - 1 else self.go(self.index + 1))
        row.addWidget(self.back)
        row.addWidget(self.next)
        tv.addLayout(row)
        self.stack.addWidget(self.tour_page)
        self.video_chip.clicked.connect(lambda: self.set_mode("video"))
        self.tour_chip.clicked.connect(lambda: self.set_mode("tour"))
        self.video_chip.setVisible(self.video is not None)
        self.tour_chip.setVisible(self.video is not None)
        QApplication.instance().applicationStateChanged.connect(self._app_state)
        win.installEventFilter(self)
        self.mode = None
        self.go(0)
        self.set_mode(mode if self.video is not None else "tour")

    # showing
    def open(self):
        self.setGeometry(self.win.rect())
        self._place()
        self.show()
        self.raise_()
        self.setFocus()

    def _place(self):
        w, h = self.width(), self.height()
        pw = min(w - 80, max(560, int(w * 0.72)), 1280)
        ph = min(h - 80, int((pw - 48) * 9 / 16) + 76)
        self.panel.setGeometry((w - pw) // 2, (h - ph) // 2, pw, ph)

    def eventFilter(self, obj, ev):
        if obj is self.win and ev.type() == QEvent.Type.Resize:
            self.setGeometry(self.win.rect())
            self._place()
        return False

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._place()

    def mousePressEvent(self, e):
        if not self.panel.geometry().contains(e.position().toPoint()):
            self.close_guide()                          # a click on the dark around it closes it

    def set_mode(self, mode):
        video = mode == "video" and self.video is not None
        self.mode = "video" if video else "tour"
        self.video_chip.setChecked(video)
        self.tour_chip.setChecked(not video)
        if video:
            self.stack.setCurrentWidget(self.video)
            self.video.play()
            self.video.setFocus()
        else:
            if self.video is not None:
                self.video.pause()
            self.stack.setCurrentWidget(self.tour_page)
            self.go(self.index)

    def _video_ready(self, path):
        """The video finished downloading: put the real player in place and start it."""
        old = self.video
        try:
            self.video = VideoView(path, on_play=self._pause_music)
        except Exception:
            return
        self.stack.addWidget(self.video)
        if old is not None:
            self.stack.removeWidget(old)
            old.deleteLater()
        self.set_mode("video")

    def _pause_music(self):
        """Your music pauses while the video plays, so the two don't play over each other."""
        try:
            import vlc
            if self.win is not None and self.win.player.get_state() == vlc.State.Playing:
                self.win.play_pause_song()
        except Exception:
            pass

    def _app_state(self, state):
        """Leaving the app (another window, minimised) pauses the video."""
        if state != Qt.ApplicationState.ApplicationActive and self.video is not None:
            self.video.pause()

    def close_guide(self):
        if self.video is not None:
            self.video.stop()
        try:
            QApplication.instance().applicationStateChanged.disconnect(self._app_state)
        except TypeError:
            pass
        self.win.removeEventFilter(self)
        self.hide()
        self.deleteLater()

    # the quick tour
    def go(self, i):
        self.index = max(0, min(i, len(self.pages) - 1))
        name, title, text = self.pages[self.index]
        pm = QPixmap(os.path.join(HERE, name))
        if pm.isNull():
            self.picture.setText("")
        else:
            ratio = self.devicePixelRatioF() or 1.0
            size = self.picture.size()
            w, h = max(320, size.width()), max(180, size.height())
            pm = pm.scaled(int(w * ratio), int(h * ratio), Qt.AspectRatioMode.KeepAspectRatio,
                           Qt.TransformationMode.SmoothTransformation)
            pm.setDevicePixelRatio(ratio)
            self.picture.setPixmap(pm)
        self.title.setText(title)
        self.text.setText(highlight(text))
        # Where you are: the current step is a green dot, the others grey.
        self.dots.setText("&nbsp;".join(
            f'<span style="color:{"#1ed760" if k == self.index else "#535353"}; '
            f'font-size:{13 if k == self.index else 10}px;">●</span>' for k in range(len(self.pages))))
        last = self.index == len(self.pages) - 1
        self.back.setEnabled(self.index > 0)
        self.next.setText("Start listening" if last else "Next")

    def keyPressEvent(self, e):
        k = e.key()
        if k == Qt.Key.Key_Escape:
            self.close_guide()
        elif self.mode == "video" and k == Qt.Key.Key_Space:
            self.video.toggle()
        elif self.mode == "tour" and k in (Qt.Key.Key_Right, Qt.Key.Key_PageDown):
            self.go(self.index + 1)
        elif self.mode == "tour" and k in (Qt.Key.Key_Left, Qt.Key.Key_PageUp):
            self.go(self.index - 1)
        else:
            super().keyPressEvent(e)
