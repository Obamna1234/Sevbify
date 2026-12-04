"""Spotify's window on Windows: no white Windows title bar. Sevbify's own dark top bar is the title bar, with
minimise / maximise / close at its right end; drag its empty space to move the window (Aero Snap still works),
double-click it to maximise, and drag any edge or corner to resize.

Everything goes through Qt (startSystemMove / startSystemResize hand the move or resize to Windows itself), so
nothing here runs inside Windows' window callback: that is what crashed beta.49 on start.

Set SEVBIFY_NATIVE_TITLE_BAR=1 to get Windows' own title bar back. SEVBIFY_CUSTOM_FRAME=1 turns this on elsewhere
(for screenshots and tests).
"""
import os
import sys

from PyQt6.QtCore import Qt, QSize, QEvent, QObject
from PyQt6.QtGui import QColor, QPainter, QPen
from PyQt6.QtWidgets import QWidget, QHBoxLayout, QPushButton

EDGE = 6          # px along each edge that resize the window


def wanted():
    if os.environ.get("SEVBIFY_NATIVE_TITLE_BAR") == "1":
        return False
    return sys.platform == "win32" or os.environ.get("SEVBIFY_CUSTOM_FRAME") == "1"


class _CaptionButton(QPushButton):
    """− □ ✕ drawn with thin lines, like Windows 11 and Spotify (no font glyphs: they differ between PCs)."""

    def __init__(self, kind, tip):
        super().__init__()
        self.kind = kind
        self.maximised = False
        self.setToolTip(tip)
        self.setAccessibleName(tip)
        self.setFixedSize(46, 32)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setStyleSheet("QPushButton { background: transparent; border: none; padding: 0; }"
                           + ("QPushButton:hover { background: #e81123; }" if kind == "close"
                              else "QPushButton:hover { background: rgba(255,255,255,0.10); }"))

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        p.setPen(QPen(QColor("#ffffff" if self.underMouse() else "#b3b3b3"), 1))
        cx, cy = self.width() // 2, self.height() // 2
        if self.kind == "min":
            p.drawLine(cx - 5, cy, cx + 5, cy)
        elif self.kind == "max":
            if self.maximised:                       # two overlapping squares: "restore down"
                p.drawRect(cx - 5, cy - 3, 8, 8)
                p.drawLine(cx - 3, cy - 5, cx + 5, cy - 5)
                p.drawLine(cx + 5, cy - 5, cx + 5, cy + 3)
            else:
                p.drawRect(cx - 5, cy - 5, 10, 10)
        else:
            p.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            p.drawLine(cx - 5, cy - 5, cx + 5, cy + 5)
            p.drawLine(cx - 5, cy + 5, cx + 5, cy - 5)
        p.end()


class CaptionButtons(QWidget):
    def __init__(self, window):
        super().__init__()
        self.window_ = window
        h = QHBoxLayout(self)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(0)
        self.min_btn = _CaptionButton("min", "Minimise")
        self.max_btn = _CaptionButton("max", "Maximise")
        self.close_btn = _CaptionButton("close", "Close")
        for b in (self.min_btn, self.max_btn, self.close_btn):
            h.addWidget(b, 0, Qt.AlignmentFlag.AlignTop)
        self.min_btn.clicked.connect(window.showMinimized)
        self.max_btn.clicked.connect(lambda: toggle_maximised(window))
        self.close_btn.clicked.connect(window.close)

    def sync(self):
        m = self.window_.isMaximized()
        self.max_btn.maximised = m
        self.max_btn.setToolTip("Restore down" if m else "Maximise")
        self.max_btn.update()

    def sizeHint(self):
        return QSize(46 * 3, 32)


class _CornerKeeper(QObject):
    """Keeps − □ ✕ in the window's top-right corner, on top of everything, and in step with maximise/restore."""

    def __init__(self, buttons):
        super().__init__(buttons)
        self.buttons = buttons

    def place(self):
        b, parent = self.buttons, self.buttons.parentWidget()
        if parent is None:
            return
        b.resize(b.sizeHint())
        b.move(parent.width() - b.width(), 0)
        b.raise_()
        b.show()
        b.sync()

    def eventFilter(self, obj, ev):
        if ev.type() in (QEvent.Type.Resize, QEvent.Type.Show, QEvent.Type.WindowStateChange, QEvent.Type.LayoutRequest):
            self.place()
        return False


