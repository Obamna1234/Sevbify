"""Playlist ••• → Cover picture…: everything about a playlist's cover in one place (the same as the phones').

- Previous covers: the last 3 (one click puts one back; no time limit). An imported playlist's own cover is one.
- From a file…: any picture on this computer.
- From songs in this playlist: every album cover in it, with a search box (artist, album or song).
- Song covers: Spotify's 2x2 of the first four albums.
"""
import os

from PyQt6.QtCore import QSize, Qt
from PyQt6.QtGui import QIcon, QPixmap
from PyQt6.QtWidgets import (QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPushButton, QToolButton,
                             QVBoxLayout)

from core.paths import PLACEHOLDER_IMAGE
from .dialogs import _Card

PILL = ("QPushButton { color: white; background: #3e3e3e; border: none; border-radius: 16px; padding: 8px 18px;"
        " font-weight: 700; } QPushButton:hover { background: #535353; }")


def _thumb(path, size):
    pm = QPixmap(path) if path and os.path.isfile(path) else QPixmap()
    if pm.isNull():
        return QPixmap()
    return pm.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                     Qt.TransformationMode.SmoothTransformation)


def song_covers(win, playlist):
    """[(picture path, album or title, artist)] — one per album, only pictures already on this computer."""
    seen_path, seen_album, out = set(), set(), []
    for s in playlist.songs:
        path = getattr(s, "album_cover_path", "") or ""
        if (not path or path == PLACEHOLDER_IMAGE) and getattr(s, "is_remote", False):
            try:
                path = win.net.cached_image(s.track.cover_url) or ""
            except Exception:
                path = ""
        if not path or path == PLACEHOLDER_IMAGE or not os.path.isfile(path):
            continue
        album = getattr(s, "album", "") or ""
        key = f"{s.artist}|{album}".casefold()
        if path in seen_path or (album and album != "Unknown Album" and key in seen_album):
            continue
        seen_path.add(path)
        seen_album.add(key)
        out.append((path, album if album and album != "Unknown Album" else s.title, s.artist, s.title))
    return out


class CoverDialog(_Card):
    def __init__(self, win, playlist):
        super().__init__(win, light=False)
        self.win, self.playlist = win, playlist
        self.setMinimumWidth(640)
        head = QLabel("Cover picture")
        head.setStyleSheet("font-size: 22px; font-weight: 800;")
        self.body.addWidget(head)
        sub = QLabel(playlist.name)
        sub.setStyleSheet("color: #b3b3b3;")
        self.body.addWidget(sub)

        previous = [c for c in getattr(playlist, "cover_history", []) if c != playlist.custom_cover
                    and (not c or os.path.isfile(c))]
        if previous:
            self.body.addWidget(self._title("Previous covers"))
            row = QHBoxLayout()
            row.setSpacing(12)
            for c in previous:
                b = QToolButton()
                b.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
                b.setIconSize(QSize(96, 96))
                pic = c or self._automatic_preview()
                b.setIcon(QIcon(_thumb(pic, 96)))
                b.setText("Song covers" if not c else "Earlier")
                b.setStyleSheet("QToolButton { color: #b3b3b3; background: transparent; border: none; padding: 4px; }"
                                " QToolButton:hover { background: #3e3e3e; border-radius: 6px; }")
                b.setCursor(Qt.CursorShape.PointingHandCursor)
                b.clicked.connect(lambda _=False, c=c: self._use(c, "Previous cover put back"))
                row.addWidget(b)
            row.addStretch()
            self.body.addLayout(row)

        buttons = QHBoxLayout()
        f = QPushButton("From a file…")
        f.setStyleSheet(PILL)
        f.clicked.connect(self._from_file)
        a = QPushButton("Song covers (automatic)")
        a.setStyleSheet(PILL)
        a.setEnabled(bool(playlist.custom_cover))
        a.clicked.connect(lambda: self._use("", "Using the playlist's song covers"))
        buttons.addWidget(f)
        buttons.addWidget(a)
        buttons.addStretch()
        self.body.addLayout(buttons)

        self.covers = song_covers(win, playlist)
        if self.covers:
            self.body.addWidget(self._title("From songs in this playlist"))
            self.search = QLineEdit()
            self.search.setPlaceholderText("Search artist, album or song")
            self.search.setStyleSheet("QLineEdit { background: #3e3e3e; color: white; border: none; border-radius: 6px;"
                                      " padding: 7px 10px; }")
            self.search.textChanged.connect(self._filter)
            self.search.setVisible(len(self.covers) > 9)
            self.body.addWidget(self.search)
            self.grid = QListWidget()
            self.grid.setViewMode(QListWidget.ViewMode.IconMode)
            self.grid.setIconSize(QSize(120, 120))
            self.grid.setGridSize(QSize(140, 170))
            self.grid.setResizeMode(QListWidget.ResizeMode.Adjust)
            self.grid.setMovement(QListWidget.Movement.Static)
            self.grid.setWordWrap(True)
            self.grid.setMinimumHeight(360)
            self.grid.setStyleSheet("QListWidget { background: transparent; border: none; color: white; }"
                                    " QListWidget::item:selected { background: #3e3e3e; border-radius: 6px; }")
            for path, album, artist, title in self.covers:
                it = QListWidgetItem(QIcon(_thumb(path, 120)), f"{album}\n{artist}")
                it.setData(Qt.ItemDataRole.UserRole, (path, album, artist, title))
                it.setToolTip(f"{album} · {artist}")
                self.grid.addItem(it)
            self.grid.itemClicked.connect(lambda it: self._use(it.data(Qt.ItemDataRole.UserRole)[0],
                                                               f"Cover changed to “{it.data(Qt.ItemDataRole.UserRole)[1]}”"))
            self.body.addWidget(self.grid)
        else:
            note = QLabel("Song covers appear here once the playlist's songs have pictures.")
            note.setStyleSheet("color: #b3b3b3;")
            self.body.addWidget(note)

        close = QPushButton("Close")
        close.setStyleSheet(PILL)
        close.clicked.connect(self.reject)
        end = QHBoxLayout()
        end.addStretch()
        end.addWidget(close)
        self.body.addLayout(end)

    def _title(self, text):
        t = QLabel(text)
        t.setStyleSheet("font-size: 14px; font-weight: 700; padding-top: 8px;")
        return t

    def _automatic_preview(self):
        from core.playlist_cover import choose
        covers = [c for c in choose(self.playlist.songs) if os.path.isfile(c)]
        return covers[0] if covers else PLACEHOLDER_IMAGE

    def _filter(self, text):
        q = text.strip().casefold()
        for i in range(self.grid.count()):
            it = self.grid.item(i)
            _, album, artist, title = it.data(Qt.ItemDataRole.UserRole)
            it.setHidden(bool(q) and not any(q in str(x).casefold() for x in (album, artist, title)))

    def _from_file(self):
        if self.win.choose_playlist_cover_file(self.playlist):
            self.win.show_status("Cover picture changed. Cover picture… has the previous one.", kind="info", timeout_ms=4000)
            self.accept()

    def _use(self, path, message):
        if self.win.set_playlist_cover(self.playlist, path):
            self.win.show_status(message, kind="info", timeout_ms=4000)
        self.accept()
