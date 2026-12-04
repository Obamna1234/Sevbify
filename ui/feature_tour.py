"""The feature tour ("How to use Sevbify"): watch the how-to video made for this system, or step through a few pages
with a picture each, showing what Sevbify can do that people might not find on their own. The video has its own
play/pause and volume, can be closed at any time, and pauses when you leave the app or close the tour. It opens once on the first start; "Don't show this again" (ticked by default) keeps it closed after that, and
Settings → About → Feature tour (or Help → Feature tour) opens it again. The pictures are screenshots of Sevbify
itself, playing openly licensed music (tools/tour_images.py makes them from the showcase run)."""
import os
import sys

from PyQt6.QtCore import Qt, QUrl
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QApplication, QCheckBox, QHBoxLayout, QLabel, QPushButton, QSlider, QStackedWidget, QWidget

from . import theme
from .dialogs import _Card

# In the built app the pictures and the video sit next to the code (PyInstaller's folder); from source, in ui/tour.
HERE = os.path.join(getattr(sys, "_MEIPASS", ""), "ui", "tour") if getattr(sys, "frozen", False) \
    else os.path.join(os.path.dirname(os.path.abspath(__file__)), "tour")


def video_path():
    """The how-to video for this computer's system (only that one is packed with the app), or ""."""
    name = {"win32": "windows", "darwin": "macos"}.get(sys.platform, "linux")
    path = os.path.join(HERE, f"howto_{name}.mp4")
    return path if os.path.isfile(path) else ""

# (picture, title, text). Short and practical: what it is and where to find it.
PAGES = [
    ("search.jpg", "Search everywhere at once",
     "One search box looks through YouTube, Bandcamp, SoundCloud, Deezer and your own music. Play any result straight "
     "away, full length; no account needed."),
    ("save.jpg", "Save with one click",
     "Click ⊕ next to a song to save it to Liked Songs, or pick any playlist. The green tick shows where it's saved."),
    ("expanded.jpg", "Now playing, bigger",
     "The ⤢ button in Now playing opens it over the whole window: the cover tilts as your mouse moves, the Canvas "
     "video plays wide, or the artist's picture fills the background, with credits and what's next."),
    ("import.jpg", "Bring your Spotify playlists",
     "Your Library → + → Import a playlist, and paste a link from Spotify, Apple Music or Deezer. More than 100 songs? "
     "In Spotify click a song, press Ctrl+A then Ctrl+C, and paste them in the second box, or turn on Settings → "
     "Read whole Spotify playlists. Your Spotify account is never signed in to."),
    ("radio.jpg", "Radio and previews",
     "Right-click any song → Go to song radio for an endless mix like it. Or scroll through quick previews of songs "
     "and save the ones you like."),
    ("podcast.jpg", "Podcasts and audiobooks",
     "Follow podcasts (with their video versions when they have one) and free audiobooks. Sevbify remembers where you "
     "stopped in each one."),
    ("pair.jpg", "Send music from your phone",
     "Settings → Your phone → Pair. Scan the code with Sevbify on your phone, and send songs and folders straight "
     "to this computer over your own Wi-Fi, encrypted. Nothing goes through the internet."),
    ("support.jpg", "Support the artist",
     "Right-click a song → Support the artist to buy their music straight from them: their own Bandcamp page or "
     "official shop, never an ad or a middleman."),
    ("mini.jpg", "Mini player and full screen",
     "A small always-on-top player for while you work, and a full-screen view with lyrics that follow the song."),
    ("private.jpg", "Private session",
     "Click your profile → Private session, and what you play isn't remembered. Sevbify never sends your listening "
     "anywhere either way."),
    ("settings.jpg", "Make it yours",
     "Ctrl + and Ctrl − zoom the whole app, the equaliser shapes the sound, and Settings has crossfade, downloads, "
     "languages and more. You can open this tour again from Settings."),
]


def available_pages():
    return [p for p in PAGES if os.path.isfile(os.path.join(HERE, p[0]))] or PAGES


