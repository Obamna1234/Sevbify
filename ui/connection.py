"""Tells the window when the computer loses or regains the internet (Wi-Fi drops, cable pulled, plane mode).

It only asks the operating system (Qt's network information); nothing is sent anywhere. Where Qt can't tell
(no backend on this system, or QtNetwork isn't packed), `connected` stays True and the app falls back on what its
own requests report (core/online/net.py: NetClient.online)."""
from PyQt6.QtCore import QObject, pyqtSignal


class Connection(QObject):
    changed = pyqtSignal(bool)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._info = None
        self.connected = True
        try:
            from PyQt6.QtNetwork import QNetworkInformation
            if QNetworkInformation.loadDefaultBackend() or QNetworkInformation.instance() is not None:
                self._info = QNetworkInformation.instance()
        except Exception:                                    # no QtNetwork or no backend: unknown means "assume online"
            self._info = None
        if self._info is not None:
            self.connected = self._reachable()
            self._info.reachabilityChanged.connect(self._on_change)

    def _reachable(self):
        from PyQt6.QtNetwork import QNetworkInformation
        r = self._info.reachability()
        # Only "no network at all" is offline. "Local network only" is also what Windows reports when its own test
        # address is blocked (a firewall, some VPNs and DNS filters) although the internet works, and wrongly hiding
        # the web parts is worse than showing them: a search that can't reach the web already says so.
        return r != QNetworkInformation.Reachability.Disconnected

    def _on_change(self, *_):
        now = self._reachable()
        if now != self.connected:
            self.connected = now
            self.changed.emit(now)

    @property
    def known(self):
        """Can the system tell us at all? (If not, the window goes by what its own requests report.)"""
        if self._info is None:
            return False
        from PyQt6.QtNetwork import QNetworkInformation
        return self._info.reachability() != QNetworkInformation.Reachability.Unknown

    def recheck(self):
        """Ask the system again now ("Try again")."""
        if self._info is not None:
            self._on_change()