def toggle_maximised(window):
    window.showNormal() if window.isMaximized() else window.showMaximized()


def start_move(window):
    h = window.windowHandle()
    if h is not None:
        h.startSystemMove()


class _Edges(QObject):
    """Resizing from the window's edges: watches the mouse over the window (an event filter on its QWindow, which
    sees every mouse move before the widgets do; not Windows' callback) and hands the resize to the system."""

    def __init__(self, window):
        super().__init__(window)
        self.window_ = window
        self._shape = None

    def _edges_at(self, pos):
        w = self.window_
        if w.isMaximized() or w.isFullScreen():
            return Qt.Edge(0)
        x, y, wd, ht = pos.x(), pos.y(), w.width(), w.height()
        e = Qt.Edge(0)
        if x <= EDGE:
            e |= Qt.Edge.LeftEdge
        elif x >= wd - EDGE:
            e |= Qt.Edge.RightEdge
        if y <= EDGE:
            e |= Qt.Edge.TopEdge
        elif y >= ht - EDGE:
            e |= Qt.Edge.BottomEdge
        return e

    @staticmethod
    def _cursor(e):
        L, R, T, B = Qt.Edge.LeftEdge, Qt.Edge.RightEdge, Qt.Edge.TopEdge, Qt.Edge.BottomEdge
        if e in (L | T, R | B):
            return Qt.CursorShape.SizeFDiagCursor
        if e in (R | T, L | B):
            return Qt.CursorShape.SizeBDiagCursor
        if e & (L | R):
            return Qt.CursorShape.SizeHorCursor
        if e & (T | B):
            return Qt.CursorShape.SizeVerCursor
        return None

    def eventFilter(self, obj, ev):
        t = ev.type()
        if t not in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress):
            return False
        try:
            pos = ev.position().toPoint()
        except AttributeError:
            return False
        e = self._edges_at(pos)
        shape = self._cursor(e)
        if shape != self._shape:
            if shape is None:
                self.window_.unsetCursor()
            else:
                self.window_.setCursor(shape)
            self._shape = shape
        if t == QEvent.Type.MouseButtonPress and shape is not None and ev.button() == Qt.MouseButton.LeftButton:
            if obj.startSystemResize(e):
                return True
        return False


def install(window, top_bar):
    """Make `window` use Sevbify's own top bar as its title bar. Returns True when it did."""
    if not wanted():
        return False
    flags = window.windowFlags() | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowMinMaxButtonsHint
    window.setWindowFlags(flags)
    window.setMouseTracking(True)
    buttons = CaptionButtons(window)
    top_bar.add_caption_buttons(buttons)
    window._caption_buttons = buttons
    central = window.centralWidget()
    buttons.setParent(central)
    keeper = _CornerKeeper(buttons)
    central.installEventFilter(keeper)
    window._caption_keeper = keeper
    keeper.place()
    window._frame_edges = _Edges(window)
    return True


def after_show(window):
    """Once the window exists: watch its edges for resizing, and on Windows 11 round its corners like other windows
    (a normal API call, not inside Windows' callback)."""
    edges = getattr(window, "_frame_edges", None)
    handle = window.windowHandle()
    if edges is None or handle is None:
        return
    if getattr(edges, "_on", None) is not handle:
        handle.installEventFilter(edges)
        edges._on = handle
    if sys.platform != "win32":
        return
    try:
        import ctypes
        hwnd = int(window.winId())
        pref = ctypes.c_int(2)                                   # DWMWCP_ROUND
        ctypes.windll.dwmapi.DwmSetWindowAttribute(hwnd, 33, ctypes.byref(pref), ctypes.sizeof(pref))
    except Exception:
        pass