class FeatureTour(_Card):
    """Back / Next through the pages; Done on the last one. done_with_tour() is True if it shouldn't open again."""

    def __init__(self, win, show_again_box=True):
        super().__init__(win, light=False)
        self.win = win
        self.pages = available_pages()
        self.index = 0
        self.setMinimumWidth(720)
        # "Watch the video" or "Step through": two chips at the top
        chips = QHBoxLayout()
        chip = ("QPushButton { color: white; background: rgba(255,255,255,0.1); border: none; border-radius: 15px;"
                " padding: 6px 16px; font-weight: 700; } QPushButton:checked { background: white; color: black; }")
        self.watch_btn = QPushButton("▶  Watch the video")
        self.steps_btn = QPushButton("Step through")
        for b in (self.watch_btn, self.steps_btn):
            b.setCheckable(True)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(chip)
            chips.addWidget(b)
        chips.addStretch()
        self.body.addLayout(chips)
        self.watch_btn.clicked.connect(lambda: self.set_mode("video"))
        self.steps_btn.clicked.connect(lambda: self.set_mode("steps"))
        self.stack = QStackedWidget()
        self.stack.setFixedSize(664, 400)
        self.picture = QLabel()
        self.picture.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.picture.setStyleSheet("background: #181818; border-radius: 8px;")
        self.stack.addWidget(self.picture)
        self.video_page, self.player = self._make_video_page()
        if self.video_page is not None:
            self.stack.addWidget(self.video_page)
        self.body.addWidget(self.stack)
        self.title = QLabel()
        self.title.setTextFormat(Qt.TextFormat.PlainText)
        self.title.setStyleSheet("font-size: 22px; font-weight: 800; padding-top: 6px;")
        self.body.addWidget(self.title)
        self.text = QLabel()
        self.text.setTextFormat(Qt.TextFormat.PlainText)
        self.text.setWordWrap(True)
        self.text.setMinimumHeight(64)
        self.text.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.text.setStyleSheet(f"color: {theme.SUBDUED}; font-size: 14px;")
        self.body.addWidget(self.text)
        self.dots = QLabel()
        self.dots.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.body.addWidget(self.dots)

        row = QHBoxLayout()
        self.body.addLayout(row)
        self.again = QCheckBox("Don't show this again")
        self.again.setChecked(True)
        self.again.setStyleSheet("QCheckBox { color: #b3b3b3; font-size: 13px; }")
        row.addWidget(self.again)
        self.again.setVisible(show_again_box)           # only once it has a parent (never its own window)
        row.addStretch()
        pill = ("QPushButton { color: white; background: transparent; border: 1px solid #7c7c7c; border-radius: 16px;"
                " padding: 6px 18px; font-weight: 700; } QPushButton:hover { border-color: white; }")
        green = ("QPushButton { color: black; background: #1ed760; border: none; border-radius: 16px;"
                 " padding: 6px 20px; font-weight: 700; } QPushButton:hover { background: #3be477; }")
        self.skip = QPushButton("Skip")
        self.back = QPushButton("Back")
        self.next = QPushButton("Next")
        for b, style in ((self.skip, pill), (self.back, pill), (self.next, green)):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(style)
            row.addWidget(b)
        self.skip.clicked.connect(self.accept)
        self.back.clicked.connect(lambda: self.go(self.index - 1))
        self.next.clicked.connect(lambda: self.accept() if self.index >= len(self.pages) - 1 else self.go(self.index + 1))
        self.finished.connect(lambda _r: self.stop_video())
        QApplication.instance().applicationStateChanged.connect(self._app_state)
        self.go(0)
        self.set_mode("video" if self.player is not None else "steps")

    # --- the video ----------------------------------------------------------------------------------------------
    def _make_video_page(self):
        path = video_path()
        try:
            from PyQt6.QtMultimedia import QMediaPlayer, QAudioOutput
            from PyQt6.QtMultimediaWidgets import QVideoWidget
        except ImportError:
            return None, None
        if not path:
            return None, None
        page = QWidget()
        from PyQt6.QtWidgets import QVBoxLayout
        v = QVBoxLayout(page)
        v.setContentsMargins(0, 0, 0, 0)
        v.setSpacing(6)
        screen = QVideoWidget()
        screen.setStyleSheet("background: black;")
        v.addWidget(screen, 1)
        player = QMediaPlayer(self)
        self.audio = QAudioOutput(self)
        self.audio.setVolume(0.7)
        player.setAudioOutput(self.audio)
        player.setVideoOutput(screen)
        player.setSource(QUrl.fromLocalFile(path))
        controls = QHBoxLayout()
        self.play_btn = QPushButton("⏸")
        self.play_btn.setToolTip("Play / pause (Space)")
        self.play_btn.setFixedSize(34, 34)
        self.play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_btn.setStyleSheet("QPushButton { color: black; background: white; border: none; border-radius: 17px;"
                                    " font-size: 14px; font-weight: 800; }")
        self.play_btn.clicked.connect(self.toggle_video)
        controls.addWidget(self.play_btn)
        self.seek = QSlider(Qt.Orientation.Horizontal)
        self.seek.setRange(0, 0)
        self.seek.sliderMoved.connect(player.setPosition)
        player.durationChanged.connect(lambda d: self.seek.setRange(0, int(d)))
        player.positionChanged.connect(lambda p: self.seek.isSliderDown() or self.seek.setValue(int(p)))
        player.playbackStateChanged.connect(self._video_state)
        controls.addWidget(self.seek, 1)
        vol_icon = QLabel("🔊")
        vol_icon.setStyleSheet(f"color: {theme.SUBDUED};")
        controls.addWidget(vol_icon)
        self.volume = QSlider(Qt.Orientation.Horizontal)
        self.volume.setRange(0, 100)
        self.volume.setValue(70)
        self.volume.setFixedWidth(100)
        self.volume.setToolTip("Video volume")
        self.volume.valueChanged.connect(lambda x: self.audio.setVolume(x / 100))
        controls.addWidget(self.volume)
        v.addLayout(controls)
        return page, player

    def set_mode(self, mode):
        video = mode == "video" and self.player is not None
        self.mode = "video" if video else "steps"
        self.watch_btn.setChecked(video)
        self.steps_btn.setChecked(not video)
        self.watch_btn.setVisible(self.player is not None)
        self.steps_btn.setVisible(self.player is not None)
        self.stack.setCurrentWidget(self.video_page if video else self.picture)
        for w in (self.title, self.text, self.dots, self.back):
            w.setVisible(not video)
        if video:
            self.title.setText("")
            self.skip.setVisible(False)
            self.next.setText("Close")
            self.next.clicked.disconnect()
            self.next.clicked.connect(self.accept)
            self._pause_music()
            self.player.play()
        else:
            self.stop_video(rewind=False)
            try:
                self.next.clicked.disconnect()
            except TypeError:
                pass
            self.next.clicked.connect(lambda: self.accept() if self.index >= len(self.pages) - 1 else self.go(self.index + 1))
            self.go(self.index)

    def _pause_music(self):
        """Your music pauses while the video plays, so the two don't play over each other."""
        try:
            import vlc
            if self.win is not None and self.win.player.get_state() == vlc.State.Playing:
                self.win.play_pause_song()
        except Exception:
            pass

    def toggle_video(self):
        if self.player is None:
            return
        from PyQt6.QtMultimedia import QMediaPlayer
        if self.player.playbackState() == QMediaPlayer.PlaybackState.PlayingState:
            self.player.pause()
        else:
            self._pause_music()
            self.player.play()

    def _video_state(self, state):
        from PyQt6.QtMultimedia import QMediaPlayer
        self.play_btn.setText("⏸" if state == QMediaPlayer.PlaybackState.PlayingState else "▶")

    def stop_video(self, rewind=True):
        if self.player is not None:
            self.player.pause()
            if rewind:
                self.player.stop()

    def _app_state(self, state):
        """Leaving the app (another window, minimised) pauses the video."""
        if state != Qt.ApplicationState.ApplicationActive and self.player is not None:
            self.player.pause()

    def hideEvent(self, e):
        self.stop_video(rewind=False)
        super().hideEvent(e)

    def _fade_in(self):
        """A short fade as the page changes, so Next and Back feel smooth."""
        from PyQt6.QtCore import QPropertyAnimation, QEasingCurve
        from PyQt6.QtWidgets import QGraphicsOpacityEffect
        for w in (self.picture, self.title, self.text):
            eff = QGraphicsOpacityEffect(w)
            w.setGraphicsEffect(eff)
            a = QPropertyAnimation(eff, b"opacity", w)
            a.setDuration(220)
            a.setStartValue(0.0)
            a.setEndValue(1.0)
            a.setEasingCurve(QEasingCurve.Type.OutCubic)
            a.finished.connect(lambda w=w: w.setGraphicsEffect(None))
            a.start(QPropertyAnimation.DeletionPolicy.DeleteWhenStopped)

    def go(self, i):
        if getattr(self, "mode", "") == "video":
            return
        before = getattr(self, "index", 0)
        self.index = max(0, min(i, len(self.pages) - 1))
        if self.index != before:
            self._fade_in()
        name, title, text = self.pages[self.index]
        pm = QPixmap(os.path.join(HERE, name))
        if pm.isNull():
            self.picture.setText("")
        else:
            ratio = self.devicePixelRatioF() or 1.0
            pm = pm.scaled(int(664 * ratio), int(400 * ratio), Qt.AspectRatioMode.KeepAspectRatio,
                           Qt.TransformationMode.SmoothTransformation)
            pm.setDevicePixelRatio(ratio)
            self.picture.setPixmap(pm)
        self.title.setText(title)
        self.text.setText(text)
        self.dots.setText(" ".join("●" if k == self.index else "○" for k in range(len(self.pages))))
        self.dots.setStyleSheet("color: #b3b3b3; font-size: 10px; letter-spacing: 2px;")
        last = self.index == len(self.pages) - 1
        self.back.setEnabled(self.index > 0)
        self.skip.setVisible(not last)
        self.next.setText("Start listening" if last else "Next")

    def keyPressEvent(self, e):
        if getattr(self, "mode", "") == "video":
            if e.key() == Qt.Key.Key_Space:
                self.toggle_video()
                return
            super().keyPressEvent(e)
            return
        if e.key() in (Qt.Key.Key_Right, Qt.Key.Key_PageDown):
            self.go(self.index + 1)
            return
        if e.key() in (Qt.Key.Key_Left, Qt.Key.Key_PageUp):
            self.go(self.index - 1)
            return
        super().keyPressEvent(e)

    def done_with_tour(self):
        return self.again.isChecked() or not self.again.isVisible()

