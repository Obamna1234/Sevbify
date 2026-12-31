import html as _html
from core.online import net as net_links
import os
import sys
import time
import vlc
from PyQt6.QtWidgets import (
    QMainWindow, QWidget, QHBoxLayout, QVBoxLayout, QStackedWidget,
    QLabel, QScrollArea, QPushButton, QFrame, QGridLayout,
    QDialog, QLineEdit, QListWidget, QAbstractItemView,
    QDialogButtonBox, QMessageBox, QSlider, QMenu, QInputDialog, QFileDialog, QSizePolicy, QApplication
)
from PyQt6.QtGui import QPixmap, QIcon, QPainter, QBrush, QPolygon, QColor, QKeySequence, QShortcut, QDesktopServices
from PyQt6.QtCore import Qt, QSize, QTimer, pyqtSignal, QPoint, QThread, QEvent, QUrl, QFileSystemWatcher, QRectF

from .top_bar import TopBar
from .library_panel import LibraryPanel, rounded, with_ring, origin_colour
from .cards import Card, QuickTile
from . import theme
from .track_table import TrackTable
from .click_slider import ClickSlider
from .queue_panel import QueuePanel
from .now_playing_panel import NowPlayingPanel, dominant_colour
from . import icons
from core.paths import (  # noqa: F401  (re-exported for older code/tests)
    PROJECT_ROOT, PLACEHOLDER_IMAGE, AUDIO_FOLDER, ALBUM_CACHE, ASSETS_FOLDER, normalise_path
)
from core.models import (  # noqa: F401
    Song, Playlist, SUPPORTED_EXTENSIONS, sanitize_filename, format_time, format_total, remember_details
)
from core import paths as core_paths
from core import playlist_order
from core.library import scan_folders
from core.storage import Storage, StoredPlaylist
from core.play_queue import PlayQueue
from core.canvas import find_canvas
from core.online.net import NetClient, OfflineError, OnlineDisabled
from core.online.providers import OnlineMusic
from core.online.models import OnlineTrack, build_match_index, find_local_match
from core.online.remote_song import RemoteSong
from .async_tasks import run_async
from .settings_page import SettingsPage
from .shows_controller import ShowsMixin, item_key
from .download_manager import DownloadManager
from core import downloader, streamer, playlist_files
from core.activity_log import log as alog
from core.platform_fixes import reveal_in_file_manager

# How long (ms) a track may sit in "opening/buffering" before we give up on it.
OPEN_TIMEOUT_MS = 10000
# Pressing "previous" more than this far into a track restarts it instead
# (same behaviour as Spotify).
PREV_RESTART_THRESHOLD_MS = 3000
HOME_TILE_WIDTH = 170   # cover is 140 px; the extra room fits titles and artist names

# Spotify-style slider: thin grey track, white fill; green fill + white knob on hover.
SLIDER_STYLE = (
    "QSlider { min-height: 16px; }"
    "QSlider::groove:horizontal { border: none; height: 4px; background: #4d4d4d; border-radius: 2px; }"
    "QSlider::sub-page:horizontal { background: #ffffff; border-radius: 2px; }"
    "QSlider::sub-page:horizontal:hover { background: #1ed760; }"
    "QSlider::handle:horizontal { background: transparent; border: none; width: 12px; height: 12px;"
    " margin: -4px 0; border-radius: 6px; }"
    "QSlider::handle:horizontal:hover { background: #ffffff; }")

from .menu_style import STYLE as MENU_STYLE  # Spotify-style menus (ui/menu_style.py)
PILL_BUTTON = ("QPushButton { color: white; background: transparent; border: 1px solid #727272; "
               "padding: 6px 16px; border-radius: 16px; font-weight: bold; } "
               "QPushButton:hover { border-color: white; }")
GREEN_BUTTON = ("QPushButton { color: black; background: #1db954; padding: 8px 16px; border: none; "
                "border-radius: 18px; font-weight: bold; } QPushButton:hover { background: #1ed760; }")


def load_pixmap(path: str) -> QPixmap:
    """Load an image, falling back to the placeholder if it is missing/corrupt."""
    pixmap = QPixmap(path) if path and os.path.exists(path) else QPixmap()
    if pixmap.isNull():
        pixmap = QPixmap(PLACEHOLDER_IMAGE)
    if pixmap.isNull():
        # Even the placeholder is missing: use a plain dark square.
        pixmap = QPixmap(300, 300)
        pixmap.fill(QColor("#282828"))
    return pixmap


_thumb_cache = {}


def cover_thumb(path: str, size: int) -> QPixmap:
    """Cover art scaled down once and cached (cards and tiles never need full size)."""
    key = (path, size)
    pm = _thumb_cache.get(key)
    if pm is None:
        pm = load_pixmap(path).scaled(size * 2, size * 2, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                      Qt.TransformationMode.SmoothTransformation)
        if len(_thumb_cache) > 1500:
            _thumb_cache.clear()
        _thumb_cache[key] = pm
    return pm


HOME_SONGS_LIMIT = 30   # Home shows a taste; Your Songs (left panel) lists everything


def draw_play_button(button_size: int = 48) -> QPixmap:
    pixmap = QPixmap(button_size, button_size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setBrush(QBrush(QColor(30, 215, 96)))
    painter.setPen(Qt.PenStyle.NoPen)
    painter.drawEllipse(0, 0, button_size, button_size)
    painter.setBrush(QBrush(Qt.GlobalColor.black))
    cx, cy = button_size // 2, button_size // 2
    s = button_size / 48
    points = QPolygon([QPoint(int(cx - 6 * s), int(cy - 10 * s)),
                       QPoint(int(cx - 6 * s), int(cy + 10 * s)),
                       QPoint(int(cx + 10 * s), cy)])
    painter.drawPolygon(points)
    painter.end()
    return pixmap


def _alive(widget):
    """False once Qt has deleted the widget (a late reply for a row that's gone)."""
    try:
        from PyQt6 import sip
        return not sip.isdeleted(widget)
    except Exception:
        return True


class ScanThread(QThread):
    """Scans music folders in the background so the window never freezes."""
    scanned = pyqtSignal(list, list)  # songs, problems

    def __init__(self, folders, parent=None, skip=()):
        super().__init__(parent)
        self.folders = list(folders)
        self.skip = list(skip)
        self._stop = False

    def stop(self):
        self._stop = True

    def run(self):
        songs, problems = scan_folders(self.folders, should_stop=lambda: self._stop, skip=self.skip)
        if not self._stop:
            self.scanned.emit(songs, problems)


class HoverableSongTile(QWidget):
    play_clicked = pyqtSignal(object)
    context_requested = pyqtSignal(object, object)  # song, global pos

    def __init__(self, song: Song, size: int):
        super().__init__()
        self.song = song
        self.size = size

        layout = QVBoxLayout()
        layout.setSpacing(8)
        layout.setContentsMargins(0, 0, 0, 0)
        self.setLayout(layout)

        self.container = QFrame()
        self.container.setFixedSize(size, size)
        self.container.setStyleSheet("QFrame { border-radius: 8px; background: #181818; }")

        self.image_label = QLabel(self.container)
        self.image_label.setGeometry(0, 0, size, size)
        pixmap = load_pixmap(song.album_cover_path).scaled(size, size, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
        self.image_label.setPixmap(pixmap)
        self.image_label.setStyleSheet("border-radius: 8px;")

        self.overlay = QLabel(self.container)
        self.overlay.setGeometry(0, 0, size, size)
        self.overlay.setStyleSheet("background-color: rgba(0, 0, 0, 100); border-radius: 8px;")
        self.overlay.hide()

        self.play_button = QLabel(self.container)
        button_size = 48
        self.play_button.setGeometry(size - button_size - 8, size - button_size - 8, button_size, button_size)
        self.play_button.hide()
        self.update_play_button()

        layout.addWidget(self.container, alignment=Qt.AlignmentFlag.AlignCenter)

        title = QLabel(song.title[:30] + "..." if len(song.title) > 30 else song.title)
        title.setStyleSheet("color: white; font-weight: 600; font-size: 12pt;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        title.setWordWrap(True)
        layout.addWidget(title)

        artist = QLabel(song.artist)
        artist.setStyleSheet("color: #b3b3b3; font-size: 10pt;")
        artist.setAlignment(Qt.AlignmentFlag.AlignCenter)
        artist.setText(artist.fontMetrics().elidedText(song.artist, Qt.TextElideMode.ElideRight, HOME_TILE_WIDTH - 6))
        layout.addWidget(artist)

        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setToolTip(f"{song.title} — {song.artist}\nClick to play · Right-click for more options")

    def update_play_button(self):
        self.play_button.setPixmap(draw_play_button(48))

    def enterEvent(self, event):
        self.container.setStyleSheet("QFrame { border-radius: 8px; background: #282828; }")
        self.overlay.show()
        self.play_button.show()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.container.setStyleSheet("QFrame { border-radius: 8px; background: #181818; }")
        self.overlay.hide()
        self.play_button.hide()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        left = event.button() == Qt.MouseButton.LeftButton
        super().mousePressEvent(event)        # first: the click may rebuild the page and delete this card
        if left:
            self.play_clicked.emit(self.song)

    def contextMenuEvent(self, event):
        self.context_requested.emit(self.song, event.globalPos())


class HoverablePlaylistTile(QWidget):
    play_clicked = pyqtSignal(object)   # green play button: play the playlist
    open_clicked = pyqtSignal(object)   # anywhere else: open the playlist page

    def __init__(self, playlist, size: int):
        super().__init__()
        self.playlist = playlist
        self.size = size

        layout = QVBoxLayout()
        layout.setSpacing(6)
        self.setLayout(layout)

        self.container = QFrame()
        self.container.setFixedSize(size, size)
        self.container.setStyleSheet("QFrame { border-radius: 8px; background: #181818; }")

        self.image_label = QLabel(self.container)
        self.image_label.setGeometry(0, 0, size, size)
        pixmap = load_pixmap(playlist.cover_path).scaled(size, size, Qt.AspectRatioMode.KeepAspectRatioByExpanding, Qt.TransformationMode.SmoothTransformation)
        self.image_label.setPixmap(pixmap)
        self.image_label.setStyleSheet("border-radius: 8px;")

        self.overlay = QLabel(self.container)
        self.overlay.setGeometry(0, 0, size, size)
        self.overlay.setStyleSheet("background-color: rgba(0, 0, 0, 100); border-radius: 8px;")
        self.overlay.hide()

        self.play_button = QLabel(self.container)
        button_size = 48
        self.play_button.setGeometry(size - button_size - 8, size - button_size - 8, button_size, button_size)
        self.play_button.hide()
        self.update_play_button()

        layout.addWidget(self.container, alignment=Qt.AlignmentFlag.AlignCenter)

        title = QLabel(playlist.name)
        title.setStyleSheet("color: white; font-weight: 600; font-size: 11pt;")
        title.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(title)

        count = QLabel(f"{len(playlist.songs)} songs")
        count.setStyleSheet("color: #b3b3b3; font-size: 9pt;")
        count.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(count)

        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def update_play_button(self):
        self.play_button.setPixmap(draw_play_button(48))

    def enterEvent(self, event):
        self.container.setStyleSheet("QFrame { border-radius: 8px; background: #282828; }")
        self.overlay.show()
        self.play_button.show()
        super().enterEvent(event)

    def leaveEvent(self, event):
        self.container.setStyleSheet("QFrame { border-radius: 8px; background: #181818; }")
        self.overlay.hide()
        self.play_button.hide()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        left = event.button() == Qt.MouseButton.LeftButton
        on_play = left and self.play_button.geometry().contains(
            self.container.mapFrom(self, event.position().toPoint()))
        super().mousePressEvent(event)        # first: the click may rebuild the page and delete this card
        if on_play:
            self.play_clicked.emit(self.playlist)
        elif left:
            self.open_clicked.emit(self.playlist)


class MainWindow(ShowsMixin, QMainWindow):
    library_loaded = pyqtSignal()

    def __init__(self, audio_folder: str = None, vlc_args=(), data_dir: str = None):
        """
        audio_folder: scan only this folder for this session (used by tests).
                      Normally the folders saved in the user's settings are used.
        data_dir:     where library.json is saved (default: %APPDATA%).
        """
        super().__init__()
        self.setWindowTitle("Sevbify")
        self.setGeometry(80, 60, 1360, 860)
        self.setMinimumSize(960, 600)
        theme.load_fonts()
        from PyQt6.QtWidgets import QApplication
        theme.apply_dark_palette(QApplication.instance())
        self.setStyleSheet(theme.base_stylesheet())

        # --- Saved user data ---------------------------------------------
        self.storage = Storage(data_dir)
        # SoundCloud songs you imported play from their own page: the list of those pages is kept with your data.
        streamer.set_allowed_store(os.path.join(self.storage.data_dir, "soundcloud_pages.json"))
        from core import activity_log as _alog
        _alog.start(self.storage.data_dir)
        self.user_data = self.storage.load()
        from core import i18n
        i18n.set_language(self.user_data.language)       # before any screen is built
        if i18n.is_rtl():
            QApplication.setLayoutDirection(Qt.LayoutDirection.RightToLeft)

        # Audio only: VLC never opens a video window (canvas loops use Qt's own video player).
        # Settings → Mono audio: VLC's own stereo mode 7 (both ears get the average; applies after a restart).
        # (Volume levelling is core/loudness.py: VLC ignores --audio-filter when it's used as a library.)
        extra = ["--stereo-mode=7"] if self.user_data.mono else []
        if os.environ.get("SEVBIFY_VLC_DEBUG"):
            extra.append("--verbose=2")          # VLC explains what it's doing (used by the automatic build)
        else:
            extra.append("--quiet")              # VLC prints nothing (no song addresses in logs)
        self.vlc_instance = vlc.Instance("--no-video", *extra, *vlc_args)
        if self.vlc_instance is None:
            raise RuntimeError(
                "libVLC could not be initialised. Make sure the 64-bit VLC media "
                "player is installed (https://www.videolan.org/vlc/)."
            )
        # SafePlayer: stop() can't freeze the window when a web stream has stalled (it switches to a fresh player).
        from ui.safe_player import SafePlayer
        self.player = SafePlayer(self.vlc_instance.media_player_new, self._prepare_player,
                                 lambda text: alog("player", text))
        # A second player for crossfading: the next song starts on it while the current one fades out
        # (Settings → Fade between songs). self.player is always the song you hear "now".
        self._spare_player = SafePlayer(self.vlc_instance.media_player_new, self._prepare_player,
                                        lambda text: alog("player", text))
        if getattr(self.user_data, "audio_device", ""):        # Connect: the output you picked last time
            for _p in (self.player, self._spare_player):
                try:
                    _p.audio_output_device_set(None, self.user_data.audio_device)
                except Exception:
                    pass
        self._zoom_at_start = self.user_data.zoom          # the zoom Sevbify is drawn at in this run
        self._xf = None                    # crossfade in progress: dict(out=player, start=time, ms=length)
        self._xf_timer = QTimer(self)
        self._xf_timer.setInterval(30)
        self._xf_timer.timeout.connect(self._crossfade_step)
        self.private_session = False
        self._quitting = False
        self._eq = None
        self._apply_equalizer()
        RemoteSong.stream_full = True                # always full songs; previews only via the song menu
        if audio_folder is not None:
            self.user_data.music_folders = [str(audio_folder)]
        self._save_timer = QTimer(self)
        self._save_timer.setSingleShot(True)
        self._save_timer.timeout.connect(self.save_now)

        # --- Online features (all optional; see Settings) -------------------
        self.net = NetClient(os.path.join(self.storage.data_dir, "cache"),
                             enabled=lambda: self.user_data.online_enabled)
        self.online = OnlineMusic(self.net, self.user_data.lastfm_api_key)

        # --- Library ------------------------------------------------------
        self.songs = []
        self.playlists = []
        self.library_ready = False
        self._scan_thread = None
        self._rescan_pending = False
        self._reported_problems = set()
        self.open_playlist = None   # playlist shown on the playlist page
        self.slider_being_moved = False

        # --- Playback state (single source of truth) ---------------------
        # PlayQueue (core/play_queue.py) decides what plays next: the context
        # (library, playlist, search results, radio), "Add to queue" songs,
        # shuffle, repeat and recently played.
        self.pq = PlayQueue()
        from core.hidden import Hidden
        self.hidden = Hidden(self.user_data)          # Hide song / Don't play this artist (core/hidden.py)
        self.pq.is_hidden = self.hidden.is_hidden
        self.pq.shuffle = self.user_data.shuffle
        self.pq.repeat = self.user_data.repeat
        self.current_song = None
        self.is_playing = False
        self._track_handled = True      # end/error of current track already processed?
        self._reached_playing = False   # did the current track ever actually start?
        self._seen_length = 0           # longest length VLC reported for it (a broken file stays 0)
        self._open_elapsed_ms = 0       # time spent waiting for the track to start
        self._consecutive_failures = 0  # stops endless skipping if every file is bad

        self._sleep_timer = QTimer(self)
        self._sleep_timer.setSingleShot(True)
        self._sleep_timer.timeout.connect(lambda: self._sleep_now())
        self._sleep_at_track_end = False

        self.timer = QTimer(self)
        self.timer.timeout.connect(self.update_progress)
        self.timer.start(100)

        # --- Layout (Spotify): black window, top bar, three rounded panels, player bar
        central = QWidget()
        central.setObjectName("central")
        central.setStyleSheet(f"#central {{ background: {theme.BLACK}; }}")
        self.setCentralWidget(central)
        self.main_layout = QVBoxLayout(central)
        self.main_layout.setContentsMargins(8, 0, 8, 0)
        self.main_layout.setSpacing(0)

        self.top_bar = TopBar()
        self.top_bar.home_clicked.connect(self.show_home)
        self.top_bar.back_clicked.connect(self.go_back)
        self.top_bar.forward_clicked.connect(self.go_forward)
        self.top_bar.settings_clicked.connect(self.open_settings)
        self.top_bar.whats_new_clicked.connect(self.show_whats_new)
        self.top_bar.search_activated.connect(lambda: self.show_search(select=False))
        self.top_bar.browse_clicked.connect(self.show_browse)
        self.top_bar.downloads_clicked.connect(self._show_downloads_menu)
        self.top_bar.menu_clicked.connect(self._show_app_menu)
        self.top_bar.online_toggled.connect(lambda: self.set_online(not self.online_enabled))
        from . import track_table as _tt
        _tt.is_saved, _tt.save_clicked_handler = self.is_saved, self._saved_mark_clicked
        from . import smooth_scroll
        smooth_scroll.install()                      # Spotify-like gliding mouse-wheel scrolling everywhere
        self.top_bar.private_toggled.connect(lambda: self.apply_settings({"private_session": not self.private_session}))
        self.main_layout.addWidget(self.top_bar)
        # Windows: Sevbify's own dark top bar is the title bar, like Spotify (ui/window_frame.py)
        from . import window_frame
        window_frame.install(self, self.top_bar)
        self.sidebar = self.top_bar        # older code/tests: .online_label, .set_online_state
        self._history, self._history_pos, self._replaying = [], -1, False

        self.top_layout = QHBoxLayout()
        self.top_layout.setSpacing(theme.GAP)
        self.main_layout.addLayout(self.top_layout, 1)

        self.library_panel = LibraryPanel(cover_thumb)
        self.library_panel.show_origin = bool(getattr(self.user_data, "show_playlist_origin", False))
        self.library_panel.create_clicked.connect(self.new_playlist)
        self.library_panel.create_folder_clicked.connect(self.create_folder)
        self.library_panel.import_clicked.connect(self.import_playlist_dialog)
        self.library_panel.folder_menu.connect(self._folder_context_menu)
        self.library_panel.open_album.connect(self.show_album)
        self.library_panel.play_album.connect(lambda a: self.play_collection(a["title"], self.album_songs(a)))
        self.library_panel.open_artist.connect(self.show_artist)
        self.library_panel.open_show.connect(self.open_library_show)
        self.library_panel.play_artist.connect(lambda a: self.play_collection(a["name"], self.artist_songs(a)))
        self.library_panel.view_changed.connect(self._library_view_changed)
        self.library_panel.expand_changed.connect(self._library_expanded)
        self.library_panel.set_view_options(self.user_data.library_sort, self.user_data.library_view,
                                            self.user_data.library_collapsed, emit=False)
        self.library_panel.open_all_songs.connect(self.show_library)
        self.library_panel.open_saved.connect(self.show_saved)
        self.library_panel.open_playlist.connect(self.show_playlist)
        self.library_panel.play_playlist.connect(self.play_playlist)
        self.library_panel.playlist_menu.connect(self._playlist_context_menu)
        self.library_panel.playlists_menu.connect(lambda pls, pos: self.build_playlists_menu(pls).exec(pos))
        self.library_panel.songs_dropped.connect(lambda pl, songs: self.add_to_playlist(pl, songs))
        self.library_panel.files_dropped.connect(lambda pl, paths: self.add_files_to_playlist(pl, paths))
        self.library_panel.new_from_files.connect(self.playlists_from_dropped)
        self.top_layout.addWidget(self.library_panel)

        self.center_panel = QFrame()
        self.center_panel.setObjectName("centerPanel")
        self.center_panel.setStyleSheet(theme.panel_style("centerPanel"))
        cl = QVBoxLayout(self.center_panel)
        cl.setContentsMargins(0, 0, 0, 0)
        self.stack = QStackedWidget()
        self.stack.setObjectName("pages")
        self.stack.setStyleSheet(f"#pages {{ background: transparent; }}")
        cl.addWidget(self.stack)
        self.top_layout.addWidget(self.center_panel, 1)

        # Right-hand panel (Queue / Now playing), hidden until toggled.
        self.right_panel = QStackedWidget()
        self.right_panel.setObjectName("rightPanel")
        self.right_panel.setStyleSheet(f"#rightPanel {{ background: {theme.PANEL}; border-radius: {theme.RADIUS}px; }}")
        self.right_panel.setFixedWidth(self.user_data.right_panel_width)
        self.queue_panel = QueuePanel(load_pixmap)
        self.queue_panel.close_requested.connect(lambda: self.set_right_panel(""))
        self.queue_panel.play_upcoming.connect(self._play_upcoming)
        self.queue_panel.play_recent.connect(lambda s: self.play_song(s, queue=list(self.pq.recent), source="Recently played"))
        self.queue_panel.remove_from_queue.connect(self._remove_from_user_queue)
        self.queue_panel.clear_user_queue.connect(self._clear_user_queue)
        self.queue_panel.save_as_playlist.connect(self.save_queue_as_playlist)
        self.right_panel.addWidget(self.queue_panel)
        self.now_playing_panel = NowPlayingPanel(load_pixmap)
        self.now_playing_panel.close_requested.connect(lambda: self.set_right_panel(""))
        self.now_playing_panel.expand_requested.connect(self.open_expanded_view)
        self.right_panel.addWidget(self.now_playing_panel)
        from .expanded_view import ExpandedView
        self.expanded_view = ExpandedView()                  # Spotify's expanded Now playing view (hidden until opened)
        self.expanded_view.hide()
        self.expanded_view.collapse_requested.connect(self.close_expanded_view)
        self.expanded_view.full_screen_requested.connect(lambda: (self.close_expanded_view(), self.open_full_screen()))
        self.expanded_view.lyrics_requested.connect(lambda: (self.close_expanded_view(), self.lyrics_btn.click()))
        self.expanded_view.menu_requested.connect(self._expanded_menu)
        self.expanded_view.artist_requested.connect(lambda name: (self.close_expanded_view(), self.go_to_artist(name)))
        self.expanded_view.mode_changed.connect(lambda m: setattr(self.user_data, "expanded_mode", m))
        self.top_layout.addWidget(self.expanded_view, 1)
        self._artist_cards = {}          # artist name -> card dict (this session)
        self._online_hooks = [self._refresh_artist_card]

        # --- Downloads (SEVBY engine, in the background) ------------------
        self.downloads = DownloadManager(self)
        self.downloads.server_for = self._server_for_track
        self.downloads.quality = self.user_data.download_quality
        self._downloaded_paths = {}      # song key -> file the download manager saved
        self._downloads_refresh = QTimer(self)
        self._downloads_refresh.setSingleShot(True)
        self._downloads_refresh.timeout.connect(self._refresh_download_views)
        self._download_rescan = QTimer(self)
        self._download_rescan.setSingleShot(True)
        self._download_rescan.timeout.connect(self.rescan_library)
        self.downloads.changed.connect(lambda: self._downloads_refresh.start(150))
        self.downloads.song_done.connect(self._on_song_downloaded)
        self.downloads.run_finished.connect(self._on_downloads_finished)
        self.downloads.problem.connect(lambda text: self.show_status("⚠ Can't download: " + text, 15000))
        downloader.ALLOW_BROWSER_COOKIES = self.user_data.use_browser_cookies
        self._playlist_files_timer = QTimer(self)
        self._playlist_files_timer.setSingleShot(True)
        self._playlist_files_timer.timeout.connect(self.write_playlist_files)
        self.right_panel.hide()
        self.top_layout.addWidget(self.right_panel)
        from .widgets import PanelResizeHandle
        # Floats over the gap left of the panel (so the gap stays the same size); follows the panel around.
        self.right_handle = PanelResizeHandle(self.right_panel, 300, 720, self._right_panel_resized,
                                              room=self._right_panel_room)
        self.right_handle.hide()

        self.home_page = QWidget()
        self.search_page = QWidget()
        self.library_page = QWidget()
        self.playlists_page = QWidget()
        self.playlist_page = QWidget()
        self.saved_page = QWidget()
        self.radio_page = QWidget()
        self.collection_page = QWidget()
        from core.audio_settings import spotify_presets
        self.settings_page = SettingsPage(spotify_presets())
        self.settings_page.changed.connect(self.apply_settings)
        self.settings_page.zoom_live = self._zoom_live
        self.settings_page.eq_preview.connect(self._preview_equalizer)
        self.settings_page.add_folder_requested.connect(lambda: (self._choose_music_folder(), self.open_settings()))
        self.settings_page.remove_folder_requested.connect(lambda f: (self.remove_music_folder(f), self.open_settings()))
        self.settings_page.restart_requested.connect(self.restart_app)
        self.settings_page.data_folder_change_requested.connect(self.change_data_folder)
        self.settings_page.old_data_remove_requested.connect(self.remove_old_data_copy)
        self.settings_page.tour_requested.connect(lambda: self.show_feature_tour(again=True))
        self.settings_page.clear_cache_requested.connect(lambda: (self.net.clear_cache(), self._refresh_storage_sizes()))
        self.settings_page.open_folder_requested.connect(
            lambda _w: QDesktopServices.openUrl(QUrl.fromLocalFile(self.download_folder())))
        self.settings_page.shortcuts_requested.connect(self._make_shortcuts)
        self.settings_page.profile_export_requested.connect(self.export_profile)
        self.settings_page.profile_import_requested.connect(self.import_profile)
        self.settings_page.import_requested.connect(self.import_playlist_dialog)
        self.settings_page.server_add_requested.connect(self.add_music_server)
        self.settings_page.server_refresh_requested.connect(
            lambda i: [self.refresh_music_server(s) for s in self.music_servers() if s["id"] == i])
        self.settings_page.server_remove_requested.connect(self.remove_music_server)
        from .phone_link import PhoneLink
        self.phone_link = PhoneLink(self)
        self.settings_page.pair_requested.connect(self.phone_link.open_pairing)
        self.settings_page.phone_remove_requested.connect(self.phone_link.forget)
        self.phone_link.phones_changed.connect(
            lambda: self.stack.currentWidget() is self.settings_page and self.open_settings())
        QTimer.singleShot(1500, lambda: not getattr(self, "_shut_down", False) and self.phone_link.start_if_paired())
        self.settings_page.check_updates_requested.connect(lambda: self.check_for_updates(manual=True))
        self.settings_page.go_back_requested.connect(self.go_back_to_previous_version)
        self.settings_page.clear_canvas_requested.connect(self.clear_canvas_storage)
        self.settings_page.hidden_changed.connect(
            lambda kind, key, on: (self.set_hidden(kind, key, on), on is None and self.open_settings()))
        self.settings_page.update_ytdlp_requested.connect(self.update_ytdlp)
        self.settings_page.reset_requested.connect(self.reset_settings)
        self.stack.addWidget(self.settings_page)
        from .lyrics_page import LyricsPage
        self.lyrics_page = LyricsPage()
        self.lyrics_page.seek_requested.connect(lambda ms: self.player.set_time(int(ms)))
        self.stack.addWidget(self.lyrics_page)
        self._lyrics_key = None

        for page in [self.home_page, self.search_page, self.library_page, self.playlists_page,
                     self.playlist_page, self.saved_page, self.radio_page, self.collection_page]:
            page.setObjectName("page")
            page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            page.setStyleSheet("#page { background: transparent; }")
            self.stack.addWidget(page)

        self.setup_player_bar()
        self.setup_home_page()
        self.setup_search_page()
        self.setup_library_page()
        self.setup_playlists_page()
        self.setup_playlist_page()
        self.setup_saved_page()
        self.setup_radio_page()
        self.setup_collection_page()
        self.setup_shows()
        self.setup_shortcuts()
        for table in (self.pl_table, self.web_table, self.radio_table):
            table.download_state = self.downloads.state
        self.collection_table.download_state = self.downloads.state

        self.show_home()

        if self.user_data.load_warning:
            self.show_status("⚠ " + self.user_data.load_warning, 20000)

        self.set_right_panel(self.user_data.right_panel, save=False)
        from .connection import Connection
        self.connection = Connection(self)                    # knows when the computer loses or regains the internet
        self.connection.changed.connect(self._connection_changed)
        self._update_online_indicator()
        self.rescan_library()
        QTimer.singleShot(8000, self._auto_update_check)      # once a day, when online
        if getattr(self.user_data, "auto_update_check", True):    # the bell's dot (tests switch this off)
            QTimer.singleShot(20000, self.check_whats_new)

    # --- Compatibility: older code/tests use .queue / .queue_index -------
    @property
    def queue(self):
        return self.pq.items

    @queue.setter
    def queue(self, songs):
        self.pq.replace_items(songs)

    @property
    def queue_index(self):
        return self.pq.index

    @queue_index.setter
    def queue_index(self, value):
        self.pq.index = value

    @property
    def current_index(self):
        return self.queue_index

    # ==================================================================
    # Library scanning
    # ==================================================================
    def scan_audio_folder(self, folder):
        """Synchronous scan of one folder (kept for compatibility)."""
        songs, _ = scan_folders([folder], recursive=False)
        return songs

    def rescan_library(self):
        """Scan the music folders in the background, then refresh every page."""
        if self._scan_thread is not None and self._scan_thread.isRunning():
            self._rescan_pending = True
            return
        self.library_count_label.setText("Scanning your music…")
        self._scan_thread = ScanThread(self.active_music_folders(), self, skip=self.not_music_folders())
        self._scan_thread.scanned.connect(self._on_scan_finished)
        self._scan_thread.finished.connect(self._on_scan_thread_done)
        self._scan_thread.start()

    def _on_scan_thread_done(self):
        if self._rescan_pending:
            self._rescan_pending = False
            self.rescan_library()

    def _on_scan_finished(self, songs, problems):
        self.songs = songs
        self._saved_keys = None
        by_key = {s.key: s for s in songs}
        first_load = not self.library_ready

        if first_load:
            self._build_playlists_from_storage(by_key)
        else:
            # Point playlists at the freshly scanned Song objects (new metadata).
            for pl in self.playlists:
                pl.songs = [by_key.get(s.key, s) for s in pl.songs]

        if self._relink_missing(songs):
            self.schedule_save(3000)
        self.pq.rebind(by_key)
        if first_load:
            for path in reversed(self.user_data.recent):
                song = by_key.get(normalise_path(path))
                if song is not None:
                    self.pq.record_played(song)
        if self.current_song is not None:
            self.current_song = by_key.get(self.current_song.key, self.current_song)
        if not getattr(self, "_session_settled", False):
            self._restore_session(by_key)      # again after a later scan: the song may live in a folder scanned later

        self.library_ready = True
        filled = self._fill_pending_slots()
        self._watch_music_folders()
        self.refresh_home()
        self.refresh_library_page()
        self.refresh_search_results()
        self.display_playlists()
        if self.open_playlist is not None:
            self.refresh_playlist_page()
        self._refresh_now_playing()
        self._queue_changed()

        # Report each problem once per session (not on every rescan). A missing music folder is usually an old
        # location (moved drive, renamed folder); it can be removed with ✕ on the Your Songs page.
        new = [p for p in problems if p not in self._reported_problems]
        self._reported_problems.update(new)
        if new:
            text = new[0]
            if text.startswith("Folder not found"):
                text += " (remove it with ✕ on Your Songs if it's gone)"
            self.show_status("⚠ " + text + (f" (+{len(new) - 1} more)" if len(new) > 1 else ""), 10000)
        if filled:
            self._schedule_playlist_files()
            names = ", ".join(f"\"{t}\"" for t in filled[:3]) + (f" and {len(filled) - 3} more" if len(filled) > 3 else "")
            self.show_status(f"⬇ Now in your library: {names}", kind="info", timeout_ms=8000)
            self.save_now()
        if first_load and self.user_data.is_new:
            self.save_now()
        self.library_loaded.emit()

    def _build_playlists_from_storage(self, by_key):
        self.playlists = []
        if self.user_data.is_new:
            return          # first run: no playlists; people make their own
        for stored in self.user_data.playlists:
            pl = Playlist(stored.name, stored.folder, stored.created, stored.last_played)
            pl.custom_cover = stored.cover
            pl.origin = getattr(stored, "origin", "")
            pl.description = getattr(stored, "description", "")
            pl.pinned = bool(getattr(stored, "pinned", False))
            pl.cover_history = list(getattr(stored, "cover_history", []) or [])[:3]
            pl.source_link = getattr(stored, "source_link", "")
            pl.kind = getattr(stored, "kind", "")
            for entry in stored.tracks:
                if isinstance(entry, dict):
                    # A song added from Radio/Search that isn't downloaded yet.
                    pl.add_song(RemoteSong(OnlineTrack.from_dict(entry["pending"])))
                    continue
                key = normalise_path(entry)
                # Missing files are kept so nothing is lost if a drive is disconnected or a file was renamed; what
                # the song was comes from the details saved with the playlist (the file can't be read any more).
                song = by_key.get(key) or Song(entry)
                if not song.exists:
                    remember_details(song, self.user_data.song_info.get(entry))
                pl.add_song(song)
            # When each song was added (saved alongside the songs); none saved = from before times were kept.
            times = getattr(stored, "added", None)
            pl.added_known = isinstance(times, list) and len(times) == len(pl.songs)
            pl.added = {playlist_order.song_key(s): t for s, t in zip(pl.songs, times)} if pl.added_known else {}
            pl.generate_cover()
            self.playlists.append(pl)

    # ------------------------------------------------------------------
    def add_music_folder(self, folder: str) -> bool:
        folder = os.path.abspath(folder)
        if not os.path.isdir(folder):
            self.show_status(f"⚠ Folder not found: {folder}")
            return False
        existing = {normalise_path(f) for f in self.user_data.music_folders}
        if normalise_path(folder) in existing:
            self.show_status("That folder is already in your library.", kind="info")
            return False
        self.user_data.music_folders.append(folder)
        self.save_now()
        self.refresh_folder_list()
        self.rescan_library()
        self.show_status(f"Added {folder} — scanning…", kind="info")
        return True

    def remove_music_folder(self, folder: str):
        key = normalise_path(folder)
        self.user_data.music_folders = [f for f in self.user_data.music_folders if normalise_path(f) != key]
        self.save_now()
        self.refresh_folder_list()
        self.rescan_library()

    def _choose_music_folder(self):
        folder = QFileDialog.getExistingDirectory(self, "Add a music folder", os.path.expanduser("~"))
        if folder:
            self.add_music_folder(folder)

    # ==================================================================
    # Saving
    # ==================================================================
    def schedule_save(self, delay_ms: int = 600):
        self._save_timer.start(delay_ms)

    def save_now(self):
        self._save_timer.stop()
        if self.library_ready:
            self.user_data.playlists = [
                StoredPlaylist(p.name, [{"pending": s.track.to_dict()} if getattr(s, "is_remote", False)
                                        else s.file_path for s in p.songs], p.folder, p.created, p.last_played,
                               p.custom_cover, getattr(p, "origin", ""), getattr(p, "description", ""),
                               bool(getattr(p, "pinned", False)), list(getattr(p, "cover_history", []))[:3],
                               getattr(p, "source_link", ""), getattr(p, "kind", ""),
                               playlist_order.stamp_playlist(p))
                for p in self.playlists
            ]
            self.user_data.recent = [s.file_path for s in self.pq.recent if s.file_path]
            info = {}
            for p in self.playlists:
                for s in p.songs:
                    if getattr(s, "is_remote", False) or not s.file_path:
                        continue
                    if s.exists:
                        info[s.file_path] = {"title": s.title, "artist": s.artist, "album": s.album,
                                             "ms": int(s.duration or 0)}
                    elif s.file_path in self.user_data.song_info:
                        info[s.file_path] = self.user_data.song_info[s.file_path]
            self.user_data.song_info = info
        try:
            self.storage.save(self.user_data)
        except Exception as e:
            self.show_status(f"⚠ Could not save your library: {e}", 10000)

    # ==================================================================
    # Playlist operations (each one saves immediately)
    # ==================================================================
    # --- Liked Songs (Spotify's heart): a playlist that's always first in Your Library ------------------------
    LIKED_NAME = "Liked Songs"

    def liked_playlist(self, create=False):
        for pl in self.playlists:
            if getattr(pl, "origin", "") == "liked":
                return pl
        if not create:
            return None
        name, n = self.LIKED_NAME, 2
        while self._name_taken(name):                       # someone already has a playlist with that name
            name, n = f"{self.LIKED_NAME} {n}", n + 1
        pl = Playlist(name)
        pl.origin = "liked"
        pl.custom_cover = self._liked_cover()
        pl.generate_cover()
        self.playlists.append(pl)
        return pl

    def _liked_cover(self):
        """Spotify's Liked Songs picture: a purple-to-blue gradient with a white heart (made once, kept with your
        data)."""
        path = os.path.join(self.storage.data_dir, "covers", "liked_songs.png")
        if os.path.isfile(path):
            return path
        from PyQt6.QtGui import QImage, QLinearGradient
        os.makedirs(os.path.dirname(path), exist_ok=True)
        img = QImage(600, 600, QImage.Format.Format_ARGB32)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        g = QLinearGradient(0, 0, 600, 600)
        g.setColorAt(0.0, QColor("#450af5"))
        g.setColorAt(1.0, QColor("#c4efd9"))
        p.fillRect(0, 0, 600, 600, g)
        p.drawPixmap(180, 180, icons.heart("#ffffff", 240, filled=True).pixmap(240, 240))
        p.end()
        img.save(path, "PNG")
        return path

    def is_saved(self, song):
        """Spotify's green tick: the song is in Liked Songs or any of your playlists (the same song found online
        counts as the one in your playlist, and the other way round)."""
        keys = getattr(self, "_saved_keys", None)
        if keys is None:
            from core.online.models import match_key
            keys = set()
            for pl in self.playlists:
                for s in pl.songs:
                    keys.add(s.key)
                    if s.artist and s.title:
                        keys.add(match_key(s.artist, s.title))
            self._saved_keys = keys
        if song is None:
            return False
        if song.key in keys:
            return True
        from core.online.models import match_key
        return bool(song.artist and song.title) and match_key(song.artist, song.title) in keys

    def _saved_mark_clicked(self, song, saved, pos):
        """The tick / + next to a song's length, like Spotify: + saves it to Liked Songs; the tick opens the
        "Add to playlist" pop-up (Saved in / Recently updated, Cancel / Done)."""
        if not saved:
            self.toggle_like(song)
            return
        self.open_save_picker(song, pos)

    def open_save_picker(self, song, pos):
        from .save_picker import SavePicker
        liked = self.liked_playlist(create=True)
        ordered = [liked] + [p for p in self.playlists if p is not liked]

        def apply(add, remove):
            for pl in add:
                if pl is liked:
                    pl.songs.insert(0, song)
                else:
                    pl.add_song(song)
                pl.generate_cover()
            for pl in remove:
                pl.songs[:] = [s for s in pl.songs if s.key != song.key]
                pl.generate_cover()
            if add or remove:
                self._playlists_changed()
                self._update_like_button()
                parts = ([f"Added to {', '.join(p.name for p in add[:2])}" + (" and more" if len(add) > 2 else "")]
                         if add else []) + ([f"removed from {len(remove)}"] if remove else [])
                self.show_status(" · ".join(parts).capitalize(), kind="info", timeout_ms=3500)

        picker = SavePicker(self, song, ordered, load_pixmap, apply, lambda: self._new_playlist_with(song))
        picker.adjustSize()
        screen = self.screen().availableGeometry() if self.screen() else None
        x, y = pos.x() - picker.width() + 20, pos.y() + 12
        if screen is not None:
            x = max(screen.left() + 8, min(x, screen.right() - picker.width() - 8))
            if y + picker.height() > screen.bottom() - 8:
                y = max(screen.top() + 8, pos.y() - picker.height() - 12)
        picker.move(x, y)
        picker.show()
        self._save_picker = picker
        return picker

    def remove_song_from(self, playlist, song):
        playlist.songs[:] = [s for s in playlist.songs if s.key != song.key]
        playlist.generate_cover()
        self._playlists_changed(playlist)
        self.show_status(f"Removed from {playlist.name}", kind="info", timeout_ms=3000)

    def is_liked(self, song):
        pl = self.liked_playlist()
        return pl is not None and song is not None and any(s.key == song.key for s in pl.songs)

    def toggle_like(self, song=None):
        """Add the song to Liked Songs (newest first, like Spotify), or take it out again."""
        song = song if song is not None else self.current_song
        if song is None:
            return
        pl = self.liked_playlist(create=True)
        if self.is_liked(song):
            pl.songs[:] = [s for s in pl.songs if s.key != song.key]
            self.show_status("Removed from Liked Songs", kind="info", timeout_ms=3000)
        else:
            pl.songs.insert(0, song)
            self.show_status("Added to Liked Songs", kind="info", timeout_ms=3000)
        self._playlists_changed(pl)
        self._update_like_button()

    # --- Windows: Like / Previous / Play / Next in the taskbar preview (hover over Sevbify in the taskbar) ---
    def _thumbbar(self):
        tb = getattr(self, "_thumb_bar", None)
        if tb is None and sys.platform == "win32" and not getattr(self, "_shut_down", False):
            from . import win_taskbar
            tb = self._thumb_bar = win_taskbar.ThumbBar(int(self.winId()), {
                "like": lambda: self.current_song is not None and self.toggle_like(),
                "previous": self.prev_song, "play": self.play_pause_song, "next": self.next_song})
        return tb

    def _update_thumbbar(self):
        tb = getattr(self, "_thumb_bar", None)
        if tb is not None:
            tb.update(self.is_liked(self.current_song), bool(getattr(self, "is_playing", False)))

    def start_taskbar_buttons(self):
        """Windows: add Like / Previous / Play / Next to the taskbar preview, once the window is open (app.py).
        Nothing here runs inside Windows' window callback (ui/win_taskbar.py says why)."""
        if sys.platform != "win32" or getattr(self, "_taskbar_filter", None) is not None:
            return
        try:
            from PyQt6.QtWidgets import QApplication
            from . import win_taskbar
            self._taskbar_filter = win_taskbar.install_filter(
                QApplication.instance(), self._taskbar_button_made, self._taskbar_clicked)
            if self._taskbar_filter is not None:
                self._taskbar_button_made()
        except Exception as e:
            alog("error", f"Taskbar buttons unavailable ({e})")

    def _taskbar_button_made(self):
        """Windows made (or remade) the taskbar button: add the buttons to it."""
        if getattr(self, "_shut_down", False):
            return
        try:
            tb = self._thumbbar()
            if tb is not None:
                tb.hwnd = int(self.winId())
                tb.added = False
                tb.add(self.is_liked(self.current_song), bool(getattr(self, "is_playing", False)))
        except Exception:
            pass

    def _taskbar_clicked(self, button_id):
        tb = getattr(self, "_thumb_bar", None)
        if tb is not None and not getattr(self, "_shut_down", False):
            from . import win_taskbar
            tb.handle(win_taskbar.WM_COMMAND, (win_taskbar.THBN_CLICKED << 16) | button_id)

    def _update_like_button(self):
        self._update_thumbbar()
        btn = getattr(self, "like_btn", None)
        if btn is None:
            return
        song = self.current_song
        btn.setVisible(song is not None)
        liked = self.is_liked(song)
        btn.setIcon(icons.heart("#1ed760" if liked else theme.SUBDUED, 16, filled=liked))
        btn.setToolTip("Remove from Liked Songs" if liked else "Add to Liked Songs")

    def _name_taken(self, name, ignore=None):
        return any(p is not ignore and p.name.casefold() == name.casefold() for p in self.playlists)

    def create_playlist(self, name: str, songs=()):
        name = name.strip()
        if not name:
            self.show_status("⚠ Please enter a playlist name.")
            return None
        if self._name_taken(name):
            self.show_status(f"⚠ You already have a playlist called \"{name}\".")
            return None
        pl = Playlist(name)
        for s in songs:
            pl.add_song(s)
        pl.generate_cover()
        self.playlists.append(pl)
        self._playlists_changed()
        return pl

    def flow_playlist(self, playlist):
        """Playlist ••• → Sort by energy…: the same songs ordered by how energetic they are, as a new playlist
        ("<name> · Energetic to calm" etc.). The original isn't touched. See core/flow_order.py."""
        from .flow_dialog import FlowDialog
        from core import flow_order
        songs = list(playlist.songs)
        if len(songs) < 3:
            return
        if len(songs) > flow_order.MAX_SONGS:
            self.show_status(f"⚠ Sort by energy works on playlists of up to {flow_order.MAX_SONGS} songs.")
            return
        dlg = FlowDialog(self, playlist.name, len(songs))
        if dlg.exec() != FlowDialog.DialogCode.Accepted:
            return
        mode, apart, start = dlg.choice()

        def info(x):
            t = getattr(x, "track", None)
            return {"artist": x.artist, "title": x.title, "album": "" if x.album == "Unknown Album" else x.album,
                    "genre": getattr(t, "genre", "") or getattr(x, "genre", "") or "",
                    "source": getattr(t, "source", "") or "", "source_id": getattr(t, "source_id", "") or ""}
        tracks = [info(x) for x in songs]
        online = bool(self.online_enabled)
        deezer = self.online.deezer if online else None
        store = flow_order.FeatureStore(os.path.join(self.storage.data_dir, "flow_features.json"))
        done = [0]

        phase = ["Sorting by energy"]

        def look_up():
            def progress(n):
                done[0] = n
            return flow_order.features_many(tracks, deezer, store, online, progress)

        def measure_and_order(feats, todo):
            # Listen to a 15-second piece of each song not measured yet (core/audio_energy.py), four at a time.
            if todo:
                from concurrent.futures import ThreadPoolExecutor
                from core import downloader
                ffmpeg = downloader.engine().ffmpeg_path() or "ffmpeg"
                done[0] = 0

                def one(i):
                    try:
                        feats[i] = flow_order.measure_with_ffmpeg(tracks[i], feats[i], deezer, store, ffmpeg)
                    except Exception:
                        pass                                  # not reachable now: the quick estimate stays
                    done[0] += 1
                with ThreadPoolExecutor(max_workers=4) as pool:
                    list(pool.map(one, todo))
                store.save()
            return feats, flow_order.order(tracks, feats, mode, apart, start)

        timer = QTimer(self)
        timer.setInterval(400)
        total = [len(tracks)]
        timer.timeout.connect(lambda: self.show_status(
            f"{phase[0]}: {done[0]} of {total[0]} songs…", kind="info", timeout_ms=2000))
        timer.start()

        def looked_up(feats):
            from core import audio_energy
            todo = flow_order.unmeasured(feats) if online else []
            if todo:
                mb = max(1, round(len(todo) * audio_energy.BYTES_PER_SONG / 1_000_000))
                from . import dialogs
                ok = dialogs.confirm(
                    self, "Measure how the songs sound?",
                    f"For an accurate order, Sevbify can listen to a 15-second piece of the <b>{len(todo)}</b> "
                    f"song{'s' if len(todo) != 1 else ''} it hasn't measured yet (about <b>{mb} MB</b>, once; "
                    "remembered after that). Otherwise it uses a quicker estimate from genre and tempo.",
                    ok_text="Measure now", cancel_text="Quick estimate")
                if not ok:
                    todo = []
            phase[0] = "Measuring how the songs sound"
            total[0] = len(todo)
            run_async(self, lambda: measure_and_order(feats, todo), on_done=finished, on_error=failed, lane="default")

        def finished(result):
            timer.stop()
            feats, new_order = result
            base = f"{playlist.name} · {flow_order.SHORT_NAMES.get(mode, 'Sorted')}"
            name, n = base, 2
            while self._name_taken(name):
                name, n = f"{base} {n}", n + 1
            pl = self.create_playlist(name, [songs[i] for i in new_order])
            if pl is None:
                return
            pl.description = (f"“{playlist.name}” sorted by energy: {flow_order.MODE_NAMES.get(mode, '')}. "
                              "Drag songs to change it.")
            self._playlists_changed()
            self.show_playlist(pl)
            self.show_status(f"Made “{name}”. Your original playlist wasn't changed.", kind="info", timeout_ms=5000)

        def failed(err):
            timer.stop()
            self.show_status(f"⚠ Sorting by energy didn't work: {err}")

        run_async(self, look_up, on_done=looked_up, on_error=failed, lane="default")

    def rename_playlist(self, playlist, new_name: str) -> bool:
        if getattr(playlist, "origin", "") == "liked":
            self.show_status("Liked Songs keeps its name.", kind="info", timeout_ms=3000)
            return False
        new_name = new_name.strip()
        if not new_name or new_name == playlist.name:
            return False
        if self._name_taken(new_name, ignore=playlist):
            self.show_status(f"⚠ You already have a playlist called \"{new_name}\".")
            return False
        old_cover = playlist.cover_path
        playlist.name = new_name
        playlist.generate_cover()
        self._remove_generated_cover(old_cover)
        self._playlists_changed(playlist)
        return True

    def delete_playlist(self, playlist):
        if playlist not in self.playlists:
            return
        if getattr(playlist, "origin", "") == "liked" and playlist.songs:
            self.show_status("Liked Songs can't be deleted while it has songs (unlike them first).", 5000)
            return
        self.playlists.remove(playlist)
        self._remove_generated_cover(playlist.cover_path)
        if self.open_playlist is playlist:
            self.open_playlist = None
            self.show_home()                    # like Spotify: deleting the open playlist goes Home
        self._playlists_changed()

    def add_to_playlist(self, playlist, songs) -> int:
        """Add songs, skipping ones already in the playlist. Returns number added."""
        songs = list(songs)
        relinked = self._relink_missing(songs, [playlist])
        existing = {s.key for s in playlist.songs}
        added = 0
        for s in songs:
            if s.key not in existing:
                playlist.add_song(s)
                existing.add(s.key)
                added += 1
        if added or relinked:
            playlist.generate_cover()
            self._playlists_changed(playlist)
            self.show_status(f"Added to {playlist.name}" if added else
                             f"Now plays from your file in {playlist.name}", kind="info", timeout_ms=3000)
        else:
            self.show_status(f"Already in {playlist.name}", kind="info", timeout_ms=3000)
        return added

    def remove_from_playlist(self, playlist, index: int):
        if 0 <= index < len(playlist.songs):
            del playlist.songs[index]
            playlist.generate_cover()
            self._playlists_changed(playlist)

    def move_song(self, playlist, src: int, dst: int):
        """Drag-and-drop reordering: move the song at `src` to position `dst`."""
        songs = playlist.songs
        if not (0 <= src < len(songs)) or src == dst:
            return
        dst = max(0, min(dst, len(songs) - 1))
        songs.insert(dst, songs.pop(src))
        if min(src, dst) < 4:
            playlist.generate_cover()
        self._playlists_changed(playlist)

    @staticmethod
    def _same_song_key(song):
        title = (getattr(song, "title", "") or "").strip().casefold()
        artist = (getattr(song, "artist", "") or "").strip().casefold()
        if not title or artist in ("", "unknown artist"):
            return None
        return artist, title

    def locate_playlist_songs(self, playlist, folder=None):
        """Playlist ••• → Locate songs in a folder…: songs you already have somewhere (a playlist imported from
        Spotify, or files that moved to another drive) are matched by artist and title (or file name) to the
        music files in a folder you pick, so they play from there instead of being downloaded again."""
        if folder is None:
            folder = QFileDialog.getExistingDirectory(self, f"Where are the songs of “{playlist.name}”?",
                                                      os.path.expanduser("~"))
        if not folder:
            return
        self.show_status(f"Looking for the songs of {playlist.name} in {os.path.basename(folder) or folder}…",
                         kind="info", timeout_ms=15000)

        def scan():
            found, _problems = scan_folders([folder], recursive=True)
            return found

        def done(found):
            fixed = self._relink_missing(found, [playlist])            # files that moved
            index = build_match_index(found)
            filled = 0
            for i, s in enumerate(list(playlist.songs)):                # songs never downloaded (imports)
                if getattr(s, "is_remote", False):
                    local = find_local_match(s.track, found, index)
                    if local is not None and all(x.key != local.key for x in playlist.songs):
                        playlist.songs[i] = local
                        filled += 1
            n = fixed + filled
            if n:
                playlist.generate_cover()
                self._playlists_changed(playlist)
            left = sum(1 for x in playlist.songs if getattr(x, "is_remote", False) or not x.exists)
            self.show_status(f"Found {n} song{'s' if n != 1 else ''} of {playlist.name} in that folder"
                             + (f" · {left} still not on this computer" if left else " · all songs are here now"),
                             kind="info", timeout_ms=8000)
        run_async(self, scan, on_done=done, on_error=lambda e: self.show_status(f"⚠ Couldn't read that folder: {e}"))

    def _relink_missing(self, candidates, playlists=None):
        """A song in a playlist whose file is gone (moved, deleted, or the folder was copied somewhere else) is
        pointed at a file you have now with the same artist and title, so it plays from your own copy instead of
        asking to be downloaded again. If the playlist already has that file, the missing copy is dropped (it's
        the same song twice). Returns how many entries were fixed."""
        found, by_name = {}, {}
        for c in candidates:
            if getattr(c, "is_remote", False) or not getattr(c, "exists", False):
                continue
            k = self._same_song_key(c)
            if k is not None:
                found.setdefault(k, c)
            by_name.setdefault(os.path.splitext(os.path.basename(c.file_path))[0].casefold(), c)
        if not found and not by_name:
            return 0
        fixed = 0
        for pl in (self.playlists if playlists is None else playlists):
            keys = {s.key for s in pl.songs}
            out, changed = [], False
            for s in pl.songs:
                if not getattr(s, "is_remote", False) and not s.exists:
                    match = found.get(self._same_song_key(s)) or \
                        by_name.get(os.path.splitext(os.path.basename(s.file_path))[0].casefold())
                    if match is not None and not (s.duration and match.duration
                                                  and abs(s.duration - match.duration) > 10000):
                        changed = True
                        fixed += 1
                        if match.key in keys:
                            continue                     # already in this playlist: drop the missing copy
                        keys.add(match.key)
                        out.append(match)
                        continue
                out.append(s)
            if changed:
                pl.songs[:] = out
                pl.generate_cover()
        return fixed

    def add_files_to_playlist(self, playlist, paths, index=None):
        """Music files or folders dropped from File Explorer. Folders add their music files (sub-folders
        included, in name order). Songs already in the playlist are skipped. Returns the number added."""
        from core.models import SUPPORTED_EXTENSIONS
        files = []
        for p in paths:
            if os.path.isdir(p):
                for root, dirs, names in os.walk(p):
                    dirs.sort(key=str.casefold)
                    files += [os.path.join(root, n) for n in sorted(names, key=str.casefold)
                              if n.lower().endswith(SUPPORTED_EXTENSIONS)]
            elif p.lower().endswith(SUPPORTED_EXTENSIONS) and os.path.isfile(p):
                files.append(p)
        by_key = {s.key: s for s in self.songs}
        new_songs = [by_key.get(normalise_path(f)) or Song(f) for f in files]
        relinked = self._relink_missing(new_songs, [playlist])     # copies of songs whose files are gone
        existing = {s.key for s in playlist.songs}
        index = len(playlist.songs) if index is None else max(0, min(index, len(playlist.songs)))
        added = 0
        for f, song in zip(files, new_songs):
            key = normalise_path(f)
            if key in existing:
                continue
            playlist.songs.insert(index + added, song)
            existing.add(key)
            added += 1
        if added or relinked:
            playlist.generate_cover()
            self._playlists_changed(playlist)
            parts = ([f"Added {added} song{'s' if added != 1 else ''} to {playlist.name}"] if added else []) + \
                ([f"{relinked} missing song{'s' if relinked != 1 else ''} now play{'s' if relinked == 1 else ''} "
                  f"from {'this file' if relinked == 1 else 'these files'}"] if relinked else [])
            self.show_status(" · ".join(parts), kind="info", timeout_ms=5000)
        elif files:
            self.show_status(f"Already in {playlist.name}", kind="info", timeout_ms=3000)
        else:
            self.show_status("Those aren't music files Sevbify can play (MP3, WAV, FLAC, OGG, M4A).", 6000)
        return added

    FOLDER_COVER_NAMES = ("cover", "folder", "front", "albumart", "album")

    def _folder_cover(self, folder):
        """A folder's own cover picture (cover.jpg, folder.png, front.jpg...), if it has one."""
        try:
            names = os.listdir(folder)
        except OSError:
            return ""
        def small(n):
            try:
                return os.path.getsize(os.path.join(folder, n)) <= 20_000_000
            except OSError:
                return False
        pics = [n for n in names if n.lower().endswith((".jpg", ".jpeg", ".png", ".webp")) and small(n)]
        for want in self.FOLDER_COVER_NAMES:
            for n in sorted(pics, key=str.casefold):
                if os.path.splitext(n)[0].lower().startswith(want):
                    return os.path.join(folder, n)
        return ""

    def playlists_from_dropped(self, paths):
        """Folders dropped on Your Library: a playlist for each, named after the folder, with its songs in the
        folder's order (sub-folders too) and the folder's cover picture. Loose music files make one playlist."""
        from core.models import SUPPORTED_EXTENSIONS
        folders = [p for p in paths if os.path.isdir(p)]
        files = [p for p in paths if os.path.isfile(p) and p.lower().endswith(SUPPORTED_EXTENSIONS)]
        made = []
        for folder, items in [(f, [f]) for f in folders] + ([("", files)] if files else []):
            base = os.path.basename(os.path.normpath(folder)) if folder else "New playlist"
            name, n = base or "New playlist", 2
            while self._name_taken(name):
                name, n = f"{base} {n}", n + 1
            pl = Playlist(name)
            self.playlists.append(pl)
            added = self.add_files_to_playlist(pl, items)
            if not added:
                self.playlists.remove(pl)
                continue
            cover = self._folder_cover(folder) if folder else ""
            if cover:
                pl.custom_cover = cover
                pl.generate_cover()
            made.append(pl)
        if made:
            self._playlists_changed()
            self.show_status(f"Made {len(made)} playlist{'s' if len(made) != 1 else ''} from what you dropped: "
                             + ", ".join(p.name for p in made[:3]), kind="info", timeout_ms=6000)
            if len(made) == 1:
                self.show_playlist(made[0])
        elif not folders and not files:
            self.show_status("Drop folders or music files (MP3, WAV, FLAC, OGG, M4A) here.", 5000)
        return made

    def move_in_playlist(self, playlist, index: int, delta: int):
        new = index + delta
        if 0 <= index < len(playlist.songs) and 0 <= new < len(playlist.songs):
            songs = playlist.songs
            songs[index], songs[new] = songs[new], songs[index]
            if min(index, new) < 4:
                playlist.generate_cover()
            self._playlists_changed(playlist)

    def _playlists_changed(self, playlist=None):
        self._saved_keys = None                      # the green ticks are worked out again
        for t in self.findChildren(TrackTable):
            t.viewport().update()
        self._ensure_playlist_covers([playlist] if playlist is not None else self.playlists)
        self.save_now()
        self._schedule_playlist_files()
        self.display_playlists()
        self._refresh_library_panel()
        if self.open_playlist is not None and (playlist is None or playlist is self.open_playlist):
            self.refresh_playlist_page()
        if self.stack.currentWidget() is self.saved_page:
            self.refresh_saved_page()

    def _remove_generated_cover(self, path):
        # Only delete collages we generated, never user artwork/placeholder.
        if path and path.endswith("_cover.png") and os.path.dirname(os.path.abspath(path)) == os.path.abspath(core_paths.ALBUM_CACHE):
            if not any(p.cover_path == path for p in self.playlists):
                try:
                    os.remove(path)
                except OSError:
                    pass

    # ==================================================================
    # Menus
    # ==================================================================
    def _new_menu(self):
        from .menu_style import spotify_menu
        return spotify_menu(QMenu(self))

    def build_song_menu(self, song, queue=None, playlist=None, row=None, source="",
                        saved_genre=None, saved_index=None):
        """Right-click menu for a song, in Spotify's order."""
        from . import track_table as _tt
        if len(_tt.menu_selection) > 1 and song in _tt.menu_selection:
            return self.build_selection_menu(list(_tt.menu_selection), list(_tt.menu_selection_rows), playlist,
                                             queue, source)
        menu = self._new_menu()
        is_remote = getattr(song, "is_remote", False)
        has_artist = bool(song.artist) and song.artist != "Unknown Artist"

        self._add_playlist_submenu(menu, [song], skip=playlist)
        if self.is_liked(song):
            menu.addAction("♥  Remove from your Liked Songs").triggered.connect(lambda: self.toggle_like(song))
        else:
            menu.addAction("♡  Add to Liked Songs").triggered.connect(lambda: self.toggle_like(song))
        menu.addAction("≡  Add to queue").triggered.connect(lambda: self.add_to_queue(song))
        self._add_send_to_phone(menu, [song])
        if has_artist and getattr(getattr(song, "track", None), "source", "") not in ("podcast", "audiobook", "youtube"):
            menu.addAction("♥  Support the artist").triggered.connect(lambda: self.support_artist(song.artist, song))
        if is_remote and song.track.source == "podcast" and hasattr(self, "save_episode"):
            if self.is_saved_episode(song):
                menu.addAction("Remove from Your Episodes").triggered.connect(lambda: self.save_episode(song, False))
            else:
                menu.addAction("⊕  Save to Your Episodes").triggered.connect(lambda: self.save_episode(song, True))
        if song.title and getattr(getattr(song, "track", None), "source", "") not in ("podcast", "audiobook"):
            if self.hidden.song_hidden(song.artist, song.title):
                menu.addAction("⊘  Show this song again").triggered.connect(lambda: self.hide_song(song, False))
            else:
                menu.addAction("⊘  Hide song").triggered.connect(lambda: self.hide_song(song))
            if has_artist:
                if self.hidden.artist_hidden(song.artist):
                    menu.addAction(f"⊘  Play {song.artist} again").triggered.connect(
                        lambda: self.hide_artist(song.artist, False))
                else:
                    menu.addAction("⊘  Don't play this artist").triggered.connect(lambda: self.hide_artist(song.artist))
        if is_remote:
            state, _note = self.downloads.state(song.track.key)
            if state in ("queued", "downloading"):
                act = menu.addAction("⬇  Downloading…" if state == "downloading" else "⬇  Queued to download")
                act.setEnabled(False)
                menu.addAction("✕  Cancel this download").triggered.connect(
                    lambda: self.downloads.cancel(song.track.key))
                menu.addAction("■  Stop all downloads").triggered.connect(self.downloads.stop)
            elif state == "stopped":
                menu.addAction("▶  Resume download").triggered.connect(lambda: self.downloads.retry(song.track.key))
            else:
                text = "⬇  Retry download" if state == "failed" else "⬇  Download"
                menu.addAction(text).triggered.connect(lambda: self.download_songs([song]))
            if saved_genre is None:
                menu.addAction("⬇  Save for later").triggered.connect(lambda: self.save_for_later(song))
        elif song.exists:
            menu.addAction("📂  Show in folder").triggered.connect(lambda: reveal_in_file_manager(song.file_path))
        elif has_artist:
            menu.addAction("⬇  Download again").triggered.connect(lambda: self.download_again([song]))
        if saved_genre is not None and saved_index is not None:
            menu.addAction("✕  Remove from To download").triggered.connect(
                lambda: self.remove_saved(saved_genre, saved_index))
        if playlist is not None and row is not None:
            menu.addAction("✕  Remove from this playlist").triggered.connect(
                lambda: self.remove_from_playlist(playlist, row))
        self._add_sleep_timer_menu(menu)
        if getattr(getattr(song, "track", None), "source", "") in ("podcast", "audiobook", "youtube") \
                and getattr(song, "track", None) is not None and getattr(self.current_song, "key", None) == song.key:
            self._add_speed_menu(menu)

        menu.addSeparator()
        play = menu.addAction("▶  Play")
        play.setEnabled(song.exists or is_remote or (self.online_enabled and has_artist))
        play.triggered.connect(lambda: self.play_song(song, queue=queue, source=source))
        if is_remote or has_artist:
            pv = menu.addAction("▷  Preview (30 s)")
            pv.setEnabled(self.online_enabled or bool(is_remote and song.track.preview_url))
            pv.triggered.connect(lambda: self.preview_song(song))
        radio = menu.addAction("◉  Go to song radio")
        radio.setEnabled(self.online_enabled and has_artist)
        if not self.online_enabled:
            radio.setText("◉  Go to song radio (turn on Online features)")
        radio.triggered.connect(lambda: self.start_radio(song))
        if has_artist:
            menu.addAction("👤  Go to artist").triggered.connect(lambda: self.go_to_artist(song.artist))
        if song.album and song.album != "Unknown Album":
            menu.addAction("💿  Go to album").triggered.connect(lambda: self.go_to_album(song))
        if has_artist:
            open_menu = menu.addMenu("↗  Open in")
            open_menu.setStyleSheet(MENU_STYLE)
            track = song.track if is_remote else OnlineTrack(song.title, song.artist)
            from core.online.net import is_web_url
            for label, url in track.links().items():
                if not is_web_url(url):
                    continue
                open_menu.addAction(label).triggered.connect(lambda _=False, u=url: QDesktopServices.openUrl(QUrl(u)))
            share_menu = menu.addMenu("⇪  Share")
            share_menu.setIcon(icons.share(theme.SUBDUED))
            share_menu.setStyleSheet(MENU_STYLE)
            for label, kind in (("Copy Spotify link", "spotify"), ("Copy YouTube link", "youtube"),
                                ("Copy song.link (opens in any music app)", "songlink")):
                share_menu.addAction(label).triggered.connect(lambda _=False, k=kind: self.share_song(song, k))

        try:
            has_canvas = bool(find_canvas(song, self.storage.data_dir))
        except Exception:
            has_canvas = False
        if has_canvas:              # like Spotify: Hide / Show Canvas for songs that have a loop
            on = self.user_data.canvas_enabled
            menu.addAction("▣  Hide Canvas" if on else "▣  Show Canvas").triggered.connect(
                lambda: self.apply_settings({"canvas_enabled": not self.user_data.canvas_enabled}))
        canvas_menu = menu.addMenu("▣  Canvas video")
        canvas_menu.setStyleSheet(MENU_STYLE)
        canvas_menu.addAction("Choose a video for this song…").triggered.connect(lambda: self.choose_canvas(song))
        if has_canvas:
            canvas_menu.addAction("Remove the video").triggered.connect(lambda: self.remove_canvas_for(song))
        if playlist is not None and row is not None:
            menu.addSeparator()
            up = menu.addAction("↑  Move up")
            up.setEnabled(row > 0)
            up.triggered.connect(lambda: self.move_in_playlist(playlist, row, -1))
            down = menu.addAction("↓  Move down")
            down.setEnabled(row < len(playlist.songs) - 1)
            down.triggered.connect(lambda: self.move_in_playlist(playlist, row, 1))
        return menu

    def build_selection_menu(self, songs, rows, playlist=None, queue=None, source=""):
        """Right-click on several selected songs (Shift / Ctrl + click): actions for all of them."""
        menu = self._new_menu()
        n = len(songs)
        head = menu.addAction(f"{n} songs selected")
        head.setEnabled(False)
        self._add_playlist_submenu(menu, songs, skip=playlist)
        menu.addAction(f"≡  Add {n} to queue").triggered.connect(lambda: [self.add_to_queue(s) for s in songs])
        pending = [s for s in songs if getattr(s, "is_remote", False)]
        if pending:
            menu.addAction(f"⬇  Download {len(pending)}").triggered.connect(lambda: self.download_songs(pending))
        gone = [s for s in songs if not getattr(s, "is_remote", False) and not s.exists]
        if gone:
            menu.addAction(f"⬇  Download {len(gone)} again (file missing)").triggered.connect(
                lambda: self.download_again(gone))
        if playlist is not None and rows:
            menu.addAction(f"✕  Remove {n} from this playlist").triggered.connect(
                lambda: self.remove_rows_from_playlist(playlist, rows))
        menu.addSeparator()
        menu.addAction("▶  Play these").triggered.connect(
            lambda: self.play_song(songs[0], queue=songs, source=source or "Selected songs"))
        return menu

    def remove_rows_from_playlist(self, playlist, rows):
        for r in sorted(set(rows), reverse=True):
            if 0 <= r < len(playlist.songs):
                del playlist.songs[r]
        self._playlists_changed(playlist)
        if self.open_playlist is playlist:
            self.refresh_playlist_page()
        self.show_status(f"Removed {len(set(rows))} songs from {playlist.name}", kind="info", timeout_ms=4000)

    def _add_playlist_submenu(self, menu, songs, skip=None):
        """"Add to playlist ▸" with a Find-a-playlist box at the top, like Spotify."""
        from PyQt6.QtWidgets import QWidgetAction, QLineEdit
        add_menu = menu.addMenu("＋  Add to playlist")
        add_menu.setStyleSheet(MENU_STYLE)
        find = QLineEdit()
        find.setPlaceholderText("Find a playlist")
        find.setClearButtonEnabled(True)
        find.setStyleSheet(f"QLineEdit {{ background: #3e3e3e; color: white; border: none; border-radius: 4px;"
                           f" padding: 6px 8px; margin: 4px; font-size: 13px; min-width: 200px; }}")
        holder = QWidgetAction(add_menu)
        holder.setDefaultWidget(find)
        add_menu.addAction(holder)
        add_menu.addAction("＋  New playlist").triggered.connect(lambda: self._new_playlist_with(songs))
        add_menu.addSeparator()
        entries = []
        for pl in self.playlists:
            if pl is skip:
                continue
            act = add_menu.addAction(pl.name)
            act.triggered.connect(lambda _=False, p=pl: self.add_to_playlist(p, songs))
            entries.append(act)
        find.textChanged.connect(
            lambda text: [a.setVisible(text.casefold() in a.text().casefold()) for a in entries])
        add_menu.aboutToShow.connect(lambda: (find.clear(), find.setFocus()))
        self._last_playlist_finder = find            # tests type into it
        return add_menu

    def go_to_artist(self, name):
        """The artist's page like Spotify's when online (popular songs, releases, plus your own songs by them);
        offline, the page made from your songs, or a search when you have none of theirs."""
        artist = self.find_artist(name)
        if self.online_enabled and name and name != "Unknown Artist":
            self.show_web_artist(name, local=artist)
        elif artist:
            self.show_artist(artist)
        else:
            self._search_for(name)

    def go_to_album(self, song):
        """Like Spotify: the whole album in its own order (your downloaded songs play from your files, the rest
        stream). Offline, or when the album isn't found online, your own copy of the album."""
        main = downloader.artist_folder(song.artist) if song.artist and song.artist != "Unknown Artist" else song.artist
        local = self.find_album(f"{song.album.casefold()}\x1f{(main or '').casefold()}")

        def fallback(*_):
            if local:
                self.show_album(local)
            else:
                self._search_for(f"{song.artist} {song.album}")
        if not self.online_enabled or not song.album or song.album == "Unknown Album":
            fallback()
            return

        def found(album):
            if album:
                self.open_web_album(album)
            else:
                fallback()
        self.show_status(f"Opening {song.album}…", kind="info", timeout_ms=6000)
        self.online_call(self.online.deezer.find_album, song.artist, song.album, on_done=found, on_error=fallback)

    def _search_for(self, text):
        self.search_input.setText(text)
        self.show_search(select=False)

    # --- ⋯ menu (File / Edit / View / Playback / Help), like Spotify's -----------------------------------------
    def build_app_menu(self):
        menu = self._new_menu()

        def sub(title):
            m = menu.addMenu(title)
            m.setStyleSheet(MENU_STYLE)
            return m

        def act(m, text, slot, keys=None, enabled=True, checked=None):
            a = m.addAction(text)
            if keys:
                a.setShortcut(QKeySequence(keys))
                a.setShortcutVisibleInContextMenu(True)
            if checked is not None:
                a.setCheckable(True)
                a.setChecked(checked)
            a.setEnabled(enabled)
            a.triggered.connect(lambda _=False: slot())
            return a

        f = sub("File")
        act(f, "New Playlist", self.new_playlist, "Ctrl+N")
        act(f, "New Playlist Folder", self.create_folder, "Ctrl+Shift+N")
        act(f, "Import playlist…", self.import_playlist_dialog)
        act(f, "Blend with a friend (copy your taste link)", self.share_taste)
        act(f, "Your listening stats (Wrapped)", self.show_wrapped)
        act(f, "Add music folder…", self._choose_music_folder)
        f.addSeparator()
        act(f, "Private Session", lambda: self.apply_settings({"private_session": not self.private_session}),
            checked=self.private_session)
        act(f, "Offline mode", lambda: self.set_online(not self.online_enabled), checked=not self.online_enabled)
        f.addSeparator()
        act(f, "Exit", self.quit_app, "Ctrl+Shift+Q")

        e = sub("Edit")
        act(e, "Search", self.show_search, "Ctrl+L")
        act(e, "Filter Your Library", self.focus_library_filter, "Ctrl+F")
        e.addSeparator()
        act(e, "Preferences…", self.open_settings, "Ctrl+P")

        v = sub("View")
        act(v, "Home", self.show_home)
        act(v, "Your Songs", self.show_library)
        act(v, "To download", self.show_saved)
        act(v, "Browse", self.show_browse)
        act(v, "Podcasts", self.show_podcasts)
        act(v, "Audiobooks", self.show_audiobooks)
        v.addSeparator()
        act(v, "Now playing view", lambda: self.toggle_right_panel("nowplaying"),
            checked=self.user_data.right_panel == "nowplaying")
        act(v, "Queue", lambda: self.toggle_right_panel("queue"), checked=self.user_data.right_panel == "queue")
        act(v, "Miniplayer", self.open_mini_player)
        act(v, "Full screen", self.open_full_screen, "F11")
        v.addSeparator()
        z = self.user_data.zoom
        pending = getattr(self, "_zoom_after_restart", None)
        zm = v.addMenu(f"Zoom ({pending or z}%{' after restart' if pending and pending != z else ''})")
        zm.setStyleSheet(MENU_STYLE)
        act(zm, "Zoom In", lambda: self.change_zoom(+1), "Ctrl+=")
        act(zm, "Zoom Out", lambda: self.change_zoom(-1), "Ctrl+-")
        act(zm, "Reset Zoom (100%)", lambda: self.change_zoom(0), "Ctrl+0")

        pb = sub("Playback")
        playing = self.player.get_state() == vlc.State.Playing
        act(pb, "Pause" if playing else "Play", self.play_pause_song, "Space")
        pb.addSeparator()
        act(pb, "Next", self.next_song, "Ctrl+Right")
        act(pb, "Previous", self.prev_song, "Ctrl+Left")
        act(pb, "Seek Forward", lambda: self.seek_by(5000), "Shift+Right")
        act(pb, "Seek Backward", lambda: self.seek_by(-5000), "Shift+Left")
        pb.addSeparator()
        act(pb, "Shuffle", self.toggle_shuffle, "Ctrl+S", checked=self.pq.shuffle)
        act(pb, "Repeat", self.cycle_repeat, "Ctrl+R", checked=self.pq.repeat != "off")
        pb.addSeparator()
        act(pb, "Volume Up", lambda: self.volume_slider.setValue(self.volume_slider.value() + 5), "Ctrl+Up")
        act(pb, "Volume Down", lambda: self.volume_slider.setValue(self.volume_slider.value() - 5), "Ctrl+Down")
        self._add_sleep_timer_menu(pb)
        self._add_speed_menu(pb)

        h = sub("Help")
        act(h, "Help and questions (FAQ)", lambda: __import__("ui.help_faq", fromlist=["x"]).show(self), "F1")
        act(h, "How to use Sevbify", lambda: self.show_feature_tour(again=True))
        act(h, "About Sevbify", self.show_about)
        act(h, "Open Sevbify's data folder", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.storage.data_dir)))
        log = os.path.join(self.storage.data_dir, "error.log")
        act(h, "Show error log", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(log)), enabled=os.path.exists(log))
        from core import activity_log as _al
        act(h, "Show activity log", lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(_al.path())))
        act(h, "Activity log…", self.show_activity_log)
        act(h, "Copy debug log", self.copy_debug_log)
        act(h, "Save a problem report…", self.save_problem_report)
        t = h.addMenu("Troubleshooting")
        t.setStyleSheet(MENU_STYLE)
        act(t, "Rescan your music", self.rescan_library, "Ctrl+Shift+R")
        act(t, "Clear online cache", self.net.clear_cache)
        return menu

    def _show_app_menu(self):
        btn = self.top_bar.menu_btn
        self.build_app_menu().exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    def focus_library_filter(self):
        self.library_panel.filter_edit.setFocus()
        self.library_panel.filter_edit.selectAll()

    def seek_by(self, ms):
        if self.player.get_state() in (vlc.State.Playing, vlc.State.Paused):
            length = self.player.get_length()
            pos = max(0, self.player.get_time() + ms)
            self.player.set_time(int(min(pos, length - 500) if length > 0 else pos))

    def show_about(self):
        from core.version import app_version
        QMessageBox.about(
            self, "About Sevbify",
            f"<h3>Sevbify {app_version()}</h3>"
            "<p>A music player for your own files, with full songs streamed while online and downloads "
            "from Bandcamp and YouTube (SEVBY's engine).</p>"
            "<p>No account, no ads, no tracking. Built with AI help (Anthropic's Claude).</p>"
            "<p>Uses VLC (libVLC, LGPL), yt-dlp (Unlicense), ffmpeg (GPL), PyQt6, the Figtree font (OFL), "
            "and data from Deezer, Wikipedia, Apple iTunes and Last.fm.</p>"
            "<p>Not affiliated with Spotify, YouTube, Bandcamp, Apple, Deezer or Sevby LLC.</p>")

    # --- Sleep timer ---------------------------------------------------------------------------------------
    SLEEP_CHOICES = ((5, "5 minutes"), (10, "10 minutes"), (15, "15 minutes"), (30, "30 minutes"),
                     (45, "45 minutes"), (60, "1 hour"))

    SPEEDS = (0.5, 0.8, 1.0, 1.2, 1.5, 1.75, 2.0, 3.0)

    def _add_speed_menu(self, menu):
        """Playback speed for podcasts and audiobooks (music always plays at normal speed), like Spotify's."""
        sub = menu.addMenu(f"⏩  Podcast and audiobook speed ({self._speed_text(self.user_data.speed)})")
        sub.setStyleSheet(MENU_STYLE)
        for r in self.SPEEDS:
            a = sub.addAction(self._speed_text(r))
            a.setCheckable(True)
            a.setChecked(abs(r - self.user_data.speed) < 1e-6)
            a.triggered.connect(lambda _=False, r=r: self.set_speed(r))

    @staticmethod
    def _speed_text(r):
        return f"{r:g}×"

    def _is_talk(self, song):
        return getattr(getattr(song, "track", None), "source", "") in ("podcast", "audiobook") or (
            getattr(getattr(song, "track", None), "source", "") == "youtube" and bool(item_key(song))
            and any(getattr(s, "key", None) == getattr(song, "key", None) for s in (getattr(self, "_show_ctx", None) or {}).get("items", [])))

    def set_speed(self, rate):
        self.user_data.speed = max(0.5, min(3.0, float(rate)))
        self.schedule_save()
        self._apply_speed()
        music = self.current_song is not None and not self._is_talk(self.current_song)
        self.show_status(f"Podcasts and audiobooks play at {self._speed_text(self.user_data.speed)}"
                         + (" (songs always play at normal speed, like on Spotify)" if music else ""),
                         kind="info", timeout_ms=4000)

    def _apply_speed(self):
        try:
            rate = self.user_data.speed if self._is_talk(self.current_song) else 1.0
            self.player.set_rate(rate)
        except Exception as e:
            print(f"Speed error: {e}")

    def _add_sleep_timer_menu(self, menu):
        sub = menu.addMenu("☾  Sleep timer")
        sub.setStyleSheet(MENU_STYLE)
        for minutes, label in self.SLEEP_CHOICES:
            sub.addAction(label).triggered.connect(lambda _=False, m=minutes: self.set_sleep_timer(m))
        sub.addAction("End of track").triggered.connect(lambda: self.set_sleep_timer("track"))
        if self._sleep_timer.isActive() or self._sleep_at_track_end:
            sub.addSeparator()
            sub.addAction("Turn off timer").triggered.connect(lambda: self.set_sleep_timer(None))
        return sub

    def set_sleep_timer(self, minutes):
        """minutes: a number, "track" (stop when this song ends) or None (off)."""
        self._sleep_timer.stop()
        self._sleep_at_track_end = minutes == "track"
        if isinstance(minutes, (int, float)) and minutes > 0:
            self._sleep_timer.start(int(minutes * 60 * 1000))
            self.show_status(f"☾ Sleep timer: music stops in {minutes} min", kind="info", timeout_ms=4000)
        elif self._sleep_at_track_end:
            self.show_status("☾ Sleep timer: music stops at the end of this song", kind="info", timeout_ms=4000)
        else:
            self.show_status("Sleep timer off", kind="info", timeout_ms=3000)

    def _sleep_now(self):
        self._sleep_at_track_end = False
        if self.player.get_state() == vlc.State.Playing:
            self.play_pause_song()
        self.show_status("☾ Sleep timer: music paused", kind="info", timeout_ms=10000)

    def _show_song_menu(self, song, global_pos, queue=None, playlist=None, row=None, source=""):
        self.build_song_menu(song, queue, playlist, row, source).exec(global_pos)

    def _new_playlist_with(self, song):
        songs = list(song) if isinstance(song, (list, tuple)) else [song]
        name, ok = QInputDialog.getText(self, "New playlist", "Playlist name:")
        if ok:
            pl = self.create_playlist(name, songs)
            if pl:
                self.show_status(f"Created {pl.name}", kind="info", timeout_ms=3000)

    # ==================================================================
    # Player bar
    # ==================================================================
    def setup_player_bar(self):
        """Spotify layout: song on the left, controls + progress in the middle,
        view toggles and volume on the right."""
        self.player_bar = QFrame()
        self.player_bar.setObjectName("playerBar")
        self.player_bar.setFixedHeight(88)
        self.player_bar.setStyleSheet(f"#playerBar {{ background: {theme.BLACK}; }}")
        row = QHBoxLayout(self.player_bar)
        row.setContentsMargins(8, 8, 8, 8)
        row.setSpacing(8)

        # --- Left: artwork, title, artist, status --------------------------
        left = QWidget()
        left.setMinimumWidth(180)
        lh = QHBoxLayout(left)
        lh.setContentsMargins(0, 0, 0, 0)
        lh.setSpacing(12)
        self.album_cover = QLabel()
        self.album_cover.setFixedSize(56, 56)
        self.set_album_cover(PLACEHOLDER_IMAGE)
        lh.addWidget(self.album_cover)
        info = QVBoxLayout()
        info.setSpacing(2)
        info.addStretch()
        self.song_info = QLabel("No song playing")          # the title
        self.song_info.setStyleSheet(f"color: {theme.TEXT}; font-size: 14px; font-weight: 600;")
        self.artist_info = QLabel("")
        self.artist_info.setStyleSheet(f"color: {theme.SUBDUED}; font-size: 12px;")
        for lbl in (self.song_info, self.artist_info):
            lbl.setMinimumWidth(0)
            lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        title_row = QHBoxLayout()
        title_row.setSpacing(8)
        title_row.addWidget(self.song_info)
        self.like_btn = QPushButton()                         # Spotify's heart next to the playing song
        self.like_btn.setFixedSize(24, 24)
        self.like_btn.setIconSize(QSize(16, 16))
        self.like_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.like_btn.setStyleSheet("QPushButton { border: none; background: transparent; }")
        self.like_btn.clicked.connect(lambda: self.toggle_like())
        self.like_btn.hide()
        title_row.addWidget(self.like_btn)
        title_row.addStretch()                                 # the heart sits right after the title, like Spotify
        self.song_info.setSizePolicy(QSizePolicy.Policy.Maximum, QSizePolicy.Policy.Preferred)
        info.addLayout(title_row)
        info.addWidget(self.artist_info)
        # Small status line for errors and confirmations.
        self.status_label = QLabel("")
        self.status_label.setTextFormat(Qt.TextFormat.PlainText)     # names from shared links / Jam: never markup
        self.status_label.setMinimumWidth(0)
        self.status_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.status_label.hide()
        info.addWidget(self.status_label)
        info.addStretch()
        self._status_timer = QTimer(self)
        self._status_timer.setSingleShot(True)
        self._status_timer.timeout.connect(self.clear_status)
        lh.addLayout(info, 1)
        row.addWidget(left, 3)

        # --- Middle: controls and progress ----------------------------------
        mid = QWidget()
        mv = QVBoxLayout(mid)
        mv.setContentsMargins(0, 0, 0, 0)
        mv.setSpacing(4)
        controls = QHBoxLayout()
        controls.setSpacing(14)
        controls.addStretch()
        self.shuffle_btn = self._icon_button("Shuffle (Ctrl+S)", self.toggle_shuffle)
        controls.addWidget(self.shuffle_btn)
        self.prev_btn = self._icon_button("Previous (Ctrl+Left)", self.prev_song)
        self.prev_btn.setIcon(icons.skip("prev", theme.SUBDUED))
        self.prev_btn.setIconSize(QSize(16, 16))
        controls.addWidget(self.prev_btn)
        self.play_btn = QPushButton()
        self.play_btn.setFixedSize(34, 34)
        self.play_btn.setIconSize(QSize(14, 14))
        self.play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.play_btn.setStyleSheet("QPushButton { background: white; border: none; border-radius: 17px; }"
                                    "QPushButton:hover { background: #f0f0f0; }"
                                    "QPushButton:pressed { background: #d0d0d0; }")
        self.play_btn.clicked.connect(self.play_pause_song)
        controls.addWidget(self.play_btn)
        self.next_btn = self._icon_button("Next (Ctrl+Right)", self.next_song)
        self.next_btn.setIcon(icons.skip("next", theme.SUBDUED))
        self.next_btn.setIconSize(QSize(16, 16))
        controls.addWidget(self.next_btn)
        self.repeat_btn = self._icon_button("Repeat (Ctrl+R)", self.cycle_repeat)
        controls.addWidget(self.repeat_btn)
        controls.addStretch()
        mv.addLayout(controls)

        prog = QHBoxLayout()
        prog.setSpacing(8)
        self.time_label = QLabel("0:00")
        self.duration_label = QLabel("0:00")
        for lbl, align in ((self.time_label, Qt.AlignmentFlag.AlignRight), (self.duration_label, Qt.AlignmentFlag.AlignLeft)):
            lbl.setStyleSheet(f"color: {theme.SUBDUED}; font-size: 12px;")
            lbl.setFixedWidth(42)
            lbl.setAlignment(align | Qt.AlignmentFlag.AlignVCenter)
        self.progress_slider = ClickSlider(Qt.Orientation.Horizontal)
        self.progress_slider.setRange(0, 1000)
        self.progress_slider.sliderPressed.connect(self.slider_pressed)
        self.progress_slider.sliderReleased.connect(self.slider_released)
        self.progress_slider.setStyleSheet(SLIDER_STYLE)
        prog.addWidget(self.time_label)
        prog.addWidget(self.progress_slider, 1)
        prog.addWidget(self.duration_label)
        mv.addLayout(prog)
        row.addWidget(mid, 4)

        # --- Right: views and volume ---------------------------------------
        right = QWidget()
        right.setMinimumWidth(180)
        rh = QHBoxLayout(right)
        rh.setContentsMargins(0, 0, 0, 0)
        rh.setSpacing(4)
        rh.addStretch()
        self.lyrics_btn = self._icon_button("Lyrics", self.toggle_lyrics)
        self.lyrics_btn.setIcon(icons.lyrics(icons.GREY))
        rh.addWidget(self.lyrics_btn)
        self.lyrics_btn.setVisible(bool(getattr(self.user_data, "lyrics_enabled", True)))
        self.nowplaying_btn = self._icon_button("Now playing view", lambda: self.toggle_right_panel("nowplaying"))
        rh.addWidget(self.nowplaying_btn)
        self.queue_btn = self._icon_button("Queue", lambda: self.toggle_right_panel("queue"))
        rh.addWidget(self.queue_btn)
        self.devices_btn = self._icon_button("Connect to a device", self.show_devices_menu)
        self.devices_btn.setIcon(icons.devices(icons.GREY))
        rh.addWidget(self.devices_btn)
        self.mute_btn = self._icon_button("Mute / unmute", self.toggle_mute)
        rh.addWidget(self.mute_btn)
        self.volume_slider = ClickSlider(Qt.Orientation.Horizontal)
        self.volume_slider.setRange(0, 100)
        self.volume_slider.setFixedWidth(96)
        self.volume_slider.setToolTip("Volume (Ctrl+Up / Ctrl+Down)")
        self.volume_slider.setStyleSheet(SLIDER_STYLE)
        self.volume_slider.setValue(self.user_data.volume)
        self.volume_slider.valueChanged.connect(self.set_volume)
        rh.addWidget(self.volume_slider)
        self.mini_btn = self._icon_button("Open Miniplayer", self.open_mini_player)
        self.mini_btn.setIcon(icons.mini_player(theme.SUBDUED, 18))
        rh.addWidget(self.mini_btn)
        self.fullscreen_btn = self._icon_button("Enter Full screen", self.open_full_screen)
        self.fullscreen_btn.setIcon(icons.fullscreen(theme.SUBDUED, 18))
        rh.addWidget(self.fullscreen_btn)
        self.mini_player = None
        self.full_screen_view = None
        row.addWidget(right, 3)
        # Spotify-style labels above the player bar's buttons (Lyrics, Queue, Connect to a device, Mute, ...).
        from .widgets import HoverHint
        for b in self.player_bar.findChildren(QPushButton):
            HoverHint.attach(b)

        self._update_mode_buttons()
        self._set_play_icon(False)
        self._update_mute_icon()
        self._apply_volume()
        self.main_layout.addWidget(self.player_bar)

    def _set_play_icon(self, playing: bool):
        """Round white button with a black play or pause symbol."""
        self.play_btn.setIcon(icons.pause("#000000", 14) if playing else icons.play("#000000", 14))
        self.play_btn.setToolTip("Pause (Space)" if playing else "Play (Space)")
        self.play_btn.setProperty("state", "pause" if playing else "play")
        self._update_thumbbar()

    def _set_now_playing_text(self, title, artist, note=""):
        self.song_info.setText(self.song_info.fontMetrics().elidedText(title, Qt.TextElideMode.ElideRight, 260))
        self.song_info.setToolTip(title)
        self.artist_info.setText(artist + (f"  ·  {note}" if note else ""))

    def setup_shortcuts(self):
        def sc(keys, fn):
            s = QShortcut(QKeySequence(keys), self)
            s.activated.connect(fn)
            return s
        # Text boxes (e.g. Search) keep the Space key for typing.
        sc(Qt.Key.Key_Space, self.play_pause_song)
        sc("Ctrl+Right", self.next_song)
        sc("Ctrl+Left", self.prev_song)
        sc("Ctrl+Up", lambda: self.volume_slider.setValue(self.volume_slider.value() + 5))
        sc("Ctrl+Down", lambda: self.volume_slider.setValue(self.volume_slider.value() - 5))
        sc("Ctrl+L", self.show_search)                 # Spotify: Ctrl+L = search
        sc("Ctrl+F", self.focus_library_filter)        # Spotify: Ctrl+F = filter Your Library
        sc("Ctrl+S", self.toggle_shuffle)
        sc("Ctrl+R", self.cycle_repeat)
        sc("Shift+Right", lambda: self.seek_by(5000))
        sc("Shift+Left", lambda: self.seek_by(-5000))
        sc("Ctrl+N", self.new_playlist)
        sc("Ctrl+Shift+N", self.create_folder)
        sc("Ctrl+P", self.open_settings)
        sc("Ctrl+Shift+R", self.rescan_library)
        sc("Ctrl+Shift+Q", self.quit_app)
        sc("F1", self.show_about)
        sc("F11", self.open_full_screen)
        # Zoom like Spotify: Ctrl + / Ctrl - / Ctrl 0 (Ctrl = also works, as on most keyboards + needs Shift)
        sc("Ctrl+=", lambda: self.change_zoom(+1))
        sc("Ctrl++", lambda: self.change_zoom(+1))
        sc("Ctrl+-", lambda: self.change_zoom(-1))
        sc("Ctrl+0", lambda: self.change_zoom(0))

    # ------------------------------------------------------------------
    # Volume
    # ------------------------------------------------------------------
    def set_volume(self, value: int):
        value = max(0, min(100, int(value)))
        if value == self.user_data.volume and not self.user_data.muted:
            return
        self.user_data.volume = value
        if self.user_data.muted and value > 0:
            self.user_data.muted = False  # moving the slider unmutes, like Spotify
        # Dragging sends many values a second; hand VLC the newest one at most every 15 ms so the sound
        # follows the slider smoothly instead of queueing up changes.
        if not hasattr(self, "_volume_timer"):
            self._volume_timer = QTimer(self)
            self._volume_timer.setSingleShot(True)
            self._volume_timer.timeout.connect(self._apply_volume)
        if not self._volume_timer.isActive():
            self._volume_timer.start(15)
        self._update_mute_icon()
        self.schedule_save()

    def toggle_mute(self):
        self.user_data.muted = not self.user_data.muted
        self._apply_volume()
        self._update_mute_icon()
        self.schedule_save()

    def _all_players(self):
        return [p for p in (self.player, getattr(self, "_spare_player", None)) if p is not None]

    def _effective_volume(self, gain=1.0):
        """VLC volume for the slider position times a fade gain (0..1). VLC (and Windows) turn the volume
        number into loudness on a cube curve, so the gain is applied as gain^(1/3): fades then sound even
        instead of dropping away at the start and jumping at the end."""
        if self.user_data.muted:
            return 0
        g = max(0.0, min(1.0, gain)) ** (1 / 3)
        level = getattr(self, "_level_factor", 1.0) if self.user_data.normalize else 1.0
        return int(round(min(200, self.user_data.volume * g * level)))

    def _apply_volume(self):
        if getattr(self, "_shut_down", False):
            return                                   # VLC was released (the window closed)
        try:
            xf = getattr(self, "_xf", None)
            if xf is not None:
                self._crossfade_step()             # both players get their share of the fade
                return
            self._last_set_volume = self._effective_volume(self._end_fade_gain())
            self.player.audio_set_volume(self._last_set_volume)
        except Exception as e:
            print(f"Volume error: {e}")

    def _end_fade_gain(self):
        """Fade the last song out at the end of the queue (nothing to crossfade into)."""
        fade = (self.user_data.fade_seconds or 0) * 1000
        if not fade or self._next_for_crossfade() is not None:
            return 1.0
        try:
            length, now = self.player.get_length(), self.player.get_time()
        except Exception:
            return 1.0
        if length <= fade * 2 or now < 0:
            return 1.0
        import math
        remaining = length - now
        if remaining >= fade:
            return 1.0
        return max(0.0, math.sin((remaining / fade) * math.pi / 2))

    # --- crossfade ------------------------------------------------------------------------------------
    def _next_for_crossfade(self):
        """True-ish when the song after this one is known now, so the two can overlap."""
        if self.current_song is None or item_key(self.current_song) or self._sleep_at_track_end:
            return None                              # podcasts / audiobooks / sleep timer: no crossfade
        pq = self.pq
        if pq.repeat == "one":
            return None
        if pq.user_queue:
            return pq.user_queue[0]
        if pq.index + 1 < len(pq.items):
            return pq.items[pq.index + 1]
        if pq.repeat == "all" and pq.items:
            return pq.items[0]
        return None

    def _maybe_start_crossfade(self):
        fade = (self.user_data.fade_seconds or 0) * 1000
        if not fade or self._xf is not None or self._next_for_crossfade() is None:
            return
        length, now = self.player.get_length(), self.player.get_time()
        if length <= fade * 2 or now < 0 or length - now > fade:
            return
        out = self.player
        self.player, self._spare_player = self._spare_player, out
        self._xf = {"out": out, "start": time.monotonic(), "ms": max(500, length - now), "in_started": None}
        self._xf_timer.start()
        self._advance_after_current(auto=True)       # starts the next song on the other player
        if self._xf is not None and self.player.get_state() not in (vlc.State.Opening, vlc.State.Buffering,
                                                                     vlc.State.Playing):
            # The next song didn't start (e.g. it's being looked up online): let the old one finish normally.
            pass

    def _crossfade_step(self):
        xf = self._xf
        if xf is None:
            self._xf_timer.stop()
            return
        import math
        t = (time.monotonic() - xf["start"]) * 1000 / xf["ms"]
        out_gain = math.cos(min(1.0, t) * math.pi / 2)                  # equal-power curve
        try:
            xf["out"].audio_set_volume(self._effective_volume(out_gain))
            if self.player.get_state() == vlc.State.Playing:
                if xf["in_started"] is None:
                    xf["in_started"] = time.monotonic()
                tin = (time.monotonic() - xf["in_started"]) * 1000 / xf["ms"]
                self.player.audio_set_volume(self._effective_volume(math.sin(min(1.0, tin) * math.pi / 2)))
                done = t >= 1 and tin >= 1
            else:
                self.player.audio_set_volume(0)
                done = t >= 1 and self.player.get_state() not in (vlc.State.Opening, vlc.State.Buffering)
        except Exception:
            done = True
        if done or t >= 3:
            self._end_crossfade()

    def _end_crossfade(self):
        xf, self._xf = self._xf, None
        self._xf_timer.stop()
        if xf is not None:
            try:
                xf["out"].stop()
            except Exception:
                pass
        try:
            self.player.audio_set_volume(self._effective_volume())
        except Exception:
            pass

    def cancel_crossfade(self):
        """Something else happened (Next, Previous, pause, a new song): stop the fading song straight away."""
        if self._xf is not None:
            self._end_crossfade()

    def _update_mute_icon(self):
        v = self.user_data.volume
        level = 0 if (self.user_data.muted or v == 0) else (1 if v < 50 else 2)
        self.mute_btn.setIcon(icons.volume(level, theme.SUBDUED))
        self.mute_btn.setProperty("level", ("muted", "low", "high")[level])
        self.mute_btn.setToolTip("Unmute" if level == 0 else "Mute")

    # ------------------------------------------------------------------
    # Status / error feedback
    # ------------------------------------------------------------------
    def show_status(self, message: str, timeout_ms: int = 6000, kind: str = "error"):
        print(message)
        alog("status", message)
        color = "#f15e6c" if kind == "error" else "#1db954"
        self.status_label.setStyleSheet(f"color: {color}; font-size: 11px;")
        self.status_label.setText(message)
        self.status_label.show()
        self._status_timer.start(timeout_ms)

    def clear_status(self):
        self.status_label.clear()
        self.status_label.hide()

    # ------------------------------------------------------------------
    # Seeking / progress
    # ------------------------------------------------------------------
    def slider_pressed(self):
        self.slider_being_moved = True

    def slider_released(self):
        self.slider_being_moved = False
        state = self.player.get_state()
        if state in (vlc.State.Playing, vlc.State.Paused):
            duration = self.player.get_length()
            if duration > 0:
                new_pos = (self.progress_slider.value() / 1000) * duration
                self.player.set_time(int(new_pos))

    def _known_length(self):
        """The longest length VLC has given for the current track, from the player or the file itself.
        A real song always has one by the time it ends; a file VLC can't read stays at 0."""
        lengths = [self._seen_length, self.player.get_length()]
        try:
            media = self.player.get_media()
            if media is not None:
                lengths.append(media.get_duration())
                if max(lengths) <= 0:
                    # Older VLC (3.0.16, Ubuntu 22.04) plays Opus but can't tell its length: audio it really
                    # decoded means the file played, so use the length from the file's own tags.
                    stats = vlc.MediaStats()
                    if media.get_stats(stats) and stats.decoded_audio > 0:
                        lengths.append(int(getattr(self.current_song, "duration", 0) or 0) or 1)
        except Exception:
            pass
        return max(lengths)

    # --- SponsorBlock: skip ad reads in YouTube episodes (Settings; only a 4-character hash prefix is sent) ---
    def _load_sponsor_segments(self, song):
        self._sponsor = (song, [], set())
        track = getattr(song, "track", None)
        if (track is None or track.source != "youtube" or not track.page_url or not self.online_enabled
                or not getattr(self.user_data, "skip_sponsors", True)):
            return
        from core import sponsorblock

        def done(segs):
            if self.current_song is song:
                self._sponsor = (song, segs, set())
        self.online_call(sponsorblock.segments, self.net, track.page_url, on_done=done, on_error=lambda _e: None)

    def _skip_sponsor(self):
        song, segs, done = getattr(self, "_sponsor", (None, [], set()))
        if song is not self.current_song or not segs:
            return
        at = self.player.get_time()
        for start, end, _cat in segs:
            if start <= at < end - 500 and start not in done:
                done.add(start)
                self.player.set_time(int(end))
                self.show_status("Skipped a sponsor segment", kind="info", timeout_ms=2500)
                return

    def update_progress(self):
        """Runs every 100 ms on the UI thread. Only uses non-blocking VLC calls."""
        if self.current_song is None:
            return
        if getattr(self, "_sponsor", None) and self.player.get_state() == vlc.State.Playing:
            self._skip_sponsor()
        if self.stack.currentWidget() is self.lyrics_page:
            self._lyrics_follow()

        state = self.player.get_state()

        if state in (vlc.State.Playing, vlc.State.Paused):
            if not self._reached_playing:
                self._reached_playing = True
                alog("player", f"playing \"{getattr(self.current_song, 'title', '')}\" "
                               f"(length {self.player.get_length() // 1000} s)")
                self._apply_volume()  # VLC can reset volume when audio output starts
                self._prefetch_neighbours()
                seek, self._restore_seek = getattr(self, "_restore_seek", None), None
                if seek and self.current_song is not None and seek[0] == self.current_song.key \
                        and getattr(getattr(self.current_song, "track", None), "source", "") not in ("podcast", "audiobook", "youtube"):
                    self.player.set_time(int(seek[1]))        # the song from last time: from where it was
                self._remember_session("playing")
            self._open_elapsed_ms = 0
            self._seen_length = max(self._seen_length, self.player.get_length())
            if self._pending_resume is not None and state == vlc.State.Playing:
                self.apply_pending_resume()
            if state == vlc.State.Playing and item_key(self.current_song):
                self.track_item_progress(self.player.get_time())
            if self.user_data.fade_seconds and state == vlc.State.Playing and self._xf is None:
                self._maybe_start_crossfade()
                if self._xf is None:
                    # Compare with what we last set, not what VLC reports: VLC's own number can be off by one
                    # after its internal rounding, and re-setting it every 100 ms made the sound stutter.
                    target = self._effective_volume(self._end_fade_gain())
                    if getattr(self, "_last_set_volume", None) != target:
                        self._last_set_volume = target
                        self.player.audio_set_volume(target)
            if not self.slider_being_moved:
                current_time = self.player.get_time()
                duration = self.player.get_length()
                if duration > 0 and current_time >= 0:
                    self.time_label.setText(format_time(current_time))
                    self.duration_label.setText(format_time(duration))
                    self.progress_slider.setValue(int((current_time / duration) * 1000))
            return

        if self._track_handled:
            return

        if state in (vlc.State.Ended, vlc.State.Error) and not self._reached_playing and self._stale_end():
            # Seen on Windows: right after a new link is handed to VLC, the player can still report how the
            # previous song finished ("Ended") for a moment. That was taken as "this link doesn't play", so every
            # streamed song was looked up 3 times and then saved to a file first (20+ s). The new media's own
            # state says whether it really ended.
            return

        if state == vlc.State.Ended and not self._reached_playing and self._known_length() > 0:
            # A very short song can start and finish between two progress checks.
            # VLC knew its length, so it really played (a broken file has length 0).
            self._reached_playing = True

        if state == vlc.State.Ended and self._reached_playing and self._known_length() <= 0:
            # VLC can say "Playing" for a moment on a file it can't read, then "Ended" with no length.
            self._reached_playing = False

        if state == vlc.State.Ended and self._reached_playing:
            # Natural end of the track: advance exactly once.
            self._track_handled = True
            self._consecutive_failures = 0
            self.progress_slider.setValue(1000)
            self._advance_after_current()
        elif state == vlc.State.Error or (state == vlc.State.Ended and not self._reached_playing):
            # VLC reports some unreadable files as "Ended" without ever playing.
            self._track_handled = True
            alog("error", f"VLC couldn't play \"{getattr(self.current_song, 'title', '')}\" (state {state})")
            if self._retry_stream():
                return
            self._handle_failed_track("could not be played (unsupported or corrupt file)")
        elif state in (vlc.State.Opening, vlc.State.Buffering, vlc.State.NothingSpecial):
            self._open_elapsed_ms += self.timer.interval()
            if self._open_elapsed_ms >= OPEN_TIMEOUT_MS:
                self._track_handled = True
                self.player.stop()
                self._handle_failed_track("took too long to open")

    def _stale_end(self):
        """True while the player's "Ended"/"Error" is left over from the previous song, not about the new one."""
        media = getattr(self, "_opened_media", None)
        if media is None:
            return False
        try:
            own = media.get_state()
        except Exception:
            return False
        if own in (vlc.State.Ended, vlc.State.Error, vlc.State.Stopped):
            return False
        return time.monotonic() - getattr(self, "_opened_at", 0) < 15     # never wait forever on a stuck link

    def set_album_cover(self, path):
        self.album_cover.setPixmap(rounded(load_pixmap(path), 56, 4))

    # ==================================================================
    # Pages
    # ==================================================================
    def _gradient_header(self, pixmap, kind, title, top_colour, play_slot, extra_buttons=()):
        """Spotify-style page header: big artwork, kind, huge title, meta line,
        green play button and pill buttons, over a colour gradient."""
        frame = QFrame()
        frame.setObjectName("gradHeader")
        frame.setStyleSheet(
            f"#gradHeader {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {top_colour},"
            f" stop:0.75 {QColor(top_colour).darker(260).name()}, stop:1 {theme.PANEL});"
            f" border-top-left-radius: {theme.RADIUS}px; border-top-right-radius: {theme.RADIUS}px; }}")
        hv = QVBoxLayout(frame)
        hv.setContentsMargins(24, 24, 24, 12)
        hv.setSpacing(18)
        row = QHBoxLayout()
        row.setSpacing(24)
        art = QLabel()
        art.setFixedSize(200, 200)
        art.setStyleSheet("background: transparent;")
        art.setPixmap(rounded(pixmap, 200, 6))
        row.addWidget(art)
        info = QVBoxLayout()
        info.addStretch()
        k = QLabel(kind)
        k.setStyleSheet("color: white; font-size: 14px; font-weight: 600; background: transparent;")
        t = QLabel(title)
        t.setStyleSheet("color: white; font-size: 56px; font-weight: 800; background: transparent;")
        meta = QLabel("")
        meta.setStyleSheet("color: rgba(255,255,255,0.8); font-size: 14px; font-weight: 600; background: transparent;")
        meta.setWordWrap(True)
        for w in (k, t, meta):
            info.addWidget(w)
        row.addLayout(info, 1)
        hv.addLayout(row)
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
        play.clicked.connect(play_slot)
        actions.addWidget(play)
        for text, slot, green in extra_buttons:
            b = QPushButton(text)
            if text.startswith("⬇ "):                  # crisp drawn icon instead of the emoji arrow
                b.setText(text[2:])
                b.setIcon(icons.download("#000000" if green else theme.TEXT, 18))
                b.setIconSize(QSize(18, 18))
            b.setStyleSheet(theme.GREEN_PILL if green else theme.PILL)
            b.setFixedHeight(36 if green else 32)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.clicked.connect(slot)
            actions.addWidget(b)
        actions.addStretch()
        hv.addLayout(actions)
        return frame, meta

    @staticmethod
    def _page_title(text):
        title = QLabel(text)
        title.setStyleSheet("font-size: 24px; font-weight: bold; color: white;")
        return title

    @staticmethod
    def _muted_label(text):
        from core.i18n import tr
        lbl = QLabel(tr(text))
        lbl.setStyleSheet("color: #b3b3b3; font-size: 14px;")
        lbl.setWordWrap(True)
        return lbl

    # --- Home -------------------------------------------------------------
    def setup_home_page(self):
        layout = QVBoxLayout(self.home_page)
        layout.setContentsMargins(0, 0, 0, 0)
        self.home_scroll = QScrollArea()
        self.home_scroll.setWidgetResizable(True)
        self.home_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.home_scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        self.home_scroll.installEventFilter(self)
        layout.addWidget(self.home_scroll)
        self._home_shelves = []
        self._home_refresh_timer = QTimer(self)
        self._home_refresh_timer.setSingleShot(True)
        self._home_refresh_timer.timeout.connect(self.refresh_home)
        loading = self._muted_label("Loading your music…")
        loading.setContentsMargins(24, 24, 24, 24)
        theme.replace_scroll_widget(self.home_scroll, loading)

    def set_home_chip(self, key):
        self._home_chip = key
        self.refresh_home()

    @staticmethod
    def _greeting():
        import datetime
        h = datetime.datetime.now().hour
        return "Good morning" if h < 12 else ("Good afternoon" if h < 18 else "Good evening")

    def schedule_home_refresh(self):
        self._home_refresh_timer.start(300)

    def refresh_home(self):
        content = QWidget()
        content.setObjectName("homeContent")
        # Soft gradient at the top, like Spotify's Home.
        content.setStyleSheet("#homeContent { background: qlineargradient(x1:0, y1:0, x2:0, y2:1,"
                              " stop:0 #1f2a26, stop:0.28 #121212, stop:1 #121212); }")
        v = QVBoxLayout(content)
        v.setContentsMargins(24, 20, 24, 24)
        v.setSpacing(8)
        self._home_shelves = []
        self._home_tiles = []

        # Chips like Spotify's Home: All / Music / Podcasts / Audiobooks
        chip_row = QHBoxLayout()
        chip_row.setSpacing(8)
        chip = getattr(self, "_home_chip", "all")
        for key, label in (("all", "All"), ("music", "Music"), ("podcasts", "Podcasts"), ("audiobooks", "Audiobooks")):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setChecked(key == chip)
            b.setFixedHeight(32)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(theme.CHIP)
            b.clicked.connect(lambda _=False, k=key: self.set_home_chip(k))
            chip_row.addWidget(b)
        chip_row.addStretch()
        v.addLayout(chip_row)
        v.addSpacing(6)

        hello = QLabel(self._greeting())
        hello.setStyleSheet(f"color: {theme.TEXT}; font-size: 32px; font-weight: 800; background: transparent;")
        v.addWidget(hello)
        v.addSpacing(8)

        def shelf(title, cards, all_rows=False):
            if not cards:
                return
            v.addSpacing(18)
            head = QLabel(title)
            head.setStyleSheet(f"color: {theme.TEXT}; font-size: 22px; font-weight: 700; background: transparent;")
            v.addWidget(head)
            grid = QGridLayout()
            grid.setHorizontalSpacing(4)
            grid.setVerticalSpacing(4)
            grid.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop)
            v.addLayout(grid)
            self._home_shelves.append({"grid": grid, "cards": cards, "all": all_rows, "cols": 0})

        if chip in ("podcasts", "audiobooks"):
            if chip == "podcasts":
                shelf("Continue listening", self._continue_cards(("podcast", "youtube")))
                shelf("Your shows", self._show_cards(self.followed_shows()), all_rows=True)
                if self._top_shows:
                    shelf("Top podcasts", self._show_cards(self._top_shows), all_rows=True)
                elif self.online_enabled and self._top_shows is None:
                    from core import podcasts as _pods
                    from .shows_controller import country_code
                    self._top_shows = []
                    self.online_call(_pods.top_shows, self.net, country_code(),
                                     on_done=lambda r: (setattr(self, "_top_shows", r), self.schedule_home_refresh()),
                                     on_error=lambda e: setattr(self, "_top_shows", None))
                more = ("Find podcasts", self.show_podcasts)
            else:
                shelf("Continue listening", self._continue_cards(("audiobook",)))
                shelf("Your audiobooks", self._book_cards(self.saved_books()), all_rows=True)
                if self._popular_books:
                    shelf("Popular free audiobooks", self._book_cards(self._popular_books), all_rows=True)
                elif self.online_enabled and self._popular_books is None:
                    from core import audiobooks as _books
                    self._popular_books = []
                    self.online_call(_books.popular, self.net,
                                     on_done=lambda r: (setattr(self, "_popular_books", r), self.schedule_home_refresh()),
                                     on_error=lambda e: setattr(self, "_popular_books", None))
                more = ("Find audiobooks", self.show_audiobooks)
            if not self._home_shelves:
                v.addWidget(self._muted_label("Nothing here yet." + ("" if self.online_enabled else
                                              " Turn on Online features (Settings) to find shows and books.")))
            btn = QPushButton(more[0])
            btn.setStyleSheet(theme.PILL)
            btn.setFixedHeight(32)
            btn.setCursor(Qt.CursorShape.PointingHandCursor)
            btn.clicked.connect(more[1])
            v.addSpacing(12)
            v.addWidget(btn, alignment=Qt.AlignmentFlag.AlignLeft)
            v.addStretch()
            theme.replace_scroll_widget(self.home_scroll, content)
            self._relayout_home()
            return

        if not self.songs and not self.playlists:
            # Nothing at all yet (no music files and no playlists). Laid out like Spotify's Settings ("Show songs
            # from"): a bold heading, grey help text, then the folders in white. With playlists (even if every song
            # in them streams), Home shows them instead, like Spotify's.
            head = QLabel("No music found yet")
            head.setStyleSheet("color: #ffffff; font-size: 16px; font-weight: 700;")
            v.addWidget(head)
            v.addWidget(self._muted_label("Add .mp3, .wav, .flac, .ogg or .m4a files to one of your music folders, "
                                          "or add a folder below."))
            v.addSpacing(8)
            sub = QLabel("Show songs from")
            sub.setStyleSheet("color: #ffffff; font-size: 14px; font-weight: 700;")
            v.addWidget(sub)
            for f in self.user_data.music_folders or []:
                row = QLabel(f)
                row.setStyleSheet("color: #ffffff; font-size: 14px;")
                v.addWidget(row)
            if not self.user_data.music_folders:
                v.addWidget(self._muted_label("No folders yet."))
            add = QPushButton("Add a music folder")                  # straight to the folder picker
            add.setObjectName("addMusicFolder")
            # Spotify's outlined pill (its Settings → "Add a source"): grey outline, white bold text.
            add.setStyleSheet("QPushButton#addMusicFolder { color: #ffffff; background: transparent; border: 1px solid"
                              " #7c7c7c; border-radius: 16px; padding: 0 16px; font-size: 14px; font-weight: 700; }"
                              " QPushButton#addMusicFolder:hover { border-color: #ffffff; }")
            add.setFixedHeight(32)
            add.setCursor(Qt.CursorShape.PointingHandCursor)
            add.clicked.connect(self._choose_music_folder)
            v.addSpacing(12)
            v.addWidget(add, alignment=Qt.AlignmentFlag.AlignLeft)
            v.addStretch()
            theme.replace_scroll_widget(self.home_scroll, content)
            return

        # Quick tiles: Your Songs, To download, playlists.
        quick = QGridLayout()
        quick.setSpacing(8)
        tiles = [(self.library_panel._special_songs, "Your Songs", self.show_library,
                  lambda: self.play_song(self.songs[0], queue=self.songs, source="Your Songs"), "Your Songs")] \
            if self.songs else []
        if self.user_data.save_for_later:
            tiles.append((self.library_panel._special_saved, "To download", self.show_saved,
                          lambda: self._play_saved(sorted(self.user_data.save_for_later)[0]), "Saved:"))
        for pl in self.playlists[:8 - len(tiles)]:
            tiles.append((cover_thumb(pl.cover_path, 64), pl.name, lambda p=pl: self.show_playlist(p),
                          lambda p=pl: self.play_playlist(p), pl.name))
        playing = self.pq.source_name if self.current_song is not None else ""
        for i, (pm, name, open_fn, play_fn, src) in enumerate(tiles):
            t = QuickTile(pm, name, playing=bool(playing) and (playing == src or playing.startswith(src)))
            t.clicked.connect(open_fn)
            t.play_clicked.connect(play_fn)
            quick.addWidget(t, i // 4, i % 4)
        self._home_quick = quick
        v.addLayout(quick)

        if chip == "all":
            shelf("Continue listening", self._continue_cards(("podcast", "youtube", "audiobook")))
            shelf("Your shows and audiobooks", self._show_cards(self.followed_shows()) + self._book_cards(self.saved_books()))

        if chip in ("all", "music"):
            shelf("Made for you", self._made_for_you_cards())
            shelf(self._country_title(), self._country_cards())

        recent = list(self.pq.recent)[:20]              # streamed songs too: they play just the same
        rc = []
        for song in recent:
            c = Card(cover_thumb(song.album_cover_path, 160), song.title, song.artist)
            c.clicked.connect(lambda s=song: self.play_song(s, queue=recent, source="Recently played"))
            c.play_clicked.connect(lambda s=song: self.play_song(s, queue=recent, source="Recently played"))
            c.context_requested.connect(lambda pos, s=song: self._show_song_menu(s, pos, queue=recent, source="Recently played"))
            rc.append(c)
        shelf("Recently played", rc)

        pc = []
        for pl in self.playlists:
            n = len(pl.songs)
            c = Card(cover_thumb(pl.cover_path, 160), pl.name, f"Playlist • {n} song{'s' if n != 1 else ''}")
            c.clicked.connect(lambda p=pl: self.show_playlist(p))
            c.play_clicked.connect(lambda p=pl: self.play_playlist(p))
            c.context_requested.connect(lambda pos, p=pl: self._playlist_context_menu(p, pos))
            pc.append(c)
        shelf("Your playlists", pc)

        sc = []
        for song in self.songs[:HOME_SONGS_LIMIT]:
            c = Card(cover_thumb(song.album_cover_path, 160), song.title, song.artist)
            c.clicked.connect(lambda s=song: self.play_song(s, queue=self.songs, source="Your Songs"))
            c.play_clicked.connect(lambda s=song: self.play_song(s, queue=self.songs, source="Your Songs"))
            c.context_requested.connect(lambda pos, s=song: self._show_song_menu(s, pos, queue=self.songs, source="Your Songs"))
            sc.append(c)
        self._home_tiles = sc
        shelf("Your songs", sc, all_rows=True)
        if len(self.songs) > HOME_SONGS_LIMIT:
            more = QPushButton(f"Show all {len(self.songs)} songs")
            more.setStyleSheet(theme.PILL)
            more.setFixedHeight(32)
            more.setCursor(Qt.CursorShape.PointingHandCursor)
            more.clicked.connect(self.show_library)
            v.addWidget(more, alignment=Qt.AlignmentFlag.AlignLeft)
        v.addStretch()
        theme.replace_scroll_widget(self.home_scroll, content)
        self._relayout_home()

    # --- Made for you: Discover Weekly, Daily Mixes, Release Radar (core/discovery.py, made on this computer) ---
    MFY_COLOURS = {"Discover Weekly": ("#3d1fa0", "#1a8f7a"), "Release Radar": ("#1a5a8f", "#c03a5a"),
                   "Daily Mix": ("#8a5a1a", "#1a1a1a")}

    def _mfy_cover(self, title, subtitle_art=None, n=0):
        """Spotify-like cover: a colour gradient (or the artist's picture) with the playlist's name on it."""
        from PyQt6.QtGui import QImage, QLinearGradient, QFont
        folder = os.path.join(self.storage.data_dir, "covers")
        os.makedirs(folder, exist_ok=True)
        path = os.path.join(folder, "mfy_" + "".join(c for c in title.lower() if c.isalnum()) + ".png")
        img = QImage(400, 400, QImage.Format.Format_ARGB32)
        p = QPainter(img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        a, b = self.MFY_COLOURS.get(title, ("#2a2a2a", "#121212"))
        if title.startswith("Daily"):
            hues = ["#c0392b", "#2e86c1", "#28a745", "#8e44ad"]
            a, b = hues[(n - 1) % 4], "#121212"
        g = QLinearGradient(0, 0, 400, 400)
        g.setColorAt(0, QColor(a))
        g.setColorAt(1, QColor(b))
        p.fillRect(0, 0, 400, 400, g)
        if subtitle_art is not None and not subtitle_art.isNull():
            p.setOpacity(0.55)
            p.drawPixmap(0, 0, subtitle_art.scaled(400, 400, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                   Qt.TransformationMode.SmoothTransformation))
            p.setOpacity(1.0)
        f = QFont(self.font())
        f.setPixelSize(44)
        f.setBold(True)
        p.setFont(f)
        p.setPen(QColor("#ffffff"))
        p.drawText(QRectF(24, 230, 352, 150), Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom
                   | Qt.TextFlag.TextWordWrap, title)
        p.end()
        img.save(path, "PNG")
        return path

    def _made_for_you_cards(self):
        """Cards for the Made for you playlists (made in the background, then Home is refreshed once)."""
        from core import discovery
        if not self.online_enabled or len(self.user_data.listens) < 5:
            return []
        data = getattr(self, "_mfy", None)
        key = (discovery.week_seed(), discovery.day_seed(), discovery.radar_seed(), len(self.user_data.listens) // 50,
               int(__import__("time").time() // (3 * 3600)))          # daylist changes through the day
        if data is None or data.get("key") != key:
            if not getattr(self, "_mfy_busy", False):
                self._mfy_busy = True
                listens = self.taste_listens()
                known = {(discovery._norm(s.artist), discovery._norm(s.title)) for s in self.songs}

                def work():
                    out = {"key": key, "lists": []}
                    try:
                        dw = discovery.discover_weekly(self.online, listens, known)
                        if dw:
                            out["lists"].append(("Discover Weekly", "Your weekly mixtape of fresh music", dw))
                    except Exception:
                        pass
                    try:
                        rr = discovery.release_radar(self.online, listens)
                        if rr:
                            out["lists"].append(("Release Radar", "New music from artists you listen to", rr))
                    except Exception:
                        pass
                    try:
                        for m in discovery.daily_mixes(self.online, listens):
                            out["lists"].append((m["title"], m["subtitle"], m["tracks"]))
                    except Exception:
                        pass
                    try:
                        dl = discovery.daylist(self.online, listens)
                        if dl:
                            out["lists"].insert(0, (dl["title"], dl["subtitle"], dl["tracks"]))
                    except Exception:
                        pass
                    for mood, _label in discovery.MOODS[:3]:
                        try:
                            mm = discovery.mood_mix(self.online, mood, listens)
                            if mm:
                                out["lists"].append((mm["title"], mm["subtitle"], mm["tracks"]))
                        except Exception:
                            pass
                    return out

                def done(out):
                    self._mfy_busy = False
                    self._mfy = out
                    if self.stack.currentWidget() is self.home_page:
                        self.refresh_home()

                def failed(_e):
                    self._mfy_busy = False
                self.online_call(work, on_done=done, on_error=failed, lane="songs")
            if data is None:
                return []
        cards = []
        for i, (title, subtitle, tracks) in enumerate(data.get("lists") or []):
            n = int(title.rsplit(" ", 1)[-1]) if title.startswith("Daily Mix") else 0
            cover = self._mfy_cover(title, n=n)
            c = Card(cover_thumb(cover, 160), title, subtitle)
            c.clicked.connect(lambda t=title, s=subtitle, tr=tracks, cv=cover: self._open_made_for_you(t, s, tr, cv))
            c.play_clicked.connect(lambda t=title, tr=tracks: self._play_made_for_you(t, tr))
            cards.append(c)
        return cards

    def _country_title(self):
        from PyQt6.QtCore import QLocale
        name = QLocale.territoryToString(QLocale().territory()) if hasattr(QLocale, "territoryToString") else ""
        return f"Top songs in {name}" if name else "Top songs"

    def _country_cards(self):
        """Most played songs in your country (Apple's public charts; only the country code is sent)."""
        if not self.online_enabled:
            return []
        data = getattr(self, "_country_top", None)
        if data is None or time.time() - data[0] > 12 * 3600:
            if not getattr(self, "_country_busy", False):
                self._country_busy = True
                from core.online.providers import country_top_songs
                from .shows_controller import country_code

                def done(tracks):
                    self._country_busy = False
                    self._country_top = (time.time(), tracks)
                    if tracks and self.stack.currentWidget() is self.home_page:
                        self.refresh_home()

                def failed(_e):
                    self._country_busy = False
                    self._country_top = (time.time(), [])
                def work():
                    tracks = country_top_songs(self.net, country_code(), 50)
                    for t in tracks[:20]:                     # covers first, so the shelf shows them at once
                        try:
                            self.net.get_image(t.cover_url)
                        except Exception:
                            pass
                    return tracks
                self.online_call(work, on_done=done, on_error=failed)
            if data is None:
                return []
        songs = self.radio_items(self._allowed(data[1]))
        for song in songs:
            if getattr(song, "is_remote", False) and song.track.cover_url:
                song.album_cover_path = self.net.cached_image(song.track.cover_url) or song.album_cover_path
        title = self._country_title()
        cards = []
        for song in songs[:20]:
            c = Card(cover_thumb(song.album_cover_path, 160), song.title, song.artist)
            c.clicked.connect(lambda s=song: self.play_song(s, queue=songs, source=title))
            c.play_clicked.connect(lambda s=song: self.play_song(s, queue=songs, source=title))
            c.context_requested.connect(lambda pos, s=song: self._show_song_menu(s, pos, queue=songs, source=title))
            cards.append(c)
        return cards

    def _open_made_for_you(self, title, subtitle, tracks, cover):
        songs = self.radio_items(self._allowed(tracks))
        self.collection_table.mark_pending = True
        self.collection_table.download_state = self.downloads.state
        self._show_collection("Made for you", title, songs, cover, f"{subtitle}  •  {len(songs)} songs",
                              ("madeforyou", title),
                              extra_buttons=(("Save to Your Library",
                                              lambda: self.save_songs_as_playlist(title, songs), False),))
        self.fetch_covers(songs, limit=len(songs))

    def _play_made_for_you(self, title, tracks):
        songs = self.radio_items(self._allowed(tracks))
        if songs:
            self.play_song(songs[0], queue=songs, source=title)

    def _relayout_home(self):
        """Fit as many card columns as the width allows. Shelves show one row;
        'Your songs' shows everything."""
        width = self.home_scroll.viewport().width() - 48
        card_w = 184 + 4
        cols = max(1, width // card_w)
        quick = getattr(self, "_home_quick", None)
        if quick is not None:
            qcols = 4 if width >= 900 else 2
            items = [quick.itemAt(i).widget() for i in range(quick.count())]
            for w in items:
                quick.removeWidget(w)
            for i, w in enumerate(items):
                quick.addWidget(w, i // qcols, i % qcols)
        for sh in getattr(self, "_home_shelves", []):
            if sh["cols"] == cols:
                continue
            try:
                sh["grid"].count()
            except RuntimeError:          # Home was rebuilt meanwhile; these cards are gone
                continue
            sh["cols"] = cols
            grid = sh["grid"]
            for c in sh["cards"]:
                grid.removeWidget(c)
            for i, c in enumerate(sh["cards"]):
                # Always put the card in the grid FIRST: show() on a card that isn't inside the window yet
                # opens it as a little window of its own (the "Sevbify mini-window" from the beta.6 test).
                hidden = not sh["all"] and i >= cols
                grid.addWidget(c, (i // cols) if not hidden else 0, (i % cols) if not hidden else 0)
                c.setVisible(not hidden)

    def eventFilter(self, obj, event):
        if obj is getattr(self, "home_scroll", None) and event.type() == QEvent.Type.Resize:
            # The inner viewport is resized just after this event; measure it then.
            QTimer.singleShot(0, self._relayout_home)
        elif obj is getattr(self, "playlist_page", None) and event.type() == QEvent.Type.Resize:
            QTimer.singleShot(0, self._fit_recommendations)
        return super().eventFilter(obj, event)

    # --- Search -----------------------------------------------------------
    def setup_search_page(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(20, 20, 20, 20)
        layout.setSpacing(10)
        self.search_page.setLayout(layout)

        # The search box itself is the pill in the top bar.
        self.search_input = self.top_bar.search_edit
        self.search_input.textChanged.connect(self.refresh_search_results)
        # Recent searches (like Spotify): a search you stayed on for a moment is remembered (not in a private session).
        self._search_memory = QTimer(self)
        self._search_memory.setSingleShot(True)
        self._search_memory.setInterval(2500)
        self._search_memory.timeout.connect(self._remember_typed_search)
        self.search_input.textChanged.connect(self._search_memory_restart)

        self.search_summary = self._muted_label("Search your library by song, artist or album.")
        layout.addWidget(self.search_summary)

        # "Browse all" (shown while the search box is empty): Podcasts, Audiobooks and music genres.
        self.browse_scroll = QScrollArea()
        self.browse_scroll.setWidgetResizable(True)
        self.browse_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.browse_scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        layout.addWidget(self.browse_scroll, 1)

        src = lambda: f"Search: {self.search_input.text().strip()}"
        # Results scroll as one page, like Spotify: chips, Top result + Songs, your songs, more songs, artists,
        # podcasts, audiobooks.
        self.results_scroll = QScrollArea()
        self.results_scroll.setWidgetResizable(True)
        self.results_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.results_scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        results = QWidget()
        results.setObjectName("searchResults")
        results.setStyleSheet("#searchResults { background: transparent; }")
        rl = QVBoxLayout(results)
        rl.setContentsMargins(0, 0, 0, 12)
        rl.setSpacing(10)
        self.results_scroll.setWidget(results)
        layout.addWidget(self.results_scroll, 1)
        self.results_scroll.hide()

        chips = QHBoxLayout()
        chips.setSpacing(8)
        self.search_chip = "all"
        self.search_chips = {}
        for key, label in (("all", "All"), ("songs", "Songs"), ("artists", "Artists"), ("albums", "Albums"),
                           ("playlists", "Playlists"), ("podcasts", "Podcasts"), ("audiobooks", "Audiobooks")):
            b = QPushButton(label)
            b.setCheckable(True)
            b.setChecked(key == "all")
            b.setFixedHeight(32)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(theme.CHIP)
            b.clicked.connect(lambda _=False, k=key: self.set_search_chip(k))
            chips.addWidget(b)
            self.search_chips[key] = b
        chips.addStretch()
        rl.addLayout(chips)

        # Top result (big card) and the first songs beside it
        self.search_top = QWidget()
        top = QHBoxLayout(self.search_top)
        top.setContentsMargins(0, 4, 0, 4)
        top.setSpacing(24)
        left = QVBoxLayout()
        left.addWidget(self._section_label("Top result"))
        self.top_result = QFrame()
        self.top_result.setObjectName("topResult")
        self.top_result.setCursor(Qt.CursorShape.PointingHandCursor)
        self.top_result.setFixedHeight(220)
        self.top_result.setMinimumWidth(320)
        self.top_result.setStyleSheet(f"#topResult {{ background: {theme.ELEVATED}; border-radius: 8px; }}"
                                      f" #topResult:hover {{ background: {theme.HOVER}; }}")
        tv = QVBoxLayout(self.top_result)
        tv.setContentsMargins(20, 20, 20, 20)
        self.top_art = QLabel()
        self.top_art.setFixedSize(92, 92)
        self.top_title = QLabel("")
        self.top_title.setStyleSheet("color: white; font-size: 30px; font-weight: 800; background: transparent;")
        self.top_title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.top_sub = QLabel("")
        self.top_sub.setStyleSheet(f"color: {theme.SUBDUED}; font-size: 14px; background: transparent;")
        tv.addWidget(self.top_art)
        tv.addStretch()
        tv.addWidget(self.top_title)
        tv.addWidget(self.top_sub)
        def top_pressed(e):
            # Left click plays it; right click opens the song's menu (it used to start playing too).
            if e.button() == Qt.MouseButton.RightButton:
                song = getattr(self, "_top_song", None)
                if song is not None:
                    queue = [x for x in self.search_table.songs_in_view() + self.web_table.songs_in_view()
                             if x is not None]
                    self._show_song_menu(song, e.globalPosition().toPoint(), queue=queue,
                                         source=f"Search: {self.search_input.text().strip()}")
            elif e.button() == Qt.MouseButton.LeftButton:
                self._play_top_result()
        self.top_result.mousePressEvent = top_pressed
        left.addWidget(self.top_result)
        top.addLayout(left, 2)
        right = QVBoxLayout()
        right.addWidget(self._section_label("Songs"))
        self.top_songs = TrackTable(sortable=False)
        self.top_songs.set_two_line_titles(True)
        self.top_songs.mark_pending = True
        self.top_songs.horizontalHeader().hide()
        self.top_songs.setColumnHidden(0, True)
        self.top_songs.setColumnHidden(3, True)
        self.top_songs.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.top_songs.play_requested.connect(lambda s, view: self.play_song(s, queue=view, source=src()))
        self.top_songs.context_requested.connect(
            lambda s, row, pos: self._show_song_menu(s, pos, queue=self.top_songs.songs_in_view(), source=src()))
        right.addWidget(self.top_songs)
        right.addStretch()
        top.addLayout(right, 3)
        rl.addWidget(self.search_top)
        self.search_top.hide()

        # "Did you mean …?" for a typo; only the finished search is checked (see core/online/spelling.py).
        self.did_you_mean = QPushButton("")
        self.did_you_mean.setCursor(Qt.CursorShape.PointingHandCursor)
        self.did_you_mean.setFlat(True)
        self.did_you_mean.setStyleSheet(f"QPushButton {{ color: {theme.TEXT}; background: transparent; border: none;"
                                        f" text-align: left; font-size: 15px; padding: 4px 0; }}"
                                        f" QPushButton:hover {{ text-decoration: underline; }}")
        self.did_you_mean.clicked.connect(self._use_did_you_mean)
        self.did_you_mean.hide()
        self._did_you_mean_text = ""
        rl.addWidget(self.did_you_mean)

        self.search_lib_header = self._section_label("In your library")
        rl.addWidget(self.search_lib_header)
        self.search_table = TrackTable(sortable=False)
        self.search_table.set_two_line_titles(True)
        self.search_table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.search_table.play_requested.connect(lambda s, view: self.play_song(s, queue=view, source=src()))
        self.search_table.context_requested.connect(
            lambda s, row, pos: self._show_song_menu(s, pos, queue=self.search_table.songs_in_view(), source=src()))
        rl.addWidget(self.search_table)

        self.search_web_header = self._section_label("More songs")
        rl.addWidget(self.search_web_header)
        self.search_web_status = self._muted_label("")
        rl.addWidget(self.search_web_status)
        self.web_table = TrackTable(sortable=False)
        self.web_table.set_two_line_titles(True)
        self.web_table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.web_table.mark_pending = True      # songs you don't have: greyed with ⬇ (online or offline)
        self.web_table.play_requested.connect(lambda s, view: self.play_song(s, queue=view, source=src()))
        self.web_table.context_requested.connect(
            lambda s, row, pos: self._show_song_menu(s, pos, queue=self.web_table.songs_in_view(), source=src()))
        rl.addWidget(self.web_table)
        # "On SoundCloud": music that isn't in the catalogue above (e.g. taken down elsewhere, or only uploaded
        # there). Playing or downloading one uses exactly that SoundCloud track.
        self.search_show_all = QPushButton("Show all songs")
        self.search_show_all.setCursor(Qt.CursorShape.PointingHandCursor)
        self.search_show_all.setStyleSheet("QPushButton { color: #b3b3b3; background: transparent; border: none;"
                                           " font-size: 14px; font-weight: 700; text-align: left; padding: 4px 16px; }"
                                           " QPushButton:hover { color: white; text-decoration: underline; }")
        self.search_show_all.clicked.connect(lambda: self.set_search_chip("songs"))
        self.search_show_all.hide()
        self.sc_header = self._section_label("On SoundCloud")
        self.sc_header.hide()
        rl.addWidget(self.sc_header)
        self.sc_table = TrackTable(sortable=False)
        self.sc_table.set_two_line_titles(True)
        self.sc_table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.sc_table.mark_pending = True
        self.sc_table.play_requested.connect(lambda s, view: self.play_song(s, queue=view, source=src()))
        self.sc_table.context_requested.connect(
            lambda s, row, pos: self._show_song_menu(s, pos, queue=self.sc_table.songs_in_view(), source=src()))
        self.sc_table.hide()
        rl.addWidget(self.sc_table)
        rl.addWidget(self.search_show_all)
        self.search_more = QVBoxLayout()              # Artists / Podcasts / Audiobooks shelves (filled per search)
        self.search_more_box = QWidget()
        self.search_more_box.setLayout(self.search_more)
        self.search_more.setContentsMargins(0, 0, 0, 0)
        rl.addWidget(self.search_more_box)
        rl.addStretch()

        self._web_search_timer = QTimer(self)
        self._web_search_timer.setSingleShot(True)
        self._web_search_timer.timeout.connect(self._run_web_search)
        self._web_query_shown = None
        for w in (self.search_lib_header, self.search_table, self.search_web_header,
                  self.search_web_status, self.web_table):
            w.hide()
        self._online_hooks.append(lambda: self.refresh_search_results())

    @staticmethod
    def _section_label(text):
        from core.i18n import tr
        lbl = QLabel(tr(text))
        lbl.setStyleSheet("color: white; font-size: 18px; font-weight: bold; padding-top: 6px;")
        return lbl

    def search(self, query: str):
        query = query.strip()
        if not query:
            return []
        exact = [s for s in self.songs if s.matches(query)]
        if exact:
            return exact
        from core.models import close_matches
        return close_matches(self.songs, query)          # small typos still find your own songs

    def show_browse(self):
        if self.search_input.text():
            self.search_input.clear()
        self.show_search(select=False)

    # --- Your Sevbify profile (Settings ▸ Your Library): one small file, never uploaded ---------------------
    @staticmethod
    def _profile_track(song):
        if getattr(song, "is_remote", False):
            return song.track.to_dict()
        d = {"title": song.title, "artist": song.artist, "album": song.album,
             "duration_ms": int(song.duration or 0), "file": os.path.basename(song.file_path or "")}
        return {k: v for k, v in d.items() if v}

    def profile_data(self):
        u = self.user_data
        settings = {"online": bool(self.online_enabled), "explicit_ok": bool(u.explicit_ok), "autoplay": bool(u.autoplay),
                    "song_quality": getattr(u, "download_quality", "best"),
                    "show_playlist_origin": bool(getattr(u, "show_playlist_origin", False)),
                    "skip_sponsors": bool(getattr(u, "skip_sponsors", True)),
                    "lyrics": bool(getattr(u, "lyrics_enabled", True)), "shuffle": bool(self.pq.shuffle),
                    "repeat": self.pq.repeat}
        return {"from": sys.platform, "folders": list(u.folders),
                "playlists": [{"name": p.name, "folder": p.folder, "origin": getattr(p, "origin", ""),
                               "cover_url": p.custom_cover if str(p.custom_cover).startswith("http") else "",
                               "created": p.created, "tracks": [self._profile_track(s) for s in p.songs]}
                              for p in self.playlists],
                "shows": list(u.shows), "books": list(u.books),
                "resume": {k: v.get("ms", 0) for k, v in u.resume.items() if isinstance(v, dict)},
                "recent": [self._profile_track(s) for s in list(self.pq.recent)[:50]],
                "searches": list(u.recent_searches), "settings": settings}

    def export_profile(self, path=None):
        from core import profile
        if path is None:
            start = os.path.join(os.path.expanduser("~"), "Sevbify profile" + profile.EXTENSION)
            path, _ = QFileDialog.getSaveFileName(self, "Export your Sevbify profile", start,
                                                  "Sevbify profile (*.sevbify)")
            if not path:
                return None
        if not path.lower().endswith(profile.EXTENSION):
            path += profile.EXTENSION
        try:
            profile.save(path, self.profile_data())
        except OSError as e:
            self.show_status(f"⚠ Couldn't save your profile: {e}", 8000)
            return None
        self.show_status(f"Profile saved: {os.path.basename(path)} ({os.path.getsize(path) // 1024 + 1} KB). "
                         "Open it in Sevbify on any device.", kind="info", timeout_ms=8000)
        return path

    def import_profile(self, path=None):
        """Adds what's in a profile: playlists (never replacing yours; same playlist twice is skipped), folders,
        podcasts, audiobooks, positions, recent searches and settings. Songs you have play from your files."""
        from core import profile
        from core.online.models import OnlineTrack
        if path is None:
            path, _ = QFileDialog.getOpenFileName(self, "Import a Sevbify profile", os.path.expanduser("~"),
                                                  "Sevbify profile (*.sevbify);;All files (*)")
            if not path:
                return None
        try:
            d = profile.load(path)
        except (OSError, profile.ProfileError) as e:
            self.show_status(f"⚠ {e}", 8000)
            return None
        u = self.user_data
        for f in d["folders"]:
            if f not in u.folders:
                u.folders.append(f)
        added = 0
        for p in d["playlists"]:
            if any(x.name.casefold() == p["name"].casefold() and
                   profile.same_playlist([self._profile_track(s) for s in x.songs], p["tracks"]) for x in self.playlists):
                continue
            name = profile.merge_names([x.name for x in self.playlists], p["name"])
            pl = self._create_imported_playlist(name, [("track", OnlineTrack.from_dict(t)) for t in p["tracks"]],
                                                p.get("cover_url", ""), origin=p.get("origin", ""))
            if pl is not None:
                pl.folder = p.get("folder", "") if p.get("folder", "") in u.folders else ""
                added += 1
        have = {podcasts_key(s) for s in u.shows}
        for s in d["shows"]:
            if podcasts_key(s) not in have:
                u.shows.append(s)
        have_books = {b.get("identifier") for b in u.books}
        u.books.extend(b for b in d["books"] if b.get("identifier") not in have_books)
        for k, ms in d["resume"].items():
            u.resume.setdefault(k, {"ms": ms, "t": 0})
        u.recent_searches = list(dict.fromkeys(u.recent_searches + d["searches"]))[:30]
        mapped = {"online": "online_enabled", "explicit_ok": "explicit_ok", "autoplay": "autoplay",
                  "song_quality": "download_quality", "show_playlist_origin": "show_playlist_origin",
                  "skip_sponsors": "skip_sponsors", "lyrics": "lyrics_enabled"}
        values = {mapped[k]: v for k, v in d["settings"].items() if k in mapped}
        if values.get("download_quality") not in (None, "best", "mp3", "small"):
            values.pop("download_quality")
        if values:
            self.apply_settings(values)
        self.save_now()
        self.display_playlists()
        self._refresh_library_panel()
        self.show_status(f"Profile imported: {added} playlist{'s' if added != 1 else ''} added"
                         f"{' (the rest were already here)' if added < len(d['playlists']) else ''}.",
                         kind="info", timeout_ms=8000)
        return added

    def _search_memory_restart(self, _text=""):
        self._search_memory.start()
        dym = getattr(self, "did_you_mean", None)
        if dym is not None and (_text or "").strip() != getattr(self, "_did_you_mean_text", ""):
            dym.hide()

    def _remember_typed_search(self):
        self.remember_search(self.search_input.text())
        self._check_spelling(self.search_input.text())

    def _check_spelling(self, text):
        """After a search has settled: if its results look unrelated, show results for DuckDuckGo's corrected
        spelling instead, like Google ("Showing results for …" with "Search instead for …")."""
        from core.online import spelling
        query = (text or "").strip()
        if query == getattr(self, "_did_you_mean_text", "") and self.did_you_mean.isVisible():
            return                                           # already showing the corrected results
        self.did_you_mean.hide()
        if len(query) < 3 or not self.online_enabled or self._web_query_shown != query \
                or query == getattr(self, "_search_as_typed", None):
            return
        shown = list(self.search_table.songs_in_view()) + list(self.web_table.songs_in_view())
        if not spelling.looks_wrong(query, shown):
            return

        def done(better):
            if better and self.search_input.text().strip() == query:
                from core.i18n import tr
                self._did_you_mean_text = better
                self._corrected_from = query
                self.search_input.setText(better)            # results for the right spelling straight away
                self.did_you_mean.setText(f"{tr('Showing results for')} “{better}”  ·  "
                                          f"{tr('Search instead for')} “{query}”")
                self.did_you_mean.show()
        self.online_call(spelling.did_you_mean, self.net, self.online, query, shown,
                         on_done=done, on_error=lambda _e: None)

    def _use_did_you_mean(self):
        """"Search instead for …": back to exactly what was typed (and don't correct it again)."""
        original = getattr(self, "_corrected_from", "")
        if original:
            self.did_you_mean.hide()
            self._search_as_typed = original
            self._did_you_mean_text = ""
            self.search_input.setText(original)

    def remember_search(self, text):
        q = (text or "").strip()
        if len(q) < 2 or self.private_session:
            return
        searches = [s for s in self.user_data.recent_searches if s.casefold() != q.casefold()]
        self.user_data.recent_searches = [q] + searches[:29]
        self.schedule_save()

    def clear_recent_searches(self):
        self.user_data.recent_searches = []
        self.schedule_save()
        self.refresh_browse()

    def _is_connected(self):
        """The computer can reach the internet. The system's word decides where it can tell (one music site timing out
        is not "offline"); only where it can't does our own last request decide."""
        conn = getattr(self, "connection", None)
        if conn is not None and not conn.connected:
            return False
        if conn is not None and getattr(conn, "known", False):
            return True
        return self.net.online is not False

    def _web_on(self):
        from core.offline_logic import web_on
        return web_on(self.online_enabled, self._is_connected())

    def _connection_changed(self, connected):
        """The system says the connection dropped or came back while the app is open."""
        if connected:
            self.net.online = None                    # forget an earlier failed request: ask again
        self._update_online_indicator()
        self.refresh_browse()
        if self.search_input.text().strip():
            self.refresh_search_results()

    def _offline_try_again(self):
        self.net.online = None
        if getattr(self, "connection", None) is not None:
            self.connection.recheck()
        self._update_online_indicator()
        self.refresh_browse()

    def _offline_search_block(self, v):
        """Offline (or Online features off): Search is still useful, for your own music. No Podcasts/Audiobooks tiles."""
        from core.offline_logic import reason, can_try_again
        v.addWidget(self._muted_label(reason(self.online_enabled, self._is_connected())))
        rows = [("Your Songs", self.show_library)]
        if self.pq.recent:
            rows.append(("Recently played", lambda: self.play_song(self.pq.recent[0], queue=list(self.pq.recent),
                                                                   source="Recently played")))
        for label, action in rows:
            b = QPushButton(label)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(f"QPushButton {{ color: {theme.TEXT}; background: transparent; border: none; text-align: left;"
                            f" font-size: 16px; padding: 10px 8px; }} QPushButton:hover {{ background: {theme.HOVER}; }}")
            b.clicked.connect(lambda _=False, a=action: a())
            v.addWidget(b)
        if can_try_again(self.online_enabled, self._is_connected()):
            again = QPushButton("Try again")
            again.setCursor(Qt.CursorShape.PointingHandCursor)
            again.setStyleSheet(f"QPushButton {{ color: {theme.TEXT}; background: transparent; border: 1px solid {theme.SUBDUED};"
                                f" border-radius: 16px; padding: 6px 18px; font-weight: 700; }}"
                                f" QPushButton:hover {{ background: {theme.HOVER}; }}")
            again.clicked.connect(self._offline_try_again)
            v.addWidget(again, 0, Qt.AlignmentFlag.AlignLeft)

    def refresh_browse(self):
        from .shows_page import TileGrid, section_title
        from core.offline_logic import search_hint
        from core.i18n import tr
        self.search_input.setPlaceholderText(tr(search_hint(self._web_on())))
        content = QWidget()
        content.setObjectName("browseContent")
        content.setStyleSheet("#browseContent { background: transparent; }")
        v = QVBoxLayout(content)
        v.setContentsMargins(0, 8, 0, 8)
        if self.user_data.recent_searches:
            head = QHBoxLayout()
            head.addWidget(section_title("Recent searches"))
            head.addStretch()
            clear = QPushButton("Clear recent searches")
            clear.setCursor(Qt.CursorShape.PointingHandCursor)
            clear.setStyleSheet(f"QPushButton {{ color: {theme.SUBDUED}; background: transparent; border: none;"
                                f" font-weight: 700; }} QPushButton:hover {{ color: {theme.TEXT}; }}")
            clear.clicked.connect(self.clear_recent_searches)
            head.addWidget(clear)
            v.addLayout(head)
            chips = QHBoxLayout()
            chips.setContentsMargins(8, 0, 8, 8)
            for q in self.user_data.recent_searches[:8]:
                b = QPushButton(q)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.setStyleSheet(f"QPushButton {{ color: {theme.TEXT}; background: {theme.ELEVATED}; border: none;"
                                f" border-radius: 15px; padding: 6px 14px; }} QPushButton:hover {{ background: {theme.HOVER}; }}")
                b.clicked.connect(lambda _=False, q=q: self.search_input.setText(q))
                chips.addWidget(b)
            chips.addStretch()
            v.addLayout(chips)
        if self._web_on():
            v.addWidget(section_title("Browse all"))
            v.addSpacing(8)
            v.addWidget(TileGrid(self.browse_tiles()))
            if not self._genres:
                v.addWidget(self._muted_label("Loading music genres…" if self._genres == [] else ""))
        else:
            self._offline_search_block(v)
        v.addStretch()
        theme.replace_scroll_widget(self.browse_scroll, content)

    def refresh_search_results(self, *_):
        query = self.search_input.text().strip()
        self.browse_scroll.setVisible(not query)
        self.results_scroll.setVisible(bool(query))
        if query != getattr(self, "_extra_query", None):
            self._extra_query = query
            self._extra_results = {}
            self._clear_search_more()
        if not query:
            # Genres are only fetched once you actually look at Browse.
            if self._genres is None and self.online_enabled and self.stack.currentWidget() is self.search_page:
                self.load_genres(then=self.refresh_browse)
            self.refresh_browse()
            for w in (self.search_lib_header, self.search_table, self.search_web_header,
                      self.search_web_status, self.web_table):
                w.hide()
            self.search_summary.hide()                    # Browse all is shown instead
            self._web_query_shown = None
            return

        results = self.search(query)
        self.search_table.set_songs(results)
        self.search_table.set_current(self.current_song)
        self._fit_table(self.search_table, 8)
        self.search_lib_header.setVisible(bool(results))
        self.search_table.setVisible(bool(results))
        if results:
            self.search_lib_header.setText(f"In your library  ·  {len(results)}")
        self._update_top_result()
        self._apply_search_chip()

        if not self.online_enabled:
            self.search_summary.setVisible(not results)
            self.search_summary.setText(f"No results in your library for \"{query}\". "
                                        "Turn on Online features in Settings to search the web too.")
            for w in (self.search_web_header, self.search_web_status, self.web_table):
                w.hide()
            return

        self.search_summary.hide()
        self.search_web_header.show()
        if len(query) < 2:
            self.search_web_status.setText("Keep typing to search the web…")
            self.search_web_status.show()
            self.web_table.hide()
            return
        if query != self._web_query_shown:
            self.search_web_status.setText("Searching…")
            self.search_web_status.show()
            self._web_search_timer.start(450)          # wait until typing pauses

    # --- Spotify-style search results: chips, Top result, Songs, and Artists / Podcasts / Audiobooks -----------
    def _fit_table(self, table, max_rows):
        rows = min(table.rowCount(), max_rows)
        header = 0 if table.horizontalHeader().isHidden() else 36
        table.setFixedHeight(header + rows * table.verticalHeader().defaultSectionSize() + 4)

    def set_search_chip(self, key):
        self.search_chip = key
        for k, b in self.search_chips.items():
            b.setChecked(k == key)
        self._apply_search_chip()
        q = self.search_input.text().strip()
        if q and key in ("artists", "albums", "playlists", "podcasts", "audiobooks"):
            self._search_extras(q)

    def _apply_search_chip(self):
        chip = getattr(self, "search_chip", "all")
        songs_shown = chip in ("all", "songs")
        has_lib = self.search_table.rowCount() > 0
        has_web = self.web_table.rowCount() > 0
        self.search_top.setVisible(chip == "all" and (has_lib or has_web))
        self.search_lib_header.setVisible(songs_shown and has_lib)
        self.search_table.setVisible(songs_shown and has_lib)
        online = self.online_enabled and len(self.search_input.text().strip()) >= 2
        self.search_web_header.setVisible(songs_shown and online)
        self.search_web_status.setVisible(songs_shown and online and bool(self.search_web_status.text()))
        self.web_table.setVisible(songs_shown and has_web)
        has_sc = self.sc_table.rowCount() > 0
        self.sc_header.setVisible(songs_shown and has_sc)
        self.sc_table.setVisible(songs_shown and has_sc)
        # Like Spotify's "All": a handful of songs, then Artists, Albums, Playlists and Podcasts; "Show all songs"
        # (or the Songs chip) lists every song found.
        short = chip == "all"
        for table, keep in ((self.web_table, 8), (self.sc_table, 4)):
            for r in range(table.rowCount()):
                table.setRowHidden(r, short and r >= keep)
            self._fit_table(table, keep if short else 50)
        more = short and (self.web_table.rowCount() > 8 or self.sc_table.rowCount() > 4)
        self.search_show_all.setVisible(more)
        self._render_search_more()

    def _update_top_result(self):
        """Top result: your own best match first, else the first web result; Songs: the next four."""
        from .library_panel import rounded
        lib, web = self.search_table.songs_in_view(), self.web_table.songs_in_view()
        everything = [x for x in lib + web if x is not None]
        if not everything:
            self.search_top.hide()
            return
        top = everything[0]
        self._top_song = top
        self.top_title.setText(self.top_title.fontMetrics().elidedText(top.title, Qt.TextElideMode.ElideRight, 420))
        kind = "Song" + (" · not downloaded" if getattr(top, "is_remote", False) else "")
        self.top_sub.setText(f"{kind}  •  {top.artist}")
        self.top_art.setPixmap(rounded(load_pixmap(top.album_cover_path), 92, 4))
        self.top_songs.set_songs(everything[:4])
        self.top_songs.set_current(self.current_song)
        self._fit_table(self.top_songs, 4)

    def _search_soundcloud(self, query):
        self.sc_table.set_songs([])
        self.sc_header.hide()
        self.sc_table.hide()
        if len(query) < 3 or self.user_data.download_source != downloader.SOURCE_BOTH:
            return

        def done(tracks):
            if self.search_input.text().strip() != query:
                return
            known = {s.key for s in self.web_table.songs_in_view() + self.search_table.songs_in_view() if s}
            # (A result's page is only remembered when you play it: a stranger's upload with a famous song's
            # name must never take over that song.)
            items = [s for s in self.radio_items(self._allowed(tracks)) if s.key not in known]
            if not items:
                return
            # Like Spotify, one list of songs: what's found elsewhere joins the end of "More songs" (where each
            # song comes from is a detail; Playback status / the song's menu say it).
            songs = [s for s in self.web_table.songs_in_view() if s is not None] + items
            self.web_table.set_songs(songs)
            self.web_table.set_current(self.current_song)
            self._fit_table(self.web_table, 60)
            self.web_table.setVisible(True)
            self._update_top_result()
            self._apply_search_chip()
            self.fetch_covers(items, limit=len(items))
        self.online_call(streamer.search_soundcloud, query, 10, on_done=done, on_error=lambda _e: None, lane="songs")

    def _play_top_result(self):
        song = getattr(self, "_top_song", None)
        if song is not None:
            queue = [x for x in self.search_table.songs_in_view() + self.web_table.songs_in_view() if x is not None]
            self.play_song(song, queue=queue, source=f"Search: {self.search_input.text().strip()}")

    def _clear_search_more(self):
        while self.search_more.count():
            item = self.search_more.takeAt(0)
            w = item.widget()
            if w is not None:
                w.hide()
                w.deleteLater()

    def _search_extras(self, query):
        """Artists (Deezer), podcasts (Apple's directory) and audiobooks (LibriVox) for this search, once each."""
        if not self.online_enabled or len(query) < 2:
            return
        from core import podcasts as _pods, audiobooks as _books
        from .shows_controller import country_code
        chip = getattr(self, "search_chip", "all")
        wanted = {"all": ("artists", "albums", "playlists", "podcasts"), "artists": ("artists",),
                  "albums": ("albums",), "playlists": ("playlists",), "podcasts": ("podcasts_full",),
                  "audiobooks": ("audiobooks",)}.get(chip, ())
        for kind in wanted:
            if kind in self._extra_results:
                continue
            self._extra_results[kind] = None                      # asked
            fn = {"artists": lambda q=query: self.online.deezer.search_artists(q, 10),
                  "albums": lambda q=query: self.online.deezer.search_albums(q, 20),
                  "playlists": lambda q=query: self.online.deezer.search_playlists(q, 20),
                  "podcasts": lambda q=query: _pods.relevant(q, _pods.search(self.net, q, 10, country_code())),
                  # The Podcasts chip also looks for the show's own YouTube channel when Apple doesn't have it.
                  "podcasts_full": lambda q=query: _pods.search_with_youtube(self.net, q, 20, country_code()),
                  "audiobooks": lambda q=query: _books.search(self.net, q, 10)}[kind]

            def done(res, k=kind, q=query):
                if q == getattr(self, "_extra_query", None):
                    self._extra_results[k] = res or []
                    self._render_search_more()

            def failed(_e, k=kind, q=query):
                if q == getattr(self, "_extra_query", None):
                    self._extra_results[k] = []
            self.online_call(fn, on_done=done, on_error=failed)

    def _render_search_more(self):
        from .shows_page import CardGrid
        self._clear_search_more()
        chip = getattr(self, "search_chip", "all")
        res = getattr(self, "_extra_results", {}) or {}
        order = {"all": ("artists", "albums", "playlists", "podcasts"), "artists": ("artists",),
                 "albums": ("albums",), "playlists": ("playlists",), "podcasts": ("podcasts_full",),
                 "audiobooks": ("audiobooks",)}.get(chip, ())
        rows = 1 if chip == "all" else 0
        for kind in order:
            items = res.get(kind)
            if items is None:
                if kind in res and chip != "all":
                    self.search_more.addWidget(self._muted_label("Searching…"))
                continue
            if not items:
                if chip != "all":
                    self.search_more.addWidget(self._muted_label(f"No {kind.replace('_full', '')} found."))
                continue
            title = {"artists": "Artists", "albums": "Albums", "playlists": "Playlists", "podcasts": "Podcasts",
                     "podcasts_full": "Podcasts", "audiobooks": "Audiobooks"}[kind]
            self.search_more.addWidget(self._section_label(title))
            if kind == "artists":
                cards = [self._card(a.get("name", ""), "Artist", a.get("picture_xl") or a.get("picture_big") or "",
                                    lambda n=a.get("name", ""): self.go_to_artist(n), round_art=True) for a in items]
            elif kind == "albums":
                cards = [self._album_card(a) for a in items]
            elif kind == "playlists":
                cards = [self._card(p.get("title", ""), f"Playlist • {p.get('nb_tracks') or 0} songs",
                                    p.get("picture_xl") or p.get("picture_big") or "",
                                    lambda p=p: self.open_web_playlist(p)) for p in items]
            elif kind in ("podcasts", "podcasts_full"):
                cards = self._show_cards(items)
            else:
                cards = self._book_cards(items)
            # "All": one row per kind that scrolls sideways (like Spotify's); a chip: everything in a grid.
            from .shows_page import Shelf
            self.search_more.addWidget(Shelf(cards) if rows == 1 else CardGrid(cards, rows=rows))

    def _run_web_search(self):
        query = self.search_input.text().strip()
        if len(query) < 2 or not self.online_enabled:
            return

        def done(tracks):
            if self.search_input.text().strip() != query:
                return                                  # user typed something else meanwhile
            self._web_query_shown = query
            items = self.radio_items(self._allowed(tracks))
            # Songs already listed under "In your library" aren't repeated; any other song you own
            # comes first, then the ones you'd still need to download.
            shown = {s.key for s in self.search_table.songs_in_view()}
            items = [s for s in items if s.key not in shown]
            items.sort(key=lambda s: getattr(s, "is_remote", False))
            self.web_table.set_songs(items)
            self.web_table.set_current(self.current_song)
            self._fit_table(self.web_table, 50)
            self.web_table.setVisible(bool(items))
            self._update_top_result()
            self._apply_search_chip()
            self._search_extras(query)
            if items:
                owned = sum(1 for s in items if not getattr(s, "is_remote", False))
                self.search_web_status.setText(
                    f"{len(items)} songs  ·  double-click to play"
                    + ("  ·  ⬇ songs stream in full while online; download them to keep" if owned < len(items) else ""))
            else:
                self.search_web_status.setText(f"No web results for \"{query}\".")
            self.fetch_covers(items, limit=len(items))
            self._search_soundcloud(query)
            self.warm_up(items)
            if not self._search_memory.isActive():          # the search had already settled
                self._check_spelling(query)

        def failed(err):
            if self.search_input.text().strip() != query:
                return
            self.web_table.hide()
            if isinstance(err, OnlineDisabled):
                self.search_web_status.setText("Online features are off (Settings).")
            elif isinstance(err, OfflineError):
                self.search_web_status.setText("You're offline. Showing your library only.")
            else:
                self.search_web_status.setText(f"Web search isn't available right now ({err}).")

        self.online_call(self.online.search, query, 30, on_done=done, on_error=failed)

    # --- Your Library -----------------------------------------------------
    def setup_library_page(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.library_page.setLayout(layout)

        from .library_panel import gradient_cover
        header, self.library_count_label = self._gradient_header(
            gradient_cover(200, "#450af5", "#c4efd9", "♪"), "Library", "Your Songs", "#5038a0",
            lambda: self.songs and self.play_song(self.library_table.songs_in_view()[0],
                                                   queue=self.library_table.songs_in_view(), source="Your Library"),
            extra_buttons=(("Add folder…", self._choose_music_folder, False),
                           ("Rescan", self.rescan_library, False)))
        self.library_count_label.setText("Scanning your music…")
        layout.addWidget(header)

        self.folder_list_widget = QWidget()
        self.folder_list_layout = QVBoxLayout()
        self.folder_list_layout.setContentsMargins(0, 0, 0, 0)
        self.folder_list_layout.setSpacing(2)
        self.folder_list_widget.setLayout(self.folder_list_layout)
        self.folder_list_widget.setContentsMargins(24, 0, 24, 0)
        layout.addWidget(self.folder_list_widget)
        self.refresh_folder_list()

        self.library_table = TrackTable(sortable=True)
        self.library_table.play_requested.connect(lambda s, view: self.play_song(s, queue=view, source="Your Library"))
        self.library_table.context_requested.connect(
            lambda s, row, pos: self._show_song_menu(s, pos, queue=self.library_table.songs_in_view(), source="Your Library"))
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(16, 0, 16, 8)
        wl.addWidget(self.library_table)
        layout.addWidget(wrap, 1)

    def refresh_folder_list(self):
        while self.folder_list_layout.count():
            item = self.folder_list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()
        for folder in self.user_data.music_folders:
            row = QWidget()
            h = QHBoxLayout()
            h.setContentsMargins(0, 0, 0, 0)
            row.setLayout(h)
            missing = "" if os.path.isdir(folder) else "   (not found)"
            lbl = QLabel(f"📁 {folder}{missing}")
            lbl.setStyleSheet(f"color: {'#b3b3b3' if not missing else '#f15e6c'}; font-size: 12px;")
            h.addWidget(lbl)
            rm = QPushButton("✕")
            rm.setToolTip("Remove this folder from your library (files are not deleted)")
            rm.setFixedSize(22, 22)
            rm.setCursor(Qt.CursorShape.PointingHandCursor)
            rm.setStyleSheet("QPushButton { color: #6a6a6a; border: none; background: transparent; } QPushButton:hover { color: white; }")
            rm.clicked.connect(lambda _=False, f=folder: self.remove_music_folder(f))
            h.addWidget(rm)
            h.addStretch()
            self.folder_list_layout.addWidget(row)

    def refresh_library_page(self):
        total = sum(s.duration for s in self.songs)
        n = len(self.songs)
        self.library_count_label.setText(
            f"{n} song{'s' if n != 1 else ''}, {format_total(total)}  ·  click a column to sort  ·  double-click to play"
            if n else "No songs yet. Add a folder that contains music.")
        self.library_table.set_songs(self.songs)
        self.library_table.set_current(self.current_song)

    # --- Playlists grid ---------------------------------------------------
    def setup_playlists_page(self):
        layout = QVBoxLayout()
        layout.setContentsMargins(20, 20, 20, 20)
        self.playlists_page.setLayout(layout)

        top = QHBoxLayout()
        top.addWidget(self._page_title("🎶 Playlists"))

        btn = QPushButton("➕ Create Playlist")
        btn.setStyleSheet("color: white; background: #1db954; padding: 8px 16px; border-radius: 20px; font-weight: bold;")
        btn.setCursor(Qt.CursorShape.PointingHandCursor)
        btn.setFixedHeight(40)  # radius 20 needs height >= 40 or Qt draws square corners
        btn.clicked.connect(self.create_playlist_dialog)
        top.addWidget(btn, alignment=Qt.AlignmentFlag.AlignRight)
        layout.addLayout(top)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setStyleSheet("QScrollArea { border: none; background: #121212; }")
        content = QWidget()
        self.playlist_scroll_layout = QGridLayout()
        self.playlist_scroll_layout.setSpacing(25)
        self.playlist_scroll_layout.setContentsMargins(0, 15, 0, 15)
        self.playlist_scroll_layout.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        content.setLayout(self.playlist_scroll_layout)
        scroll.setWidget(content)
        layout.addWidget(scroll)

    def _refresh_library_panel(self):
        if not hasattr(self, "library_panel"):
            return
        n_saved = len(self.songs_to_download())
        playing = self.pq.source_name if self.current_song is not None else ""
        albums, artists = self._library_collections()
        self.library_panel.set_items(self.playlists, len(self.songs), n_saved, playing, albums, artists,
                                     self.user_data.folders, self.library_show_entries() if hasattr(self, "net") else [])

    # --- Albums and artists from your files (Your Library chips and pages) -------------------------------
    def _library_collections(self):
        """Albums and artists made from your songs. Built once per scan; "recent" comes from Recently played."""
        if getattr(self, "_collections_for", None) is not self.songs:
            self._collections_for = self.songs
            albums, artists = {}, {}
            for s in self.songs:
                if not s.exists:
                    continue
                try:
                    added = os.path.getmtime(s.file_path)
                except OSError:
                    added = 0
                main = downloader.artist_folder(s.artist) if s.artist and s.artist != "Unknown Artist" else ""
                if s.album and s.album != "Unknown Album":
                    key = f"{s.album.casefold()}\x1f{(main or s.artist).casefold()}"
                    a = albums.setdefault(key, dict(key=key, title=s.album, artist=main or s.artist, songs=[],
                                                    cover_path=s.album_cover_path, added=0))
                    a["songs"].append(s)
                    a["added"] = max(a["added"], added)
                if main:
                    ar = artists.setdefault(main.casefold(), dict(key=main.casefold(), name=main, songs=[],
                                                                  cover_path=s.album_cover_path, added=0))
                    ar["songs"].append(s)
                    ar["added"] = max(ar["added"], added)
                    if ar["cover_path"] == PLACEHOLDER_IMAGE:
                        ar["cover_path"] = s.album_cover_path
            self._albums, self._artists = list(albums.values()), list(artists.values())
        recent = list(self.pq.recent)
        rank = {s.key: len(recent) - i for i, s in enumerate(recent)}
        for col in (self._albums, self._artists):
            for c in col:
                c["recent"] = max([rank.get(s.key, 0) for s in c["songs"]] or [0])
        return self._albums, self._artists

    def album_songs(self, album):
        return list(album["songs"])

    def artist_songs(self, artist):
        return list(artist["songs"])

    def find_album(self, key):
        return next((a for a in self._library_collections()[0] if a["key"] == key), None)

    def find_artist(self, name):
        key = downloader.artist_folder(name).casefold() if name else ""
        return next((a for a in self._library_collections()[1] if a["key"] == key), None)

    def play_collection(self, name, songs):
        songs = [s for s in songs if s.exists]
        if songs:
            self.play_song(songs[0], queue=songs, source=name)

    def show_album(self, album):
        songs = self.album_songs(album)
        years = ""
        self._show_collection("Album", album["title"], songs, album["cover_path"],
                              f"{album['artist']}  •  {len(songs)} song{'s' if len(songs) != 1 else ''}{years}",
                              ("album", album["key"]))

    def show_artist(self, artist):
        songs = self.artist_songs(artist)
        albums = len({s.album for s in songs if s.album and s.album != "Unknown Album"})
        meta = f"{len(songs)} song{'s' if len(songs) != 1 else ''} on your computer" + \
            (f"  •  {albums} album{'s' if albums != 1 else ''}" if albums else "")
        self._show_collection("Artist", artist["name"], songs, artist["cover_path"], meta, ("artist", artist["key"]))

    def setup_collection_page(self):
        lay = QVBoxLayout(self.collection_page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self._collection_header_box = QVBoxLayout()
        lay.addLayout(self._collection_header_box)
        self.collection_table = TrackTable(sortable=True)
        self.collection_table.play_requested.connect(
            lambda s, view: self.play_song(s, queue=view, source=self._collection_name))
        self.collection_table.context_requested.connect(
            lambda s, row, pos: self._show_song_menu(s, pos, queue=self.collection_table.songs_in_view(),
                                                     source=self._collection_name))
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(16, 0, 16, 8)
        wl.addWidget(self.collection_table)
        lay.addWidget(wrap, 1)
        self._collection_name = ""

    def _show_collection(self, kind, title, songs, cover_path, meta_text, nav, extra_buttons=()):
        self.warm_up(list(songs))
        while self._collection_header_box.count():
            item = self._collection_header_box.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        cover = load_pixmap(cover_path)
        colour = dominant_colour(cover)
        top = QColor.fromHsv(colour.hsvHue(), min(255, colour.hsvSaturation() + 40), min(210, colour.value() + 60))
        self._collection_name = title
        header, meta = self._gradient_header(cover, kind, title, top.name(),
                                             lambda: self.play_collection(title, songs), extra_buttons=extra_buttons)
        meta.setText(meta_text)
        self._collection_header_box.addWidget(header)
        self.collection_table.set_songs(songs)
        self.collection_table.set_current(self.current_song)
        self.stack.setCurrentWidget(self.collection_page)
        self._set_nav(nav[0], nav[1])

    # --- Folders in Your Library ----------------------------------------------------------------------
    def create_folder(self, name="New Folder"):
        base, n = name, 2
        while name.casefold() in (f.casefold() for f in self.user_data.folders):
            name, n = f"{base} {n}", n + 1
        self.user_data.folders.append(name)
        self.library_panel._open_folders.add(name)
        self._playlists_changed()
        return name

    def rename_folder(self, old, new):
        new = (new or "").strip()
        if not new or new == old or new.casefold() in (f.casefold() for f in self.user_data.folders if f != old):
            return False
        self.user_data.folders = [new if f == old else f for f in self.user_data.folders]
        for pl in self.playlists:
            if pl.folder == old:
                pl.folder = new
        if old in self.library_panel._open_folders:
            self.library_panel._open_folders.discard(old)
            self.library_panel._open_folders.add(new)
        self._playlists_changed()
        return True

    def delete_folder(self, name):
        """Remove a folder; its playlists stay, outside any folder."""
        self.user_data.folders = [f for f in self.user_data.folders if f != name]
        for pl in self.playlists:
            if pl.folder == name:
                pl.folder = ""
        self._playlists_changed()

    def move_to_folder(self, playlist, folder):
        playlist.folder = folder if folder in self.user_data.folders else ""
        if folder:
            self.library_panel._open_folders.add(folder)
        self._playlists_changed(playlist)

    def _folder_context_menu(self, name, global_pos):
        menu = self._new_menu()
        menu.addAction("✎  Rename").triggered.connect(lambda: self._rename_folder_dialog(name))
        menu.addAction("⊖  Delete").triggered.connect(lambda: self._confirm_delete_folder(name))
        menu.addSeparator()
        menu.addAction("Create playlist in this folder").triggered.connect(
            lambda: self.move_to_folder(self.new_playlist(open_it=False), name))
        menu.exec(global_pos)

    def _rename_folder_dialog(self, name):
        from . import dialogs
        res = dialogs.edit_details(self, "Rename folder", name, can_change_cover=False)
        if res and res[0]:
            self.rename_folder(name, res[0])

    def _confirm_delete_folder(self, name):
        from . import dialogs
        n = sum(1 for p in self.playlists if p.folder == name)
        extra = (f" The {n} playlist{'s' if n != 1 else ''} inside stay in Your Library." if n else "")
        if dialogs.confirm(self, "Delete folder?", f"This will delete <b>{_html.escape(name)}</b> from <b>Your Library</b>.{extra}"):
            self.delete_folder(name)

    # --- Playlist covers ----------------------------------------------------------------------------------
    def choose_playlist_cover(self, playlist):
        """Playlist ••• → Cover picture…: previous covers, a picture file, a song's cover, or song covers (ui/cover_dialog)."""
        from .cover_dialog import CoverDialog
        CoverDialog(self, playlist).exec()

    def choose_playlist_cover_file(self, playlist):
        path, _ = QFileDialog.getOpenFileName(self, "Choose a cover picture", os.path.expanduser("~"),
                                              "Pictures (*.jpg *.jpeg *.png *.webp *.bmp)")
        if path:
            return self.set_playlist_cover(playlist, path)
        return False

    def set_playlist_cover(self, playlist, source):
        """Use a picture as the playlist's cover (copied into Sevbify's data folder), or "" for song covers. The cover it
        had is remembered (the last 3, no time limit) so Cover picture… can put it back."""
        import shutil
        import uuid
        folder = os.path.join(self.storage.data_dir, "covers")
        old = playlist.custom_cover
        if source and os.path.dirname(os.path.abspath(source)) != os.path.abspath(folder):
            os.makedirs(folder, exist_ok=True)
            ext = os.path.splitext(source)[1].lower() or ".jpg"
            dest = os.path.join(folder, uuid.uuid4().hex + (ext if ext in (".jpg", ".jpeg", ".png", ".webp", ".bmp") else ".jpg"))
            try:
                shutil.copyfile(source, dest)
            except OSError as e:
                self.show_status(f"⚠ Couldn't use that picture: {e}")
                return False
            source = dest
        if source == old:
            return True
        history = [c for c in getattr(playlist, "cover_history", []) if c not in (old, source)]
        history.insert(0, old)
        dropped = history[3:]
        playlist.cover_history = history[:3]
        playlist.custom_cover = source or ""
        for c in dropped:                      # a picture no longer the cover or one of the last 3: its copy can go
            if c and os.path.dirname(os.path.abspath(c)) == os.path.abspath(folder):
                try:
                    os.remove(c)
                except OSError:
                    pass
        playlist.generate_cover()
        self._playlists_changed(playlist)
        return True

    # --- Import playlists from Spotify, Apple Music or a file ---------------------------------------------
    def import_playlist_dialog(self):
        """Import…: one box for any link. Sevbify works out what it is (a profile, a playlist, an album or a song)
        and says so before anything is added; the list underneath shows what can be imported and from where."""
        from core import import_sources as S
        d = QDialog(self)
        d.setWindowTitle("Import")
        d.setMinimumWidth(560)
        d.setStyleSheet(f"QDialog {{ background: #282828; }} QLabel {{ color: white; }}"
                        f" QLabel#sub {{ color: {theme.SUBDUED}; font-size: 12px; }}"
                        " QLabel#kind { font-size: 13px; font-weight: 700; }"
                        " QLabel#problem { color: #f15e6c; font-size: 12px; }")
        v = QVBoxLayout(d)
        v.setContentsMargins(24, 20, 24, 20)
        v.setSpacing(10)
        h = QLabel("Import")
        h.setStyleSheet("font-size: 20px; font-weight: 800;")
        v.addWidget(h)
        sub = QLabel("Paste a link. Sevbify works out what it is and tells you before anything is added. Songs you "
                     "already have in your music folders play from your files; the rest stream while online and are "
                     "listed under To download. Nobody is signed in to, and private playlists are never seen.")
        sub.setObjectName("sub")
        sub.setWordWrap(True)
        v.addWidget(sub)
        link = QLineEdit()
        link.setPlaceholderText("Paste the link here")
        v.addWidget(link)
        problem = QLabel("")
        problem.setObjectName("problem")
        problem.setWordWrap(True)
        problem.hide()
        v.addWidget(problem)
        wrapped = [sub]
        for kind, title, line in (("profile", "Profile", "Every public playlist on someone's profile."),
                                  ("playlist", "Playlist", "One playlist, whole, in the same order."),
                                  ("album", "Album", "One album, saved as an album."),
                                  ("song", "Song link", "A single song, added to a playlist you choose."),
                                  ("artist", "Artist page", "The artist's albums, to choose from.")):
            name = QLabel(title)
            name.setObjectName("kind")
            v.addWidget(name)
            what = QLabel(f"{line}  {' · '.join(S.SERVICES[x] for x in S.ACCEPTS[kind])}")
            what.setObjectName("sub")
            what.setWordWrap(True)
            v.addWidget(what)
            wrapped.append(what)
        row = QHBoxLayout()
        file_btn = QPushButton("Choose a file…")
        file_btn.setStyleSheet(PILL_BUTTON)
        file_btn.setToolTip("A .csv spreadsheet from a playlist export site (how your Liked Songs come across), "
                            "a .txt with one “Artist - Title” per line, or an .m3u playlist")
        row.addWidget(file_btn)
        row.addStretch()
        cancel = QPushButton("Cancel")
        cancel.setStyleSheet(PILL_BUTTON)
        go = QPushButton("Import")
        go.setStyleSheet(GREEN_BUTTON)
        go.setDefault(True)
        row.addWidget(cancel)
        row.addWidget(go)
        v.addLayout(row)
        cancel.clicked.connect(d.reject)
        # Room for every line of the explanations (wrapped text otherwise got its last line cut off).
        for lbl in wrapped:
            lbl.setMinimumHeight(lbl.heightForWidth(d.minimumWidth() - 48) + 2)

        def check():
            why = self.import_problem(link.text())
            if why:                                   # said here, under the box, instead of closing and hinting below
                problem.setText(why)
                problem.setMinimumHeight(problem.heightForWidth(d.minimumWidth() - 48) + 2)
                problem.show()
                return
            d.accept()
        go.clicked.connect(check)
        link.textChanged.connect(lambda _t: problem.hide())

        def pick():
            path, _ = QFileDialog.getOpenFileName(d, "Import a playlist file", os.path.expanduser("~"),
                                                  "Playlists (*.csv *.txt *.m3u *.m3u8 *.sevbify)")
            if path:
                d.done(2)
                self.import_from_file(path, ask_name=True)
        file_btn.clicked.connect(pick)
        result = d.exec()
        text = link.text().strip()
        d.deleteLater()                          # not left for Python's garbage collector (pick() holds it in a cycle)
        if result == 1 and text:
            self.import_from_link(text)

    def import_problem(self, text):
        """Why this text can't be imported, in plain words ("" when it can be tried)."""
        from core import importers, import_sources as S
        text = (text or "").strip()
        if not text:
            return "Paste a link first."
        if "sevbify://" in text or text.startswith("{") or importers.parse_track_links(text) or S.is_short_link(text):
            return ""
        info = S.classify(text)
        if info is None:
            return ("Sevbify doesn't know that link. It reads Spotify, Apple Music, Deezer, SoundCloud, Jamendo, "
                    "YouTube and Bandcamp links.")
        return info.get("unsupported") or ""

    def import_from_link(self, text, song_links=""):
        """A playlist / album link, and/or Spotify song links copied from the Spotify app (all songs, in order)."""
        if "sevbify://" in (text or "") or (text or "").lstrip().startswith("{"):
            return self.open_shared(text)                    # a shared Sevbify playlist / taste (no server, no lookup)
        from core import importers, import_sources as S
        ids = importers.parse_track_links(song_links) or (importers.parse_track_links(text)
                                                          if importers.parse_link(text) is None else [])
        if not song_links.strip() and len(ids) <= 1:
            # One link: Sevbify works out what it is (profile, playlist, album, song, artist page) and reads it with
            # patience. Several Spotify song links pasted together are still read the way they always were, below.
            if not self.online_enabled:
                self.show_status("⚠ Importing from a link needs Online features (Settings).", 8000)
                return
            if S.is_short_link(text):
                return self.online_call(S.expand_short_link, text, on_done=self._import_link,
                                        on_error=lambda e: self.show_status(f"⚠ Couldn't open that link: {e}", 12000))
            return self._import_link(text)
        if importers.parse_link(text) is None and not ids:
            self.show_status(f"⚠ {importers.LINK_HELP}, or Spotify song links.", 8000)
            return
        if not self.online_enabled:
            self.show_status("⚠ Importing from a link needs Online features (Settings).", 8000)
            return
        self.show_status("Reading the playlist…", kind="info", timeout_ms=15000)
        progress = {"done": 0, "total": len(ids)}

        def work():
            head = None
            if importers.parse_link(text) is not None:
                try:
                    head = importers.fetch_from_link(self.net, text, self.user_data.jamendo_client_id,
                                                      self.user_data.spotify_full)
                except importers.ImportError_:
                    if not ids:
                        raise
            if ids:
                got = importers.fetch_tracks_from_links(
                    self.net, song_links or text, progress=lambda a, b: progress.update(done=a, total=b),
                    should_stop=lambda: getattr(self, "_shut_down", False))
                if not got["tracks"]:
                    raise importers.ImportError_("Spotify didn't answer for those song links. Try again later.")
                head = dict(head or {"name": "Imported from Spotify", "cover_url": ""})
                head.update(tracks=got["tracks"], truncated=False, failed=got["failed"], chosic_url="")
            return head

        timer = QTimer(self)
        timer.timeout.connect(lambda: progress["total"] and self.show_status(
            f"Reading songs from Spotify… {progress['done']} of {progress['total']}", kind="info", timeout_ms=3000))
        if ids:
            timer.start(700)

        def done(result):
            timer.stop()
            pl = self._create_imported_playlist(result["name"], [("track", t) for t in result["tracks"]],
                                                result.get("cover_url"), result.get("truncated"),
                                                origin=importers.origin_of(text))
            if result.get("failed"):
                self.show_status(f"Imported {len(result['tracks'])} songs; {result['failed']} link(s) couldn't be "
                                 "read.", kind="info", timeout_ms=10000)
            if pl is not None and result.get("chosic_url"):
                QTimer.singleShot(0, lambda: self.offer_chosic(pl, text, result["chosic_url"]))
            return pl

        def failed(err):
            timer.stop()
            self.show_status(f"⚠ Couldn't import: {err}", 12000)
        self.online_call(work, on_done=done, on_error=failed)

    def _import_link(self, text):
        from core import import_sources as S
        info = S.classify(text)
        if info is None or info.get("unsupported"):
            self.show_status("⚠ " + (self.import_problem(text) or "That link couldn't be read."), 10000)
            return None
        if info["kind"] in ("profile", "artist"):
            return self.import_collection(info)
        if info["kind"] == "song":
            return self._import_one_song(info)
        return self._import_one(info["link"])

    def _import_one(self, link, checking=None):
        """One playlist or album from its link (with waits and retries when the site is busy). `checking`: the
        playlist whose ••• → Check for new songs asked."""
        from core import import_sources as S
        self.show_status("Checking for new songs…" if checking is not None else "Reading the link…", kind="info",
                         timeout_ms=20000)

        def done(got):
            if not got.get("ok"):
                alog("import", f"skipped {link}: {got.get('reason')}")
                self.show_status(f"⚠ Couldn't import: {got.get('reason')}", 12000)
                return None
            head = got["playlist"]
            alog("import", f"{head.get('kind') or 'playlist'} “{head.get('name')}” · {len(head['tracks'])} songs"
                           + (f" · {got['tries']} tries" if got.get("tries", 1) > 1 else ""))
            return self._add_imported(head)
        return self.online_call(S.import_one, self.net, link, self.user_data.jamendo_client_id,
                                on_done=done, on_error=lambda e: self.show_status(f"⚠ Couldn't import: {e}", 12000))

    def _add_imported(self, head, show=True):
        """A playlist or album that was read from a link. Importing the same link again refreshes the playlist you
        have (the link's songs in the link's order, then any you added yourself) instead of making a numbered copy."""
        from core.online.models import local_key, match_key
        link = head.get("source_link") or ""
        tracks = list(head.get("tracks") or [])
        streamer.allow_pages([t.page_url for t in tracks])      # imported from SoundCloud: each may play from its own page
        same = next((p for p in self.playlists if link and getattr(p, "source_link", "") == link), None)
        if same is None:
            pl = self._create_imported_playlist(head.get("name") or "Imported playlist", [("track", t) for t in tracks],
                                                head.get("cover_url"), head.get("truncated"),
                                                origin=head.get("origin") or "link", show=show)
            if pl is not None:
                pl.source_link = link
                pl.kind = "album" if head.get("kind") == "album" else ""
                self._playlists_changed(pl)
            return pl

        # The same rules as the phones (PlaylistLogic there, with the same tests): the link's songs in the link's
        # order; a song you have stays as it is, handed out one for one, so two songs that count as the same (a
        # song listed twice, or "Song" and "Song - Remastered") stay two rows; and nothing you had is ever dropped:
        # songs the link no longer has, and extra copies, follow at the end.
        # A file of yours can stand for a link's song under more than one name: by its tags, by its file name when
        # it has no tags ("Artist - Title.mp3"), and as the file Sevbify itself saved for that song (its tags may be
        # spelled differently). Without all three, the file wasn't recognised and the song was added again at
        # every check.
        saved_as = {}
        for track_key, path in self._downloaded_paths.items():
            saved_as.setdefault(path, set()).add(track_key)

        def keys_of(song):
            if getattr(song, "is_remote", False):
                return {song.track.key}
            artist, title = getattr(song, "artist", "") or "", getattr(song, "title", "") or ""
            return {match_key(artist, title), local_key(artist, title)} | saved_as.get(getattr(song, "key", None), set())
        entries = list(same.songs)
        waiting = {}                                        # a key -> the places of your entries, in order
        for i, song in enumerate(entries):
            for k in keys_of(song):
                waiting.setdefault(k, []).append(i)
        taken = [False] * len(entries)                      # by place, not by object: the same file can be in twice
        added, merged = 0, []
        for t in tracks:
            i = next((i for i in waiting.get(t.key, ()) if not taken[i]), None)
            if i is None:
                merged.append(RemoteSong(t))
                added += 1
            else:
                taken[i] = True
                merged.append(entries[i])
        same.songs = merged + [song for i, song in enumerate(entries) if not taken[i]]
        self._fill_pending_slots()
        same.generate_cover()
        self._playlists_changed(same)
        if show:
            self.show_status(f"“{same.name}” is up to date" if not added else
                             f"“{same.name}”: {added} new song{'s' if added != 1 else ''} added", kind="info",
                             timeout_ms=8000)
            self.show_playlist(same)
        return same

    def change_source_link(self, playlist):
        """Playlist ••• → Change source link…: paste a playlist link, see what it is, then use it. The new link is read
        completely BEFORE anything changes (a failure leaves the playlist and its old link alone); then the playlist
        takes the link and is refreshed from it the way "Check for new songs" does, which never drops a song."""
        from core import import_sources as S
        kind = "album" if getattr(playlist, "kind", "") == "album" else "playlist"
        dlg = QDialog(self)
        dlg.setWindowTitle("Change source link")
        dlg.setMinimumWidth(460)
        box = QVBoxLayout(dlg)
        box.addWidget(QLabel(f"Paste a link to a {kind} (Spotify, Deezer, Apple Music, SoundCloud, YouTube, Jamendo or Bandcamp):"))
        edit = QLineEdit()
        edit.setPlaceholderText("https://…")
        edit.setMaxLength(S.MAX_PASTE + 1)             # one more than is read, so too much text is said, not cut
        box.addWidget(edit)
        card = QLabel("")
        card.setWordWrap(True)
        card.setVisible(False)
        box.addWidget(card)
        buttons = QDialogButtonBox()
        go = buttons.addButton("Check link", QDialogButtonBox.ButtonRole.AcceptRole)
        cancel = buttons.addButton("Cancel", QDialogButtonBox.ButtonRole.RejectRole)
        box.addWidget(buttons)
        state = {"head": None, "busy": False, "closed": False}
        dlg.finished.connect(lambda _r: state.update(closed=True))          # a read that ends after Cancel is ignored
        cancel.clicked.connect(dlg.reject)
        edit.textChanged.connect(lambda _t: (state.update(head=None), go.setText("Check link"), card.setVisible(False)))

        def show_card(text, bad=False):
            card.setText(text)
            card.setStyleSheet(f"color: {'#f15e6c' if bad else theme.TEXT}; padding: 6px 0;")
            card.setVisible(True)

        def pressed():
            if state["busy"]:
                return
            if state["head"] is not None:
                return dlg.accept()
            state["busy"] = True
            go.setEnabled(False)
            show_card("Reading the link…")
            asked = edit.text()                          # what was in the box when Check link was pressed

            def done(got):
                if state["closed"]:
                    return
                state["busy"] = False
                go.setEnabled(True)
                if edit.text() != asked:                 # the box was changed meanwhile: this answer is for another link
                    return card.setVisible(False)
                if not got.get("ok"):
                    return show_card(got.get("reason") or "Couldn't read that link", bad=True)
                head = got["playlist"]
                why = S.source_change_problem(getattr(playlist, "source_link", ""), head.get("source_link") or "",
                                              [p.source_link for p in self.playlists if p is not playlist
                                               and getattr(p, "source_link", "")])
                if why:
                    return show_card(why, bad=True)
                state["head"] = head
                n = len(head.get("tracks") or [])
                show_card(f"{got['info']['label']}: {head.get('name') or ''}\n{n} song{'s' if n != 1 else ''}. "
                          f"Nothing is removed from your playlist.")
                go.setText("Use this link")

            def failed(e):
                if state["closed"]:
                    return
                state["busy"] = False
                go.setEnabled(True)
                if edit.text() == asked:
                    show_card(f"Couldn't read that link: {e}", bad=True)
            self.online_call(S.read_new_source, self.net, asked, kind, self.user_data.jamendo_client_id,
                             on_done=done, on_error=failed)
        go.clicked.connect(pressed)
        if dlg.exec() != QDialog.DialogCode.Accepted or state["head"] is None:
            return
        self._apply_new_source(playlist, state["head"])

    def _apply_new_source(self, playlist, head):
        """The playlist takes the new link and is refreshed from it. Only called with a link that was read in full."""
        from core import import_sources as S
        if not any(playlist is q for q in self.playlists):                 # deleted while the window was open
            return
        new = head.get("source_link") or ""
        why = S.source_change_problem(getattr(playlist, "source_link", ""), new,
                                      [p.source_link for p in self.playlists if p is not playlist and getattr(p, "source_link", "")])
        if why or not new.startswith("https://") or len(new) > 500:
            return self.show_status(f"⚠ {why or 'Not changed: that link can not be kept'}", 10000)
        old, old_origin, before = playlist.source_link, getattr(playlist, "origin", ""), len(playlist.songs)
        playlist.source_link = new
        playlist.origin = head.get("origin") or playlist.origin
        try:
            self._add_imported(head, show=False)
        except Exception as e:                           # nothing half-done: the old link stays
            playlist.source_link, playlist.origin = old, old_origin
            self._playlists_changed(playlist)
            alog("import", f"could not change the source link of “{playlist.name}”: {e}")
            return self.show_status("⚠ Not changed: that link could not be used", 10000)
        alog("import", f"changed the source link of “{playlist.name}” to {new}")
        self._source_undo = {"playlist": playlist, "link": old, "origin": old_origin}
        added = max(0, len(playlist.songs) - before)
        self.show_status(f"Source link changed. {added} song{'s' if added != 1 else ''} added. "
                         f"(Undo: ••• menu of “{playlist.name}”)", kind="info", timeout_ms=12000)

    def undo_source_link(self):
        """Puts the old link back. The songs that came in stay (nothing is ever removed)."""
        u = getattr(self, "_source_undo", None)
        self._source_undo = None
        if not u or not any(u["playlist"] is q for q in self.playlists):
            return
        pl = u["playlist"]
        if any(p is not pl and getattr(p, "source_link", "") == u["link"] for p in self.playlists):
            return self.show_status("⚠ Another playlist now comes from the old link, so it was not put back.", 10000)
        pl.source_link = u["link"]
        pl.origin = u.get("origin", pl.origin)           # the badge says the old service again
        self._playlists_changed(pl)
        alog("import", f"put back the old source link of “{pl.name}”")
        self.show_status(f"The old source link of “{pl.name}” is back. The songs that came in stay.", kind="info",
                         timeout_ms=10000)

    def check_for_new_songs(self, playlist):
        """Playlist ••• → Check for new songs: read the link it was imported from again."""
        if getattr(playlist, "source_link", ""):
            self._import_one(playlist.source_link, checking=playlist)

    def check_playlists_for_new_songs(self, playlists):
        """Several playlists: one after the other (never a burst of requests), staying on the page you're on, and one
        line at the end saying what came in, like the phones do."""
        from core import import_sources as S
        todo = [p for p in self._still_here(playlists) if getattr(p, "source_link", "")]
        if not todo:
            return
        total = len(todo)
        tally = {"added": 0, "failed": 0}
        self.library_panel.clear_picked()

        def finish():
            said = "No new songs" if not tally["added"] else f"{tally['added']} new song{'s' if tally['added'] != 1 else ''} added"
            if tally["failed"]:
                said += f". {tally['failed']} couldn't be checked (Help → Activity log… has the reasons)."
            self.show_status(said, kind="info", timeout_ms=10000)

        def step():
            pl = None
            while todo and pl is None:
                pl = todo.pop(0)
                if not any(pl is q for q in self.playlists):        # deleted meanwhile
                    pl = None
            if pl is None:
                return finish()
            self.show_status(f"Checking for new songs… {total - len(todo)} of {total}", kind="info", timeout_ms=30000)
            link, before = pl.source_link, len(pl.songs)

            def done(got, pl=pl, link=link, before=before):
                if got.get("ok"):
                    self._add_imported(got["playlist"], show=False)
                    tally["added"] += max(0, len(pl.songs) - before)
                else:
                    tally["failed"] += 1
                    alog("import", f"skipped {link}: {got.get('reason')}")
                step()

            def failed(e, link=link):
                tally["failed"] += 1
                alog("import", f"skipped {link}: {e}")
                step()
            self.online_call(S.import_one, self.net, link, self.user_data.jamendo_client_id, on_done=done, on_error=failed)
        step()

    def _import_one_song(self, info):
        from core import import_sources as S

        def done(track):
            names = [p.name for p in self.playlists if getattr(p, "kind", "") != "album"]
            new = "New playlist…"
            pick, ok = QInputDialog.getItem(self, "Add to a playlist", f"“{track.title}” by {track.artist}\n\nAdd it to:",
                                            names + [new], 0, False)
            if not ok:
                return None
            streamer.allow_pages([track.page_url])            # a SoundCloud song may play from its own page
            if pick == new:
                return self._create_imported_playlist(track.title, [("track", track)], track.cover_url,
                                                      origin=info["service"])
            pl = next((p for p in self.playlists if p.name == pick), None)
            if pl is not None:
                self.add_to_playlist(pl, [RemoteSong(track)])
                alog("import", f"song “{track.title}” into “{pl.name}”")
            return pl
        self.show_status("Reading the link…", kind="info", timeout_ms=15000)
        return self.online_call(S.fetch_song, self.net, info, on_done=done,
                                on_error=lambda e: self.show_status(f"⚠ Couldn't read that song: {e}", 12000))

    def import_collection(self, info):
        """A profile or curator page (its public playlists) or an artist page (its albums): list them, let the user
        choose, then import them one at a time with real progress and a summary. Nobody signs in."""
        from core import import_sources as S
        self.show_status("Reading what is on that page…", kind="info", timeout_ms=20000)

        def listed(got):
            items = got.get("items") or []
            what = "album" if got.get("kind") == "artist" else "playlist"
            if not items:
                self.show_status(f"That page has no public {what}s to import.", kind="info", timeout_ms=8000)
                return
            chosen = self.choose_imports_dialog(got.get("name") or info["label"], what, items, picture=got.get("picture") or "")
            if chosen:
                self.run_import(got.get("name") or "", chosen)
        return self.online_call(S.list_collection, self.net, info, on_done=listed,
                                on_error=lambda e: self.show_status(f"⚠ Couldn't read that page: {e}", 12000))

    def choose_imports_dialog(self, name, what, items, picture=""):
        """Which of a profile's playlists (or an artist's albums) to import: all ticked to start."""
        from PyQt6.QtWidgets import QCheckBox, QListWidgetItem
        from PyQt6 import sip
        d = QDialog(self)
        d.setWindowTitle("Choose what to import")
        d.setMinimumSize(480, 520)
        d.setStyleSheet(f"QDialog {{ background: #282828; }} QLabel {{ color: white; }}"
                        f" QLabel#sub {{ color: {theme.SUBDUED}; font-size: 12px; }} QCheckBox {{ color: white; }}"
                        " QListWidget { background: #1f1f1f; color: white; border: none; border-radius: 6px; }"
                        " QListWidget::item { padding: 6px; }")
        v = QVBoxLayout(d)
        v.setContentsMargins(24, 20, 24, 20)
        h = QLabel(name)
        h.setStyleSheet("font-size: 20px; font-weight: 800;")
        if str(picture).startswith("https://"):           # the profile's own picture, round like Spotify's profiles
            from .library_panel import circle
            top = QHBoxLayout()
            face = QLabel()
            face.setFixedSize(56, 56)
            top.addWidget(face)
            top.addWidget(h, 1)
            v.addLayout(top)

            def show_face(pixmap):
                if not sip.isdeleted(face) and not pixmap.isNull():
                    face.setPixmap(circle(pixmap, 56))
            self._with_image(picture, show_face)
        else:
            v.addWidget(h)
        count = QLabel(f"{len(items)} {'' if what == 'album' else 'public '}{what}{'s' if len(items) != 1 else ''}")
        count.setObjectName("sub")
        v.addWidget(count)
        every = QCheckBox("Select all")
        every.setChecked(True)
        v.addWidget(every)
        box = QListWidget()
        have = {p.name.casefold() for p in self.playlists}
        for it in items:
            line = it["name"] + (f"  ·  {it['songs']} songs" if it.get("songs") else "")
            if it["name"].casefold() in have:
                line += "  ·  you have one with this name"
            row = QListWidgetItem(line)
            row.setFlags(row.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            row.setCheckState(Qt.CheckState.Checked)
            box.addItem(row)
            cover = str(it.get("cover_url") or "")
            if cover.startswith("https://"):               # the playlist's own picture, when the service gives one

                def show(pixmap, row=row):
                    if not sip.isdeleted(box) and not pixmap.isNull():
                        row.setIcon(QIcon(pixmap.scaled(40, 40, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                        Qt.TransformationMode.SmoothTransformation)))
                self._with_image(cover, show)
        box.setIconSize(QSize(40, 40))
        v.addWidget(box, 1)
        buttons = QHBoxLayout()
        buttons.addStretch()
        cancel = QPushButton("Cancel")
        cancel.setStyleSheet(PILL_BUTTON)
        go = QPushButton()
        go.setStyleSheet(GREEN_BUTTON)
        go.setDefault(True)
        buttons.addWidget(cancel)
        buttons.addWidget(go)
        v.addLayout(buttons)

        def ticked():
            return [i for i in range(box.count()) if box.item(i).checkState() == Qt.CheckState.Checked]

        def refresh(*_a):
            n = len(ticked())
            go.setText(f"Import {n} {what}{'s' if n != 1 else ''}")
            go.setEnabled(n > 0)
        box.itemChanged.connect(refresh)
        every.toggled.connect(lambda on: [box.item(i).setCheckState(Qt.CheckState.Checked if on else Qt.CheckState.Unchecked)
                                          for i in range(box.count())])
        cancel.clicked.connect(d.reject)
        go.clicked.connect(d.accept)
        refresh()
        ok = d.exec() == 1
        chosen = [items[i] for i in ticked()] if ok else []
        d.deleteLater()
        return chosen

    def run_import(self, whose, items):
        """Import the chosen playlists one at a time: a window with a real bar ("12 of 43"), each playlist's state,
        and Cancel import. Close the window and it carries on (the status line keeps count); at the end a summary
        says what came in, and for each one left out, why."""
        from PyQt6.QtWidgets import QProgressBar
        from core import import_sources as S
        if getattr(self, "_import_run", None) and self._import_run.get("running"):
            self.show_status("An import is already running.", kind="info", timeout_ms=6000)
            return None
        run = {"rows": [dict(it, state="waiting", note="", got=0, head=None) for it in items], "stop": False,
               "note": "", "running": True, "whose": whose}
        # An artist's page gives albums, a profile gives playlists: say which, and "1 album" not "1 albums".
        what = "album" if items and all(it.get("kind") == "album" for it in items) else "playlist"
        run["what"] = what

        def things(count):
            return f"{count} {what}" + ("" if count == 1 else "s")
        self._import_run = run
        n = len(items)
        d = QDialog(self)
        d.setWindowTitle("Importing")
        d.setMinimumSize(520, 460)
        d.setStyleSheet(f"QDialog {{ background: #282828; }} QLabel {{ color: white; }}"
                        f" QLabel#sub {{ color: {theme.SUBDUED}; font-size: 12px; }}"
                        " QListWidget { background: #1f1f1f; color: white; border: none; border-radius: 6px; }"
                        " QListWidget::item { padding: 5px; }"
                        " QProgressBar { background: #3e3e3e; border: none; border-radius: 3px; max-height: 6px; }"
                        " QProgressBar::chunk { background: #1ed760; border-radius: 3px; }")
        v = QVBoxLayout(d)
        v.setContentsMargins(24, 20, 24, 20)
        head = QLabel("")
        head.setStyleSheet("font-size: 18px; font-weight: 800;")
        v.addWidget(head)
        bar = QProgressBar()
        bar.setRange(0, n)
        bar.setTextVisible(False)
        v.addWidget(bar)
        now = QLabel("")
        now.setObjectName("sub")
        v.addWidget(now)
        box = QListWidget()
        box.addItems([r["name"] for r in run["rows"]])
        v.addWidget(box, 1)
        hint = QLabel("You can close this window. The import carries on and tells you when it is done.")
        hint.setObjectName("sub")
        v.addWidget(hint)
        row = QHBoxLayout()
        stop = QPushButton("Cancel import")
        stop.setStyleSheet(PILL_BUTTON)
        row.addWidget(stop)
        row.addStretch()
        close = QPushButton("Close")
        close.setStyleSheet(PILL_BUTTON)
        row.addWidget(close)
        v.addLayout(row)
        close.clicked.connect(d.close)

        def ask_stop():
            if QMessageBox.question(d, "Cancel import?", f"The {what}s already imported stay. The rest are left out; "
                                    "you can try them again from the summary.") == QMessageBox.StandardButton.Yes:
                run["stop"] = True
        stop.clicked.connect(ask_stop)

        def work():
            for r in run["rows"]:
                if run["stop"] or getattr(self, "_shut_down", False):
                    break
                r["state"] = "reading"
                got = S.import_one(self.net, r["link"], self.user_data.jamendo_client_id,
                                   should_stop=lambda: run["stop"] or getattr(self, "_shut_down", False),
                                   note=lambda t: run.update(note=t))
                run["note"] = ""
                if got.get("ok"):
                    r["head"], r["tries"], r["state"] = got["playlist"], got.get("tries", 1), "fetched"
                elif got.get("cancelled"):
                    r["state"], r["note"] = "cancelled", "Cancelled"
                else:
                    r["state"], r["note"] = "skipped", got.get("reason") or "Couldn't be read"
                time.sleep(0.3)                   # unhurried: asking a site for 40 playlists in a burst gets refused
            return True

        def tick():
            for r in run["rows"]:
                if r["state"] == "fetched":                           # made into a playlist here, on the UI thread
                    pl = self._add_imported(r.pop("head"), show=False)
                    r["state"], r["got"] = ("done", len(pl.songs)) if pl is not None else ("skipped", 0)
                    if pl is None:
                        r["note"] = "Sevbify couldn't make the playlist"
                    else:
                        r["name"] = pl.name
                        alog("import", f"{'album' if pl.kind == 'album' else 'playlist'} “{pl.name}” · {len(pl.songs)} songs")
            done = sum(1 for r in run["rows"] if r["state"] in ("done", "skipped"))
            reading = next((r for r in run["rows"] if r["state"] == "reading"), None)
            text = f"Importing {min(done + 1, n)} of {things(n)}"
            if d.isVisible():
                head.setText(text)
                bar.setValue(done)
                now.setText(("Now: " + reading["name"] if reading else "") + (" · " + run["note"] if run["note"] else ""))
                for i, r in enumerate(run["rows"]):
                    state = {"done": f"✓  {r['got']} songs", "skipped": "!  " + r["note"], "reading": run["note"] or "reading…",
                             "cancelled": "cancelled"}.get(r["state"], "waiting")
                    box.item(i).setText(f"{r['name']}   ·   {state}")
            elif run["running"]:
                self.show_status(text + "…", kind="info", timeout_ms=1500)
        timer = QTimer(self)
        timer.timeout.connect(tick)
        timer.start(400)

        def finished(_ok=None):
            for r in run["rows"]:
                if r["state"] in ("waiting", "reading"):
                    r["state"], r["note"] = "cancelled", "Cancelled"
            run["running"] = False
            tick()
            timer.stop()
            d.close()
            d.deleteLater()
            made = sum(1 for r in run["rows"] if r["state"] == "done")
            missed = [r for r in run["rows"] if r["state"] == "skipped"]
            alog("import", f"finished: {made} of {things(n)}" + (f" · {len(missed)} skipped" if missed else ""))
            for r in missed:
                alog("import", f"  skipped “{r['name'][:120]}”: {r['note'][:200]}")
            self.import_summary_dialog(run)
        self.online_call(work, on_done=finished, on_error=lambda e: (self.show_status(f"⚠ Couldn't import: {e}", 12000),
                                                                     finished()))
        tick()
        d.show()
        return run

    def import_summary_dialog(self, run):
        """After a profile import: how many came in, and each one that was left out with its reason."""
        rows = run["rows"]
        made = sum(1 for r in rows if r["state"] == "done")
        left = [r for r in rows if r["state"] in ("skipped", "cancelled")]
        if not left:
            what = run.get("what", "playlist")
            self.show_status(f"Imported the {what}." if made == 1 else f"Imported all {made} {what}s.", kind="info",
                             timeout_ms=10000)
            return None
        d = QDialog(self)
        d.setWindowTitle("Import finished")
        d.setMinimumSize(520, 360)
        d.setStyleSheet(f"QDialog {{ background: #282828; }} QLabel {{ color: white; }}"
                        f" QLabel#sub {{ color: {theme.SUBDUED}; font-size: 12px; }}"
                        " QListWidget { background: #1f1f1f; color: #ffa42b; border: none; border-radius: 6px; }"
                        " QListWidget::item { padding: 6px; }")
        v = QVBoxLayout(d)
        v.setContentsMargins(24, 20, 24, 20)
        h = QLabel(f"Imported {made} of {len(rows)}")
        h.setStyleSheet("font-size: 20px; font-weight: 800;")
        v.addWidget(h)
        sub = QLabel(f"{len(left)} {'was' if len(left) == 1 else 'were'} left out. Here is why for each one.")
        sub.setObjectName("sub")
        v.addWidget(sub)
        box = QListWidget()
        lines = [f"{r['name']}  —  {r['note'] or 'Couldn’t be read'}" for r in left]
        box.addItems(lines)
        v.addWidget(box, 1)
        row = QHBoxLayout()
        again = QPushButton(f"Try the {len(left)} again")
        again.setStyleSheet(GREEN_BUTTON)
        copy = QPushButton("Copy")
        copy.setStyleSheet(PILL_BUTTON)
        close = QPushButton("Close")
        close.setStyleSheet(PILL_BUTTON)
        row.addWidget(copy)
        row.addStretch()
        row.addWidget(close)
        row.addWidget(again)
        v.addLayout(row)
        copy.clicked.connect(lambda: (QApplication.clipboard().setText(f"Imported {made} of {len(rows)}\n" + "\n".join(lines)),
                                      self.show_status("Copied", kind="info", timeout_ms=3000)))
        close.clicked.connect(d.reject)
        again.clicked.connect(d.accept)
        retry = d.exec() == 1
        d.deleteLater()
        if retry:
            self.run_import(run.get("whose", ""), [{k: r[k] for k in ("link", "name", "songs", "kind") if k in r} for r in left])
        return d

    def show_activity_log(self):
        """Help → Activity log…: what was imported and what wasn't, in plain words, with Copy / Save as .txt / Clear."""
        from PyQt6.QtWidgets import QPlainTextEdit
        from core import activity_log as _al
        d = QDialog(self)
        d.setWindowTitle("Activity log")
        d.setMinimumSize(640, 420)
        d.setStyleSheet(f"QDialog {{ background: #282828; }} QLabel {{ color: white; }}"
                        f" QLabel#sub {{ color: {theme.SUBDUED}; font-size: 12px; }}"
                        " QPlainTextEdit { background: #1a1a1a; color: #d0d0d0; border: none; border-radius: 6px;"
                        " font-family: Consolas, Menlo, monospace; font-size: 12px; padding: 6px; }")
        v = QVBoxLayout(d)
        v.setContentsMargins(24, 20, 24, 20)
        h = QLabel("Activity log")
        h.setStyleSheet("font-size: 20px; font-weight: 800;")
        v.addWidget(h)
        sub = QLabel("Imports, in plain words: what came in, what didn't and why. Kept only on this computer.")
        sub.setObjectName("sub")
        v.addWidget(sub)
        box = QPlainTextEdit()
        box.setReadOnly(True)
        box.setPlainText(_al.recent_text() or "Nothing yet. Your next import is written here.")
        v.addWidget(box, 1)
        row = QHBoxLayout()
        copy, save, clear, debug, close = (QPushButton(t) for t in ("Copy", "Save as .txt…", "Clear", "Copy debug log", "Close"))
        copy.setStyleSheet(GREEN_BUTTON)
        for b in (save, clear, debug, close):
            b.setStyleSheet(PILL_BUTTON)
        debug.setToolTip("The technical details to send when something breaks (links shortened, no email addresses)")
        for b in (copy, save, clear, debug):
            row.addWidget(b)
        row.addStretch()
        row.addWidget(close)
        v.addLayout(row)
        copy.clicked.connect(lambda: (QApplication.clipboard().setText(_al.recent_text()),
                                      self.show_status("Activity log copied", kind="info", timeout_ms=3000)))
        debug.clicked.connect(self.copy_debug_log)

        def save_as():
            path, _ = QFileDialog.getSaveFileName(d, "Save the activity log", os.path.join(
                os.path.expanduser("~"), f"Sevbify activity {time.strftime('%Y-%m-%d %H%M')}.txt"), "Text (*.txt)")
            if path:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(_al.recent_text() + "\n")
                self.show_status(f"Saved {os.path.basename(path)}", kind="info", timeout_ms=5000)
        save.clicked.connect(save_as)
        clear.clicked.connect(lambda: (_al.clear(), box.setPlainText("Nothing yet. Your next import is written here.")))
        close.clicked.connect(d.accept)
        d.exec()
        d.deleteLater()

    def copy_debug_log(self):
        """Help → Copy debug log: the same text as Save a problem report…, on the clipboard (no file to open)."""
        from core import activity_log as _al
        QApplication.clipboard().setText(_al.report_text())
        self.show_status("Debug log copied. Paste it wherever you are describing the problem.", kind="info",
                         timeout_ms=6000)

    # --- Your own music servers (Jellyfin, Nextcloud / WebDAV) ------------------------------------------------
    def _server_for_track(self, track):
        from core import servers
        return servers.find(self.music_servers(), track)

    def music_servers(self):
        from core import server_store
        if not hasattr(self, "_servers"):
            self._servers = server_store.load(self.storage.data_dir)
        return self._servers

    def add_music_server(self, kind):
        """Settings → Music servers → Add: sign in, then the server's songs become a playlist."""
        from PyQt6.QtWidgets import QInputDialog, QLineEdit
        from core import servers, server_store
        if not self.online_enabled:
            self.show_status("Turn on Online features to connect a server.", 6000)
            return
        title = "Add a Jellyfin server" if kind == "jellyfin" else "Add a Nextcloud server"
        addr, ok = QInputDialog.getText(self, title, "Server address (like https://music.example.com):")
        if not ok or not addr.strip():
            return
        user, ok = QInputDialog.getText(self, title, "User name:")
        if not ok or not user.strip():
            return
        label = "Password (used once to sign in; only a revocable token is kept):" if kind == "jellyfin" else \
            "App password (Nextcloud → Settings → Security → Create new app password):"
        secret, ok = QInputDialog.getText(self, title, label, QLineEdit.EchoMode.Password)
        if not ok or not secret:
            return
        folder = ""
        if kind == "webdav":
            folder, ok = QInputDialog.getText(self, title, "Music folder on the server (empty = everything):", text="Music")
            if not ok:
                return
        self.show_status("Connecting…", kind="info", timeout_ms=10000)

        def work():
            if kind == "jellyfin":
                return servers.jellyfin_sign_in(addr, user.strip(), secret)
            return servers.webdav_connect(addr, user.strip(), secret, folder)

        def done(srv):
            self.music_servers().append(srv)
            server_store.save(self.storage.data_dir, self._servers)
            self.show_status(f"Connected to {srv['name']}. Loading its songs…", kind="info", timeout_ms=8000)
            self.refresh_music_server(srv)
            if self.stack.currentWidget() is self.settings_page:
                self.open_settings()

        def failed(err):
            self.show_status(f"⚠ Couldn't connect: {err}", 12000)
        self.online_call(work, on_done=done, on_error=failed)

    def refresh_music_server(self, srv):
        """The server's songs as a playlist named after it (made or updated)."""
        from core import servers

        def done(tracks):
            pl = next((p for p in self.playlists if getattr(p, "origin", "") == "server:" + srv["id"]), None)
            items = [RemoteSong(t) for t in tracks]
            if pl is None:
                pl = self._create_imported_playlist(srv["name"], [("track", t) for t in tracks], origin="link",
                                                    enrich=False)
                if pl is None:
                    return
                pl.origin = "server:" + srv["id"]
            else:
                pl.songs = items
            self._fill_pending_slots()
            self._playlists_changed(pl)
            self.show_status(f"{srv['name']}: {len(tracks)} songs", kind="info", timeout_ms=8000)
        self.online_call(servers.songs, srv, on_done=done,
                         on_error=lambda e: self.show_status(f"⚠ {srv['name']}: {e}", 12000))

    def remove_music_server(self, server_id):
        from core import server_store
        self._servers = [s for s in self.music_servers() if s["id"] != server_id]
        server_store.save(self.storage.data_dir, self._servers)
        self.show_status("Server removed (its sign-in was deleted from this computer).", kind="info", timeout_ms=6000)
        self.open_settings()

    def offer_chosic(self, pl, link, url):
        """Spotify only shared the first 100 songs: get the rest with Chosic's exporter in the browser. The link is
        copied for you, and the file Chosic downloads is picked up from Downloads by itself (for 15 minutes)."""
        box = QMessageBox(self)
        box.setWindowTitle("Sevbify")
        box.setText(f"Spotify only shared the first {len(pl.songs)} songs of “{pl.name}”.")
        box.setInformativeText("Two ways to get all of them, without signing in to anything:\n\n"
                               "1. In the Spotify app on this computer, open the playlist, click any song, press "
                               "Ctrl+A then Ctrl+C, and click “Paste copied songs”.\n\n"
                               "2. Chosic's free exporter: it opens in your browser with the link copied. Paste it "
                               "there, press Export (CSV), and Sevbify adds the downloaded file to this playlist.")
        paste = box.addButton("Paste copied songs", QMessageBox.ButtonRole.ActionRole)
        go = box.addButton("Open Chosic", QMessageBox.ButtonRole.AcceptRole)
        box.addButton(f"Keep the first {len(pl.songs)}", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is paste:
            from core import importers
            copied = QApplication.clipboard().text()
            if not importers.parse_track_links(copied):
                self.show_status("No Spotify songs were copied: in the Spotify app, click a song in the playlist, "
                                 "press Ctrl+A then Ctrl+C, and try again.", 10000)
                return
            self.delete_playlist(pl)                     # the full playlist replaces the first 100
            self.import_from_link(link, copied)
            return
        if box.clickedButton() is not go:
            return
        QApplication.clipboard().setText(link.strip())
        QDesktopServices.openUrl(QUrl(url))
        self._watch_downloads_for(pl)

    def _watch_downloads_for(self, pl, minutes=15):
        """Look in Downloads every 2 seconds for a new .csv / .txt (a finished download), then import it into pl."""
        import time as _t
        folder = os.path.join(os.path.expanduser("~"), "Downloads")
        started = _t.time() - 5
        old = getattr(self, "_chosic_timer", None)
        if old is not None:
            old.stop()
        timer = QTimer(self)
        self._chosic_timer = timer
        skipped = set()
        self.show_status("Waiting for the file from Chosic in Downloads…", kind="info", timeout_ms=15000)

        def look():
            if _t.time() - started > minutes * 60 or pl not in self.playlists:
                timer.stop()
                return
            try:
                names = os.listdir(folder)
            except OSError:
                return
            for n in names:
                p = os.path.join(folder, n)
                if not n.lower().endswith((".csv", ".txt")):
                    continue
                try:
                    st = os.stat(p)
                except OSError:
                    continue
                if st.st_mtime < started or _t.time() - st.st_mtime < 1.5 or p in skipped:
                    continue                                   # older, still being written, or already declined
                if not self._looks_like_song_list(p):
                    skipped.add(p)                             # e.g. a bank statement: never read further or sent
                    continue
                timer.stop()
                answer = QMessageBox.question(self, "Sevbify", f"Add the songs from “{n}” to “{pl.name}”?")
                if answer == QMessageBox.StandardButton.Yes:
                    self._fill_from_file(pl, p)
                else:
                    skipped.add(p)
                    timer.start(2000)
                return
        timer.timeout.connect(look)
        timer.start(2000)

    @staticmethod
    def _looks_like_song_list(path):
        """A CSV / text export of songs (a header naming a title and an artist column), not any other file."""
        from core import importers, downloader
        try:
            with open(path, "rb") as f:
                text = importers.decode_text(f.read(256 * 1024))
            return bool(downloader.engine()._structured_to_lines(text))
        except Exception:
            return False

    def _fill_from_file(self, pl, path):
        """Replace an imported playlist's songs with the full list from a file (keeps its name and cover)."""
        from core import importers
        try:
            result = importers.read_playlist_file(path)
        except OSError as e:
            self.show_status(f"⚠ Couldn't read {os.path.basename(path)}: {e}", 10000)
            return
        tracks = [v for k, v in result["items"] if k == "track"]
        if len(tracks) <= len(pl.songs):
            self.show_status(f"{os.path.basename(path)} has no more songs than “{pl.name}” already has.", 8000)
            return
        pl.songs = [RemoteSong(t) for t in tracks]
        self._fill_pending_slots()
        self._playlists_changed(pl)
        if self.open_playlist is pl:
            self.refresh_playlist_page()
        self.show_status(f"“{pl.name}” now has all {len(pl.songs)} songs (from {os.path.basename(path)}).",
                         kind="info", timeout_ms=10000)
        self._check_imported(pl)

    def import_from_file(self, path, ask_name=False, name=None):
        """A playlist file: you name it (the file's name is filled in), then every song is checked online so a
        spelling mistake can be fixed before you stream or download it."""
        from core import importers
        if path.lower().endswith(".sevbify"):                # a playlist or taste a friend shared
            try:
                if os.path.getsize(path) > 3_000_000:
                    raise OSError("too big for a shared playlist")
                with open(path, encoding="utf-8", errors="replace") as f:
                    return self.open_shared(f.read())
            except OSError as e:
                self.show_status(f"⚠ Couldn't read {os.path.basename(path)}: {e}", 10000)
                return None
        try:
            result = importers.read_playlist_file(path)
        except OSError as e:
            self.show_status(f"⚠ Couldn't read {os.path.basename(path)}: {e}", 10000)
            return None
        if not result["items"]:
            self.show_status(f"⚠ No songs found in {os.path.basename(path)}.", 8000)
            return None
        if ask_name:
            from PyQt6.QtWidgets import QInputDialog
            from core.i18n import tr
            text, ok = QInputDialog.getText(self, tr("Import a playlist"), tr("Playlist name") + ":",
                                            text=result["name"])
            if not ok:
                return None
            name = text.strip() or result["name"]
        pl = self._create_imported_playlist(name or result["name"], result["items"], origin="file", enrich=False)
        if pl is not None:
            self._check_imported(pl)
        return pl

    def _check_imported(self, pl):
        """Look every not-yet-downloaded song of an imported file up once; offer "Did you mean" for typos."""
        from core import import_check
        songs = [s for s in pl.songs if getattr(s, "is_remote", False)]
        if not songs or not self.online_enabled:
            return
        progress = {"done": 0, "total": len(songs)}
        timer = QTimer(self)
        timer.timeout.connect(lambda: self.show_status(
            f"Checking “{pl.name}”: {progress['done']} of {progress['total']} songs", kind="info", timeout_ms=3000))
        timer.start(800)
        tracks = [s.track for s in songs]

        def work():
            return import_check.check_tracks(
                self.online, self.net, tracks, progress=lambda a, b: progress.update(done=a),
                should_stop=lambda: getattr(self, "_shut_down", False) or pl not in self.playlists)

        def done(results):
            timer.stop()
            if pl not in self.playlists:
                return
            problems = []
            for song, res in zip(songs, results):
                if res["status"] == import_check.OK:
                    self._apply_found(song, res["track"])
                else:
                    sug = res["suggestion"]
                    problems.append((song, import_check.as_text(song.track),
                                     import_check.as_text(sug) if sug is not None else ""))
            self.fetch_covers(songs, limit=len(songs))
            self.schedule_save()
            if self.open_playlist is pl:
                self.refresh_playlist_page()
            if not problems:
                self.show_status(f"All {len(songs)} songs in “{pl.name}” were found: ready to stream or download.",
                                 kind="info", timeout_ms=8000)
                return
            self._review_import(pl, problems)

        def failed(err):
            timer.stop()
            self.show_status(f"⚠ Couldn't check the songs: {err}", 8000)
        self.online_call(work, on_done=done, on_error=failed)

    def _apply_found(self, song, t):
        for field in ("cover_url", "preview_url", "album", "genre", "duration_ms", "source_id", "artist_id"):
            value = getattr(t, field, None)
            if value and not getattr(song.track, field, None):
                setattr(song.track, field, value)
        song.album = song.album or song.track.album
        song.duration = song.duration or song.track.duration_ms

    def _review_import(self, pl, problems):
        from .import_review import ImportReview
        from core import import_check
        rows = [(pl.songs.index(s) + 1 if s in pl.songs else 0, written, sug) for s, written, sug in problems]
        dlg = ImportReview(self, pl.name, rows)
        if not dlg.exec():
            self.show_status(f"{len(problems)} songs in “{pl.name}” kept as written (they may not stream).",
                             kind="info", timeout_ms=8000)
            return
        fixes = dlg.fixes()
        for i, text in fixes.items():
            song = problems[i][0]
            if song not in pl.songs:
                continue
            idx = pl.songs.index(song)
            pl.songs[idx] = RemoteSong(import_check.corrected(song.track, text))
        self._playlists_changed(pl)
        if self.open_playlist is pl:
            self.refresh_playlist_page()
        fixed = [s for s in pl.songs if getattr(s, "is_remote", False) and not s.track.cover_url]
        self._enrich_slots(fixed)
        self.show_status(f"Fixed {len(fixes)} song{'s' if len(fixes) != 1 else ''} in “{pl.name}”.", kind="info",
                         timeout_ms=6000)

    def _create_imported_playlist(self, name, items, cover_url="", truncated=False, origin="link", enrich=True,
                                  show=True):
        base, n = name.strip() or "Imported playlist", 2
        name = base
        while self._name_taken(name):
            name, n = f"{base} ({n})", n + 1
        by_key = {s.key: s for s in self.songs}
        songs = []
        for kind, value in items:
            if kind == "file":
                key = normalise_path(value)
                songs.append(by_key.get(key) or Song(value))
            else:
                songs.append(RemoteSong(value))
        pl = self.create_playlist(name, [])
        if pl is None:
            return None
        pl.songs = songs
        pl.origin = origin
        filled = self._fill_pending_slots()                   # songs already in your music folders
        pl.generate_cover()
        self._playlists_changed(pl)
        pending = [s for s in pl.songs if getattr(s, "is_remote", False)]
        if show:
            self.show_status(f"Imported “{pl.name}”: {len(pl.songs)} songs"
                             + (f", {len(pl.songs) - len(pending)} from your music" if len(pending) < len(pl.songs) else "")
                             + (". It came in short: the site didn't share every song" if truncated else ""),
                             kind="info", timeout_ms=10000)
            self.show_playlist(pl)
        if cover_url and self.online_enabled:
            def got_cover(path, playlist=pl):
                if path and playlist in self.playlists and not playlist.custom_cover:
                    self.set_playlist_cover(playlist, path)
            self.online_call(self.net.get_image, cover_url, on_done=got_cover)
        if pending and self.online_enabled and enrich:
            self._enrich_slots(pending)
        return pl

    def _enrich_slots(self, songs, chunk=8):
        """Imported songs only have artist + title: look up cover art, album and a preview in the background.
        Done a few songs at a time so covers appear while you look at the playlist (beta.6 waited for all of
        them, and a long playlist ran into Deezer's limit of 50 lookups per 5 seconds)."""
        todo = [s for s in songs if getattr(s, "is_remote", False) and not s.track.cover_url]
        if not todo or not self.online_enabled:
            return
        part, rest = todo[:chunk], todo[chunk:]
        tracks = [s.track for s in part]

        def work():
            import time as _t
            out = []
            for t in tracks:
                for attempt in range(2):
                    try:
                        out.append(self.online.enrich(t))
                        break
                    except Exception as e:
                        if attempt == 0 and "quota" in str(e).lower():
                            _t.sleep(5)                 # Deezer: wait for the next 5-second window
                            continue
                        out.append(t)
                        break
                _t.sleep(0.11)                          # stay under Deezer's 10 lookups a second
            return out

        def done(enriched):
            for song, t in zip(part, enriched):
                if t is song.track:
                    continue
                for field in ("cover_url", "preview_url", "album", "genre", "duration_ms", "source_id", "artist_id"):
                    value = getattr(t, field, None)
                    if value and not getattr(song.track, field, None):
                        setattr(song.track, field, value)
                song.album = song.album or song.track.album
                song.duration = song.duration or song.track.duration_ms
            self.fetch_covers(part, limit=len(part))
            self.schedule_save()
            if self.open_playlist is not None and any(s in self.open_playlist.songs for s in part):
                self.pl_table.set_songs(self.open_playlist.songs)
                self.pl_table.set_current(self.current_song)
            if rest:
                self._enrich_slots(rest, chunk)
        self.online_call(work, on_done=done, on_error=lambda _e: rest and self._enrich_slots(rest, chunk))

    def new_playlist(self, open_it=True):
        """Create → Playlist: a new empty "My Playlist #N" straight away, like Spotify (rename it later)."""
        n = len(self.playlists) + 1
        while self._name_taken(f"My Playlist #{n}"):
            n += 1
        pl = self.create_playlist(f"My Playlist #{n}", [])
        if pl is not None and open_it:
            self.show_playlist(pl)
        return pl

    def _library_view_changed(self):
        lp = self.library_panel
        self.user_data.library_sort, self.user_data.library_view = lp.sort, lp.view
        self.user_data.library_collapsed = lp.collapsed
        self.schedule_save()

    def _library_expanded(self, on):
        """Your Library filling the window (Spotify's expand button) or back to normal."""
        self.center_panel.setVisible(not on)
        if on:
            self.right_panel.hide()
        else:
            self.set_right_panel(self.user_data.right_panel, save=False)

    def support_artist(self, artist, song=None):
        """Where to buy this music straight from the artist (core/support.py): the song's own Bandcamp page, then
        the artist's own links from MusicBrainz. Nothing opens until you click a link."""
        from core import streamer, support
        from .support_dialog import SupportDialog
        title = getattr(song, "title", "") if song is not None else ""
        track = getattr(song, "track", None)
        page = getattr(track, "page_url", "") or ""
        if "bandcamp.com" not in page and song is not None:
            page = streamer.remembered_page(song.artist, song.title, "Bandcamp") or page
        d = SupportDialog(self, f"Support {artist}", "Buy their music straight from them, or from the closest thing.")
        empty = ("No links from the artist themselves were found, so none are shown (Sevbify never guesses). "
                 "Their Bandcamp or official website is usually the best place to buy.")
        if not self.online_enabled:
            d.show_links([], "Go online to find where to buy this artist's music.")
        else:
            self.online_call(support.for_song, self.net, artist, title, page, getattr(track, "source", ""),
                             on_done=lambda links: d.show_links(links, empty),
                             on_error=lambda _e: d.show_links([], empty))
        if getattr(self, "_auto_answer_dialogs", None) is not None:      # tests
            d.show()
            return d
        d.exec()
        return d

    def support_show(self, show):
        from core import support
        from .support_dialog import SupportDialog
        d = SupportDialog(self, f"Support {show.title}", "Back the podcast directly.")
        d.show_links(support.for_show(show), "This show hasn't listed a way to support it in its feed.")
        if getattr(self, "_auto_answer_dialogs", None) is not None:
            d.show()
            return d
        d.exec()
        return d

    def _add_send_to_phone(self, menu, songs, title=""):
        """'Send to <phone>' for each paired phone that's connected now (songs on this computer only)."""
        link = getattr(self, "phone_link", None)
        if link is None:
            return
        local = [s.file_path for s in songs if s is not None and not getattr(s, "is_remote", False)
                 and getattr(s, "exists", False)]
        for sess in link.connected():
            act = menu.addAction(f"📱  Send to {sess.name}")
            act.setEnabled(bool(local))
            act.triggered.connect(lambda _=False, s=sess: link.send(s, local, title))

    def build_playlist_menu(self, playlist):
        """A playlist's ••• / right-click menu, in Spotify's order (only what Sevbify can do)."""
        menu = self._new_menu()
        menu.addAction("≡  Add to queue").triggered.connect(lambda: [self.add_to_queue(x) for x in playlist.songs])
        self._add_send_to_phone(menu, playlist.songs, title=playlist.name)
        menu.addSeparator()
        menu.addAction("✎  Edit details").triggered.connect(lambda: self.edit_playlist_details(playlist))
        menu.addAction("📌  Unpin playlist" if getattr(playlist, "pinned", False) else "📌  Pin playlist").triggered.connect(
            lambda: self.pin_playlist(playlist, not getattr(playlist, "pinned", False)))
        menu.addAction("⊖  Delete").triggered.connect(lambda: self._confirm_delete_playlist(playlist))
        pending = [x for x in playlist.songs if getattr(x, "is_remote", False)]
        dl = menu.addAction(f"⬇  Download {len(pending)} song{'s' if len(pending) != 1 else ''}" if pending
                            else "⬇  Downloaded")
        dl.setEnabled(bool(pending))
        dl.triggered.connect(lambda: self.download_with_choice(playlist.songs, playlist.name))
        waiting = sum(1 for x in playlist.songs if getattr(x, "is_remote", False) or not x.exists)
        loc = menu.addAction("📂  Locate songs in a folder…")
        loc.setToolTip("You already have these songs somewhere: point Sevbify at the folder instead of downloading "
                       "them again.")
        loc.setEnabled(waiting > 0)
        loc.triggered.connect(lambda: self.locate_playlist_songs(playlist))
        if getattr(playlist, "source_link", ""):
            again = menu.addAction("↻  Check for new songs")
            again.setToolTip("Reads the link this playlist was imported from again and adds what is new.")
            again.triggered.connect(lambda: self.check_for_new_songs(playlist))
            menu.addAction("🔗  Change source link…").triggered.connect(lambda: self.change_source_link(playlist))
            undo = getattr(self, "_source_undo", None)
            if undo and undo["playlist"] is playlist:
                menu.addAction("↩  Undo source link change").triggered.connect(self.undo_source_link)
        flow = menu.addAction("〰  Sort by energy…")
        flow.setToolTip("Makes a copy of this playlist with the songs arranged by energy (energetic to calm, calm "
                        "to energetic, or mixed). This playlist isn't changed.")
        flow.setEnabled(len(playlist.songs) >= 3)
        flow.triggered.connect(lambda: self.flow_playlist(playlist))
        menu.addSeparator()
        menu.addAction("♫  Create playlist").triggered.connect(lambda: self.new_playlist())
        menu.addAction("＋  Create folder").triggered.connect(lambda: self.create_folder())
        menu.addSeparator()
        self._add_folder_submenu(menu, playlist)
        other = menu.addMenu("＋  Add to other playlist")
        other.setStyleSheet(MENU_STYLE)
        others = [p for p in self.playlists if p is not playlist]
        for p in others:
            other.addAction(p.name).triggered.connect(lambda _=False, t=p: self.add_to_playlist(t, list(playlist.songs)))
        other.setEnabled(bool(others) and bool(playlist.songs))
        menu.addAction("🖼  Cover picture…").triggered.connect(lambda: self.choose_playlist_cover(playlist))
        share = menu.addMenu("⇪  Share and export")
        share.setStyleSheet(MENU_STYLE)
        share.addAction("Share with a friend (link or file)…").triggered.connect(lambda: self.share_playlist(playlist))
        share.addAction("Export playlist file (.m3u8)…").triggered.connect(lambda: self.export_playlist_file(playlist))
        share.addAction("Copy songs to a folder or phone…").triggered.connect(lambda: self.copy_playlist_songs(playlist))
        share.addAction("Copy song list (Artist - Title)").triggered.connect(
            lambda: QApplication.clipboard().setText("\n".join(f"{x.artist} - {x.title}" for x in playlist.songs)))
        return menu

    def pin_playlist(self, playlist, on=True):
        playlist.pinned = bool(on)
        self.schedule_save()
        self._refresh_library_panel()
        self.show_status("Pinned to the top of Your Library" if on else "Unpinned", kind="info", timeout_ms=3000)

    def _playlist_context_menu(self, playlist, global_pos):
        self.build_playlist_menu(playlist).exec(global_pos)

    # --- several playlists at once (Ctrl-click / Shift-click in Your Library, then right-click) ---------
    def _still_here(self, playlists):
        """The chosen playlists that are still in the library (one may have been deleted meanwhile)."""
        return [p for p in playlists if any(p is q for q in self.playlists) and getattr(p, "origin", "") != "liked"]

    @staticmethod
    def _songs_once(playlists):
        seen, out = set(), []
        for p in playlists:
            for s in p.songs:
                if s.key not in seen:
                    seen.add(s.key)
                    out.append(s)
        return out

    def build_playlists_menu(self, playlists):
        """What can be done with several playlists: the same choices as the phones' bar."""
        pls = self._still_here(playlists)
        n = len(pls)
        menu = self._new_menu()
        head = menu.addAction(f"{n} playlists")
        head.setEnabled(False)
        menu.addSeparator()
        songs = self._songs_once(pls)
        pending = [x for x in songs if getattr(x, "is_remote", False)]
        dl = menu.addAction(f"⬇  Download {len(pending)} song{'s' if len(pending) != 1 else ''}" if pending else "⬇  Downloaded")
        dl.setEnabled(bool(pending))
        dl.triggered.connect(lambda: self.download_with_choice(pending, f"{n} playlists"))
        move = menu.addMenu("📁  Add to folder")
        move.setStyleSheet(MENU_STYLE)

        def new_folder():
            name = self.create_folder()
            if name:
                self.move_playlists_to_folder(pls, name)
        move.addAction("＋  Create folder").triggered.connect(new_folder)
        for f in self.user_data.folders:
            move.addAction(f).triggered.connect(lambda _=False, name=f: self.move_playlists_to_folder(pls, name))
        if any(p.folder for p in pls):
            move.addSeparator()
            move.addAction("Take out of folders").triggered.connect(lambda: self.move_playlists_to_folder(pls, ""))
        merge = menu.addAction("♫  Merge into one playlist…")
        merge.setEnabled(n > 1)
        merge.triggered.connect(lambda: self.merge_playlists(pls))
        menu.addAction("⊖  Delete…").triggered.connect(lambda: self.delete_playlists(pls))
        menu.addSeparator()
        play = menu.addAction("▶  Play together")
        play.setEnabled(bool(songs))
        play.triggered.connect(lambda: self.play_song(songs[0], queue=songs, source=f"{n} playlists"))
        queue = menu.addAction("≡  Add to queue")
        queue.setEnabled(bool(songs))
        queue.triggered.connect(lambda: [self.add_to_queue(x) for x in songs])
        other = menu.addMenu("＋  Add to another playlist")
        other.setStyleSheet(MENU_STYLE)
        others = [p for p in self.playlists if not any(p is q for q in pls) and getattr(p, "kind", "") != "album"
                  and getattr(p, "origin", "") != "liked"]
        for p in others:
            other.addAction(p.name).triggered.connect(lambda _=False, t=p: self.add_to_playlist(t, list(songs)))
        other.setEnabled(bool(others) and bool(songs))
        menu.addAction("⊖  Remove repeated songs").triggered.connect(lambda: self.remove_repeated_songs(pls))
        linked = [p for p in pls if getattr(p, "source_link", "")]
        again = menu.addAction("↻  Check for new songs")
        again.setEnabled(bool(linked))
        again.triggered.connect(lambda: self.check_playlists_for_new_songs(linked))
        all_pinned = bool(pls) and all(getattr(p, "pinned", False) for p in pls)
        menu.addAction("📌  Unpin" if all_pinned else "📌  Pin to the top").triggered.connect(
            lambda: [self.pin_playlist(p, not all_pinned) for p in self._still_here(pls)])
        return menu

    def move_playlists_to_folder(self, playlists, folder):
        pls = self._still_here(playlists)
        for p in pls:
            self.move_to_folder(p, folder)
        self.library_panel.clear_picked()
        n = f"{len(pls)} playlist{'s' if len(pls) != 1 else ''}"
        self.show_status(f"{n} moved to “{folder}”" if folder else f"{n} taken out of their folders",
                         kind="info", timeout_ms=5000)

    def merge_playlists(self, playlists, name=None):
        """A new playlist with every song of the chosen ones, each song once. The chosen playlists stay as they are."""
        pls = self._still_here(playlists)
        if len(pls) < 2:
            return None
        if name is None:
            start = f"{pls[0].name} + {pls[1].name}" if len(pls) == 2 else f"{pls[0].name} + {len(pls) - 1} more"
            name, ok = QInputDialog.getText(self, "Merge into one playlist", "Name the merged playlist:", text=start[:80])
            if not ok:
                return None
        name = (name or "").strip() or "Merged playlist"
        base, k = name, 1
        while self._name_taken(name):
            k += 1
            name = f"{base} ({k})"
        made = self.create_playlist(name, self._songs_once(pls))
        if made is not None:
            self.library_panel.clear_picked()
            self.show_status(f"Made “{made.name}” with {len(made.songs)} songs. The {len(pls)} playlists are still there.",
                             kind="info", timeout_ms=8000)
        return made

    def delete_playlists(self, playlists, ask=True):
        from . import dialogs
        pls = self._still_here(playlists)
        if not pls:
            return 0
        names = ", ".join(f"<b>{_html.escape(p.name)}</b>" for p in pls[:3]) + (f" and {len(pls) - 3} more" if len(pls) > 3 else "")
        if ask and not dialogs.confirm(self, f"Delete {len(pls)} playlists?" if len(pls) > 1 else "Delete from Your Library?",
                                       f"{names} will leave <b>Your Library</b>. Your music files stay where they are, and the "
                                       "songs stay in your other playlists."):
            return 0
        gone = 0
        for p in self._still_here(pls):
            self.delete_playlist(p)
            gone += 1
        self.library_panel.clear_picked()
        self.show_status(f"{gone} playlist{'s' if gone != 1 else ''} deleted", kind="info", timeout_ms=5000)
        return gone

    def remove_repeated_songs(self, playlists, ask=True):
        """Takes out songs that are in one playlist more than once (the first one stays). Asks first, with the count."""
        from . import dialogs
        pls = self._still_here(playlists)
        repeats = sum(len(p.songs) - len({s.key for s in p.songs}) for p in pls)
        if repeats and ask and not dialogs.confirm(
                self, f"Remove {repeats} repeated song{'s' if repeats != 1 else ''}?",
                f"From {len(pls)} playlist{'s' if len(pls) != 1 else ''}. A song counts as repeated when it is in one "
                "playlist more than once; the first one stays. This can't be undone.", ok_text="Remove"):
            return 0
        removed = 0
        for p in self._still_here(playlists):
            seen, keep = set(), []
            for s in p.songs:
                if s.key not in seen:
                    seen.add(s.key)
                    keep.append(s)
            if len(keep) != len(p.songs):
                removed += len(p.songs) - len(keep)
                p.songs[:] = keep
                self._playlists_changed(p)
        self.show_status("No repeated songs in those playlists" if not removed else
                         f"{removed} repeated song{'s' if removed != 1 else ''} removed", kind="info", timeout_ms=6000)
        return removed

    def _add_folder_submenu(self, menu, playlist):
        """"Move to folder ▸" like Spotify: a Find a folder box, + Create folder, then your folders."""
        from PyQt6.QtWidgets import QWidgetAction, QLineEdit
        move = menu.addMenu("📁  Move to folder")
        move.setStyleSheet(MENU_STYLE)
        find = QLineEdit()
        find.setPlaceholderText("Find a folder")
        find.setClearButtonEnabled(True)
        find.setStyleSheet("QLineEdit { background: #3e3e3e; color: white; border: none; border-radius: 4px;"
                           " padding: 6px 8px; margin: 4px; font-size: 13px; min-width: 200px; }")
        holder = QWidgetAction(move)
        holder.setDefaultWidget(find)
        move.addAction(holder)

        def create_and_move():
            name = self.create_folder()
            if name:
                self.move_to_folder(playlist, name)
        move.addAction("＋  Create folder").triggered.connect(create_and_move)
        entries = []
        for f in self.user_data.folders:
            a = move.addAction(f)
            a.setEnabled(f != playlist.folder)
            a.triggered.connect(lambda _=False, name=f: self.move_to_folder(playlist, name))
            entries.append(a)
        if playlist.folder:
            move.addSeparator()
            move.addAction("Remove from folder").triggered.connect(lambda: self.move_to_folder(playlist, ""))
        find.textChanged.connect(lambda text: [a.setVisible(text.casefold() in a.text().casefold()) for a in entries])
        move.aboutToShow.connect(lambda: (find.clear(), find.setFocus()))
        return move

    def edit_playlist_details(self, playlist):
        from . import dialogs
        res = dialogs.edit_details(self, "Edit details", playlist.name, load_pixmap(playlist.cover_path),
                                   description=getattr(playlist, "description", ""))
        if res is None:
            return
        name, cover, description = res
        if name and name != playlist.name:
            self.rename_playlist(playlist, name)
        if description is not None and description != getattr(playlist, "description", ""):
            playlist.description = description[:300]
            self._playlists_changed(playlist)
        if cover:
            self.choose_playlist_cover(playlist)

    def export_playlist_file(self, playlist):
        from core import playlist_files as pf
        start = os.path.join(self.download_folder(), pf.safe_name(playlist.name) + ".m3u8")
        path, _ = QFileDialog.getSaveFileName(self, "Export playlist", start, "Playlist (*.m3u8)")
        if not path:
            return
        try:
            n, pending = pf.export_playlist(playlist.songs, path)
        except OSError as e:
            self.show_status(f"⚠ Couldn't save the playlist: {e}", 10000)
            return
        self.show_status(f"Saved {os.path.basename(path)}: {n} songs"
                         + (f" ({pending} not downloaded yet are listed as notes, not songs)" if pending else "")
                         + ". A playlist file lists your music files; it doesn't contain them.",
                         kind="info", timeout_ms=12000)

    def copy_playlist_songs(self, playlist):
        """Copy the actual music files, in order, plus a playlist file, into a folder (a phone, USB stick…)."""
        from core import playlist_files as pf
        dest = QFileDialog.getExistingDirectory(self, f"Copy “{playlist.name}” to…", os.path.expanduser("~"))
        if not dest:
            return
        songs = list(playlist.songs)
        self.show_status(f"Copying “{playlist.name}”…", kind="info", timeout_ms=30000)

        def done(res):
            text = (f"Copied “{playlist.name}” to {res['folder']}: {res['copied']} copied"
                    + (f", {res['skipped']} already there" if res["skipped"] else "")
                    + (f", {res['pending']} not downloaded yet (download them first)" if res["pending"] else ""))
            self.show_status(text, kind="info", timeout_ms=15000)
        from .async_tasks import run_async
        run_async(self, lambda: pf.copy_playlist(songs, dest, playlist.name), on_done=done,
                  on_error=lambda e: self.show_status(f"⚠ Couldn't copy: {e}", 12000))

    def display_playlists(self):
        self._refresh_library_panel()
        if self.library_ready:
            self.schedule_home_refresh()
        for i in reversed(range(self.playlist_scroll_layout.count())):
            w = self.playlist_scroll_layout.itemAt(i).widget()
            if w:
                w.hide()
                self.playlist_scroll_layout.removeWidget(w)
                w.deleteLater()

        if not self.playlists:
            self.playlist_scroll_layout.addWidget(
                self._muted_label("No playlists yet. Click ➕ Create Playlist to make one."), 0, 0)
            return

        for idx, pl in enumerate(self.playlists):
            tile = HoverablePlaylistTile(pl, 150)
            tile.play_clicked.connect(self.play_playlist)
            tile.open_clicked.connect(self.show_playlist)
            self.playlist_scroll_layout.addWidget(tile, idx // 4, idx % 4)

    def play_playlist(self, playlist):
        if playlist.songs:
            self.play_song(playlist.songs[0], queue=playlist.songs, source=playlist.name)
        else:
            self.show_status(f"\"{playlist.name}\" is empty.", kind="info")

    def create_playlist_dialog(self):
        d = QDialog(self)
        d.setWindowTitle("Create Playlist")
        d.setFixedSize(400, 500)
        d.setStyleSheet("background-color: #282828; color: white;")
        layout = QVBoxLayout()
        d.setLayout(layout)

        name_input = QLineEdit()
        name_input.setPlaceholderText("Enter playlist name")
        name_input.setStyleSheet("QLineEdit { background: #3e3e3e; color: white; border: none; padding: 10px; border-radius: 5px; }")
        layout.addWidget(name_input)

        hint = QLabel("Pick songs now, or leave empty and add songs later (right-click any song).")
        hint.setWordWrap(True)
        hint.setStyleSheet("color: #b3b3b3; font-size: 11px;")
        layout.addWidget(hint)

        song_list = QListWidget()
        song_list.setSelectionMode(QAbstractItemView.SelectionMode.MultiSelection)
        song_list.setStyleSheet("QListWidget { background: #3e3e3e; color: white; border: none; border-radius: 5px; } QListWidget::item { padding: 8px; } QListWidget::item:selected { background: #1db954; }")
        for s in self.songs:
            song_list.addItem(f"{s.title} - {s.artist}")
        layout.addWidget(song_list)

        btns = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        btns.setStyleSheet("QPushButton { background: #1db954; color: white; border: none; padding: 8px 16px; border-radius: 20px; font-weight: bold; } QPushButton:hover { background: #1ed760; }")
        btns.accepted.connect(d.accept)
        btns.rejected.connect(d.reject)
        layout.addWidget(btns)

        if d.exec():
            name = name_input.text().strip()
            if not name:
                QMessageBox.warning(self, "Create Playlist", "Please enter a playlist name.")
                return
            if self._name_taken(name):
                QMessageBox.warning(self, "Create Playlist", f"You already have a playlist called \"{name}\".")
                return
            # Keep the order the songs appear in the list, not the click order.
            rows = sorted(idx.row() for idx in song_list.selectedIndexes())
            self.create_playlist(name, [self.songs[r] for r in rows])

    # --- Saved for later --------------------------------------------------
    def setup_saved_page(self):
        layout = QVBoxLayout(self.saved_page)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        from .library_panel import gradient_cover
        header, meta = self._gradient_header(
            gradient_cover(200, "#1ed760", "#0b5c33", "⬇"), "Downloads", "To download", "#137a43",
            lambda: self.user_data.save_for_later and self._play_saved(sorted(self.user_data.save_for_later)[0]))
        meta.setText("Everything waiting to be downloaded: the ⬇ songs in your playlists, plus songs you saved "
                     "from Radio or Search (sorted by genre). When a song arrives it leaves this list and fills "
                     "its place in every playlist it was added to.")
        layout.addWidget(header)
        self.saved_scroll = QScrollArea()
        self.saved_scroll.setWidgetResizable(True)
        self.saved_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.saved_scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        self.saved_scroll.setContentsMargins(16, 0, 16, 0)
        layout.addWidget(self.saved_scroll, 1)
        self.refresh_saved_page()

    def saved_songs(self, genre):
        return [RemoteSong(OnlineTrack.from_dict(d)) for d in self.user_data.save_for_later.get(genre, [])]

    def refresh_saved_page(self):
        self._refresh_library_panel()
        content = QWidget()
        content.setObjectName("savedContent")
        content.setStyleSheet("#savedContent { background: transparent; }")
        v = QVBoxLayout(content)
        v.setContentsMargins(24, 0, 24, 12)
        v.setSpacing(6)
        genres = sorted(self.user_data.save_for_later, key=str.casefold)
        in_playlists = self.playlist_songs_to_download()
        everything = self.songs_to_download()
        if everything:
            top = QHBoxLayout()
            top.addWidget(self._muted_label(
                f"{len(everything)} song{'s' if len(everything) != 1 else ''} to download. Each one fills its "
                "place in its playlist when it arrives."), 1)
            all_btn = QPushButton(f"Download all {len(everything)}" if len(everything) > 1 else "Download")
            all_btn.setIcon(icons.download("#000000", 18))
            all_btn.setIconSize(QSize(18, 18))
            all_btn.setStyleSheet(GREEN_BUTTON)
            all_btn.setFixedHeight(36)
            all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            all_btn.clicked.connect(lambda: self.download_songs(self.songs_to_download()))
            top.addWidget(all_btn)
            v.addLayout(top)
        if not genres and not in_playlists:
            v.addWidget(self._muted_label("Nothing to download. Songs you add to a playlist from Radio or web "
                                          "search, or save with “Save for later”, show up here."))
        all_remote = []
        self._saved_tables = []
        self._saved_genres = genres
        if in_playlists:
            head = QHBoxLayout()
            head.addWidget(self._section_label(f"In your playlists  ·  {len(in_playlists)}"))
            head.addStretch()
            v.addLayout(head)
            table = TrackTable(sortable=False)
            table.mark_pending = True
            table.download_state = self.downloads.state
            table.set_songs(in_playlists)
            table.setFixedHeight(36 + len(in_playlists) * table.verticalHeader().defaultSectionSize() + 4)
            table.play_requested.connect(lambda s, view: self.play_song(s, queue=view, source="To download"))
            table.context_requested.connect(
                lambda s, row, pos, t=table: self._show_song_menu(s, pos, queue=t.songs_in_view(),
                                                                   source="To download"))
            v.addWidget(table)
            self._saved_tables.append((table, self.playlist_songs_to_download))
            all_remote += in_playlists
        for genre in genres:
            songs = self.saved_songs(genre)
            all_remote += songs
            head = QHBoxLayout()
            lbl = self._section_label(f"{genre}  ·  {len(songs)}")
            head.addWidget(lbl)
            head.addStretch()
            for text, slot, icon in (
                    ("Play", lambda _=False, g=genre: self._play_saved(g), icons.play(theme.TEXT, 14)),
                    ("Download all", lambda _=False, g=genre: self.download_songs(self.saved_songs(g)),
                     icons.download(theme.TEXT, 18)),
                    ("Add all to playlist…", lambda _=False, g=genre: self._add_saved_to_playlist(g),
                     icons.plus(theme.TEXT, 16)),
                    ("Export…", lambda _=False, g=genre: self.export_song_list(self.saved_songs(g), g), None)):
                b = QPushButton(text)
                if icon is not None:
                    b.setIcon(icon)
                    b.setIconSize(QSize(16, 16))
                b.setStyleSheet(PILL_BUTTON)
                b.setFixedHeight(32)
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.clicked.connect(slot)
                head.addWidget(b)
            v.addLayout(head)
            table = TrackTable(sortable=False)
            table.mark_pending = True
            table.download_state = self.downloads.state
            table.set_songs(songs)
            table.setFixedHeight(36 + len(songs) * table.verticalHeader().defaultSectionSize() + 4)
            table.play_requested.connect(lambda s, view, g=genre: self.play_song(s, queue=view, source=f"Saved: {g}"))
            table.context_requested.connect(
                lambda s, row, pos, t=table, g=genre: self._show_song_menu(
                    s, pos, queue=t.songs_in_view(), source=f"Saved: {g}", saved_genre=g, saved_index=row))
            v.addWidget(table)
            self._saved_tables.append((table, lambda g=genre: self.saved_songs(g)))
        v.addStretch()
        theme.replace_scroll_widget(self.saved_scroll, content)
        self.fetch_covers(all_remote)

    def save_for_later(self, song):
        if not getattr(song, "is_remote", False):
            self.show_status("That song is already in your library.", kind="info", timeout_ms=3000)
            return
        track = song.track
        if not hasattr(self, "_saving_keys"):
            self._saving_keys = set()          # saves still waiting for their genre lookup
        already = track.key in self._saving_keys or any(
            OnlineTrack.from_dict(d).key == track.key for items in self.user_data.save_for_later.values() for d in items)
        if already:
            self.show_status(f"\"{song.title}\" is already saved for later.", kind="info", timeout_ms=3000)
            return
        self._saving_keys.add(track.key)

        def add(genre):
            self._saving_keys.discard(track.key)
            genre = (genre or "Other").strip() or "Other"
            track.genre = genre
            self.user_data.save_for_later.setdefault(genre, []).append(track.to_dict())
            self.save_now()
            self.refresh_saved_page()
            self.show_status(f"⬇ Saved for later · {genre}: {song.title}", kind="info", timeout_ms=4000)

        self.online_call(self.online.genre_of, track, on_done=add, on_error=lambda _e: add(track.genre or "Other"))

    def remove_saved(self, genre, index):
        items = self.user_data.save_for_later.get(genre, [])
        if 0 <= index < len(items):
            del items[index]
            if not items:
                del self.user_data.save_for_later[genre]
            self.save_now()
            self.refresh_saved_page()

    def _play_saved(self, genre):
        songs = self.saved_songs(genre)
        if songs:
            self.play_song(songs[0], queue=songs, source=f"Saved: {genre}")

    def _add_saved_to_playlist(self, genre):
        songs = self.saved_songs(genre)
        if not songs:
            return
        new_label = "New playlist…"
        names = [new_label] + [p.name for p in self.playlists]
        choice, ok = QInputDialog.getItem(self, "Add to playlist",
                                          f"Add {len(songs)} {genre} songs to:", names, 0, False)
        if not ok:
            return
        if choice == new_label:
            name, ok = QInputDialog.getText(self, "New playlist", "Playlist name:", text=genre)
            if ok:
                self.create_playlist(name, songs)
        else:
            pl = next(p for p in self.playlists if p.name == choice)
            self.add_to_playlist(pl, songs)

    def export_song_list(self, songs, name="songs"):
        """Save a list as .txt ("Artist - Title" per line) or .m3u playlist."""
        default = os.path.join(os.path.expanduser("~"), sanitize_filename(name) + ".txt")
        path, chosen = QFileDialog.getSaveFileName(self, "Export list", default,
                                                   "Text list (*.txt);;M3U playlist (*.m3u)")
        if not path:
            return None
        return self.write_song_list(songs, path, m3u=path.lower().endswith(".m3u") or "m3u" in chosen.lower())

    @staticmethod
    def write_song_list(songs, path, m3u=False):
        lines = ["#EXTM3U"] if m3u else []
        for s in songs:
            if m3u:
                lines.append(f"#EXTINF:{int(s.duration / 1000) if s.duration else -1},{s.artist} - {s.title}")
                lines.append(s.file_path if s.file_path else f"# not downloaded yet: {s.artist} - {s.title}")
            else:
                lines.append(f"{s.artist} - {s.title}")
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write("\n".join(lines) + "\n")
        return path

    # --- Single playlist page --------------------------------------------
    def setup_playlist_page(self):
        # Like Spotify, the whole page scrolls as one (the header, the songs and Recommended under them), and a slim
        # bar with Play and the name sticks to the top once the header has scrolled away.
        outer = QVBoxLayout()
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)
        self.playlist_page.setLayout(outer)
        self.pl_scroll = QScrollArea()
        self.pl_scroll.setWidgetResizable(True)
        self.pl_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.pl_scroll.setStyleSheet("QScrollArea { border: none; background: transparent; }")
        content = QWidget()
        content.setStyleSheet("background: transparent;")
        self.pl_scroll.setWidget(content)
        outer.addWidget(self.pl_scroll)
        layout = QVBoxLayout(content)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)

        # Header with a colour gradient taken from the cover (set in refresh_playlist_page).
        self.pl_header = QFrame()
        self.pl_header.setObjectName("plHeader")
        hv = QVBoxLayout(self.pl_header)
        hv.setContentsMargins(24, 24, 24, 12)
        hv.setSpacing(18)
        header = QHBoxLayout()
        header.setSpacing(24)
        self.pl_cover = QLabel()
        self.pl_cover.setFixedSize(220, 220)
        self.pl_cover.setStyleSheet("background: transparent;")
        header.addWidget(self.pl_cover)

        info = QVBoxLayout()
        info.addStretch()
        kind = QLabel("Playlist")
        kind.setStyleSheet("color: white; font-size: 14px; font-weight: 600; background: transparent;")
        info.addWidget(kind)
        self.pl_title = QLabel()
        self.pl_title.setStyleSheet("color: white; font-size: 56px; font-weight: 800; background: transparent;")
        self.pl_title.setMinimumWidth(0)
        self.pl_title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        info.addWidget(self.pl_title)
        # The description (Edit details), under the name like Spotify's; clicking it opens Edit details.
        self.pl_desc = QLabel()
        self.pl_desc.setStyleSheet("color: rgba(255,255,255,0.7); font-size: 14px; background: transparent;")
        self.pl_desc.setMinimumWidth(0)
        self.pl_desc.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.pl_desc.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pl_desc.setToolTip("Edit details")
        self.pl_desc.mousePressEvent = lambda e: (self.open_playlist is not None
                                                  and self.edit_playlist_details(self.open_playlist))
        self.pl_desc.hide()
        info.addWidget(self.pl_desc)
        self.pl_meta = QLabel()
        self.pl_meta.setStyleSheet("color: rgba(255,255,255,0.75); font-size: 14px; font-weight: 600; background: transparent;")
        info.addWidget(self.pl_meta)
        header.addLayout(info, 1)
        hv.addLayout(header)

        actions = QHBoxLayout()
        actions.setSpacing(16)
        self.pl_play_btn = QPushButton()
        self.pl_play_btn.setIcon(icons.play("#000000", 22))
        self.pl_play_btn.setIconSize(QSize(22, 22))
        self.pl_play_btn.setFixedSize(56, 56)
        self.pl_play_btn.setStyleSheet(f"QPushButton {{ border: none; background: {theme.GREEN}; border-radius: 28px; }}"
                                       "QPushButton:hover { background: #3be477; }")
        self.pl_play_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pl_play_btn.setToolTip("Play")
        self.pl_play_btn.clicked.connect(lambda: self.open_playlist and self.play_playlist(self.open_playlist))
        actions.addWidget(self.pl_play_btn)
        def round_btn(icon, tip, slot, size=40):
            b = QPushButton()
            b.setIcon(icon)
            b.setIconSize(QSize(int(size * 0.7), int(size * 0.7)))
            b.setFixedSize(size, size)
            b.setToolTip(tip)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(f"QPushButton {{ background: transparent; border: none; border-radius: {size // 2}px; }}"
                            f" QPushButton:hover {{ background: rgba(255,255,255,0.08); }}")
            b.clicked.connect(slot)
            return b
        # Spotify's row: ▶ | preview | shuffle | download | ••• ...... search | Custom order
        self.pl_preview_btn = QPushButton()
        self.pl_preview_btn.setFixedSize(36, 44)
        self.pl_preview_btn.setIconSize(QSize(30, 38))
        self.pl_preview_btn.setToolTip("Preview: flick through the songs one by one")
        self.pl_preview_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pl_preview_btn.setStyleSheet("QPushButton { background: transparent; border: 2px solid rgba(255,255,255,0.7);"
                                          " border-radius: 6px; } QPushButton:hover { border-color: white; }")
        self.pl_preview_btn.clicked.connect(self.open_preview)
        actions.addWidget(self.pl_preview_btn)
        self.pl_shuffle_btn = round_btn(icons.shuffle(theme.SUBDUED, 28), "Shuffle play", self._shuffle_open_playlist)
        actions.addWidget(self.pl_shuffle_btn)
        # Spotify's newer button: scroll through previews of the playlist's songs, one at a time.
        self.pl_feed_btn = round_btn(icons.preview_feed(theme.SUBDUED, 26),
                                     "Scroll through previews of tracks from this playlist",
                                     lambda: self.open_preview_feed(self.open_playlist.songs if self.open_playlist else [],
                                                                    self.open_playlist.name if self.open_playlist else ""))
        actions.addWidget(self.pl_feed_btn)
        self.pl_download_btn = round_btn(icons.download(theme.SUBDUED, 30), "Download",
                                         lambda: self.open_playlist and self.download_with_choice(
                                             self.open_playlist.songs, self.open_playlist.name))
        actions.addWidget(self.pl_download_btn)
        self.pl_more_btn = round_btn(icons.more(theme.SUBDUED, 28), "More options for this playlist",
                                     self._show_open_playlist_menu)
        actions.addWidget(self.pl_more_btn)
        actions.addStretch()
        self.pl_filter = QLineEdit()
        self.pl_filter.setPlaceholderText("Search in playlist")
        self.pl_filter.setClearButtonEnabled(True)
        self.pl_filter.setFixedWidth(220)
        self.pl_filter.setStyleSheet("QLineEdit { background: rgba(255,255,255,0.1); color: white; border: none;"
                                     " border-radius: 4px; padding: 6px 8px; font-size: 13px; }")
        self.pl_filter.hide()
        self.pl_filter.textChanged.connect(lambda _t: self._show_playlist_songs())
        self.pl_search_btn = round_btn(icons.search(theme.SUBDUED, 22), "Search in playlist", self._toggle_pl_filter, 36)
        actions.addWidget(self.pl_filter)
        actions.addWidget(self.pl_search_btn)
        from PyQt6.QtWidgets import QComboBox
        self.pl_sort = QComboBox()
        self.pl_sort.addItems(["Custom order", "Recently added", "Title", "Artist", "Album", "Duration"])
        self.pl_sort.setToolTip("Sort this view (the playlist's own order isn't changed)")
        self.pl_sort.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pl_sort.setStyleSheet(f"QComboBox {{ background: transparent; color: {theme.SUBDUED}; border: none;"
                                   f" font-size: 14px; padding: 4px 8px; }} QComboBox:hover {{ color: white; }}"
                                   f" QComboBox QAbstractItemView {{ background: #282828; color: white;"
                                   f" selection-background-color: #3e3e3e; }}")
        self.pl_sort.currentIndexChanged.connect(lambda _i: self._show_playlist_songs())
        actions.addWidget(self.pl_sort)
        hv.addLayout(actions)
        pills = QHBoxLayout()
        pills.setSpacing(8)
        add_btn = QPushButton("  Add")
        add_btn.setIcon(icons.plus(theme.TEXT, 14))
        details_btn = QPushButton("✎  Name && details")
        for b in (add_btn, details_btn):
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setFixedHeight(32)
            b.setStyleSheet("QPushButton { color: white; background: rgba(255,255,255,0.1); border: none;"
                            " border-radius: 16px; padding: 0 14px; font-size: 13px; font-weight: 700; }"
                            " QPushButton:hover { background: rgba(255,255,255,0.18); }")
        add_btn.setToolTip("Find songs to add (search), or drag songs and files onto this playlist")
        add_btn.clicked.connect(lambda: self.show_search(select=True))
        details_btn.clicked.connect(self._rename_open_playlist)
        pills.addWidget(add_btn)
        pills.addWidget(details_btn)
        pills.addStretch()
        hv.addLayout(pills)
        layout.addWidget(self.pl_header)

        self.pl_empty = self._muted_label(
            "This playlist is empty. Drag songs here (or onto the playlist on the left), drop music files or "
            "folders from File Explorer, or right-click any song and choose “Add to playlist”.")
        self.pl_empty.setContentsMargins(24, 12, 24, 0)
        layout.addWidget(self.pl_empty)

        self.pl_table = TrackTable(sortable=False)
        self.pl_table.set_two_line_titles(True)
        self.pl_table.delete_requested.connect(
            lambda rows: self.open_playlist is not None and self.remove_rows_from_playlist(
                self.open_playlist, [self._pl_index(r) for r in rows]))
        self.pl_table.mark_pending = True
        self.pl_table.reorder_enabled = True
        self.pl_table.accept_files = True
        self.pl_table.rows_moved.connect(lambda a, b: self.open_playlist and self.move_song(self.open_playlist, a, b))
        self.pl_table.files_dropped.connect(
            lambda paths, row: self.open_playlist and self.add_files_to_playlist(self.open_playlist, paths, row))
        self.pl_table.play_requested.connect(
            lambda s, view: self.open_playlist and self.play_song(s, queue=self.open_playlist.songs,
                                                                  source=self.open_playlist.name))
        self.pl_table.context_requested.connect(
            lambda s, row, pos: self.open_playlist and self._show_song_menu(
                s, pos, queue=self.open_playlist.songs, playlist=self.open_playlist, row=self._pl_index(row),
                source=self.open_playlist.name))
        self.pl_table.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.pl_table.model().rowsInserted.connect(lambda *_a: QTimer.singleShot(0, self._size_playlist_table))
        self.pl_table.model().rowsRemoved.connect(lambda *_a: QTimer.singleShot(0, self._size_playlist_table))
        self.pl_table.model().modelReset.connect(lambda *_a: QTimer.singleShot(0, self._size_playlist_table))
        table_wrap = QWidget()
        tw = QVBoxLayout(table_wrap)
        tw.setContentsMargins(16, 0, 16, 8)
        tw.addWidget(self.pl_table)
        layout.addWidget(table_wrap)

        # "Find more" (like Spotify's, under the songs): a search right here, each result with an Add button.
        fm_row = QHBoxLayout()
        fm_row.setContentsMargins(24, 0, 24, 0)
        fm_row.addStretch()
        self.pl_find_more_link = QPushButton("Find more")
        self.pl_find_more_link.setCursor(Qt.CursorShape.PointingHandCursor)
        self.pl_find_more_link.setStyleSheet("QPushButton { color: #b3b3b3; background: transparent; border: none;"
                                             " font-size: 14px; font-weight: 700; }"
                                             " QPushButton:hover { color: white; text-decoration: underline; }")
        self.pl_find_more_link.clicked.connect(lambda: self._show_find_more(True))
        fm_row.addWidget(self.pl_find_more_link)
        layout.addLayout(fm_row)
        self.pl_find_more = QWidget()
        fv = QVBoxLayout(self.pl_find_more)
        fv.setContentsMargins(24, 12, 24, 8)
        fv.setSpacing(10)
        top = QHBoxLayout()
        ft = QLabel("Let's find something for your playlist")
        ft.setStyleSheet("color: white; font-size: 22px; font-weight: 800;")
        top.addWidget(ft)
        top.addStretch()
        fclose = QPushButton("✕")
        fclose.setToolTip("Close")
        fclose.setCursor(Qt.CursorShape.PointingHandCursor)
        fclose.setFixedSize(32, 32)
        fclose.setStyleSheet("QPushButton { color: #b3b3b3; background: transparent; border: none; font-size: 18px; }"
                             " QPushButton:hover { color: white; }")
        fclose.clicked.connect(lambda: self._show_find_more(False))
        top.addWidget(fclose)
        fv.addLayout(top)
        self.pl_find_input = QLineEdit()
        self.pl_find_input.setPlaceholderText("Search for songs")
        self.pl_find_input.setClearButtonEnabled(True)
        self.pl_find_input.setFixedWidth(360)
        self.pl_find_input.setStyleSheet("QLineEdit { background: #2a2a2a; color: white; border: none; border-radius: 4px;"
                                         " padding: 8px 10px; font-size: 14px; }")
        fv.addWidget(self.pl_find_input)
        self.pl_find_results = QVBoxLayout()
        self.pl_find_results.setSpacing(0)
        fv.addLayout(self.pl_find_results)
        self.pl_find_timer = QTimer(self)
        self.pl_find_timer.setSingleShot(True)
        self.pl_find_timer.setInterval(400)
        self.pl_find_timer.timeout.connect(self._run_find_more)
        self.pl_find_input.textChanged.connect(lambda _t: self.pl_find_timer.start())
        self.pl_find_more.hide()
        layout.addWidget(self.pl_find_more)

        # Recommended (like Spotify, under a playlist): songs like the ones in it; ⊕ adds one, ↻ shows others.
        self.pl_recs = QWidget()
        rv = QVBoxLayout(self.pl_recs)
        rv.setContentsMargins(24, 8, 24, 16)
        rh = QHBoxLayout()
        rt = QLabel("Recommended")
        rt.setStyleSheet("color: white; font-size: 22px; font-weight: 800;")
        rh.addWidget(rt)
        rs = QLabel("Based on what's in this playlist")
        rs.setStyleSheet(f"color: {theme.SUBDUED}; font-size: 13px;")
        rh.addWidget(rs)
        rh.addStretch()
        self.pl_recs_refresh = QPushButton("Refresh")
        self.pl_recs_refresh.setStyleSheet(PILL_BUTTON)
        self.pl_recs_refresh.clicked.connect(lambda: self._load_recommendations(self.open_playlist, fresh=True))
        rh.addWidget(self.pl_recs_refresh)
        rv.addLayout(rh)
        self.pl_recs_table = TrackTable(sortable=False)
        self.pl_recs_table.set_two_line_titles(True)
        self.pl_recs_table.mark_pending = True
        self.pl_recs_table.setFixedHeight(330)                # _fit_recommendations makes it smaller on short windows
        self.pl_recs_table.play_requested.connect(
            lambda s, view: self.play_song(s, queue=self.pl_recs_table.songs_in_view(), source="Recommended"))
        self.pl_recs_table.context_requested.connect(
            lambda s, row, pos: self._show_song_menu(s, pos, queue=self.pl_recs_table.songs_in_view(),
                                                     source="Recommended"))
        rv.addWidget(self.pl_recs_table)
        self.pl_recs.hide()
        layout.addWidget(self.pl_recs)
        layout.addStretch(1)
        self.playlist_page.installEventFilter(self)
        self._make_playlist_sticky_bar()

    def _show_find_more(self, show):
        self.pl_find_more.setVisible(show)
        self.pl_find_more_link.setVisible(not show)
        if show:
            self.pl_find_input.setFocus()
            QTimer.singleShot(50, lambda: self.pl_scroll.ensureWidgetVisible(self.pl_find_input, 0, 120))
        else:
            self.pl_find_input.clear()
            self._clear_find_more()

    def _clear_find_more(self):
        while self.pl_find_results.count():
            w = self.pl_find_results.takeAt(0).widget()
            if w is not None:
                w.deleteLater()

    def _run_find_more(self):
        """Search for songs to add to the open playlist: your own music first, then the web (the same search as
        the search page: songs play in full from Bandcamp, YouTube or SoundCloud)."""
        self.pl_find_timer.stop()                    # asked for now: the waiting search isn't run a second time
        q = self.pl_find_input.text().strip()
        self._clear_find_more()
        pl = self.open_playlist
        if len(q) < 2 or pl is None:
            return
        words = q.casefold().split()
        mine = [x for x in self.songs if all(w in f"{x.title} {x.artist} {x.album}".casefold() for w in words)][:5]
        self._fill_find_more(pl, q, mine)
        if not self.online_enabled:
            return

        def done(tracks):
            if self.pl_find_input.text().strip() != q or self.open_playlist is not pl:
                return
            known = {x.key for x in mine}
            web = [x for x in self.radio_items(self._allowed(tracks)) if x.key not in known][:15]
            self._fill_find_more(pl, q, web, append=True)
        self.online_call(self.online.search, q, 20, on_done=done, on_error=lambda _e: None, lane="songs")

    def _fill_find_more(self, pl, q, songs, append=False):
        if not append:
            self._clear_find_more()
        have = {x.key for x in pl.songs}
        for song in songs:
            row = QFrame()
            row.setObjectName("findRow")
            row.setStyleSheet("#findRow { border-radius: 4px; } #findRow:hover { background: rgba(255,255,255,0.07); }")
            h = QHBoxLayout(row)
            h.setContentsMargins(8, 6, 8, 6)
            h.setSpacing(12)
            art = QLabel()
            art.setFixedSize(40, 40)
            art.setStyleSheet("background: #333; border-radius: 3px;")
            path = getattr(song, "album_cover_path", "") or ""
            if path and os.path.isfile(path):
                art.setPixmap(QPixmap(path).scaled(40, 40, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                                   Qt.TransformationMode.SmoothTransformation))
            else:
                url = getattr(getattr(song, "track", None), "cover_url", "") or ""
                if url and self.online_enabled:
                    self.online_call(self.net.get_image, url, lane="images",
                                     on_done=lambda p, a=art: _alive(a) and a.setPixmap(QPixmap(p).scaled(
                                         40, 40, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                                         Qt.TransformationMode.SmoothTransformation)),
                                     on_error=lambda _e: None)
            h.addWidget(art)
            text = QLabel(f"<span style='color:white; font-size:14px;'>{_html.escape(song.title)}</span><br>"
                          f"<span style='color:#b3b3b3; font-size:13px;'>{_html.escape(song.artist)}</span>")
            text.setTextFormat(Qt.TextFormat.RichText)
            h.addWidget(text, 3)
            album = QLabel(getattr(song, "album", "") or "")
            album.setTextFormat(Qt.TextFormat.PlainText)
            album.setStyleSheet("color: #b3b3b3; font-size: 13px;")
            h.addWidget(album, 2)
            add = QPushButton("Added" if song.key in have else "Add")
            add.setEnabled(song.key not in have)
            add.setFixedHeight(30)
            add.setMinimumWidth(72)
            add.setCursor(Qt.CursorShape.PointingHandCursor)
            add.setStyleSheet("QPushButton { color: white; background: transparent; border: 1px solid #7c7c7c;"
                              " border-radius: 15px; padding: 0 16px; font-weight: 700; }"
                              " QPushButton:hover { border-color: white; }"
                              " QPushButton:disabled { color: #7c7c7c; border-color: #3e3e3e; }")

            def do_add(_c=False, s=song, b=add):
                # add_to_playlist refreshes the page and says "Added to …" itself: nothing is rebuilt twice here
                if self.add_to_playlist(pl, [s]) and _alive(b):
                    b.setText("Added")
                    b.setEnabled(False)
            add.clicked.connect(do_add)
            h.addWidget(add)
            row.mouseDoubleClickEvent = lambda e, s=song: self.play_song(s, queue=[s], source=f"Search: {q}")
            self.pl_find_results.addWidget(row)

    def show_playlist(self, playlist):
        if getattr(self, "open_playlist", None) is not playlist and hasattr(self, "pl_find_more"):
            self._show_find_more(False)
        self.open_playlist = playlist
        self.refresh_playlist_page()
        self.stack.setCurrentWidget(self.playlist_page)
        self._set_nav("playlist", playlist)
        self.warm_up(list(playlist.songs))
        # Songs saved without artwork (e.g. imported before this version): look their covers up now.
        remote = [s for s in playlist.songs if getattr(s, "is_remote", False)]
        if remote and self.online_enabled:
            asked = self.__dict__.setdefault("_covers_looked_up", set())
            todo = [s for s in remote if not s.track.cover_url and s.track.key not in asked]
            asked.update(s.track.key for s in todo)
            self.fetch_covers(remote, limit=len(remote))
            if todo:
                self._enrich_slots(todo)

    def refresh_playlist_page(self):
        pl = self.open_playlist
        if pl is None:
            return
        cover = load_pixmap(pl.cover_path)
        pic = rounded(cover, 220, 6)
        if getattr(self.user_data, "show_playlist_origin", False):
            pic = with_ring(pic, 220, origin_colour(getattr(pl, "origin", "")), radius=6)
        self.pl_cover.setPixmap(pic)
        c = dominant_colour(cover)
        top = QColor.fromHsv(c.hsvHue(), min(255, c.hsvSaturation() + 30), min(200, c.value() + 50))
        self._pl_colour = c.darker(140).name()             # the sticky bar's colour (like Spotify's)
        if getattr(self, "pl_scroll", None) is not None and getattr(self, "_pl_shown_for", None) is not pl:
            self._pl_shown_for = pl
            self.pl_scroll.verticalScrollBar().setValue(0)  # a newly opened playlist starts at the top
        self.pl_header.setStyleSheet(
            f"#plHeader {{ background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 {top.name()},"
            f" stop:0.7 {c.darker(160).name()}, stop:1 {theme.PANEL}); border-top-left-radius: {theme.RADIUS}px;"
            f" border-top-right-radius: {theme.RADIUS}px; }}")
        self.pl_title.setText(pl.name)
        n = len(pl.songs)
        pending = sum(1 for s in pl.songs if getattr(s, "is_remote", False))
        missing = sum(1 for s in pl.songs if not s.exists and not getattr(s, "is_remote", False))
        meta = f"{n} song{'s' if n != 1 else ''}, {format_total(pl.total_duration)}"
        if pending:
            meta += (f" · ⬇ {pending} not downloaded yet (download to play offline)" if pending == 1 else
                     f" · ⬇ {pending} not downloaded yet (download them to play offline)")
        if missing:
            meta += f" · {missing} missing"
        self.pl_meta.setText(meta)
        desc = (getattr(pl, "description", "") or "").replace("\n", " ")
        self.pl_desc.setVisible(bool(desc))
        self.pl_desc.setText(self.pl_desc.fontMetrics().elidedText(desc, Qt.TextElideMode.ElideRight,
                                                                   max(200, self.pl_desc.width() or 700)))
        self.pl_desc.setToolTip(desc if len(desc) > 60 else "Edit details")
        self._update_playlist_download_button()
        self._show_playlist_songs()
        self.fetch_covers([s for s in pl.songs if getattr(s, "is_remote", False)])
        self.pl_table.setVisible(True)               # stays visible so songs and files can be dropped in
        self.pl_preview_btn.setIcon(QIcon(rounded(cover, 38, 4)))
        self.pl_preview_btn.setVisible(bool(pl.songs))
        self.pl_title.setText(pl.name)
        size = 56 if len(pl.name) <= 16 else (44 if len(pl.name) <= 24 else (34 if len(pl.name) <= 36 else 26))
        self.pl_title.setStyleSheet(f"color: white; font-size: {size}px; font-weight: 800; background: transparent;")
        self.pl_empty.setVisible(not pl.songs)
        self._load_recommendations(pl)

    def _load_recommendations(self, pl, fresh=False):
        """Songs like this playlist's (song radio from a few of its songs), not already in it, not hidden."""
        if pl is None or not pl.songs or not self.online_enabled:
            self._hide_recommendations()
            return
        cache = self.__dict__.setdefault("_recs", {})
        key = (id(pl), len(pl.songs))
        if not fresh and key in cache:
            self._show_recommendations(pl, cache[key])
            return
        import random as _r
        seeds = [s for s in pl.songs if s.artist and s.artist != "Unknown Artist"]
        seeds = _r.sample(seeds, min(3, len(seeds)))
        if not seeds:
            if not fresh:                   # nothing to ask with: a Refresh leaves what is shown
                self._hide_recommendations()
            return
        have = {(s.artist.casefold(), s.title.casefold()) for s in pl.songs}

        def work():
            out, seen = [], set(have)
            for s in seeds:
                for t in self.online.radio(s.artist, s.title, limit=20):
                    k = (t.artist.casefold(), t.title.casefold())
                    if k not in seen:
                        seen.add(k)
                        out.append(t)
            _r.shuffle(out)
            return out[:30]

        def done(tracks, playlist=pl, k=key):
            tracks = self._allowed(tracks)[:10]
            if fresh and not tracks:
                return                      # Refresh found nothing new: keep the songs (and the button) on screen
            cache[k] = tracks
            if self.open_playlist is playlist:
                self._show_recommendations(playlist, tracks)

        def failed(_e):
            if not fresh:                   # a failed Refresh (offline) keeps what is shown, so it can be pressed again
                self._hide_recommendations()
        self.online_call(work, on_done=done, on_error=failed)

    def _show_recommendations(self, pl, tracks):
        if not tracks:
            self._hide_recommendations()
            return
        items = self.radio_items(tracks)
        self.pl_recs_table.set_songs(items)
        self.fetch_covers([s for s in items if getattr(s, "is_remote", False)])
        self._recs_ready = True
        self.pl_recs.show()
        QTimer.singleShot(0, self._fit_recommendations)

    def _hide_recommendations(self):
        self._recs_ready = False
        self.pl_recs.hide()

    def _fit_recommendations(self):
        """Recommended sits under the playlist's songs (the page scrolls down to it, like Spotify's)."""
        self._size_playlist_table()
        if not getattr(self, "_recs_ready", False) or self.open_playlist is None:
            return
        t = self.pl_recs_table
        rows = sum(1 for r in range(t.rowCount()) if not t.isRowHidden(r))
        t.setFixedHeight(t.horizontalHeader().height() + sum(t.rowHeight(r) for r in range(t.rowCount())
                                                              if not t.isRowHidden(r)) + 4 if rows else 0)
        t.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.pl_recs.show()

    def _size_playlist_table(self):
        """The songs table is as tall as all its rows: the page scrolls, not the table."""
        t = getattr(self, "pl_table", None)
        if t is None:
            return
        h = t.horizontalHeader().height() if t.horizontalHeader().isVisible() else 0
        h += sum(t.rowHeight(r) for r in range(t.rowCount()) if not t.isRowHidden(r))
        t.setFixedHeight(h + 2 * t.frameWidth() + 4)

    def _make_playlist_sticky_bar(self):
        from .cards import green_play_button
        bar = QFrame(self.playlist_page)
        bar.setObjectName("plSticky")
        bar.setFixedHeight(64)
        hl = QHBoxLayout(bar)
        hl.setContentsMargins(24, 0, 24, 0)
        hl.setSpacing(14)
        play = green_play_button(44)
        play.setToolTip("Play")
        play.clicked.connect(lambda: self.open_playlist is not None and self.open_playlist.songs and self.play_song(
            self.open_playlist.songs[0], queue=self.open_playlist.songs, source=self.open_playlist.name))
        hl.addWidget(play)
        self.pl_sticky_name = QLabel("")
        self.pl_sticky_name.setStyleSheet("color: white; font-size: 22px; font-weight: 800; background: transparent;")
        hl.addWidget(self.pl_sticky_name)
        hl.addStretch()
        bar.hide()
        self.pl_sticky = bar
        self.pl_scroll.verticalScrollBar().valueChanged.connect(self._update_playlist_sticky_bar)

    def _update_playlist_sticky_bar(self, *_a):
        bar = getattr(self, "pl_sticky", None)
        if bar is None:
            return
        show = self.pl_scroll.verticalScrollBar().value() > max(80, self.pl_header.height() - 64)
        if show:
            colour = getattr(self, "_pl_colour", None) or "#2a2a2a"
            bar.setStyleSheet(f"#plSticky {{ background: {colour}; }}")
            self.pl_sticky_name.setText(self.open_playlist.name if self.open_playlist is not None else "")
            bar.setGeometry(0, 0, self.pl_scroll.viewport().width(), 64)
            bar.raise_()
        bar.setVisible(show)


    def _rename_playlist_dialog(self, pl):
        self.edit_playlist_details(pl)

    # --- the playlist page's view: search in playlist, sort, and rows <-> playlist positions -------------------
    def _pl_view(self):
        pl = self.open_playlist
        if pl is None:
            return []
        songs = list(pl.songs)
        q = self.pl_filter.text().strip().casefold() if hasattr(self, "pl_filter") else ""
        if q:
            songs = [x for x in songs if q in f"{x.title} {x.artist} {x.album}".casefold()]
        key = self.pl_sort.currentText() if hasattr(self, "pl_sort") else "Custom order"
        if key == "Recently added":
            songs = playlist_order.recently_added(pl, songs)
        elif key == "Title":
            songs.sort(key=lambda x: x.title.casefold())
        elif key == "Artist":
            songs.sort(key=lambda x: (x.artist.casefold(), x.album.casefold()))
        elif key == "Album":
            songs.sort(key=lambda x: (x.album.casefold(), x.title.casefold()))
        elif key == "Duration":
            songs.sort(key=lambda x: x.duration or 0)
        return songs

    def _show_playlist_songs(self):
        view = self._pl_view()
        self._pl_view_songs = view
        custom = len(view) == len(self.open_playlist.songs) if self.open_playlist else True
        custom = custom and (not hasattr(self, "pl_sort") or self.pl_sort.currentIndex() == 0)
        self.pl_table.reorder_enabled = custom          # drag to reorder only in the playlist's own order
        self.pl_table.set_songs(view)
        self.pl_table.set_current(self.current_song)

    def _pl_index(self, row):
        """Position in the playlist of the song shown on this row (the view may be sorted or searched)."""
        pl, view = self.open_playlist, getattr(self, "_pl_view_songs", None)
        if pl is None or not view or not (0 <= row < len(view)):
            return row
        song = view[row]
        for i, x in enumerate(pl.songs):
            if x is song:
                return i
        return row

    def _toggle_pl_filter(self):
        show = self.pl_filter.isHidden()
        self.pl_filter.setVisible(show)
        if show:
            self.pl_filter.setFocus()
        else:
            self.pl_filter.clear()

    def open_preview(self):
        """Spotify's Preview for the open playlist (a page of its own; Close or Esc goes back)."""
        pl = self.open_playlist
        if pl is None or not pl.songs:
            return
        from .player_views import PreviewPage
        if getattr(self, "preview_page", None) is None:
            self.preview_page = PreviewPage(self)
            self.preview_page.setObjectName("page")
            self.preview_page.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, True)
            self.preview_page.setStyleSheet("#page { background: qlineargradient(x1:0, y1:0, x2:0, y2:1,"
                                            " stop:0 #2b2b2b, stop:1 #121212); border-radius: 8px; }")
            self.stack.addWidget(self.preview_page)
        self.stack.setCurrentWidget(self.preview_page)
        self._set_nav("preview", pl)
        start = pl.songs.index(self.current_song) if self.current_song in pl.songs else 0
        self.preview_page.open(pl, start)

    def _shuffle_open_playlist(self):
        pl = self.open_playlist
        if pl is None or not pl.songs:
            return
        if not self.pq.shuffle:
            self.toggle_shuffle()
        import random
        self.play_song(random.choice(pl.songs), queue=pl.songs, source=pl.name)

    def _show_open_playlist_menu(self):
        if self.open_playlist is not None:
            b = self.pl_more_btn
            self.build_playlist_menu(self.open_playlist).exec(b.mapToGlobal(b.rect().bottomLeft()))

    def _confirm_delete_playlist(self, pl):
        """Spotify's "Delete from Your Library?" card. Only the playlist goes; music files are never touched."""
        from . import dialogs
        if dialogs.confirm(self, "Delete from Your Library?",
                           f"This will delete <b>{_html.escape(pl.name)}</b> from <b>Your Library</b>. Your music files stay "
                           "where they are."):
            self.delete_playlist(pl)

    def _rename_open_playlist(self):
        if self.open_playlist is not None:
            self.edit_playlist_details(self.open_playlist)

    def _confirm_delete_open_playlist(self):
        if self.open_playlist is not None:
            self._confirm_delete_playlist(self.open_playlist)

    # ==================================================================
    # Playback
    # ==================================================================
    # --- carrying on after Sevbify was closed (core/session.py) --------------------------------------------
    def _remember_session(self, state=None):
        """Note what is playing (or was just chosen), its queue and place, for the next time Sevbify opens. Never in
        a Private Session. A problem writing it must never get in the way of the music."""
        from core import session
        try:
            if self.private_session or not self.pq.items or self.pq.current is None:
                return
            if state is None:
                state = session.FINDING if not self._reached_playing else (session.PLAYING if self.is_playing else session.PAUSED)
            at = 0
            if state != session.FINDING:
                try:
                    at = max(0, int(self.player.get_time()))
                except Exception:
                    at = 0
            session.save(self.storage.data_dir, session.pack(state, self.pq.source_name, list(self.pq.items), self.pq.index, at))
        except Exception as e:
            alog("player", f"session not saved: {e}")

    def _restore_session(self, by_key):
        """Sevbify opened: a song that was still being found a moment ago is found and played; otherwise the song you
        were on is shown again, paused, with its queue (press play to carry on from where it was)."""
        from core import session
        from core.online.models import OnlineTrack
        from core.online.remote_song import RemoteSong
        self._restore_seek = None
        try:
            if self.private_session or self.pq.items or self.current_song is not None:
                self._session_settled = True       # something is on already (or nothing may be kept): leave it be
                return
            raw = session.load(self.storage.data_dir)
            if not raw:
                self._session_settled = True
                return
            got = session.unpack(raw, lambda p: by_key.get(normalise_path(p)),
                                 lambda d: RemoteSong(OnlineTrack.from_dict(d)))
            if not got:
                return                             # its song isn't in the library (yet): look again after the next scan
            self._session_settled = True
            state, saved_at, source, songs, index, at = got
            what = session.on_open(state, saved_at, int(time.time() * 1000), len(songs))
            if what == "none":
                return
            self.pq.original = list(songs)             # in the order it was (not shuffled again)
            self.pq.items = list(songs)
            self.pq.index = index
            self.pq.source_name = source
            song = songs[index]
            alog("player", f"session: {what} \"{song.title}\" ({state}, {len(songs)} songs)")
            if what == "continue":
                self._start_current()
                return
            self.current_song = song
            self._reached_playing = False
            self._set_now_playing_text(song.title, song.artist)
            self.set_album_cover(song.album_cover_path)
            self.duration_label.setText(format_time(song.duration) if song.duration > 0 else "--:--")
            at = session.start_at(at, song.duration)
            if at > 0:
                self._restore_seek = (song.key, at)
                self.time_label.setText(format_time(at))
            self._queue_changed()
        except Exception as e:
            alog("player", f"session not restored: {e}")

    def play_song(self, song: Song, queue=None, source=None):
        """Start playing a song. Never blocks the UI.

        queue:  the list of songs to continue with (the "context"). If omitted,
                the current context is kept when it contains the song,
                otherwise the whole library is used.
        source: name shown as "Next from: <source>" in the queue panel.
        """
        self.cancel_crossfade()
        self._pause_popped_video()
        if queue is not None:
            self.pq.set_context(queue, song, source if source is not None else self.pq.source_name)
        elif song in self.pq.items:
            self.pq.index = self.pq.items.index(song)
        else:
            self.pq.set_context(self.songs, song, source or "Your Songs")
        self._consecutive_failures = 0
        if self.user_data.np_on_play and not self.right_panel.isVisible() and not self.library_panel.expanded \
                and self.isVisible():
            self.set_right_panel("nowplaying")
        self._start_current()

    def _start_current(self):
        if getattr(self, "_shut_down", False) or not self.queue:
            return
        song = self.pq.current
        if song is None:
            return
        self.current_song = song
        alog("play", f"\"{song.title}\" - {song.artist} ("
                     + (f"{song.track.source}, not downloaded" if getattr(song, "is_remote", False) else
                        "your file" if song.exists else "file missing") + f", from {self.pq.source_name or '?'})")
        self._check_lyrics(song)
        if not self.private_session:
            self.pq.record_played(song)
            if getattr(song, "track", None) is None or song.track.source not in ("podcast", "audiobook", "youtube"):
                from core import discovery
                discovery.record(self.user_data.listens, song.artist, song.title)
        self._notify_track(song)
        self._queue_changed()
        self._update_now_playing(song)
        self._refresh_library_panel()
        self.schedule_save(3000)

        # Show what we are trying to play straight away.
        self._set_now_playing_text(song.title, song.artist)
        self.set_album_cover(song.album_cover_path)
        self.time_label.setText("0:00")
        self.duration_label.setText(format_time(song.duration) if song.duration > 0 else "--:--")
        self.progress_slider.setValue(0)
        self._refresh_now_playing()

        self._reached_playing = False
        self._seen_length = 0
        self._open_elapsed_ms = 0
        if getattr(self, "_restore_seek", None) and self._restore_seek[0] != song.key:
            self._restore_seek = None
        self._remember_session("finding")

        is_remote = getattr(song, "is_remote", False)
        if is_remote and song.track.source in ("podcast", "audiobook", "youtube"):
            self._load_sponsor_segments(song)
            self.start_item(song)                       # podcast episode / audiobook chapter (shows_controller)
            return
        if is_remote:
            if not self.online_enabled:
                self.player.stop()
                self._track_handled = True
                self._handle_failed_track("online features are switched off")
                return
            if not song.track.stream_url:
                # Always the full song, with no pop-up first: a 30-second clip only plays when you pick Preview
                # from the song's menu. (Downloading still shows its one-time note.)
                self._stream_full_song(song)
                return
        elif not song.exists:
            # The downloaded file was moved or deleted: play the song online instead (like a song you haven't
            # downloaded yet), and it's ready to download again.
            if self.online_enabled and song.artist and song.artist != "Unknown Artist":
                self._stream_full_song(song)
                return
            self.player.stop()
            self._track_handled = True
            self._handle_failed_track("file not found (moved or deleted?)" +
                                      ("" if self.online_enabled else "; turn on Online features to play it online"))
            return

        if is_remote and song.track.source in ("jellyfin", "webdav"):
            # Your own server: the sign-in is added only here, never saved with the song.
            from core import servers
            srv = servers.find(self.music_servers(), song.track)
            if srv is None:
                self.player.stop()
                self._track_handled = True
                self._handle_failed_track("its server was removed in Settings")
                return
            from core import server_relay
            try:
                self._play_media(server_relay.local_address(srv, song.track))
            except servers.ServerError as e:
                self.player.stop()
                self._track_handled = True
                self._handle_failed_track(str(e))
            return
        if is_remote and not net_links.is_outside_link(song.playable_url):
            # A link from a feed or file that points into your own network (router, printer): never opened.
            self.player.stop()
            self._track_handled = True
            self._handle_failed_track("its link points to a device on your own network")
            return
        self._play_media(song.playable_url if is_remote else song.file_path)
        # Note: any "Skipped …" message is left visible; it clears on its own timer.

    def _play_media(self, location, headers=None, resolved=False):
        """Hand a file path or web link to VLC and start playing it.

        A web link is never given to VLC as it is, unless Sevbify itself worked it out a moment ago (`resolved`:
        a YouTube/SoundCloud stream found by the downloader) or it is one of Sevbify's own 127.0.0.1 relays. Any
        other link (a podcast episode from a feed, a chapter, a preview, a link from an imported file) is played
        THROUGH Sevbify's checked relay: the player only ever talks to this computer, and the relay refuses any
        address or redirect that leads to a device on your own network, and anything that is a list of other
        addresses instead of sound."""
        if "://" in str(location) and not resolved:
            from core import stream_relay
            via = stream_relay.for_player(location)
            if not via:
                alog("player", "not opened: the link isn't on the open internet")
                try:
                    self.player.stop()
                except Exception:
                    pass
                self._track_handled = True
                self._handle_failed_track("its link points to a device on your own network")
                return False
            if via != str(location):
                headers = None                       # the relay does the asking
            location = via
        alog("player", f"opening {location if '://' in str(location) else '[file] ' + os.path.basename(str(location))}")
        try:
            self.player.stop()
            media = self.vlc_instance.media_new(location)
            for name, value in (headers or {}).items():
                option = {"user-agent": "http-user-agent", "referer": "http-referrer"}.get(name.lower())
                if option and value:
                    media.add_option(f":{option}={value}")
            self.player.set_media(media)
            self._opened_media, self._opened_at = media, time.monotonic()
            self._start_levelling(location, headers)
            QTimer.singleShot(4000, lambda: self.smart_downloads_check() if not getattr(self, "_shut_down", False) else None)
            if self.player.play() == -1:
                raise RuntimeError("VLC refused to start playback")
            self._apply_volume()
            self._apply_speed()
        except Exception as e:
            self._track_handled = True
            self._handle_failed_track(f"playback error: {e}")
            return False
        self._track_handled = False
        self.is_playing = True
        self._set_play_icon(True)
        return True

    def _start_levelling(self, location, headers=None):
        """Volume levelling: the gain for this song, from what was measured before, or measured now (ffmpeg, in
        the background, first minute) and applied as soon as it's known."""
        from core import loudness
        self._level_factor = 1.0
        song = self.current_song
        key = str(getattr(song, "key", "") or "") if song is not None else ""
        if not self.user_data.normalize or not key:
            return
        known = self.user_data.loudness.get(key)
        if known is not None:
            self._level_factor = loudness.volume_factor(loudness.gain_db(known))
            return
        busy = self.__dict__.setdefault("_level_busy", set())
        if key in busy or ("://" in str(location) and not self.online_enabled):
            return
        busy.add(key)
        from core.sevby_engine import ffmpeg_path

        def done(lufs):
            busy.discard(key)
            if lufs is None:
                return
            loudness.remember(self.user_data.loudness, key, lufs)
            self.schedule_save()
            if self.current_song is not None and str(getattr(self.current_song, "key", "")) == key:
                self._level_factor = loudness.volume_factor(loudness.gain_db(lufs))
                self._apply_volume()
        run_async(self, loudness.measure, location, ffmpeg_path(), headers, on_done=done,
                  on_error=lambda _e: busy.discard(key), lane="songs")

    def smart_downloads_check(self, force=False):
        """Settings → Smart downloads: songs you keep playing are downloaded for you (at most 20 a day)."""
        from core import smart_downloads
        u = self.user_data
        if not u.smart_downloads or not self.online_enabled or not u.download_notice_accepted:
            return []
        now = time.monotonic()
        if not force and now - getattr(self, "_smart_dl_at", -1e9) < 600:
            return []
        self._smart_dl_at = now
        today = time.strftime("%Y%m%d")
        day, _, n = (u.smart_dl_day or "").partition(":")
        done = int(n) if day == today and n.isdigit() else 0
        pool, seen = [], set()
        for p in self.playlists:
            for s in p.songs:
                if getattr(s, "is_remote", False) and id(s) not in seen:
                    seen.add(id(s))
                    pool.append(s)

        def have(s):
            return self.downloads.state(s.track.key)[0] in ("queued", "downloading", "done")
        picks = smart_downloads.pick(self.taste_listens(), pool, have, done_today=done)
        if not picks:
            return []
        added = self.downloads.request([s.track for s in picks], self.music_download_folder(), u.download_source)
        if added:
            u.smart_dl_day = f"{today}:{done + added}"
            self.schedule_save()
            alog("download", f"smart downloads: {added} song(s) you keep playing")
            self.show_status(f"⬇ Smart downloads: downloading {added} song{'s' if added != 1 else ''} you keep playing",
                             kind="info", timeout_ms=5000)
        return picks

    def _stream_full_song(self, song):
        """Find the full song online (in the background) and stream it; if it can't be found, skip it."""
        track = getattr(song, "track", None)
        if track is not None and track.source == "soundcloud" and track.page_url:
            streamer.remember_page(song.artist, song.title, "SoundCloud", track.page_url)   # exactly that track
        self.player.stop()
        self._track_handled = True                   # nothing to watch until the stream is found
        self.is_playing = True
        self._set_play_icon(True)
        self._set_now_playing_text(song.title, song.artist, "Finding the full song…")
        token = object()
        self._stream_token = token
        self._warm_token = None                       # a page's warm-up gives way to what you actually played
        # Look up the songs around this one straight away too (not only once it plays), so skipping quickly
        # through several songs finds each one already looked up or on its way.
        QTimer.singleShot(0, self._prefetch_neighbours)

        def still_wanted():
            return getattr(self, "_stream_token", None) is token and self.current_song is song \
                and not getattr(self, "_shut_down", False)

        def done(res):
            alog("stream", f"\"{song.title}\" found on {res.get('source')} {res.get('timings') or ''}")
            from core import source_status
            source_status.worked(str(res.get("source") or ""))
            if not still_wanted():
                return
            if res.get("duration_ms") and not song.duration:
                song.duration = res["duration_ms"]
            self._set_now_playing_text(song.title, song.artist, f"Full song · {res['source']} · not downloaded")
            self._streaming = {"song": song, "url": res["url"], "page": res.get("page", ""),
                               "headers": res.get("headers") or {},
                               "tries": getattr(self, "_streaming", {}).get("tries", 0)
                               if getattr(self, "_streaming", {}).get("song") is song else 0}
            # YouTube links go through Sevbify's own relay, which fetches them the way downloads do (YouTube
            # refused the player's own requests on a home connection; the download of the same link worked).
            from core import stream_relay
            via = stream_relay.local_address(res["url"], res.get("headers")) \
                if "googlevideo.com" in res["url"] else ""
            self._streaming["relayed"] = bool(via)
            self._play_media(via or res["url"], None if via else res.get("headers"), resolved=True)

        def failed(err):
            alog("stream", f"\"{song.title}\" not found: {err}")
            if not still_wanted():
                return
            self._track_handled = True                # skip it; never swap in the 30-second clip
            from core import source_status
            note = source_status.failed(f"{self.user_data.download_source} {err}")
            self._handle_failed_track("full song not found")
            if note:
                self.show_status(f"⚠ {note}", 15000)
                self._check_engine_fix(source_status.source_of(f"{self.user_data.download_source} {err}"))

        self.online_call(self._find_song_fn(song), song.artist, song.title, song.duration,
                         self.user_data.download_source, on_done=done, on_error=failed, lane="songs", priority=10)

    @staticmethod
    def _find_song_fn(song):
        """streamer.find_full_song for this song; a song imported from SoundCloud is asked for at its own page."""
        track = getattr(song, "track", None)
        page = getattr(track, "page_url", "") if getattr(track, "source", "") == "soundcloud" else ""
        if not page:
            return streamer.find_full_song
        import functools
        return functools.partial(streamer.find_full_song, page_hint=page)

    def _check_engine_fix(self, source):
        """YouTube or SoundCloud keep failing: look up whether a newer yt-dlp exists (core/engine_fix.py) and say
        what was found. A fix is only downloaded if you say yes. Either way your own files and downloads still play."""
        from core import engine_fix
        if not engine_fix.start_if_due(source):
            return

        def show(r):
            if not r or getattr(self, "_shut_down", False):
                return
            box = QMessageBox(self)
            box.setWindowTitle("Sevbify")
            box.setIcon(QMessageBox.Icon.Information)
            box.setText(r["title"])
            box.setInformativeText(r["text"])
            if r.get("offer"):
                yes = box.addButton("Download fix", QMessageBox.ButtonRole.AcceptRole)
                box.addButton("Not now", QMessageBox.ButtonRole.RejectRole)
                box.exec()
                if box.clickedButton() is yes:
                    run_async(self, lambda: engine_fix.download(r["source"]), on_done=show, lane="default")
            elif r.get("fixed"):
                now = box.addButton("Restart now", QMessageBox.ButtonRole.AcceptRole)
                box.addButton("Later", QMessageBox.ButtonRole.RejectRole)
                box.exec()
                if box.clickedButton() is now:
                    self.restart_app()
            else:
                box.addButton(QMessageBox.StandardButton.Ok)
                box.exec()
        run_async(self, lambda: engine_fix.wait(120), on_done=show, lane="default")

    def _needs_lookup(self, song):
        """Would this song have to be found online before it can play (a song you haven't downloaded, or one
        whose file is gone)?"""
        if song is None:
            return False
        if getattr(song, "is_remote", False):
            return song.track.source not in ("podcast", "audiobook", "youtube", "jellyfin", "webdav") \
                and not song.track.stream_url
        return not song.exists and bool(song.artist) and song.artist != "Unknown Artist"

    def warm_up(self, songs, n=3):
        """A page of songs is open (a playlist, an album, search results): look up the first few streamed songs
        while you look, so tapping one starts at once. Only the lookup (no audio); a newer page replaces it."""
        if not self.online_enabled or not self.user_data.download_notice_accepted or getattr(self, "_shut_down", False):
            return
        todo = [s for s in songs if s is not None and self._needs_lookup(s)][:n]
        token = object()
        self._warm_token = token

        def go():
            if getattr(self, "_warm_token", None) is not token or getattr(self, "_shut_down", False):
                return
            for s in todo:
                run_async(self, self._find_song_fn(s), s.artist, s.title, s.duration, self.user_data.download_source,
                          on_done=lambda _r: None, on_error=lambda _e: None, lane="songs")
        QTimer.singleShot(800, go)

    def _prefetch_neighbours(self):
        """While a song plays, quietly find the next and previous songs online too, so Next and Previous start
        straight away instead of after the 5-10 s search (like Spotify loading the next song early). Only the
        lookup is done (no audio is downloaded); the result is kept for a while in the streamer's memory."""
        self._maybe_extend_radio()
        if not self.online_enabled or not self.user_data.download_notice_accepted or getattr(self, "_shut_down", False):
            return
        pq = self.pq
        # The next three (your queue first) and the one before: skipping forward a few at a time starts at once.
        wanted = list(pq.user_queue[:3])
        i = pq.index + 1
        while len(wanted) < 3 and pq.items and i < len(pq.items):
            wanted.append(pq.items[i])
            i += 1
        if len(wanted) < 3 and pq.items and pq.repeat == "all":
            wanted.append(pq.items[0])
        if pq.items and pq.index > 0:
            wanted.append(pq.items[pq.index - 1])
        source = self.user_data.download_source
        cur_key = getattr(self.current_song, "key", None)
        for song in wanted:
            if song is self.current_song or (cur_key and getattr(song, "key", None) == cur_key) \
                    or not self._needs_lookup(song):
                continue
            run_async(self, self._find_song_fn(song), song.artist, song.title, song.duration, source,
                      on_done=lambda _r: None, on_error=lambda _e: None, lane="songs")

    RADIO_EXTEND_WHEN_LEFT = 15         # songs left in a radio when more are fetched
    RADIO_MAX_SONGS = 1000
    RADIO_START_SONGS = 100             # Spotify starts with ~50; this starts longer and keeps adding while it plays

    def _maybe_extend_radio(self):
        """A radio keeps going: when fewer than 8 songs are left, more similar songs are added to the end, found
        from a song that played recently (so the station drifts slowly, like Spotify's, but doesn't stop)."""
        name = getattr(self, "_radio_name", "")
        pq = self.pq
        if not name or pq.source_name != name or not self.online_enabled or getattr(self, "_radio_extending", False):
            return
        if pq.repeat != "off" or len(pq.items) - pq.index - 1 >= self.RADIO_EXTEND_WHEN_LEFT \
                or len(pq.items) >= self.RADIO_MAX_SONGS:
            return
        recent = [s for s in pq.items[max(0, pq.index - 6):pq.index + 1] if s.artist and s.title]
        if not recent:
            return
        import random as _random
        seed = _random.choice(recent)
        have = [getattr(s, "track", None) or s for s in pq.items]
        self._radio_extending = True

        def done(tracks):
            self._radio_extending = False
            if pq.source_name != name:
                return                                   # something else is playing now
            known = {(s.artist.casefold(), s.title.casefold()) for s in pq.items}
            items = [s for s in self.radio_items(self._allowed(tracks or []))
                     if (s.artist.casefold(), s.title.casefold()) not in known]
            if not items:
                return
            pq.items.extend(items)
            pq.original.extend(items)
            self._radio_songs = list(pq.items)
            self._queue_changed()
            if self.stack.currentWidget() is self.radio_page and self._radio_name == name:
                self.radio_table.set_songs(self._radio_songs)        # the page shows the new songs too
                self.radio_table.set_current(self.current_song)
            self.fetch_covers(items, limit=len(items))
            alog("radio", f"{name}: {len(items)} more songs (now {len(pq.items)})")

        def failed(_e):
            self._radio_extending = False
        self.online_call(lambda: self.online.radio(seed.artist, seed.title, limit=50, exclude=have),
                         on_done=done, on_error=failed)

    def _retry_stream(self):
        """A streamed song VLC couldn't open (e.g. YouTube refused that link): look it up again once with a fresh
        link; if that fails too, save the audio to a temporary file first and play that. True if retrying."""
        st = getattr(self, "_streaming", None) or {}
        song = st.get("song")
        if song is None or song is not self.current_song or getattr(self, "_shut_down", False):
            return False
        st["tries"] = st.get("tries", 0) + 1
        alog("retry", f"\"{song.title}\": attempt {st['tries'] + 1} ("
                      + ("fresh link" if st["tries"] == 1 else "save to a temporary file first") + ")")
        if st["tries"] == 1 and not st.get("relayed") and st.get("url"):
            from core import stream_relay
            via = stream_relay.local_address(st["url"], st.get("headers"))
            if via:                                     # the same link, fetched the way downloads do
                st["relayed"] = True
                self._set_now_playing_text(song.title, song.artist, "Trying another way…")
                self._play_media(via)
                return True
        if st["tries"] == 1:
            streamer.link_failed(st["url"])
            self._set_now_playing_text(song.title, song.artist, "That link didn't play, trying another…")
            self._stream_full_song(song)
            return True
        if st["tries"] == 2 and st.get("page"):
            self._set_now_playing_text(song.title, song.artist, "Getting the song another way (a few seconds)…")
            folder = os.path.join(self.storage.data_dir, "cache", "stream")
            os.makedirs(folder, exist_ok=True)
            for old in os.listdir(folder):                    # only the song playing now is kept
                try:
                    os.remove(os.path.join(folder, old))
                except OSError:
                    pass
            token = object()
            self._stream_token = token

            def ready(path):
                if getattr(self, "_stream_token", None) is token and self.current_song is song and path:
                    self._set_now_playing_text(song.title, song.artist, "Full song · not downloaded")
                    self._play_media(path)

            def failed(_err):
                if getattr(self, "_stream_token", None) is token and self.current_song is song:
                    self._handle_failed_track("could not be played (the website refused the song)")
            # A name of its own: a skipped song's download may still be running and must not share the file.
            self.online_call(streamer.download_original_audio, st["page"], os.path.join(folder, f"now{time.monotonic_ns()}"),
                             on_done=ready, on_error=failed)
            return True
        return False

    def open_preview_feed(self, songs, source_name, start=0):
        """Spotify's "Scroll through previews": one song at a time, big cover, a short preview playing."""
        songs = [x for x in songs if x is not None]
        if not songs:
            return None
        if self.player.get_state() == vlc.State.Playing:
            self.play_pause_song()
        old = getattr(self, "_preview_feed", None)
        if old is not None:
            try:
                old.close_feed()
            except RuntimeError:
                pass
        from .preview_feed import PreviewFeed
        self._preview_feed = PreviewFeed(self, songs, source_name)
        self._preview_feed.open(start)
        return self._preview_feed

    def preview_song(self, song):
        """Song menu → Preview: the 30-second clip in a small window with a seek bar (main playback pauses)."""
        track = getattr(song, "track", None)
        # A saved song's preview link has usually expired (Deezer's links carry an expiry time): ask again online.
        url = "" if self.online_enabled else (track.preview_url if track is not None else "")

        def show(u):
            if getattr(self, "_shut_down", False):
                return
            # Only a secure web link (or a clip already on this computer) is played.
            if not u or not (str(u).startswith("https://") or os.path.isfile(str(u))):
                self.show_status("No preview for this song", kind="info", timeout_ms=4000)
                return
            was_playing = self.player.get_state() == vlc.State.Playing
            if was_playing:
                self.play_pause_song()
            from .preview_dialog import PreviewDialog
            old = getattr(self, "_preview_window", None)
            if old is not None:
                try:
                    old.close()
                except RuntimeError:
                    pass
            def full():
                if self.current_song is not None and self.queue:
                    self.pq.user_queue.insert(0, song)        # your song stays as the one before it
                    self._queue_changed()
                    self.next_song()
                else:
                    self.play_song(song, [song])

            def save(button):
                if not self.is_saved(song):
                    self.toggle_like(song)
                else:
                    self.open_save_picker(song, button.mapToGlobal(button.rect().bottomLeft()))
                return self.is_saved(song)

            dlg = PreviewDialog(self, self.vlc_instance, u, song.title, song.artist,
                                cover=load_pixmap(song.album_cover_path), on_full=full,
                                on_queue=lambda: self.add_to_queue(song), on_save=save,
                                saved=self.is_saved(song), resume_note=was_playing)

            def closed(_=None):
                # Close: your song carries on where it paused (not after Play full song, which plays that instead).
                if was_playing and not dlg.full_chosen and self.player.get_state() != vlc.State.Playing \
                        and not getattr(self, "_shut_down", False):
                    self.play_pause_song()
            dlg.destroyed.connect(closed)
            self._preview_window = dlg
            dlg.show()

        if url:
            show(url)
            return
        if not self.online_enabled:
            return

        did = track.source_id if track is not None and track.source == "deezer" else ""
        saved = track.preview_url if track is not None else ""       # used if the fresh lookup fails
        self.online_call(self.online.deezer.fresh_preview, song.artist, song.title, did,
                         on_done=lambda u: show(u or saved), on_error=lambda _e: show(saved))

    def show_feature_tour(self, again=False, mode="video"):
        """How to use Sevbify (ui/feature_tour.py). On the first start (app.py) a small welcome card in the corner
        offers it; once it's answered it doesn't come back. again=True (Settings / Help) opens the guide itself."""
        from .feature_tour import FeatureTour, WelcomeCard, set_data_dir
        set_data_dir(self.storage.data_dir)          # where the how-to video is kept once it's downloaded
        if not again:
            if self.user_data.tour_seen:
                return None

            def chosen(what):
                self.user_data.tour_seen = True
                self.schedule_save()
                if what in ("video", "tour"):
                    self.show_feature_tour(again=True, mode=what)
            card = WelcomeCard(self, chosen)
            card.open()
            self._welcome_card = card
            return card
        old = getattr(self, "_guide", None)
        if old is not None:
            try:
                old.close_guide()
            except RuntimeError:
                pass
        guide = FeatureTour(self, mode)
        guide.open()
        self._guide = guide
        return guide

    def _accept_online_notice(self):
        """Show the one-time notice about downloading/streaming from Bandcamp and YouTube. True if accepted."""
        if self.user_data.download_notice_accepted:
            return True
        answer = QMessageBox.question(self, "Sevbify", self.DOWNLOAD_NOTICE.format(folder=self.download_folder()))
        if answer != QMessageBox.StandardButton.Yes:
            return False
        self.user_data.download_notice_accepted = True
        self.schedule_save()
        return True

    def _refresh_now_playing(self):
        for table in (self.library_table, self.search_table, self.pl_table, self.radio_table):
            table.set_current(self.current_song)

    def _handle_failed_track(self, reason: str):
        song = self.current_song
        alog("skip", f"\"{getattr(song, 'title', '')}\": {reason}")
        name = song.title if song else "Track"
        self.is_playing = False
        self._set_play_icon(False)
        self._consecutive_failures += 1
        if self._consecutive_failures >= max(1, len(self.queue)):
            # Every song in the queue has failed: stop instead of looping forever.
            self._consecutive_failures = 0
            self.show_status(f"⚠ Can't play \"{name}\": {reason}. No playable songs left in the queue.", 10000)
            return
        self.show_status(f"⚠ Skipped \"{name}\": {reason}")
        # Skip on the next event-loop turn so the UI stays responsive.
        QTimer.singleShot(0, lambda: self._advance_after_current(auto=False))

    def _advance_after_current(self, auto=True):
        """auto=True: the song finished by itself (repeat rules apply)."""
        if auto and self.current_song is not None and item_key(self.current_song):
            self.item_finished(self.current_song)
        if auto and self._sleep_at_track_end:
            # Sleep timer "End of track": stop here instead of playing the next song.
            self._sleep_at_track_end = False
            self.is_playing = False
            self._set_play_icon(False)
            self.show_status("☾ Sleep timer: music stopped", kind="info", timeout_ms=10000)
            return
        if self.pq.advance(auto=auto) is None:
            last = self.current_song
            if auto and self.user_data.autoplay and self.online_enabled and last is not None \
                    and last.artist and last.artist != "Unknown Artist":
                self.start_radio(last, autoplay=True)        # keep playing similar songs, like Spotify
                return
            # End of the queue with repeat off: stop, like Spotify.
            self.is_playing = False
            self._set_play_icon(False)
            self.progress_slider.setValue(0)
            self.time_label.setText("0:00")
            self._queue_changed()
            return
        self._start_current()

    # --- Lyrics (like Spotify's lyrics view) --------------------------------------------------------------
    def _set_lyrics_available(self, available):
        """Like Spotify: with no lyrics for the song, the Lyrics button is dimmed and shows a "not allowed" pointer."""
        self._lyrics_available = available
        b = self.lyrics_btn
        if available:
            b.setToolTip("Lyrics")
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            if self.stack.currentWidget() is not self.lyrics_page:
                b.setIcon(icons.lyrics(icons.GREY))
        else:
            b.setToolTip("Lyrics aren't available for this song")
            b.setCursor(Qt.CursorShape.ForbiddenCursor)
            b.setIcon(icons.crossed(icons.lyrics(icons.GREY)))

    def _check_lyrics(self, song):
        """Find out in the background whether the new song has lyrics (the answer is cached)."""
        if not hasattr(self, "lyrics_btn"):
            return
        from core import lyrics as L
        path = "" if getattr(song, "is_remote", False) else getattr(song, "file_path", "")
        if path and L.from_file(path):
            self._set_lyrics_available(True)
            return
        track = getattr(song, "track", None)
        if getattr(track, "source", "") in ("podcast", "audiobook", "youtube"):
            self._set_lyrics_available(False)           # episodes and chapters have no lyrics
            return
        if not self.online_enabled:
            self._set_lyrics_available(True)            # can't tell offline: the page explains
            return
        self._set_lyrics_available(True)                # until we know
        if not getattr(self.user_data, "lyrics_enabled", True):
            return
        album = song.album if song.album and song.album != "Unknown Album" else ""
        duration = getattr(track, "duration_ms", 0) or int(getattr(song, "duration", 0) or 0)

        def done(lyr):
            if self.current_song is song:
                self._set_lyrics_available(lyr is not None and not (lyr.instrumental and not lyr.plain.strip()))

        def ask():                                      # a moment later: the song itself is found first
            if self.current_song is song and not getattr(self, "_shut_down", False):
                self.online_call(L.find, self.net, song.artist, song.title, album, duration, on_done=done,
                                 on_error=lambda _e: None)
        QTimer.singleShot(2000, ask)

    def toggle_lyrics(self):
        if not getattr(self, "_lyrics_available", True) and self.stack.currentWidget() is not self.lyrics_page:
            return                                       # no lyrics for this song (the button says so)
        if self.stack.currentWidget() is self.lyrics_page:
            self.go_back()
            return
        self.stack.setCurrentWidget(self.lyrics_page)
        self._set_nav("lyrics")
        self.lyrics_btn.setIcon(icons.lyrics(icons.GREEN, dot=True))
        self._lyrics_key = None
        self._lyrics_follow()

    def _lyrics_follow(self):
        """Load the lyrics when the song changes; highlight the line being sung."""
        song = self.current_song
        if song is None:
            return
        key = (song.artist, song.title)
        if key != self._lyrics_key:
            self._lyrics_key = key
            self._load_lyrics(song)
            return
        try:
            self.lyrics_page.set_position(max(0, self.player.get_time()))
        except Exception:
            pass

    def _load_lyrics(self, song):
        from core import lyrics as L
        title = f"{song.title} · {song.artist}"
        path = "" if getattr(song, "is_remote", False) else getattr(song, "file_path", "")
        local = L.from_file(path)
        if local:
            self.lyrics_page.show_lyrics(local, title)
            return
        if not self.online_enabled:
            self.lyrics_page.show_message("Lyrics need the internet (or a .lrc file next to your song).", title)
            return
        self.lyrics_page.show_message("Loading lyrics…", title)
        album = song.album if song.album and song.album != "Unknown Album" else ""
        duration = getattr(getattr(song, "track", None), "duration_ms", 0) or int(getattr(song, "duration", 0) or 0)

        def done(lyr, key=self._lyrics_key):
            if key != self._lyrics_key:
                return
            if lyr is None:
                self.lyrics_page.show_message("No lyrics found for this song.", title)
            elif lyr.instrumental and not lyr.plain.strip():
                self.lyrics_page.show_message("Instrumental: no lyrics.", title)
            else:
                self.lyrics_page.show_lyrics(lyr, title)
        self.online_call(L.find, self.net, song.artist, song.title, album, duration, on_done=done,
                         on_error=lambda e: self.lyrics_page.show_message(f"Lyrics aren't available right now ({e}).", title))

    # --- Share (Sevbify has no accounts: a shared song is its Spotify / YouTube link) ----------------------
    def share_song(self, song, kind="spotify"):
        from core import share, streamer
        from PyQt6.QtWidgets import QApplication
        track = getattr(song, "track", None)
        page = getattr(track, "page_url", "") if track is not None else ""
        names = {"spotify": "Spotify", "youtube": "YouTube", "songlink": "song.link"}

        def copy(links):
            url = links.get(kind) or (links.get("spotify") if kind == "songlink" else "")
            if not url:
                self.show_status("song.link didn't answer; copied the Spotify link instead.", 6000)
                url = links.get("spotify", "")
            QApplication.clipboard().setText(url)
            exact = links.get("exact", {}).get(kind, kind == "songlink")
            self.show_status(f"{names[kind]} link copied" + ("" if exact else " (a search for the song)"),
                             kind="info", timeout_ms=5000)
        if not self.online_enabled:
            copy(dict(share.search_links(song.artist, song.title), exact={}))
            return
        self.show_status("Finding the song's link…", kind="info", timeout_ms=10000)

        def work():
            yt = streamer.youtube_page(song.artist, song.title, getattr(track, "duration_ms", 0) or 0,
                                       search=kind == "youtube")
            return share.links(self.net, song.artist, song.title, page, yt)
        self.online_call(work, on_done=copy,
                         on_error=lambda _e: copy(dict(share.search_links(song.artist, song.title), exact={})))

    # --- Connect: which speakers / headphones Sevbify plays through ----------------------------------------
    def audio_devices(self):
        """[(id, name)] of the sound outputs VLC can use (speakers, headphones, Bluetooth...)."""
        out = []
        try:
            mods = self.player.audio_output_device_enum()
            mod = mods
            while mod:
                d = mod.contents
                dev = d.device.decode("utf-8", "replace") if isinstance(d.device, bytes) else str(d.device or "")
                name = d.description.decode("utf-8", "replace") if isinstance(d.description, bytes) else str(d.description or "")
                out.append((dev, name or dev or "Default"))
                mod = d.next
            if mods:
                vlc.libvlc_audio_output_device_list_release(mods)
        except Exception:
            pass
        if not out:
            # VLC only lists the player's outputs once sound has started; before that (or if it can't), ask for
            # the system's outputs directly. Windows' module is "mmdevice", macOS "auhal", Linux "pulse"/"alsa".
            mods_by_os = {"nt": ("mmdevice", "directsound", "wasapi")}.get(os.name) or (
                ("auhal",) if sys.platform == "darwin" else ("pulse", "alsa"))
            for module in mods_by_os:
                try:
                    lst = self.vlc_instance.audio_output_device_list_get(module)
                except Exception:
                    continue
                item = lst
                while item:
                    d = item.contents
                    dev = d.device.decode("utf-8", "replace") if isinstance(d.device, bytes) else str(d.device or "")
                    name = d.description.decode("utf-8", "replace") if isinstance(d.description, bytes) \
                        else str(d.description or "")
                    out.append((dev, name or dev or "Default"))
                    item = d.next
                if lst:
                    try:
                        vlc.libvlc_audio_output_device_list_release(lst)
                    except Exception:
                        pass
                if out:
                    break
        return out

    def set_audio_device(self, device_id):
        for p in (self.player, getattr(self, "_spare_player", None)):
            if p is not None:
                try:
                    p.audio_output_device_set(None, device_id)
                except Exception:
                    pass
        self.user_data.audio_device = device_id
        self.schedule_save()
        self.devices_btn.setIcon(icons.devices(icons.GREEN if device_id else icons.GREY))

    def show_devices_menu(self):
        menu = self._new_menu()
        title = menu.addAction("Connect to a device")
        title.setEnabled(False)
        menu.addSeparator()
        current = getattr(self.user_data, "audio_device", "")
        devices = self.audio_devices()
        if not devices:
            menu.addAction("This computer (Windows' default)").setEnabled(False)
        for dev, name in devices:
            a = menu.addAction(name or "Default")
            a.setCheckable(True)
            a.setChecked(dev == current or (not current and not dev))
            a.triggered.connect(lambda _=False, d=dev: self.set_audio_device(d))
        menu.addSeparator()
        from PyQt6.QtGui import QDesktopServices
        from PyQt6.QtCore import QUrl
        if os.name == "nt":
            menu.addAction("Bluetooth & devices settings…").triggered.connect(
                lambda: QDesktopServices.openUrl(QUrl("ms-settings:bluetooth")))
            menu.addAction("Sound settings…").triggered.connect(
                lambda: QDesktopServices.openUrl(QUrl("ms-settings:sound")))
        menu.exec(self.devices_btn.mapToGlobal(self.devices_btn.rect().topLeft()))

    def _pause_popped_video(self):
        """Music starting while a video plays in the mini player: pause the video (not both at once)."""
        page = getattr(self, "video_page", None)
        if page is not None and page.popped_out and page.player is not None:
            page.player.pause()

    def play_pause_song(self):
        try:
            if not self.pq.items:
                if not self.songs:
                    return
                self.pq.set_context(self.songs, self.songs[0], "Your Songs")

            state = self.player.get_state()
            self.cancel_crossfade()

            if state == vlc.State.Playing:
                self.player.set_pause(1)
                self._set_play_icon(False)
                self.is_playing = False
                self.now_playing_panel.set_playing(False)
                self._remember_session("paused")
            elif state == vlc.State.Paused:
                self._pause_popped_video()
                self.player.set_pause(0)
                self._set_play_icon(True)
                self.is_playing = True
                self.now_playing_panel.set_playing(True)
            elif state in (vlc.State.Opening, vlc.State.Buffering):
                return  # still loading; ignore extra clicks
            else:
                self._consecutive_failures = 0
                self.queue_index = min(self.queue_index, len(self.queue) - 1)
                self._start_current()
        except Exception as e:
            self.show_status(f"⚠ Play/Pause error: {e}")

    RADIO_EARLY_SKIP_MS = 30_000

    def _radio_skip_feedback(self):
        """Skipping a radio song in its first 30 seconds: play less of that artist for the rest of this radio
        (like Spotify). Kept in memory only, never saved or sent anywhere."""
        song = self.current_song
        if (song is None or not self._radio_name or self.pq.source_name != self._radio_name
                or song == self._radio_seed or self.pq.user_queue):
            return
        try:
            heard = self.player.get_time()
        except Exception:
            return
        if 0 <= heard < self.RADIO_EARLY_SKIP_MS:
            n = self.pq.drop_upcoming_by_artist(getattr(song, "artist", ""))
            if n:
                self.show_status(f"Got it: less {song.artist} on this radio", kind="info", timeout_ms=3000)

    def next_song(self):
        self.cancel_crossfade()
        self._radio_skip_feedback()
        if self.pq.items or self.pq.user_queue:
            self._consecutive_failures = 0
            if self.pq.advance(auto=False) is not None:
                self._start_current()

    def prev_song(self):
        self.cancel_crossfade()
        if not self.queue:
            return
        self._consecutive_failures = 0
        if self.player.get_state() in (vlc.State.Playing, vlc.State.Paused) and \
                self.player.get_time() > PREV_RESTART_THRESHOLD_MS:
            # Like Spotify: restart the current song if we're a few seconds in.
            self.player.set_time(0)
            return
        self.pq.previous()
        self._start_current()

    # ------------------------------------------------------------------
    # Queue, shuffle, repeat, right panel
    # ------------------------------------------------------------------
    def _icon_button(self, tooltip, slot):
        b = QPushButton()
        b.setToolTip(tooltip)
        b.setFixedSize(32, 32)
        b.setIconSize(QSize(18, 18))
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet("QPushButton { border: none; background: transparent; border-radius: 16px; }"
                        "QPushButton:hover { background: rgba(255,255,255,0.08); }")
        b.clicked.connect(slot)
        return b

    def _update_mode_buttons(self):
        on = self.pq.shuffle
        # Tooltips like Spotify's, naming what's playing: "Enable shuffle for Rock".
        ctx = self.pq.source_name if self.current_song is not None and self.pq.source_name else ""
        for_ctx = f" for {ctx}" if ctx else ""
        smart = on and getattr(self, "_smart_shuffle", False)
        self.shuffle_btn.setIcon(icons.shuffle(icons.GREEN if on else icons.GREY, dot=on, smart=smart))
        self.shuffle_btn.setToolTip(("Disable Smart Shuffle" if smart else
                                     ("Enable Smart Shuffle" if on and self.online_enabled else "Disable shuffle")
                                     if on else f"Enable shuffle{for_ctx}") + " (Ctrl+S)")
        mode = self.pq.repeat
        self.repeat_btn.setIcon(icons.repeat(icons.GREY if mode == "off" else icons.GREEN,
                                             one=(mode == "one"), dot=(mode != "off")))
        self.repeat_btn.setToolTip({"off": f"Enable repeat{for_ctx}", "all": "Enable repeat one",
                                    "one": "Disable repeat"}[mode] + " (Ctrl+R)")
        if hasattr(self, "queue_btn") and hasattr(self, "right_panel"):
            shown = not self.right_panel.isHidden()
            q = shown and self.right_panel.currentWidget() is self.queue_panel
            n = shown and self.right_panel.currentWidget() is self.now_playing_panel
            self.queue_btn.setIcon(icons.queue(icons.GREEN if q else icons.GREY, dot=q))
            self.nowplaying_btn.setIcon(icons.now_playing(icons.GREEN if n else icons.GREY, dot=n))

    def toggle_shuffle(self):
        """Off → Shuffle → Smart Shuffle (adds recommended songs to what you're playing, like Spotify) → off.
        Smart Shuffle is offered when online; its songs are only in the queue, never saved to your playlist."""
        smart_ok = self.online_enabled and self.pq.toggle_allowed()
        if not self.pq.shuffle:
            self.pq.set_shuffle(True)
        elif not getattr(self, "_smart_shuffle", False) and smart_ok:
            self._smart_shuffle = True
            self._add_smart_songs()
        else:
            self._smart_shuffle = False
            self._remove_smart_songs()
            self.pq.set_shuffle(False)
        self.user_data.shuffle = self.pq.shuffle
        self._update_mode_buttons()
        self._queue_changed()
        self.schedule_save()

    def _add_smart_songs(self):
        """Smart Shuffle: one recommended song after every few of yours (song radio from a few of them)."""
        import random as _r
        ctx = [s for s in self.pq.items if not getattr(s, "_smart", False)]
        seeds = [s for s in ctx if s.artist and s.artist != "Unknown Artist"]
        seeds = _r.sample(seeds, min(3, len(seeds)))
        if not seeds:
            return
        have = {(s.artist.casefold(), s.title.casefold()) for s in ctx}

        def work():
            out, seen = [], set(have)
            for s in seeds:
                for t in self.online.radio(s.artist, s.title, limit=15):
                    k = (t.artist.casefold(), t.title.casefold())
                    if k not in seen:
                        seen.add(k)
                        out.append(t)
            _r.shuffle(out)
            return out

        def done(tracks):
            if not getattr(self, "_smart_shuffle", False):
                return
            items = self.radio_items(self._allowed(tracks))
            for s in items:
                try:
                    s._smart = True
                except AttributeError:
                    pass
            upcoming = self.pq.items[self.pq.index + 1:]
            mixed, it = [], iter(items)
            for n, s in enumerate(upcoming, 1):
                mixed.append(s)
                if n % 3 == 0:
                    nxt = next(it, None)
                    if nxt is not None:
                        mixed.append(nxt)
            self.pq.items = self.pq.items[: self.pq.index + 1] + mixed
            self._queue_changed()
            self.show_status("Smart Shuffle: recommended songs added to what you're playing (not to your playlist)",
                             kind="info", timeout_ms=5000)
        self.online_call(work, on_done=done, on_error=lambda _e: None)

    def _remove_smart_songs(self):
        cur = self.pq.current
        keep = [s for s in self.pq.items if not getattr(s, "_smart", False) or s is cur]
        self.pq.index = keep.index(cur) if cur in keep else 0
        self.pq.items = keep

    def cycle_repeat(self):
        self.user_data.repeat = self.pq.cycle_repeat()
        self._update_mode_buttons()
        self._queue_changed()
        self.schedule_save()

    def add_to_queue(self, song):
        self.pq.add_to_queue(song)
        self._queue_changed()
        self.show_status(f"Added to queue: {song.title}", kind="info", timeout_ms=2500)

    def _remove_from_user_queue(self, position):
        self.pq.remove_from_user_queue(position)
        self._queue_changed()

    def _clear_user_queue(self):
        self.pq.user_queue.clear()
        self._queue_changed()

    def _play_upcoming(self, position):
        if self.pq.jump_to_upcoming(position) is not None:
            self._consecutive_failures = 0
            self._start_current()

    def _update_now_playing(self, song):
        self._update_like_button()
        canvas = (find_canvas(song, self.storage.data_dir)
                  if song is not None and self.user_data.canvas_enabled
                  else None)
        if song is not None and self.user_data.canvas_enabled:
            from core import canvas_loops
            clip = canvas_loops.cached(self.storage.data_dir, song.artist, song.title) or None
            if clip and not canvas_loops.looked_at(self.storage.data_dir, song.artist, song.title):
                # A loop made before still pictures were recognised (beta.53 showed a cover standing still as the
                # Canvas): it is looked at once, in the background, before it is shown again. The copy next to a
                # downloaded song is the same clip, so it waits too; a Canvas video of your own always shows.
                if canvas is None or canvas_loops.same_clip(canvas, clip):
                    canvas = None
                self._look_at_canvas(song)
            elif canvas is None:
                canvas = clip
                if canvas is None:
                    self._fetch_canvas(song)
        self._canvas_now = canvas
        self.now_playing_panel.set_song(song, self.pq.source_name, canvas_path=canvas, playing=True)
        self._refresh_artist_card()
        if self.expanded_view.isVisible():
            self._fill_expanded_view()

    def _look_at_canvas(self, song):
        """A kept loop that hasn't been checked for being a still picture: checked now (needs no internet), then
        shown, or removed so the cover stays."""
        from core import canvas_loops
        looking = getattr(self, "_canvas_looking", None)
        if looking is None:
            looking = self._canvas_looking = set()
        k = canvas_loops.key(song.artist, song.title)
        if k in looking:
            return
        looking.add(k)
        path = "" if getattr(song, "is_remote", False) else (getattr(song, "file_path", "") or "")

        def work():
            return canvas_loops.checked(self.storage.data_dir, song.artist, song.title, path)

        def done(clip):
            looking.discard(k)
            if self.current_song is not song or not self.user_data.canvas_enabled:
                return
            show = find_canvas(song, self.storage.data_dir) or clip or None
            if show and getattr(self, "_canvas_now", None) is None:
                self._canvas_now = show
                self.now_playing_panel.set_canvas(show, playing=self.is_playing)
                if self.expanded_view.isVisible():
                    self._fill_expanded_view()
        run_async(self, work, on_done=done, on_error=lambda _e: looking.discard(k))

    def _fetch_canvas(self, song):
        """Canvas from the song's official music video (core/canvas_loops.py), cut in the background."""
        if not (self.user_data.canvas_auto and self.online_enabled and getattr(song, "artist", "")
                and song.artist != "Unknown Artist" and getattr(getattr(song, "track", None), "source", "")
                not in ("podcast", "audiobook", "youtube")):
            return
        if self.isMinimized() or not self.isVisible():
            # Nobody can see the loop (minimised, or playing from the tray): fetch it when the window comes back,
            # not now. Saves data on a hotspot or mobile broadband.
            self._canvas_pending = song
            return
        self._canvas_pending = None
        from core import canvas_loops, downloader

        def work():
            return canvas_loops.get(self.storage.data_dir, song.artist, song.title,
                                    downloader.engine().search_youtube_candidates,
                                    int((getattr(song, "duration_ms", 0) or 0) / 1000), self.user_data.canvas_cache_mb)

        def done(path):
            if path and self.current_song is song and self.user_data.canvas_enabled:
                self._canvas_now = path
                self.now_playing_panel.set_canvas(path, playing=self.is_playing)
                if self.expanded_view.isVisible():
                    self._fill_expanded_view()
        self.online_call(work, on_done=done, on_error=lambda _e: None)

    # --- Expanded Now playing view ------------------------------------------------------------------------
    def open_expanded_view(self):
        self._expanded_restore = (self.library_panel.isVisible(), self.right_panel.isVisible())
        for w in (self.library_panel, self.center_panel, self.right_panel):
            w.hide()
        self.expanded_view.mode = getattr(self.user_data, "expanded_mode", "art") or "art"
        self.expanded_view.show()
        self._fill_expanded_view()

    def close_expanded_view(self):
        if not self.expanded_view.isVisible():
            return
        self.expanded_view.hide()
        if self.expanded_view.video_player is not None:
            self.expanded_view.video_player.stop()
        lib, right = getattr(self, "_expanded_restore", (True, True))
        self.library_panel.setVisible(lib)
        self.center_panel.show()
        self.right_panel.setVisible(right)

    def _fill_expanded_view(self):
        ev = self.expanded_view
        song = self.current_song
        canvas = (find_canvas(song, self.storage.data_dir)
                  if song is not None and self.user_data.canvas_enabled else None) or getattr(self, "_canvas_now", None)
        cover = getattr(self.now_playing_panel.artwork, "_pixmap", None)
        ev.set_song(song, cover, canvas_path=canvas, has_lyrics=bool(getattr(self, "_lyrics_available", False)))

        def later(s=song):                       # the cover and lyrics check often finish a moment later
            if _alive(self) and _alive(ev) and self.current_song is s and ev.isVisible():
                pm = getattr(self.now_playing_panel.artwork, "_pixmap", None)
                if pm is not None and not pm.isNull():
                    from .expanded_view import dominant_colour
                    ev.cover.set_pixmap(pm)
                    ev.backdrop.colour = dominant_colour(pm)
                    ev.backdrop.update()
                ev.b_lyrics.setEnabled(bool(getattr(self, "_lyrics_available", False)))
        QTimer.singleShot(900, later)
        QTimer.singleShot(3000, later)
        up_user, up_ctx = self.pq.upcoming(1)
        ev.set_next((up_user or up_ctx or [None])[0])
        if song is None:
            return
        self._fill_expanded_artist(song)
        if self.online_enabled:
            from core import credits
            self.online_call(credits.for_song, self.net, song.artist, song.title,
                             on_done=lambda people, s=song: self.current_song is s and ev.set_credits(people),
                             on_error=lambda _e: ev.set_credits([]))
        else:
            ev.set_credits([])

    def _fill_expanded_artist(self, song):
        """The expanded view's "About the artist": photo, fans / listeners and a few lines of bio (as soon as the
        artist's details arrive; they're looked up when the song starts)."""
        ev = self.expanded_view
        card = self._artist_cards.get(song.artist) or {}
        stats = card.get("listeners_text") or card.get("fans_text") or ""
        if not stats:
            n = card.get("listeners") or card.get("fans")
            if n:
                stats = f"{int(n):,} {'monthly listeners' if card.get('listeners') else 'fans on Deezer'}"
        bio = (card.get("bio") or "").strip()
        ev.set_artist(None, bio[:300] + ("…" if len(bio) > 300 else ""), stats=stats)
        url = card.get("picture_url")
        if url and self.online_enabled:
            self.online_call(self.net.get_image, url,
                             on_done=lambda path, s=song: (self.current_song is s and ev.isVisible()
                                                           and ev.set_artist(QPixmap(path), ev.about_text.text())))

    def _expanded_menu(self, button):
        song = self.current_song
        if song is None:
            return
        menu = self.build_song_menu(song, queue=self.pq.items, source=self.pq.source_name)
        menu.addSeparator()
        if self.is_taste_excluded(song):
            menu.addAction("◎  Include in your taste profile").triggered.connect(
                lambda: self.set_taste_excluded(song, False))
        else:
            menu.addAction("◎  Exclude from your taste profile").triggered.connect(
                lambda: self.set_taste_excluded(song, True))
        self._add_sleep_timer_menu(menu)
        menu.addAction("ⓘ  View credits").triggered.connect(lambda: self.show_credits(song))
        menu.exec(button.mapToGlobal(button.rect().bottomLeft()))

    # --- Collaborative playlists and Blend (core/share_playlist.py): links and files, no server ----------------
    def share_playlist(self, playlist):
        """Share this playlist as a link (to paste in any messaging app) or a small file."""
        from core import share_playlist as SP
        from .dialogs import _Card
        link = SP.playlist_link(playlist.name, playlist.songs, getattr(playlist, "description", "") or "")
        d = _Card(self, light=False)
        d.setMinimumWidth(520)
        h = QLabel(f"Share “{playlist.name}”")
        h.setTextFormat(Qt.TextFormat.PlainText)
        h.setStyleSheet("font-size: 22px; font-weight: 800;")
        d.body.addWidget(h)
        t = QLabel("Send this link in any messaging app (or save it as a file). It holds only the playlist: names of "
                   "the songs and their public links, nothing about you, and it's stored nowhere else. Your friend opens "
                   "it in Sevbify (Import a playlist → paste), adds songs, and sends theirs back: you merge it in.")
        t.setWordWrap(True)
        t.setStyleSheet(f"color: {theme.SUBDUED}; font-size: 13px;")
        d.body.addWidget(t)
        box = QLineEdit(link)
        box.setReadOnly(True)
        d.body.addWidget(box)
        size = QLabel(f"{len(playlist.songs)} songs · {len(link):,} characters"
                      + (" (long: some apps cut long messages, so a file may be safer)" if len(link) > 30000 else ""))
        size.setStyleSheet(f"color: {theme.SUBDUED}; font-size: 12px;")
        d.body.addWidget(size)
        row = QHBoxLayout()
        copy = QPushButton("Copy link")
        copy.setStyleSheet(GREEN_BUTTON)
        copy.clicked.connect(lambda: (QApplication.clipboard().setText(link), copy.setText("Copied")))
        save = QPushButton("Save as file…")
        save.setStyleSheet(PILL_BUTTON)

        def save_file():
            path, _ = QFileDialog.getSaveFileName(d, "Save playlist", os.path.join(os.path.expanduser("~"),
                                                  "".join("_" if c in '\\/:*?"<>|' else c for c in playlist.name) + ".sevbify"),
                                                  "Sevbify playlist (*.sevbify)")
            if path:
                with open(path, "w", encoding="utf-8") as f:
                    f.write(SP.playlist_file_text(playlist.name, playlist.songs))
                save.setText("Saved")
        save.clicked.connect(save_file)
        close = QPushButton("Close")
        close.setStyleSheet(PILL_BUTTON)
        close.clicked.connect(d.accept)
        row.addWidget(copy)
        row.addWidget(save)
        row.addStretch()
        row.addWidget(close)
        d.body.addLayout(row)
        if getattr(self, "_auto_answer_dialogs", None) is not None:      # tests
            d.show()
            return d, link
        d.exec()
        d.deleteLater()
        return None, link

    def open_shared(self, text):
        """A shared playlist or taste (link or file). Shows what's in it first; nothing plays or opens by itself."""
        from core import share_playlist as SP
        from core.online.models import OnlineTrack
        from .dialogs import confirm
        try:
            got = SP.read(text)
        except SP.ShareError as e:
            self.show_status(f"⚠ {e}", 8000)
            return None
        if got["type"] == "taste":
            return self.make_blend(got)
        songs = got["songs"]
        if not songs:
            self.show_status("⚠ That shared playlist has no songs.", 6000)
            return None
        tracks = [OnlineTrack(title=s["title"], artist=s["artist"], album=s["album"], duration_ms=s["duration_ms"],
                              source=s["source"], page_url=s["page_url"]) for s in songs]
        mine = next((p for p in self.playlists if p.name == got["name"]), None)
        if mine is not None:
            m = SP.merge(mine.songs, songs)
            text_ = (f"<b>{len(m['add'])}</b> of its {len(songs)} songs aren't in your “{_html.escape(mine.name)}” yet. "
                     "Add them to yours?"
                     + (f"<br><br>Their copy doesn't have {len(m['missing'])} of your songs; yours are kept."
                        if m["missing"] else ""))
            if m["add"] and confirm(self, "Merge shared playlist?", text_, ok_text="Add them"):
                add = {SP._key(s["artist"], s["title"]) for s in m["add"]}
                mine.songs.extend(RemoteSong(t) for t in tracks if SP._key(t.artist, t.title) in add)
                self._fill_pending_slots()
                self._playlists_changed(mine)
                self.show_playlist(mine)
                self.show_status(f"Added {len(m['add'])} songs to “{mine.name}”", kind="info")
                return mine
            if not m["add"]:
                self.show_status(f"You already have every song in “{mine.name}”.", kind="info")
                return mine
            return None
        if not confirm(self, "Add shared playlist?",
                       f"<b>{_html.escape(got['name'])}</b> · {len(songs)} songs. It's added to Your Library; songs "
                       "stream when you play them and nothing downloads by itself.", ok_text="Add playlist"):
            return None
        return self._create_imported_playlist(got["name"], [("track", t) for t in tracks], origin="file", enrich=False)

    def share_taste(self):
        """Blend: send your taste (top artists and songs, no dates) to a friend."""
        from core import share_playlist as SP
        link = SP.taste_link(self.taste_listens())
        QApplication.clipboard().setText(link)
        self.show_status("Your taste link is copied: send it to a friend. They open it in Sevbify (Import a playlist → "
                         "paste) to make a Blend, and send theirs back for yours. It holds only your top artists and "
                         "songs.", kind="info", timeout_ms=12000)
        return link

    def make_blend(self, their_taste):
        from core import share_playlist as SP
        from core.online.models import OnlineTrack
        from .dialogs import confirm
        b = SP.blend(self.taste_listens(), their_taste)
        if not b["songs"]:
            self.show_status("⚠ Not enough listening yet to make a Blend.", 6000)
            return None
        if not confirm(self, "Make a Blend?",
                       f"<b>{_html.escape(b['name'])}</b>: {len(b['songs'])} songs from both your tastes"
                       + (f", {b['together']} you both love" if b["together"] else "") + ".", ok_text="Make Blend"):
            return None
        tracks = [OnlineTrack(title=s["title"], artist=s["artist"]) for s in b["songs"]]
        return self._create_imported_playlist(b["name"], [("track", t) for t in tracks], origin="file", enrich=False)

    # --- What's new (the bell): new episodes of followed shows and new releases from artists you play -------
    def check_whats_new(self):
        if not self.online_enabled:
            return
        from core import whats_new
        shows = self.followed_shows()
        listens = self.taste_listens()

        def done(items):
            self._whats_new = items
            self.top_bar.set_new(whats_new.unseen(items, self.user_data.whats_new_seen))
        self.online_call(whats_new.gather, self.net, self.online, shows, listens, on_done=done,
                         on_error=lambda _e: None)

    def show_whats_new(self):
        import time as _t
        items = getattr(self, "_whats_new", None)
        self.user_data.whats_new_seen = _t.time()
        self.top_bar.set_new(0)
        self.schedule_save()
        if items is None:
            self.show_status("Looking for what's new…", kind="info")
            self.check_whats_new()
            QTimer.singleShot(6000, lambda: getattr(self, "_whats_new", None) is not None and self.show_whats_new())
            return
        if not items:
            self.show_status("Nothing new in the last two weeks. Follow shows and play artists you like, and their "
                             "new episodes and releases show up here.", kind="info", timeout_ms=8000)
            return
        self._show_web_collection("Playlist", "What's new", [x["track"] for x in items], "")

    def show_wrapped(self, period="This year"):
        """Your Wrapped: your listening as a story of full-screen cards (ui/wrapped_story.py), worked out on this
        computer from what you've played (core/wrapped.py). Nothing is sent anywhere."""
        from core import wrapped
        from .wrapped_story import WrappedStory
        durations = {wrapped._key(s.artist, s.title): getattr(s, "duration_ms", 0) or 0 for s in self.songs}
        state = {}

        def stats_for(p):
            state["st"] = wrapped.stats(self.taste_listens(), p, durations)
            return state["st"]

        def make_playlist(st):
            from core.online.models import OnlineTrack
            items = [("track", OnlineTrack(title=s["title"], artist=s["artist"])) for s in st.get("top_50", [])]
            if items:
                self._create_imported_playlist(f"Your Top Songs ({st['period']})", items, origin="file", enrich=True)
        old = getattr(self, "_wrapped_story", None)
        if old is not None:
            try:
                old.close_story()
            except RuntimeError:
                pass
        story = WrappedStory(self, period, stats_for, make_playlist)
        self._wrapped_story = story
        story.open()
        return story, state

    def show_credits(self, song):
        """Song credits (MusicBrainz, core/credits.py) in a small card."""
        from core import credits
        from .support_dialog import SupportDialog
        d = SupportDialog(self, f"Credits: {song.title}", song.artist)
        d.status.setText("Looking up credits…")

        def show(people):
            d.status.setText("\n".join(f"{p['name']} · {', '.join(p['roles'])}" for p in people)
                             or "No credits found for this song.")
            d.status.setTextFormat(Qt.TextFormat.PlainText)
        if self.online_enabled:
            self.online_call(credits.for_song, self.net, song.artist, song.title, on_done=show,
                             on_error=lambda _e: show([]))
        else:
            show([])
        if getattr(self, "_auto_answer_dialogs", None) is not None:      # tests
            d.show()
            return d
        d.exec()
        return d

    def _refresh_artist_card(self):
        """Fill 'About the artist' for the current song (online, cached per artist)."""
        panel = self.now_playing_panel
        song = self.current_song
        if song is None or not song.artist or song.artist == "Unknown Artist":
            panel.set_card_message("")
            return
        if not self.online_enabled:
            panel.set_card_message("Artist info is off. Turn on Online features in Settings to see it.")
            return
        artist = song.artist
        if artist in self._artist_cards:
            self._show_artist_card(artist, self._artist_cards[artist])
            return
        panel.set_card_message("Loading artist info…")

        def done(card):
            self._artist_cards[artist] = card
            if self.current_song is not None and self.current_song.artist == artist:
                self._show_artist_card(artist, card)
                if self.expanded_view.isVisible():
                    self._fill_expanded_artist(self.current_song)

        def failed(err):
            if self.current_song is not None and self.current_song.artist == artist:
                if isinstance(err, OnlineDisabled):
                    panel.set_card_message("Artist info is off. Turn on Online features in Settings to see it.")
                elif isinstance(err, OfflineError):
                    panel.set_card_message("You're offline. Artist info will show when you're back online.")
                else:
                    panel.set_card_message("")

        self.online_call(self.online.artist_card, artist, on_done=done, on_error=failed)

    def _show_artist_card(self, artist, card):
        panel = self.now_playing_panel
        if not any(card.get(k) for k in ("bio", "fans", "listeners", "picture_url")):
            panel.set_card_message("")
            return
        panel.set_artist_card(card)
        url = card.get("picture_url")
        if url:
            self.online_call(self.net.get_image, url,
                             on_done=lambda path: (self.current_song is not None and self.current_song.artist == artist
                                                   and panel.set_artist_image(path)))

    def _queue_changed(self):
        if not self.right_panel.isHidden() and self.right_panel.currentWidget() is self.queue_panel:
            user, upcoming = self.pq.upcoming(limit=QueuePanel.MAX_ROWS)
            self.queue_panel.refresh(self.current_song, user, upcoming, self.pq.source_name, list(self.pq.recent))

    def set_right_panel(self, name, save=True):
        """name: "" (hidden), "queue" or "nowplaying"."""
        widget = {"queue": self.queue_panel, "nowplaying": self.now_playing_panel}.get(name)
        if widget is None:
            self.right_panel.hide()
            name = ""
        else:
            self.right_panel.setCurrentWidget(widget)
            self.right_panel.show()
        self.user_data.right_panel = name
        self._update_mode_buttons()
        self._queue_changed()
        self.now_playing_panel.set_playing(self.is_playing)
        if save:
            self.schedule_save()

    MIN_MIDDLE = 420                      # the middle of the window is never squeezed narrower than this

    def _right_panel_room(self):
        """The widest the right panel may be in this window: what's left after Your Library and a readable middle."""
        lib = self.library_panel.width() if self.library_panel.isVisible() else 0
        return self.width() - lib - self.MIN_MIDDLE - 4 * theme.GAP

    def resizeEvent(self, e):
        super().resizeEvent(e)
        # A smaller window: the right panel gives way first, so the middle stays readable (like Spotify).
        rp = getattr(self, "right_panel", None)
        if rp is not None and rp.isVisible() and getattr(self, "right_handle", None) is not None:
            w = self.right_handle.clamp(rp.width())
            if w != rp.width():
                rp.setFixedWidth(w)

    def _right_panel_resized(self, width):
        self.user_data.right_panel_width = int(width)
        self.schedule_save(1500)

    def reset_settings(self, which="all"):
        """Settings → Reset appearance / Reset all settings (asks first). Playlists, music folders, downloads,
        podcasts and audiobooks are never touched."""
        from core.storage import default_settings
        from . import dialogs
        text = ("Zoom, Your Library's layout, the side panel and Canvas go back to how Sevbify starts."
                if which == "appearance" else
                "Every setting goes back to how Sevbify starts. Your playlists, music folders, downloads, "
                "podcasts and audiobooks are kept.")
        if not dialogs.confirm(self, "Reset settings?", text, "Reset"):
            return False
        values = default_settings(which)
        self.apply_settings(values)
        if "volume" in values:
            self.volume_slider.setValue(values["volume"])
        if hasattr(self, "library_panel"):
            self.library_panel.set_view_options(sort=values.get("library_sort"), view=values.get("library_view"),
                                                collapsed=values.get("library_collapsed"), emit=False)
        if "right_panel" in values:
            self.set_right_panel(values["right_panel"])
        self.save_now()
        self.open_settings()
        if values.get("zoom") == 100 and self._zoom_at_start != 100 and not self._zoom_live(100):
            self.show_restart_bar("Zoom 100%")
        self.show_status("Settings reset.", kind="info", timeout_ms=4000)
        return True

    def choose_canvas(self, song):
        """Use your own short looping video as this song's Canvas (Spotify's own loops can't be fetched
        without signing in to Spotify, so Sevbify never tries)."""
        from core import canvas as cv
        path, _ = QFileDialog.getOpenFileName(self, f"Canvas video for “{song.title}”", os.path.expanduser("~"),
                                              "Videos (*.mp4 *.webm *.mov *.m4v)")
        if not path:
            return
        try:
            cv.set_canvas(song, path, self.storage.data_dir)
        except (OSError, ValueError) as e:
            self.show_status(f"⚠ Couldn't use that video: {e}", 8000)
            return
        if not self.user_data.canvas_enabled:
            self.apply_settings({"canvas_enabled": True})
        if self.current_song is song:
            self._update_now_playing(song)
        self.show_status(f"Canvas set for “{song.title}”", kind="info", timeout_ms=4000)

    def remove_canvas_for(self, song):
        from core import canvas as cv
        if not cv.remove_canvas(song, self.storage.data_dir):
            self.show_status("That video is next to your music files; delete or rename it there.", kind="info",
                             timeout_ms=8000)
        if self.current_song is song:
            self._update_now_playing(song)

    def change_zoom(self, step):
        """Ctrl + / Ctrl - / Ctrl 0, like Spotify: the new size shows straight away and a small "110%" note pops
        up. If this computer's Qt can't change size while running, the bar at the bottom offers a restart."""
        from core.storage import ZOOM_LEVELS
        cur = getattr(self, "_zoom_after_restart", None) or self.user_data.zoom
        if step == 0:
            new = 100
        else:
            levels = list(ZOOM_LEVELS)
            i = levels.index(cur) if cur in levels else levels.index(100)
            new = levels[max(0, min(len(levels) - 1, i + step))]
        self.apply_settings({"zoom": new})
        if self._zoom_live(new):
            self._zoom_after_restart = None
            if getattr(self, "restart_bar", None) is not None:
                self.restart_bar.hide()
            self._show_zoom_note(new)
        else:
            self._zoom_after_restart = new
            self.show_restart_bar(f"Zoom {new}%")
        return new

    def _zoom_live(self, new):
        """Redraw every open Sevbify window at the new zoom now. False when that isn't possible here."""
        drawn = getattr(self, "_zoom_at_start", 100)
        if new == drawn:
            return True
        try:
            from . import live_zoom
            if not live_zoom.available():
                return False
            from PyQt6.QtWidgets import QApplication
            skip = (Qt.WindowType.Popup, Qt.WindowType.ToolTip)
            windows = [w for w in QApplication.topLevelWidgets()
                       if w.isVisible() and w.windowType() not in skip]
            if self in windows:                              # the main window first, the others on top of it
                windows.remove(self)
                windows.insert(0, self)
            if not live_zoom.apply(drawn, new, windows):
                return False
        except Exception as e:
            alog("error", f"Live zoom failed ({e}); offering a restart instead")
            return False
        self._zoom_at_start = new
        if getattr(self, "_thumb_bar", None) is not None:   # Windows gives the window a new taskbar button
            self._thumb_bar.hwnd = int(self.winId())
            self._thumb_bar.added = False
        return True

    def _show_zoom_note(self, percent):
        """Spotify's little zoom note in the middle of the window (fades after a moment)."""
        note = getattr(self, "_zoom_note", None)
        if note is None:
            note = self._zoom_note = QLabel(self)
            note.setAlignment(Qt.AlignmentFlag.AlignCenter)
            note.setStyleSheet("QLabel { background: rgba(40,40,40,0.95); color: white; border-radius: 8px;"
                               " font-size: 15px; font-weight: 700; padding: 10px 22px; }")
            note.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            self._zoom_note_timer = QTimer(self)
            self._zoom_note_timer.setSingleShot(True)
            self._zoom_note_timer.timeout.connect(note.hide)
        note.setText(f"{percent}%")
        note.adjustSize()
        note.move((self.width() - note.width()) // 2, (self.height() - note.height()) // 2)
        note.show()
        note.raise_()
        self._zoom_note_timer.start(1200)

    def show_restart_bar(self, text):
        """A small bar above the player with "Restart now" (zoom and a few settings apply after a restart)."""
        if getattr(self, "restart_bar", None) is None:
            self.restart_bar = QFrame()
            self.restart_bar.setObjectName("restartBar")
            self.restart_bar.setStyleSheet(f"#restartBar {{ background: {theme.ELEVATED}; border-radius: 8px; }}"
                                           " QLabel { color: white; font-size: 13px; }")
            h = QHBoxLayout(self.restart_bar)
            h.setContentsMargins(14, 6, 8, 6)
            self._restart_text = QLabel("")
            h.addWidget(self._restart_text, 1)
            go = QPushButton("Restart now")
            go.setStyleSheet(GREEN_BUTTON)
            go.setFixedHeight(32)
            go.setCursor(Qt.CursorShape.PointingHandCursor)
            go.clicked.connect(self.restart_app)
            later = QPushButton("Later")
            later.setStyleSheet(PILL_BUTTON)
            later.setFixedHeight(32)
            later.setCursor(Qt.CursorShape.PointingHandCursor)
            later.clicked.connect(lambda: self.restart_bar.hide())
            h.addWidget(later)
            h.addWidget(go)
            self.main_layout.insertWidget(self.main_layout.indexOf(self.player_bar), self.restart_bar)
        same = getattr(self, "_zoom_at_start", 100) == self.user_data.zoom
        self._restart_text.setText(f"{text}: restart Sevbify to see it." if not same else
                                   f"{text}: that's the size Sevbify is showing now.")
        self.restart_bar.show()

    def open_mini_player(self):
        """Spotify's Miniplayer: a small always-on-top window with the cover and controls."""
        from .player_views import MiniPlayer
        if self.mini_player is None:
            self.mini_player = MiniPlayer(self)
            geo = self.geometry()
            self.mini_player.move(geo.right() - 360, geo.bottom() - 440)
        self.mini_player.show()
        self.mini_player.raise_()
        self.showMinimized()

    def open_full_screen(self):
        """Spotify's Full screen view (Esc or the button in its corner to leave). Playback carries on."""
        from .player_views import FullScreenView
        if self.full_screen_view is None:
            self.full_screen_view = FullScreenView(self)
        # Full screen on the monitor Sevbify is on, and only that one (it spread onto the next monitor).
        fs = self.full_screen_view
        screen = self.screen()
        if screen is not None:
            fs.winId()                                   # make sure it has a native window to place
            if fs.windowHandle() is not None:
                fs.windowHandle().setScreen(screen)
            fs.setGeometry(screen.geometry())
        fs.showFullScreen()
        if screen is not None:
            fs.setGeometry(screen.geometry())
        self.full_screen_view.raise_()
        self.full_screen_view.activateWindow()

    def toggle_right_panel(self, name):
        showing = not self.right_panel.isHidden() and self.user_data.right_panel == name
        self.set_right_panel("" if showing else name)

    # ------------------------------------------------------------------
    # Online features
    # ------------------------------------------------------------------
    @property
    def online_enabled(self):
        return bool(self.user_data.online_enabled)

    def online_call(self, fn, *args, on_done=None, on_error=None, lane="default", priority=0):
        """Run an online request in the background; callbacks run on the UI thread.
        Does nothing (calls on_error with OnlineDisabled) when online features are off."""
        if lane == "default" and getattr(fn, "__name__", "") == "get_image":
            lane, priority = "images", 2_100_000_000          # a single picture (artist photo, card): first
        if not self.online_enabled:
            if on_error:
                on_error(OnlineDisabled("Online features are switched off in Settings."))
            return None

        def done(result):
            self._update_online_indicator()
            if on_done:
                on_done(result)

        def failed(err):
            self._update_online_indicator()
            alog("online", f"{getattr(fn, '__qualname__', fn)} failed: {err}")
            if not isinstance(err, OfflineError):
                print(f"Online error: {err}\n{getattr(err, '__traceback_text__', '')}")
            if on_error:
                on_error(err)

        return run_async(self, fn, *args, on_done=done, on_error=failed, lane=lane, priority=priority)

    # ------------------------------------------------------------------
    # "Not downloaded yet" slots + watching music folders
    # ------------------------------------------------------------------
    FRESH_FILE_SECONDS = 8   # a file this new may still be being written

    def _fill_pending_slots(self):
        """Replace online placeholders with your own files once they exist.
        Each song keeps its exact position (e.g. #18 stays #18). Returns titles filled."""
        import time as _time
        index = build_match_index(self.songs)
        filled, too_new = [], False

        def local_for(song):
            nonlocal too_new
            if not getattr(song, "is_remote", False):
                if song.exists or not song.artist or song.artist == "Unknown Artist":
                    return None
                # A song whose file was moved or deleted: the copy you downloaded again (or moved) takes its place.
                m = find_local_match(OnlineTrack(song.title, song.artist, album=song.album,
                                                 duration_ms=int(song.duration or 0)), self.songs, index)
                return m if m is not None and m.exists and m.key != song.key else None
            saved = self._downloaded_paths.get(song.track.key)
            if saved:
                # Downloaded by Sevbify: the file is complete, and its name/tags may use the official
                # spelling, so link it directly instead of matching by name.
                for s in self.songs:
                    if s.key == saved:
                        return s
            match = find_local_match(song.track, self.songs, index)
            if match is None:
                return None
            try:
                if _time.time() - os.path.getmtime(match.file_path) < self.FRESH_FILE_SECONDS:
                    too_new = True          # still downloading/copying: try again shortly
                    return None
            except OSError:
                return None
            return match

        for pl in self.playlists:
            changed = False
            for i, s in enumerate(pl.songs):
                m = local_for(s)
                if m is not None:
                    pl.songs[i] = m
                    filled.append(m.title)
                    changed = True
            if changed:
                pl.generate_cover()
        for seq in (self.pq.items, self.pq.original, self.pq.user_queue):
            for i, s in enumerate(seq):
                m = local_for(s)
                if m is not None:
                    seq[i] = m
        # Saved-for-later songs you now own leave the list (they're in your library).
        for genre in list(self.user_data.save_for_later):
            kept = []
            for d in self.user_data.save_for_later[genre]:
                m = find_local_match(OnlineTrack.from_dict(d), self.songs, index)
                if m is None:
                    kept.append(d)
                elif m.title not in filled:
                    filled.append(m.title)
            if kept:
                self.user_data.save_for_later[genre] = kept
            else:
                del self.user_data.save_for_later[genre]
        if too_new:
            QTimer.singleShot((self.FRESH_FILE_SECONDS + 4) * 1000, self.rescan_library)
        if filled and hasattr(self, "saved_page"):
            self.refresh_saved_page()
        return list(dict.fromkeys(filled))

    def _watch_music_folders(self):
        """Rescan automatically when files are added to a music folder."""
        if not hasattr(self, "_watcher"):
            self._watcher = QFileSystemWatcher(self)
            self._watch_timer = QTimer(self)
            self._watch_timer.setSingleShot(True)
            self._watch_timer.timeout.connect(self.rescan_library)
            self._watcher.directoryChanged.connect(lambda _p: self._watch_timer.start(3000))
        old = self._watcher.directories()
        if old:
            self._watcher.removePaths(old)
        dirs = []
        for root in self.active_music_folders():
            if not os.path.isdir(root):
                continue
            for d, subdirs, _files in os.walk(root):
                dirs.append(d)
                if len(dirs) >= 1500:     # plenty for normal libraries; avoids OS limits
                    break
            if len(dirs) >= 1500:
                break
        if dirs:
            self._watcher.addPaths(dirs)

    # ------------------------------------------------------------------
    # Downloading "not downloaded yet" songs (SEVBY engine, background)
    # ------------------------------------------------------------------
    DOWNLOAD_SUBFOLDER = "Sevbify downloads"

    def playlist_songs_to_download(self):
        """Not-downloaded songs in any playlist (each song once), in playlist order."""
        seen, out = set(), []
        for pl in self.playlists:
            for s in pl.songs:
                if getattr(s, "is_remote", False) and s.track.key not in seen:
                    seen.add(s.track.key)
                    out.append(s)
        return out

    def songs_to_download(self):
        """Everything waiting to be downloaded: playlist slots plus Saved for later (each song once)."""
        out = self.playlist_songs_to_download()
        seen = {s.track.key for s in out}
        for genre in sorted(self.user_data.save_for_later, key=str.casefold):
            for s in self.saved_songs(genre):
                if s.track.key not in seen:
                    seen.add(s.track.key)
                    out.append(s)
        return out

    def download_folder(self):
        """Where downloads go (songs are filed in Artist sub-folders inside it):
        1. the folder chosen in Settings, else
        2. a music folder that already is a "Sevbify downloads" folder (never nest a second one inside it), else
        3. "Sevbify downloads" inside the first music folder that exists, else
        4. ~/Music/Sevbify downloads, added to your music folders."""
        chosen = self.user_data.download_folder
        if chosen:
            os.makedirs(chosen, exist_ok=True)
            if not any(normalise_path(chosen).startswith(normalise_path(f)) for f in self.user_data.music_folders):
                self.add_music_folder(chosen)
            return chosen
        existing = [f for f in self.user_data.music_folders if os.path.isdir(f)]
        for f in existing:
            if os.path.basename(os.path.normpath(f)) == self.DOWNLOAD_SUBFOLDER:
                return f
        for f in existing:
            return os.path.join(f, self.DOWNLOAD_SUBFOLDER)
        folder = os.path.join(os.path.expanduser("~"), "Music", self.DOWNLOAD_SUBFOLDER)
        os.makedirs(folder, exist_ok=True)
        self.add_music_folder(folder)
        return folder

    def music_download_folder(self):
        """Songs go in "Music" inside the download folder, one folder per artist, next to "Podcasts" and
        "Audiobooks" (songs downloaded before stay where they are and still play)."""
        folder = os.path.join(self.download_folder(), "Music")
        os.makedirs(folder, exist_ok=True)
        return folder

    DOWNLOAD_NOTICE = (
        "To play full songs you don't have yet and to download them, Sevbify looks for each song on "
        "Bandcamp first, then on YouTube. Streams play straight away; downloads are saved as MP3s in:\n"
        "{folder}\n\n"
        "Only download music you have the right to download, for example songs you have bought or that "
        "the artist offers for free. Streaming or downloading YouTube audio outside YouTube's own player "
        "goes against YouTube's terms of service; you decide whether to use it. 30-second previews only "
        "play when you pick Preview from a song's menu.\n\n"
        "Sevbify is not affiliated with YouTube, Bandcamp, Apple, Spotify, Deezer or Sevby LLC (sevby.com).\n\n"
        "Continue?")

    def download_with_choice(self, songs, title="these songs"):
        """The playlist's Download button: download everything, or pick the songs first (Spotify-style card)."""
        pending = [s for s in songs if getattr(s, "is_remote", False)]
        seen, unique = set(), []
        for s in pending:                                  # the same song twice in a playlist downloads once
            key = (s.artist.casefold(), s.title.casefold())
            if key not in seen:
                seen.add(key)
                unique.append(s)
        if not unique:
            self.show_status("Every song here is already on your computer.", kind="info", timeout_ms=3000)
            return 0
        from . import dialogs
        chosen = dialogs.choose_downloads(self, title, unique)
        return self.download_songs(chosen) if chosen else 0

    def download_again(self, songs):
        """Songs whose downloaded file was moved or deleted: download them again (they fill their old place)."""
        from core.online.remote_song import RemoteSong
        again = [RemoteSong(OnlineTrack(s.title, s.artist, album="" if s.album == "Unknown Album" else s.album,
                                        duration_ms=int(s.duration or 0)))
                 for s in songs if not getattr(s, "is_remote", False) and not s.exists
                 and s.artist and s.artist != "Unknown Artist"]
        return self.download_songs(again) if again else 0

    def download_songs(self, songs):
        """Queue the not-downloaded songs among `songs` for download. Returns how many were queued."""
        tracks = [s.track for s in songs if getattr(s, "is_remote", False)]
        if not tracks:
            self.show_status("Those songs are already on your computer.", kind="info", timeout_ms=3000)
            return 0
        folder = self.music_download_folder()
        if not self._accept_online_notice():
            return 0
        added = self.downloads.request(tracks, folder, self.user_data.download_source)
        if added:
            self.show_status(f"⬇ Downloading {added} song{'s' if added != 1 else ''} in the background…",
                             kind="info", timeout_ms=4000)
        else:
            self.show_status("Already downloading.", kind="info", timeout_ms=3000)
        return added

    def _schedule_playlist_files(self, delay_ms=2000):
        self._playlist_files_timer.start(delay_ms)

    def write_playlist_files(self):
        """Keep <download folder>/Playlists/*.m3u8 in step with your playlists (Settings can turn it off).
        Only when the download folder already exists: nothing is created just for this."""
        if not self.user_data.playlist_files:
            return []
        try:
            folder = self.user_data.download_folder or next(
                (os.path.join(f, self.DOWNLOAD_SUBFOLDER) if os.path.basename(os.path.normpath(f)) != self.DOWNLOAD_SUBFOLDER
                 else f for f in self.user_data.music_folders if os.path.isdir(f)), "")
            if not folder or not os.path.isdir(folder):
                return []
            return playlist_files.write_playlist_files(folder, self.playlists)
        except OSError as e:
            print(f"Could not write playlist files: {e}")
            return []

    def _on_song_downloaded(self, key, path, title):
        if path:
            self._downloaded_paths[key] = normalise_path(path)
            if self.user_data.canvas_keep_downloads:
                # Its Canvas clip (if one was made) goes next to it, so it loops offline too.
                from core import canvas_loops
                for s in [self.current_song] + [x for pl in self.playlists for x in pl.songs]:
                    t = getattr(s, "track", None)
                    if t is not None and getattr(t, "key", None) == key:
                        try:
                            canvas_loops.keep_with_download(
                                canvas_loops.cached(self.storage.data_dir, s.artist, s.title), path)
                        except OSError:
                            pass
                        break
        self._download_rescan.start(400)

    def _on_downloads_finished(self, result):
        ok, failed = result["ok"], result["failed"]
        if result["stopped"]:
            text = f"Downloads stopped · {ok} finished"
        else:
            text = f"⬇ Downloads finished · {ok} downloaded"
        if failed:
            text += f" · {len(failed)} failed (click the ⬇ button at the top to retry)"
        self.show_status(text, kind="error" if failed else "info", timeout_ms=10000)
        self._refresh_download_views()

    def _refresh_download_views(self):
        if theme.user_is_busy():
            # A mouse button is held or a menu is open: refreshing now would rebuild the rows under it.
            self._downloads_refresh.start(300)
            return
        d = self.downloads
        if d.is_busy():
            tip = (d.step_text or "Downloading") + "\nClick for Pause, Stop and the list of songs."
            self.top_bar.set_downloads(d.summary(), tip)
        elif d.stopped_count():
            n = d.stopped_count()
            self.top_bar.set_downloads(f"⬇ {n} stopped", "Click to resume", failed=False)
        elif d.failed_count():
            n = d.failed_count()
            self.top_bar.set_downloads(f"⬇ {n} failed", "Click to retry the songs that failed", failed=True)
        else:
            self.top_bar.set_downloads("")
        if self.open_playlist is not None:
            self._update_playlist_download_button()
            self._show_playlist_songs()
        for table in (self.web_table, self.radio_table):
            if table.rowCount():
                table.set_songs(table.songs_in_view())
                table.set_current(self.current_song)
        if self.stack.currentWidget() is self.saved_page and not self._update_saved_tables():
            self.refresh_saved_page()

    def _update_saved_tables(self):
        """Refresh the To download lists in place when the same songs are still listed (only their state
        changed). Returns False when the page needs rebuilding."""
        tables = getattr(self, "_saved_tables", None)
        if not tables:
            return False
        genres = sorted(self.user_data.save_for_later, key=str.casefold)
        if genres != getattr(self, "_saved_genres", None):
            return False
        new_lists = [getter() for _table, getter in tables]
        for (table, _g), songs in zip(tables, new_lists):
            if [s.key for s in songs] != [s.key for s in table.songs_in_view() if s is not None]:
                return False
        for (table, _g), songs in zip(tables, new_lists):
            table.set_songs(songs)
            table.set_current(self.current_song)
        return True

    def _update_playlist_download_button(self):
        pl = self.open_playlist
        waiting = [s for s in (pl.songs if pl else []) if getattr(s, "is_remote", False)
                   and self.downloads.state(s.track.key)[0] not in ("queued", "downloading")]
        pl = self.open_playlist
        all_here = bool(pl and pl.songs) and not waiting and not any(getattr(x, "is_remote", False) for x in pl.songs)
        self.pl_download_btn.setIcon(icons.downloaded(theme.GREEN, 30) if all_here else icons.download(theme.SUBDUED, 30))
        self.pl_download_btn.setToolTip(f"Download {len(waiting)} song{'s' if len(waiting) != 1 else ''}" if waiting
                                        else ("Downloaded: every song is on your computer" if all_here else
                                              "Downloading…" if pl and pl.songs else "Nothing to download"))
        self.pl_download_btn.setEnabled(bool(waiting))
        self.pl_download_btn.setVisible(bool(pl and pl.songs))
        self.pl_download_btn.setProperty("waiting", len(waiting))

    def build_downloads_menu(self):
        """The download pill's menu: what's happening, Pause / Resume / Stop all, and each song with its own
        Cancel / Retry. Downloads keep running in the background while you use the rest of Sevbify."""
        menu = self._new_menu()
        d = self.downloads
        if d.is_busy():
            info = menu.addAction(d.summary())
            info.setEnabled(False)
            if d.step_text:
                step = menu.addAction(d.step_text)
                step.setEnabled(False)
            menu.addSeparator()
            if d.paused:
                menu.addAction("▶  Resume downloads").triggered.connect(d.resume)
            else:
                menu.addAction("❚❚  Pause after this song").triggered.connect(d.pause)
            menu.addAction("■  Stop all downloads").triggered.connect(d.stop)
        if d.stopped_count():
            menu.addAction(f"▶  Resume {d.stopped_count()} stopped").triggered.connect(d.resume)
        if d.failed_count():
            menu.addAction(f"↻  Retry {d.failed_count()} failed").triggered.connect(
                lambda: d.retry_failed(self.music_download_folder(), self.user_data.download_source))
        items = d.items()
        if items:
            menu.addSeparator()
            labels = {"queued": "Waiting", "downloading": "Downloading…", "failed": "Failed", "stopped": "Stopped"}
            for key, state, title, artist, note in items[:15]:
                sub = menu.addMenu(f"{labels.get(state, state)}  ·  {title} — {artist}")
                sub.setStyleSheet(MENU_STYLE)
                if state in ("queued", "downloading"):
                    sub.addAction("✕  Cancel this download").triggered.connect(lambda _=False, k=key: d.cancel(k))
                else:
                    sub.addAction("↻  Try again").triggered.connect(lambda _=False, k=key: d.retry(k))
                    sub.addAction("✕  Remove from the list").triggered.connect(lambda _=False, k=key: d.cancel(k))
                if note and state == "failed":
                    why = sub.addAction(f"Why: {note}")
                    why.setEnabled(False)
            if len(items) > 15:
                more = menu.addAction(f"… and {len(items) - 15} more")
                more.setEnabled(False)
        menu.addSeparator()
        menu.addAction("📂  Open download folder").triggered.connect(
            lambda: QDesktopServices.openUrl(QUrl.fromLocalFile(self.download_folder())))
        return menu

    def _show_downloads_menu(self):
        btn = self.top_bar.downloads_btn
        self.build_downloads_menu().exec(btn.mapToGlobal(btn.rect().bottomLeft()))

    # ------------------------------------------------------------------
    # Go to Radio
    # ------------------------------------------------------------------
    def start_radio(self, seed, autoplay=False):
        """Build a radio station from a song (online) and continue playing from it."""
        if not self.online_enabled:
            self.show_status("⚠ Radio needs Online features (Settings).")
            return
        name = f"{seed.title} Radio"
        self.show_status(f"Starting {name}…", kind="info", timeout_ms=15000)

        def done(tracks):
            tracks = self._allowed(tracks)
            if not tracks:
                self.show_status(f"⚠ Couldn't find songs similar to \"{seed.title}\".")
                return
            items = self.radio_items(tracks)
            playing_seed = self.current_song is not None and self.current_song == seed and self.is_playing
            radio_songs = self._mix_in_your_songs([seed] + [s for s in items if s != seed], seed)
            if autoplay:
                # The queue ended: carry on with the radio's next song, without changing the page.
                start = radio_songs[1] if len(radio_songs) > 1 else seed
                self.pq.set_context(radio_songs, start, name)
                self._radio_name, self._radio_songs, self._radio_seed = name, radio_songs, seed
                self._consecutive_failures = 0
                self._start_current()
                self.show_status(f"Autoplay: {name}", kind="info", timeout_ms=4000)
                return
            self.pq.set_context(radio_songs, seed, name)
            self.show_radio_page(name, radio_songs, seed)
            if playing_seed:
                self._queue_changed()
            else:
                self._consecutive_failures = 0
                self._start_current()
            local = sum(1 for s in items if not getattr(s, "is_remote", False))
            self.show_status(f"{name}: {len(items)} songs ({local} from your library, others "
                             "streamed in full)",
                             kind="info", timeout_ms=6000)
            if self.user_data.right_panel == "":
                self.set_right_panel("queue")
            self.fetch_covers(items)

        def failed(err):
            if isinstance(err, OfflineError):
                self.show_status("⚠ You're offline, so Radio can't find new songs right now.")
            else:
                self.show_status(f"⚠ Radio couldn't start: {err}")

        self.online_call(lambda: self.online.radio(seed.artist, seed.title, limit=self.RADIO_START_SONGS),
                         on_done=done, on_error=failed)

    # --- Radio page: makes it obvious you're listening to a radio ---------------------------------------------
    def setup_radio_page(self):
        lay = QVBoxLayout(self.radio_page)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self._radio_header_box = QVBoxLayout()
        self._radio_header_box.setContentsMargins(0, 0, 0, 0)
        lay.addLayout(self._radio_header_box)
        self.radio_table = TrackTable(sortable=False)
        self.radio_table.mark_pending = True
        self.radio_table.play_requested.connect(
            lambda s, view: self.play_song(s, queue=self._radio_songs, source=self._radio_name))
        self.radio_table.context_requested.connect(
            lambda s, row, pos: self._show_song_menu(s, pos, queue=self._radio_songs, source=self._radio_name))
        wrap = QWidget()
        wl = QVBoxLayout(wrap)
        wl.setContentsMargins(16, 0, 16, 8)
        wl.addWidget(self.radio_table)
        lay.addWidget(wrap, 1)
        self._radio_songs, self._radio_name, self._radio_seed = [], "", None

    def show_radio_page(self, name=None, songs=None, seed=None):
        """Show a radio (the last one when called without arguments, e.g. from Back/Forward)."""
        if name is not None:
            self._radio_name, self._radio_songs, self._radio_seed = name, list(songs), seed
        if not self._radio_songs:
            self.show_home()
            return
        while self._radio_header_box.count():
            item = self._radio_header_box.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        seed = self._radio_seed or self._radio_songs[0]
        cover = load_pixmap(seed.album_cover_path)
        colour = dominant_colour(cover)
        top = QColor.fromHsv(colour.hsvHue(), min(255, colour.hsvSaturation() + 40), min(210, colour.value() + 60))
        songs = self._radio_songs
        header, meta = self._gradient_header(
            cover, "Song radio", self._radio_name, top.name(),
            lambda: self.play_song(songs[0], queue=songs, source=self._radio_name),
            extra_buttons=[("Save as playlist", lambda: self.save_songs_as_playlist(self._radio_name, songs), False),
                           ("⬇ Download", lambda: self.download_with_choice(songs, self._radio_name), False)])
        artists = list(dict.fromkeys(s.artist for s in songs if s.artist and s.artist != seed.artist))
        with_text = ("With " + ", ".join(artists[:3]) + (" and more" if len(artists) > 3 else "")) if artists else ""
        pending = sum(1 for s in songs if getattr(s, "is_remote", False))
        parts = [p for p in (with_text, f"{len(songs)} songs",
                             f"⬇ {pending} not downloaded yet" if pending else "") if p]
        meta.setText("  •  ".join(parts))
        self._radio_header_box.addWidget(header)
        self.radio_table.set_songs(songs)
        self.radio_table.set_current(self.current_song)
        self.fetch_covers(songs, limit=len(songs))
        self.stack.setCurrentWidget(self.radio_page)
        self._set_nav("radio")

    def save_songs_as_playlist(self, base, songs):
        """Keep a list of songs (a Radio) as a normal playlist; songs you don't have stay ⬇ slots."""
        songs = list(songs)
        if not songs:
            return None
        base = base or "New playlist"
        name, n = base, 2
        while self._name_taken(name):
            name, n = f"{base} {n}", n + 1
        pl = self.create_playlist(name, songs)
        if pl is not None:
            pending = sum(1 for s in songs if getattr(s, "is_remote", False))
            self.show_status(f"Saved “{pl.name}”" + (f" · {pending} to download" if pending else ""),
                             kind="info", timeout_ms=5000)
        return pl

    def _allowed(self, tracks):
        """Settings → Allow explicit content off: leave out online songs marked explicit. Hidden songs and artists
        (core/hidden.py) are always left out of radio and mixes."""
        tracks = self.hidden.keep(tracks) if getattr(self, "hidden", None) else list(tracks)
        if self.user_data.explicit_ok:
            return list(tracks)
        return [t for t in tracks if not getattr(t, "explicit", False)]

    # --- Exclude from your taste profile (like Spotify): left out of Made for you and Wrapped -------------------
    def taste_listens(self):
        from core.hidden import song_key
        excluded = set(self.user_data.taste_excluded)
        return [list(x) for x in self.user_data.listens if song_key(x[0], x[1]) not in excluded]

    def is_taste_excluded(self, song):
        from core.hidden import song_key
        return song_key(song.artist, song.title) in set(self.user_data.taste_excluded)

    def set_taste_excluded(self, song, on=True):
        from core.hidden import song_key
        key = song_key(song.artist, song.title)
        ex = [k for k in self.user_data.taste_excluded if k != key]
        if on:
            ex.append(key)
        self.user_data.taste_excluded = ex[-2000:]
        self._mfy = None                                 # mixes are worked out again without it
        self.save_now()
        self.show_status(f"“{song.title}” won't shape your mixes or Wrapped" if on
                         else f"“{song.title}” counts towards your mixes again", kind="info", timeout_ms=5000)

    # --- Hide song / Don't play this artist ---------------------------------------------------------------
    def hide_song(self, song, on=True):
        self.hidden.hide_song(song.artist, song.title, on)
        self._after_hide(f"Hidden “{song.title}”" if on else f"“{song.title}” will play again", on)

    def hide_artist(self, artist, on=True):
        self.hidden.hide_artist(artist, on)
        self._after_hide(f"Won't play {artist}" if on else f"{artist} will play again", on)

    def _after_hide(self, text, on):
        self.save_now()
        for t in self.findChildren(TrackTable):
            t._apply_highlight()
        if self.stack.currentWidget() is self.settings_page:
            self.open_settings()
        if on and not self.user_data.hide_note_seen:
            from .dialogs import info_with_never_again
            if info_with_never_again(self, "Hidden",
                                     "It won't play by itself any more: playlists, albums, radio and mixes skip it. "
                                     "You can still play it by picking it yourself.\n\nChanged your mind? "
                                     "Settings → Hidden songs and artists lists everything you've hidden, with a "
                                     "switch to bring each one back."):
                self.user_data.hide_note_seen = True
                self.save_now()
        self.show_status(text + (" · Undo in Settings → Hidden songs and artists" if on else ""), kind="info",
                         timeout_ms=6000)

    def set_hidden(self, kind, key, on):
        """Settings: switch one hidden song or artist on/off (or remove it with on=None)."""
        for e in (self.user_data.hidden_songs if kind == "song" else self.user_data.hidden_artists):
            if e["key"] == key:
                if on is None:
                    self.hidden.remove(kind, key)
                elif kind == "song":
                    self.hidden.hide_song(e["artist"], e["title"], on)
                else:
                    self.hidden.hide_artist(e["artist"], on)
                break
        self.save_now()
        for t in self.findChildren(TrackTable):
            t._apply_highlight()

    def save_queue_as_playlist(self):
        """Keep the current Radio (or any queue source) as a normal playlist. Songs you don't have yet
        stay as "not downloaded" slots and show up under To download."""
        return self.save_songs_as_playlist(self.pq.source_name, self.pq.original)

    def _mix_in_your_songs(self, radio_songs, seed, rng=None):
        """Like Spotify, sprinkle in songs you already have by the radio's artists (about 1 in 8, never
        two together, never in the first few)."""
        import random
        rng = rng or random.Random()
        artists = {s.artist.casefold() for s in radio_songs if s.artist}
        present = {s.key for s in radio_songs}
        yours = [s for s in self.songs if s.exists and s.artist and s.artist.casefold() in artists
                 and s.key not in present and s != seed]
        if not yours:
            return radio_songs
        rng.shuffle(yours)
        yours = yours[:max(2, len(radio_songs) // 8)]
        out = list(radio_songs)
        pos = 4
        for song in yours:
            out.insert(min(pos, len(out)), song)
            pos += rng.randint(5, 8)
        return out

    def radio_items(self, tracks):
        """Turn online tracks into queue items: your own file if you have the song,
        otherwise an online (preview) song."""
        index = build_match_index(self.songs)
        out = []
        for t in tracks:
            local = find_local_match(t, self.songs, index)
            if local is not None:
                out.append(local)
            elif t.stream_url or t.preview_url or (t.source in ("soundcloud", "apple") and (t.page_url or t.title)):
                out.append(RemoteSong(t))
            # else: nothing we're allowed to play here, so leave it out
        return out

    def fetch_covers(self, songs, limit=40):
        """Download cover art for online songs in the background, then refresh views."""
        pending = [s for s in songs if getattr(s, "is_remote", False) and s.track.cover_url
                   and s.album_cover_path == PLACEHOLDER_IMAGE][:limit]
        # Covers have their own threads; the page you opened last goes first, top of the list first.
        self._cover_batch = getattr(self, "_cover_batch", 0) + 1
        base = min(self._cover_batch * 1000, 2_000_000_000)
        for i, s in enumerate(pending):
            def done(path, song=s):
                if path:
                    song.album_cover_path = path
                    self._schedule_view_refresh()
            self.online_call(self.net.get_image, s.track.cover_url, on_done=done, lane="images",
                             priority=base - i)

    def _ensure_playlist_covers(self, playlists):
        """Spotify-style pictures for playlists without one: the first 4 different albums' covers. Covers of songs
        you haven't downloaded come from the cache, or are fetched (then the picture is made again)."""
        from core.playlist_cover import choose
        fetch = []
        for pl in playlists:
            if pl is None or pl.custom_cover:
                continue
            wanted = set(choose(pl.songs))
            for s in pl.songs:
                if not getattr(s, "is_remote", False) or s.album_cover_path != PLACEHOLDER_IMAGE:
                    continue
                url = s.track.cover_url
                if not url or url not in wanted:
                    continue
                cached = self.net.cached_image(url)
                if cached:
                    s.album_cover_path = cached
                else:
                    fetch.append(s)
            pl.generate_cover()
        if fetch and self.online_enabled:
            self.fetch_covers(fetch, limit=16)

    def _refresh_playlist_covers(self):
        changed = False
        for pl in self.playlists:
            if pl.custom_cover:
                continue
            old = pl.cover_path
            pl.generate_cover()
            changed = changed or pl.cover_path != old
        if changed:
            self.display_playlists()
            self._refresh_library_panel()

    def _schedule_view_refresh(self):
        if not hasattr(self, "_view_refresh_timer"):
            self._view_refresh_timer = QTimer(self)
            self._view_refresh_timer.setSingleShot(True)
            self._view_refresh_timer.timeout.connect(self._refresh_online_views)
        self._view_refresh_timer.start(250)

    def _refresh_online_views(self):
        self._refresh_playlist_covers()
        self._queue_changed()
        self.web_table.refresh_artwork()
        self.pl_table.refresh_artwork()
        self.radio_table.refresh_artwork()
        self.sc_table.refresh_artwork()
        if hasattr(self, "collection_table"):                  # Made for you, albums and other song lists
            self.collection_table.refresh_artwork()
        from .shows_controller import _gone
        for t in getattr(self, "_live_song_tables", []):          # artist / genre pages' song lists
            if not _gone(t):
                t.refresh_artwork()
        top = getattr(self, "_top_song", None)
        if top is not None and hasattr(self, "top_songs"):   # the Top result card and its four songs (search)
            from .library_panel import rounded
            self.top_art.setPixmap(rounded(load_pixmap(top.album_cover_path), 92, 4))
            self.top_songs.refresh_artwork()
        if self.current_song is not None and getattr(self.current_song, "is_remote", False):
            self.set_album_cover(self.current_song.album_cover_path)
            self.now_playing_panel.artwork.set_pixmap(load_pixmap(self.current_song.album_cover_path))

    def set_online(self, on):
        """Online / Offline (the button at the top right, File → Offline mode, Settings → Online features).
        Offline means Sevbify contacts nothing at all; your own music and downloaded episodes still play."""
        on = bool(on)
        if on == self.online_enabled:
            self._update_online_indicator()
            return
        if not on and self.downloads.is_busy():
            self.downloads.stop()
        self.apply_settings({"online_enabled": on})
        if self.stack.currentWidget() is self.settings_page:
            self.open_settings()
        self.show_status("Online: search, radio, podcasts and downloads are back." if on else
                         "Offline: Sevbify contacts nothing now. Your own music and downloads still play. "
                         "A song already streaming plays to its end.", kind="info", timeout_ms=6000)

    def _update_online_indicator(self):
        now = self._is_connected()                       # Search's Browse page follows the connection both ways
        if getattr(self, "_was_connected", now) != now and hasattr(self, "search_input"):
            self._was_connected = now
            try:
                self.refresh_browse()
            except Exception:
                pass
        self._was_connected = now
        if not self.online_enabled:
            state = "disabled"
        elif self.net.online is False:
            state = "offline"
        else:
            state = "online"
        self.top_bar.set_online_state(state)

    def open_settings(self):
        """Settings as a page in the middle, like Spotify."""
        from core.version import app_version
        from core import shortcuts
        from core.startup_settings import can_start_at_login
        from core import updates
        from core import servers as _servers
        info = dict(version=app_version(), private_session=self.private_session,
                    servers=[_servers.public(s) for s in self.music_servers()],
                    phones=self.phone_link.phones() if getattr(self, "phone_link", None) else [],
                    phones_available=bool(getattr(self, "phone_link", None) and self.phone_link.available()),
                    ytdlp=updates.ytdlp_version(), ytdlp_age=updates.ytdlp_age_days(),
                    app_update=getattr(self, "_app_update_text", ""),
                    hidden=self.hidden.entries(),
                    canvas_cache_mb=__import__("core.canvas_loops", fromlist=["x"]).size_mb(self.storage.data_dir),
                    has_previous=__import__("core.app_update", fromlist=["x"]).can_install()
                    and __import__("core.app_update", fromlist=["x"]).has_previous(),
                    download_folder=self.user_data.download_folder or self._download_folder_preview(),
                    can_start_at_login=can_start_at_login(), can_make_shortcuts=shortcuts.can_create(),
                    portable=__import__("core.portable", fromlist=["x"]).is_portable(self.storage.data_dir),
                    data_folder=self.storage.data_dir,
                    old_data_folder=__import__("core.portable", fromlist=["x"]).previous_dir(),
                    old_data_removable=__import__("core.portable", fromlist=["x"]).can_remove_previous(
                        self.storage.data_dir))
        self.settings_page.build(self.user_data, info)
        self.stack.setCurrentWidget(self.settings_page)
        self._set_nav("settings")
        self._refresh_storage_sizes()

    # --- Updates (Sevbify and yt-dlp) ----------------------------------------------------------------------
    def check_for_updates(self, manual=False):
        """Ask GitHub for a newer Sevbify and yt-dlp. manual=False: the once-a-day check at start-up."""
        from core import updates
        if not self.online_enabled:
            if manual:
                self.settings_page.set_update_status(app="Turn on Online features to check for updates.")
            return
        self.user_data.last_update_check = time.time()
        self.schedule_save()
        if manual:
            self.settings_page.set_update_status(app="Checking…")

        def got_app(r):
            if r["newer"]:
                text = f"Sevbify {r['latest']} is available."
                # Asked once per new version (or whenever you press Check for updates).
                if manual or self.user_data.update_asked != r["latest"]:
                    self.user_data.update_asked = r["latest"]
                    self.schedule_save()
                    QTimer.singleShot(0, lambda: self.offer_update(r))
            else:
                text = r["message"]
            self._app_update_text = text
            if manual or r["newer"]:
                self.settings_page.set_update_status(app=text)
        # "Check for updates" asks GitHub again (the daily check may use the answer from the last 6 hours).
        self.online_call(lambda: updates.check_app(self.net, fresh=manual), on_done=got_app,
                         on_error=lambda e: manual and self.settings_page.set_update_status(app=f"Couldn't check ({e})."))

        def got_ytdlp(r):
            if r["newer"]:
                self.settings_page.set_update_status(
                    ytdlp=f"yt-dlp {r['latest']} is available (you have {r['current']}). Click Update yt-dlp.")
                if not manual:
                    self.show_status("A newer yt-dlp is out: update it in Settings if songs stop working.",
                                     kind="info", timeout_ms=12000)
            elif manual:
                self.settings_page.set_update_status(ytdlp=f"yt-dlp {r['current']} is up to date."
                                                     if r["latest"] else "Couldn't reach GitHub to check yt-dlp.")
        self.online_call(updates.check_ytdlp, on_done=got_ytdlp)

    def offer_update(self, r):
        """"Sevbify X is out": Download (then restart) / Later. Running from source: open the release page."""
        from core import app_update
        if getattr(self, "_shut_down", False) or getattr(self, "_update_busy", False):
            return
        box = QMessageBox(self)
        box.setWindowTitle("Update Sevbify")
        box.setText(f"Sevbify {r['latest']} is available (you have {r['current']}).")
        # Installed in place only when GitHub gave the file's checksum and Sevbify's folder is clearly its own
        # (never a folder that also holds other things); otherwise the release page is opened instead.
        can = (app_update.can_install() and bool(r.get("url")) and bool(r.get("sha256"))
               and app_update.looks_like_sevbify(app_update.install_target(), exe_name=os.path.basename(sys.executable)))
        box.setInformativeText("It downloads in the background, then Sevbify restarts to finish. Your playlists, "
                               "settings and music stay as they are." if can else
                               "Open the release page to download it.")
        go = box.addButton("Download" if can else "Open the release page", QMessageBox.ButtonRole.AcceptRole)
        box.addButton("Later", QMessageBox.ButtonRole.RejectRole)
        box.exec()
        if box.clickedButton() is not go:
            return
        if not can:
            from . import open_web
            open_web(r.get("page") if str(r.get("page", "")).startswith("https://github.com/Obamna1234/Sevbify/")
                     else "https://github.com/Obamna1234/Sevbify/releases")
            return
        self._update_busy = True
        self.show_status(f"Downloading Sevbify {r['latest']}…", kind="info", timeout_ms=600000)
        self.settings_page.set_update_status(app=f"Downloading Sevbify {r['latest']}…")

        def ready(new_app):
            self._update_busy = False
            self._pending_update = new_app
            self.settings_page.set_update_status(app=f"Sevbify {r['latest']} is ready: it's installed when you restart.")
            self.show_status(f"Sevbify {r['latest']} is ready", kind="info", timeout_ms=8000)
            ask = QMessageBox.question(self, "Update Sevbify",
                                       f"Sevbify {r['latest']} is downloaded. Restart now to finish?\n\n"
                                       "(Later: it's put in place when you close Sevbify.)")
            if ask == QMessageBox.StandardButton.Yes:
                self.install_update_and_quit(reopen=True)

        def failed(err):
            self._update_busy = False
            self.settings_page.set_update_status(app=f"The update couldn't be downloaded ({err}).")
            self.show_status(f"⚠ The update couldn't be downloaded: {err}", timeout_ms=10000)
        self.online_call(app_update.prepare, r["url"], self.storage.data_dir, r.get("sha256", ""), r.get("size", 0),
                         on_done=ready, on_error=failed)

    def install_update_and_quit(self, reopen=True):
        """Hand over to the updater script (it waits for Sevbify to close, swaps the app, reopens it) and quit."""
        from core import app_update
        new_app = getattr(self, "_pending_update", None)
        if not new_app or not os.path.exists(new_app):
            return False
        try:
            target = app_update.install_target()
            if not app_update.looks_like_sevbify(target, exe_name=os.path.basename(sys.executable)):
                raise app_update.UpdateError("Sevbify's folder holds other files too, so it wasn't replaced")
            cmd = app_update.restart_command(new_app, target, os.getpid(), os.path.join(self.storage.data_dir, "update"),
                                             exe_name=os.path.basename(sys.executable), reopen=reopen)
            app_update.launch_detached(cmd)
        except Exception as e:
            self.show_status(f"⚠ Couldn't install the update: {e}", timeout_ms=10000)
            return False
        self._pending_update = None
        if reopen:
            self._quitting = True
            self.close()
            QApplication.quit()
        return True

    def clear_canvas_storage(self):
        from core import canvas_loops
        canvas_loops.clear(self.storage.data_dir)
        self.show_status("Canvas storage cleared", kind="info")
        if self.stack.currentWidget() is self.settings_page:
            self.open_settings()

    def go_back_to_previous_version(self):
        """Settings → Go back to the previous version (kept by the updater next to the app)."""
        from core import app_update
        from .dialogs import confirm
        if not (app_update.can_install() and app_update.has_previous()):
            self.show_status("There's no previous version on this computer.")
            return False
        if not confirm(self, "Go back to the previous version?",
                       "Sevbify closes, switches to the version you had before the last update, and opens again. "
                       "Your library and settings stay as they are. This version is kept, so you can switch back.",
                       ok_text="Go back", safe_default=True):
            return False
        try:
            cmd = app_update.rollback_command(os.getpid(), os.path.join(self.storage.data_dir, "update"),
                                              exe_name=os.path.basename(sys.executable))
            app_update.launch_detached(cmd)
        except Exception as e:
            self.show_status(f"⚠ Couldn't go back: {e}", timeout_ms=10000)
            return False
        self._quitting = True
        self.close()
        QApplication.quit()
        return True

    def _auto_update_check(self):
        if self.user_data.auto_update_check and time.time() - (self.user_data.last_update_check or 0) > 86400:
            self.check_for_updates(manual=False)
            self._auto_update_ytdlp()

    def _auto_update_ytdlp(self):
        """YouTube changes all the time and an old yt-dlp is the usual reason streaming or downloads stop: when
        it's more than a week old, fetch the newest official one in the background (checksum-checked)."""
        from core import updates
        if not self.online_enabled:
            return
        try:
            age = updates.ytdlp_age_days()
        except Exception:
            age = None
        if age is None or age <= 7:
            return

        def done(result):
            if result and result[0]:
                self.show_status("yt-dlp was updated in the background; it's used from the next start.",
                                 kind="info", timeout_ms=8000)
        self.online_call(updates.update_ytdlp, on_done=done, on_error=lambda _e: None)

    def update_ytdlp(self):
        from core import updates
        if not self.online_enabled:
            self.settings_page.set_update_status(ytdlp="Turn on Online features to update yt-dlp.")
            return
        self.settings_page.set_update_status(ytdlp="Downloading the newest yt-dlp…")
        self.online_call(updates.update_ytdlp,
                         on_done=lambda r: self.settings_page.set_update_status(ytdlp=r[1]),
                         on_error=lambda e: self.settings_page.set_update_status(ytdlp=f"Couldn't update ({e})."))

    def _download_folder_preview(self):
        """Where downloads would go, without creating anything."""
        for f in self.user_data.music_folders:
            if os.path.isdir(f):
                return f if os.path.basename(os.path.normpath(f)) == self.DOWNLOAD_SUBFOLDER \
                    else os.path.join(f, self.DOWNLOAD_SUBFOLDER)
        return os.path.join(os.path.expanduser("~"), "Music", self.DOWNLOAD_SUBFOLDER)

    def _refresh_storage_sizes(self):
        def size_of(path):
            total = 0
            for root, _dirs, files in os.walk(path):
                for f in files:
                    try:
                        total += os.path.getsize(os.path.join(root, f))
                    except OSError:
                        pass
            return total

        def nice(n):
            return f"{n / 1048576:.0f} MB" if n >= 1048576 else f"{n / 1024:.0f} KB"

        def work():
            return (nice(size_of(self.user_data.download_folder or self._download_folder_preview())),
                    nice(size_of(os.path.join(self.storage.data_dir, "cache"))))
        run_async(self, work, on_done=lambda r: self.settings_page.set_sizes(*r))

    def _make_shortcuts(self):
        from core import shortcuts
        ok, msg = shortcuts.create_windows_shortcuts()
        self.show_status(msg, kind="info" if ok else "error", timeout_ms=6000)

    def save_problem_report(self, path=None):
        """Help → Save a problem report…: the activity log + error log in one file, to send when something's wrong."""
        from core import activity_log as _al
        if path is None:
            start = os.path.join(os.path.expanduser("~"), "Desktop" if os.path.isdir(
                os.path.join(os.path.expanduser("~"), "Desktop")) else "", f"Sevbify report {time.strftime('%Y-%m-%d %H%M')}.txt")
            path, _ = QFileDialog.getSaveFileName(self, "Save a problem report", start, "Text (*.txt)")
            if not path:
                return None
        _al.report(path)
        self.show_status(f"Saved {os.path.basename(path)}. Send that file along with what went wrong.",
                         kind="info", timeout_ms=8000)
        return path

    def change_data_folder(self):
        """Settings → Data folder → Change…: copy everything to a folder you choose (checked file by file) and use it
        from the next start. Nothing is moved or deleted; the old copy stays until "Remove old copy"."""
        from PyQt6.QtWidgets import QFileDialog
        from core import portable
        folder = QFileDialog.getExistingDirectory(self, "Choose where Sevbify keeps your data", self.storage.data_dir)
        if not folder:
            return False
        use_existing = False
        folder = portable.target_for(folder)     # a folder with your own files in it: a "Sevbify data" folder inside
        if portable.has_data(folder):
            box = QMessageBox(self)
            box.setWindowTitle("Sevbify")
            box.setText("That folder already has Sevbify data in it (playlists and settings).")
            box.setInformativeText("Use what's there, or replace it with your current data?")
            use = box.addButton("Use what's there", QMessageBox.ButtonRole.AcceptRole)
            replace = box.addButton("Replace it", QMessageBox.ButtonRole.DestructiveRole)
            box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
            box.exec()
            if box.clickedButton() is use:
                use_existing = True
            elif box.clickedButton() is not replace:
                return False
        self.save_now()
        try:
            where = portable.move_to(self.storage.data_dir, folder, use_existing=use_existing)
        except OSError as e:
            QMessageBox.warning(self, "Sevbify", "Your data folder wasn't changed:\n" + str(e))
            return False
        answer = QMessageBox.question(self, "Sevbify", f"Sevbify will keep your data in:\n{where}\n\nRestart now to "
                                      "start using it? The old copy stays where it was until you remove it in "
                                      "Settings.")
        if answer == QMessageBox.StandardButton.Yes:
            self.restart_app()
        return True

    def remove_old_data_copy(self):
        from core import portable
        old = portable.previous_dir()
        if not old:
            return False
        if not portable.can_remove_previous(self.storage.data_dir):
            # Not a folder Sevbify made itself (it may hold your own files too): never deleted from here.
            portable.forget_previous()
            self.show_status("Sevbify no longer lists that folder. It wasn't deleted: remove it yourself if you "
                             "don't need it.", kind="info", timeout_ms=8000)
            self.open_settings()
            return True
        answer = QMessageBox.question(self, "Sevbify", f"Delete the old copy of your data in:\n{old}\n\nYour "
                                      "playlists and settings in the folder Sevbify uses now aren't touched.")
        if answer != QMessageBox.StandardButton.Yes:
            return False
        try:
            portable.remove_previous(self.storage.data_dir)
        except OSError as e:
            QMessageBox.warning(self, "Sevbify", "The old copy wasn't removed:\n" + str(e))
            return False
        self.show_status("Old copy removed.", kind="info", timeout_ms=4000)
        self.open_settings()
        return True

    def set_portable(self, on):
        """Settings → "Keep my data next to the app": copy your data there (or back), used from the next start."""
        from core import portable
        from core.storage import default_data_dir
        here = self.storage.data_dir
        if bool(on) == portable.is_portable(here):
            return True
        self.save_now()
        try:
            if on:
                where = portable.enable(here)
            else:
                os.environ.pop("SEVBIFY_DATA_DIR", None)
                where = portable.disable(here, default_data_dir())
        except OSError as e:
            QMessageBox.warning(self, "Sevbify", "Couldn't copy your data there:\n" + str(e) +
                                ("\n\nIf Sevbify is in Program Files, move its folder somewhere you can write to "
                                 "(e.g. Documents or a USB stick) first." if on else ""))
            return False
        QMessageBox.information(self, "Sevbify", f"Your data was copied to:\n{where}\n\nRestart Sevbify to use it. "
                                "The old copy was left where it was; you can delete it once everything looks right.")
        return True

    def apply_settings(self, values):
        """Apply and save changed settings. `values` may hold any subset of the settings."""
        u = self.user_data
        if "portable" in values:
            self.set_portable(bool(values.pop("portable")))
            if not values:
                return
        was_online = u.online_enabled
        if "canvas_cache_mb" in values:
            u.canvas_cache_mb = max(0, min(5000, int(values["canvas_cache_mb"])))
            from core import canvas_loops
            canvas_loops.trim(self.storage.data_dir, u.canvas_cache_mb)
        simple = ("online_enabled", "phone_remote", "spotify_full", "canvas_auto", "canvas_keep_downloads", "jamendo_client_id", "download_folder", "playlist_files", "explicit_ok",
                  "autoplay", "fade_seconds", "normalize", "mono", "smart_downloads", "np_on_play", "notify_track", "zoom", "proxy_mode",
                  "proxy_url", "hw_accel", "close_to_tray", "disabled_folders", "auto_update_check", "skip_sponsors",
                  "language", "save_space", "ad_free_podcasts")
        for key in simple:
            if key in values:
                setattr(u, key, values[key])
        if "normalize" in values:
            self._level_factor = 1.0
            self._apply_volume()
        for key in ("volume", "muted", "library_view", "library_sort", "library_collapsed", "right_panel"):
            if key in values:
                setattr(u, key, values[key])
        if "right_panel_width" in values:
            u.right_panel_width = min(720, max(300, int(values["right_panel_width"])))
            self.right_panel.setFixedWidth(u.right_panel_width)
        if "shuffle" in values and bool(values["shuffle"]) != self.pq.shuffle:
            self.toggle_shuffle()
        if values.get("repeat") in ("off", "all", "one"):
            while self.pq.repeat != values["repeat"]:
                self.cycle_repeat()
        if "volume" in values or "muted" in values:
            self._apply_volume()
            self._update_mute_icon()
        if "lastfm_api_key" in values and values["lastfm_api_key"] != u.lastfm_api_key:
            u.lastfm_api_key = values["lastfm_api_key"]
            self.online.set_lastfm_key(u.lastfm_api_key)
        if "use_browser_cookies" in values:
            u.use_browser_cookies = bool(values["use_browser_cookies"])
            downloader.ALLOW_BROWSER_COOKIES = u.use_browser_cookies
        if values.get("download_source") in downloader.SOURCES:
            u.download_source = values["download_source"]
        from core import quality as _q
        if values.get("download_quality") in _q.SONG_QUALITIES:
            u.download_quality = values["download_quality"]
            self.downloads.quality = u.download_quality
        if values.get("audiobook_quality") in _q.AUDIOBOOK_QUALITIES:
            u.audiobook_quality = values["audiobook_quality"]
        if values.get("video_quality") in _q.VIDEO_QUALITIES:
            u.video_quality = values["video_quality"]
        if "show_playlist_origin" in values:
            u.show_playlist_origin = bool(values["show_playlist_origin"])
            self.library_panel.set_show_origin(u.show_playlist_origin)
            if self.open_playlist is not None:
                self.refresh_playlist_page()
        if "lyrics_enabled" in values:
            u.lyrics_enabled = bool(values["lyrics_enabled"])
            self.lyrics_btn.setVisible(u.lyrics_enabled)
            if not u.lyrics_enabled and self.stack.currentWidget() is self.lyrics_page:
                self.show_home()
        if "stream_full" in values:
            u.stream_full = True                     # no longer a choice: songs always play in full
        if "private_session" in values:
            # Private session (like Spotify's): while on, songs aren't added to Recently played (Home, the
            # "recent" list in your save file), podcast / audiobook positions aren't saved, and Your Library's
            # "Recents" order isn't changed by what you play. It ends when Sevbify closes or after 6 hours.
            # Sevbify has no account, so nothing about your listening is sent anywhere either way.
            self.private_session = bool(values["private_session"])
            streamer.private = self.private_session          # found pages aren't written to disk meanwhile
            from core import activity_log
            activity_log.set_private(self.private_session)
            self.top_bar.set_private(self.private_session)
            if not hasattr(self, "_private_timer"):
                self._private_timer = QTimer(self)
                self._private_timer.setSingleShot(True)
                self._private_timer.timeout.connect(lambda: self.apply_settings({"private_session": False}))
            if self.private_session:
                self._private_timer.start(6 * 3600 * 1000)
            else:
                self._private_timer.stop()
            self.show_status("Private session on: what you play isn't remembered (ends when you close Sevbify "
                             "or after 6 hours)" if self.private_session else "Private session off",
                             kind="info", timeout_ms=5000)
        if "phone_link" in values:
            u.phone_link = bool(values["phone_link"])
            if getattr(self, "phone_link", None) is not None:
                self.phone_link.stop() if not u.phone_link else self.phone_link.start_if_paired()
        if "library_compact" in values:
            self.library_panel.set_view_options(view="compact" if values["library_compact"] else "list")
        if any(k in values for k in ("eq_enabled", "eq_bands", "eq_preset", "eq_points")):
            u.eq_enabled = bool(values.get("eq_enabled", u.eq_enabled))
            u.eq_bands = list(values.get("eq_bands", u.eq_bands))
            if "eq_points" in values or "eq_bands" in values:
                u.eq_points = list(values.get("eq_points") or [])
            u.eq_preset = values.get("eq_preset", u.eq_preset)
            self._apply_equalizer()
        if "canvas_enabled" in values:
            u.canvas_enabled = bool(values["canvas_enabled"])
            if self.current_song is not None:
                self._update_now_playing(self.current_song)
        if "startup" in values:
            from core.startup_settings import set_start_at_login
            u.startup = values["startup"]
            set_start_at_login(u.startup)
        if "close_to_tray" in values:
            self._ensure_tray()
        if "disabled_folders" in values:
            self.rescan_library()
        if "fade_seconds" in values and not u.fade_seconds:
            self._apply_volume()
        if was_online != u.online_enabled:
            self.net.online = None
            self._online_setting_changed()
        self._update_online_indicator()
        self.save_now()

    # --- playback settings ------------------------------------------------------------------------------
    def _preview_equalizer(self, bands):
        """While you drag a dot: hear it straight away (like Spotify), saved when you let go."""
        from core.audio_settings import make_equalizer
        try:
            self._eq = make_equalizer(vlc, bands)
            for p in self._all_players():
                p.set_equalizer(self._eq)
        except Exception as e:
            print(f"Equalizer error: {e}")

    def _prepare_player(self, p):
        """Set up a fresh VLC player like the old one (used when a stuck player is replaced)."""
        if getattr(self.user_data, "audio_device", ""):
            try:
                p.audio_output_device_set(None, self.user_data.audio_device)
            except Exception:
                pass
        if getattr(self, "_eq", None) is not None:
            try:
                p.set_equalizer(self._eq)
            except Exception:
                pass
        try:                                         # your volume (and mute, which is volume 0) straight away
            v = getattr(self, "_last_set_volume", None)
            p.audio_set_volume(int(v if v is not None else self._effective_volume()))
        except Exception:
            pass

    def _apply_equalizer(self):
        from core.audio_settings import make_equalizer
        try:
            if self.user_data.eq_enabled:
                self._eq = make_equalizer(vlc, self.user_data.eq_bands)    # keep a reference while VLC uses it
                for p in self._all_players():
                    p.set_equalizer(self._eq)
            else:
                for p in self._all_players():
                    p.set_equalizer(None)
                self._eq = None
        except Exception as e:
            print(f"Equalizer error: {e}")

    def active_music_folders(self):
        """Music folders that are switched on in Settings."""
        off = {normalise_path(f) for f in self.user_data.disabled_folders}
        return [f for f in self.user_data.music_folders if normalise_path(f) not in off]

    # --- tray icon, close to tray, notifications, restart ---------------------------------------------
    def _ensure_tray(self):
        from PyQt6.QtWidgets import QSystemTrayIcon
        if getattr(self, "tray", None) is not None or not QSystemTrayIcon.isSystemTrayAvailable():
            return getattr(self, "tray", None)
        from PyQt6.QtWidgets import QApplication
        self.tray = QSystemTrayIcon(QApplication.instance().windowIcon(), self)
        self.tray.setToolTip("Sevbify")
        menu = self._new_menu()
        menu.addAction("Show Sevbify").triggered.connect(self._show_from_tray)
        menu.addAction("Play / Pause").triggered.connect(self.play_pause_song)
        menu.addAction("Next").triggered.connect(self.next_song)
        menu.addAction("Previous").triggered.connect(self.prev_song)
        menu.addSeparator()
        menu.addAction("Quit Sevbify").triggered.connect(self.quit_app)
        self.tray.setContextMenu(menu)
        self.tray.activated.connect(lambda reason: self._show_from_tray()
                                    if reason == QSystemTrayIcon.ActivationReason.Trigger else None)
        self.tray.show()
        return self.tray

    def _show_from_tray(self):
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def quit_app(self):
        self._quitting = True
        self.close()

    def _notify_track(self, song):
        if not self.user_data.notify_track or self.isActiveWindow():
            return
        tray = self._ensure_tray()
        if tray is not None:
            tray.showMessage(song.title, song.artist, QIcon(load_pixmap(song.album_cover_path)), 4000)

    def restart_app(self):
        from PyQt6.QtCore import QProcess
        from core.startup_settings import restart_command
        exe, args = restart_command()
        self.save_now()
        started = QProcess.startDetached(exe, args)
        if (started[0] if isinstance(started, tuple) else started):
            self.quit_app()
        else:
            self.show_status("⚠ Couldn't restart Sevbify; please close and open it again.", 8000)

    def _online_setting_changed(self):
        """Hook for pages/panels that show online content (refresh or hide it)."""
        for hook in getattr(self, "_online_hooks", []):
            hook()

    def showEvent(self, event):
        super().showEvent(event)
        from . import window_frame
        QTimer.singleShot(0, lambda: _alive(self) and window_frame.after_show(self))
        QTimer.singleShot(0, self._fetch_pending_canvas)

    def changeEvent(self, event):
        super().changeEvent(event)
        if event.type() == QEvent.Type.WindowStateChange and getattr(self, "_caption_buttons", None) is not None:
            self._caption_buttons.sync()
        if event.type() == QEvent.Type.WindowStateChange:
            QTimer.singleShot(0, self._fetch_pending_canvas)

    def _fetch_pending_canvas(self):
        """The window is back: the playing song's Canvas loop, if it was left until now (see _fetch_canvas)."""
        song = getattr(self, "_canvas_pending", None)
        if song is None or self.isMinimized() or not self.isVisible():
            return
        self._canvas_pending = None
        if song is getattr(self, "current_song", None) and getattr(self, "_canvas_now", None) is None:
            self._fetch_canvas(song)

    def closeEvent(self, event):
        """Save, stop audio and release VLC cleanly when the window closes (or hide to the tray)."""
        if self.user_data.close_to_tray and not self._quitting and not getattr(self, "_shut_down", False) \
                and self._ensure_tray() is not None:
            self.hide()
            event.ignore()
            self.tray.showMessage("Sevbify is still playing", "Quit from this icon's menu.", QIcon(), 2500) \
                if not getattr(self, "_tray_hint_shown", False) else None
            self._tray_hint_shown = True
            return
        if getattr(self, "_shut_down", False):
            # Already released; touching VLC again would crash.
            super().closeEvent(event)
            return
        self._remember_session()                # where you were, for next time
        self._shut_down = True
        if getattr(self, "_taskbar_filter", None) is not None:
            try:
                from PyQt6.QtWidgets import QApplication
                QApplication.instance().removeNativeEventFilter(self._taskbar_filter)
            except Exception:
                pass
        if getattr(self, "phone_link", None) is not None:
            self.phone_link.stop()
        if getattr(self, "_pending_update", None):
            self.install_update_and_quit(reopen=False)       # downloaded earlier: put in place now
        preview = getattr(self, "_preview_window", None)
        if preview is not None:
            try:
                preview.close()                              # its player must go before VLC is released
            except RuntimeError:
                pass
        if getattr(self, "_search_memory", None) is not None:
            self._search_memory.stop()
        if getattr(self, "video_page", None) is not None:
            self.video_page.stop()                      # also closes the video mini player
        for view in (getattr(self, "mini_player", None), getattr(self, "full_screen_view", None)):
            if view is not None:
                view.timer.stop()
                view.close()
        try:
            if self._save_timer.isActive():
                self.save_now()
            if self._scan_thread is not None:
                self._scan_thread.stop()
                self._scan_thread.wait(3000)
            # Stop downloading (finished songs are kept) and let the worker end before VLC is released.
            self.downloads.stop()
            self.downloads.wait(10000)
            if hasattr(self, "_watcher"):
                self._watcher.removePaths(self._watcher.directories() or [])
            self.timer.stop()
            self.cancel_crossfade()
            for t in (getattr(self, "_volume_timer", None), self._xf_timer):
                if t is not None:
                    t.stop()
            stuck = False
            for p in self._all_players():
                p.stop()
                p.release()
                stuck = stuck or bool(getattr(p, "stuck", False))
            if not stuck:                            # a player still stopping in the background still needs VLC
                self.vlc_instance.release()
        except Exception as e:
            print(f"Shutdown error: {e}")
        super().closeEvent(event)

    # ==================================================================
    # Navigation
    # ==================================================================
    def _record_history(self, entry):
        if self._replaying:
            return
        if 0 <= self._history_pos < len(self._history) and self._history[self._history_pos] == entry:
            return
        del self._history[self._history_pos + 1:]
        self._history.append(entry)
        self._history = self._history[-50:]
        self._history_pos = len(self._history) - 1
        self.top_bar.set_history(self._history_pos > 0, False)

    def _replay(self, pos):
        if not (0 <= pos < len(self._history)):
            return
        self._history_pos = pos
        kind, arg = self._history[pos]
        self._replaying = True
        try:
            if kind == "playlist":
                if arg in self.playlists:
                    self.show_playlist(arg)
                else:
                    self.show_home()
            else:
                {"home": self.show_home, "search": lambda: self.show_search(select=False),
                 "library": self.show_library, "playlists": self.show_library,
                 "saved": self.show_saved, "radio": self.show_radio_page, "settings": self.open_settings,
                 "podcasts": self.show_podcasts, "audiobooks": self.show_audiobooks,
                 "show": lambda: (self.stack.setCurrentWidget(self.show_page) if self._show_ctx
                                  and self._show_ctx["obj"].key == arg else self.show_home()),
                 "genre": lambda: self.show_genre(next(g for g in (self._genres or []) if g["id"] == arg))
                 if any(g["id"] == arg for g in (self._genres or [])) else self.show_home(),
                 "webcollection": self.show_home,
                 "yourepisodes": self.open_your_episodes,
                 "web_artist": lambda: self.show_web_artist(arg, local=self.find_artist(arg)),
                 "preview": lambda: self.show_playlist(arg) if arg in self.playlists else self.show_home(),
                 "video": self.show_home,
                 "lyrics": self.toggle_lyrics,
                 "album": lambda: (self.show_album(self.find_album(arg)) if self.find_album(arg) else self.show_home()),
                 "artist": lambda: (self.show_artist(next((a for a in self._library_collections()[1]
                                                           if a["key"] == arg), None))
                                    if any(a["key"] == arg for a in self._library_collections()[1])
                                    else self.show_home()),
                 }.get(kind, self.show_home)()
        finally:
            self._replaying = False
        self.top_bar.set_history(pos > 0, pos < len(self._history) - 1)

    def go_back(self):
        self._replay(self._history_pos - 1)

    def go_forward(self):
        self._replay(self._history_pos + 1)

    def _set_nav(self, kind, arg=None):
        self.top_bar.set_home_active(kind == "home")
        if hasattr(self, "lyrics_btn"):
            self.lyrics_btn.setIcon(icons.lyrics(icons.GREEN, dot=True) if kind == "lyrics" else (icons.lyrics(icons.GREY) if getattr(self, "_lyrics_available", True) else icons.crossed(icons.lyrics(icons.GREY))))
        if self.library_panel.expanded:
            self.library_panel.set_expanded(False)            # opening something leaves the expanded library
        active = arg if kind == "playlist" else ((kind, arg) if kind in ("album", "artist", "show") else kind)
        self.library_panel.set_active(active)
        if kind == "playlist" and arg is not None and not self.private_session:
            import time as _time
            arg.last_played = _time.time()                     # "Recents" = recently played or opened
            self.schedule_save()
        self._record_history((kind, arg))

    def show_home(self):
        self.stack.setCurrentWidget(self.home_page)
        self._set_nav("home")

    def show_search(self, select=True):
        self.stack.setCurrentWidget(self.search_page)
        if not self.search_input.text().strip():
            self.refresh_search_results()                 # empty box: show Browse all
        self._set_nav("search")
        self.search_input.setFocus()
        if select:
            self.search_input.selectAll()

    def show_library(self):
        self.stack.setCurrentWidget(self.library_page)
        self._set_nav("library")

    def show_playlists(self):
        self.stack.setCurrentWidget(self.playlists_page)
        self._set_nav("playlists")

    def show_saved(self):
        self.refresh_saved_page()
        self.stack.setCurrentWidget(self.saved_page)
        self._set_nav("saved")


def podcasts_key(show_dict):
    """The same show from any device: its feed (or Apple id)."""
    return (show_dict.get("feed_url") or "").rstrip("/").casefold() or f"apple:{show_dict.get('apple_id', '')}"
