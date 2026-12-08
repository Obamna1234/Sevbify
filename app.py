# app.py
import os
import sys
import time
import traceback
from pathlib import Path

# Make sure the project folder is importable even when the app is launched
# from a different working directory (e.g. "python C:\path\to\app.py").
PROJECT_ROOT = Path(__file__).resolve().parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

# Portable mode ("Sevbify data" folder next to the app): must be decided before anything reads the data folder.
from core import portable as _portable
_portable.apply_at_start()

# The ready-made app carries its own copy of VLC's playback engine; use it before anything loads VLC.
from core.vlc_setup import use_bundled_vlc
BUNDLED_VLC = use_bundled_vlc()

from PyQt6.QtWidgets import QApplication, QMessageBox
from PyQt6.QtCore import QTimer

# "--smoke-test": start, wait for the library to load, then exit with code 0
# (or non-zero on any error) without showing pop-ups. Used by the automatic
# Windows build to check the packaged .exe really works.
SMOKE_TEST = "--smoke-test" in sys.argv
# "--journey <folder>" / "--journey-again <folder>": the automatic end-to-end check (ui/journey.py). Uses a
# separate data folder (SEVBIFY_DATA_DIR) set by the test, never yours.
JOURNEY = next((a for a in ("--journey", "--journey-again") if a in sys.argv), "")
JOURNEY_DIR = sys.argv[sys.argv.index(JOURNEY) + 1] if JOURNEY and sys.argv.index(JOURNEY) + 1 < len(sys.argv) else ""
# Only on the test computers: they set SEVBIFY_E2E=1 and a separate data folder. Typed by hand on a real
# install, the flag is ignored, so it can never change someone's own library or close the app on them.
if JOURNEY and not (os.environ.get("SEVBIFY_E2E") == "1" and JOURNEY_DIR and os.environ.get("SEVBIFY_DATA_DIR")
                    and not _portable.is_portable(os.environ["SEVBIFY_DATA_DIR"])):
    JOURNEY, JOURNEY_DIR = "", ""


if sys.platform.startswith("linux"):
    VLC_HELP = (
        "The music player needs the VLC media player to be installed.\n\n"
        "Install it from your system's software centre, or in a terminal:\n"
        "  Ubuntu / Debian / Mint:  sudo apt install vlc\n"
        "  Fedora:  sudo dnf install vlc   (needs RPM Fusion)\n"
        "  Arch:  sudo pacman -S vlc\n"
        "Then start Sevbify again.\n\n"
        "Technical details:\n{details}"
    )
else:
    VLC_HELP = (
        "The music player needs the VLC media player to be installed.\n\n"
        "1. Download VLC from https://www.videolan.org/vlc/\n"
        "2. Install the 64-bit version (it must match your 64-bit Python).\n"
        "3. Start this app again.\n\n"
        "Technical details:\n{details}"
    )


def _log_stderr(text: str):
    # A windowed .exe has no console: sys.stderr is None there.
    if sys.stderr is not None:
        try:
            sys.stderr.write(text)
        except Exception:
            pass


def _smoke_log(text: str):
    from core.storage import default_data_dir
    try:
        os.makedirs(default_data_dir(), exist_ok=True)
        with open(os.path.join(default_data_dir(), "smoke-test.log"), "a", encoding="utf-8") as f:
            f.write(text + "\n")
    except OSError:
        pass


def _smoke_playback():
    """Play a generated one-second tone through libVLC's silent output: WAV, plus MP3, FLAC, OGG, Opus and
    M4A made with the bundled ffmpeg, and the MP3 again as a web stream from a local server (like previews).
    A file VLC can't read ends with length 0. Returns (ok, details)."""
    import functools, http.server, math, struct, subprocess, tempfile, threading, wave
    try:
        import vlc
        lib = getattr(getattr(vlc, "dll", None), "_name", "?")
        if getattr(sys, "frozen", False) and (os.name == "nt" or sys.platform == "darwin") and not BUNDLED_VLC:
            return False, f"the app has no bundled VLC (loaded {lib})"
        folder = tempfile.mkdtemp()
        files = [os.path.join(folder, "smoke.wav")]
        with wave.open(files[0], "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(22050)
            w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(i / 10))) for i in range(22050)))
        from core import downloader
        ff = downloader.engine().ffmpeg_path()
        for name, extra in (("smoke.mp3", []), ("smoke.flac", []), ("smoke.ogg", ["-c:a", "libvorbis"]),
                            ("smoke.opus", ["-c:a", "libopus", "-ar", "48000"]), ("smoke.m4a", ["-c:a", "aac"])):
            out = os.path.join(folder, name)
            subprocess.run([ff, "-y", "-loglevel", "error", "-i", files[0], *extra, out], timeout=60,
                           creationflags=0x08000000 if os.name == "nt" else 0)
            if not os.path.isfile(out):
                return False, f"ffmpeg could not make {name} for the check"
            files.append(out)
        # Serve the folder over http so web-stream playback is checked too (no internet needed).
        class QuietHandler(http.server.SimpleHTTPRequestHandler):
            def log_message(self, *args):       # the windowed app has no console to log to
                pass

        handler = functools.partial(QuietHandler, directory=folder)
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        files.append(f"http://127.0.0.1:{server.server_address[1]}/smoke.mp3")
        inst = vlc.Instance("--aout=adummy", "--no-video", "--quiet")
        results = []
        for path in files:
            player = inst.media_player_new()
            media = inst.media_new(path)
            player.set_media(media)
            player.play()
            end = time.time() + 10
            while time.time() < end and player.get_state() not in (vlc.State.Ended, vlc.State.Error):
                time.sleep(0.05)
            state, length = player.get_state(), media.get_duration()
            decoded = 0
            try:
                stats = vlc.MediaStats()
                if media.get_stats(stats):
                    decoded = stats.decoded_audio
            except Exception:
                pass
            player.stop(); player.release()
            label = "web stream" if path.startswith("http") else os.path.splitext(path)[1][1:].upper()
            # Older VLC (e.g. 3.0.16 on Ubuntu 22.04) plays Opus fine but can't tell its length: audio that
            # was really decoded counts as played.
            if state == vlc.State.Ended and length <= 0 and decoded > 0:
                length = -decoded
            if state != vlc.State.Ended or length == 0:
                inst.release()
                why = _vlc_log_for(vlc, path)
                server.shutdown()
                return False, f"{label} did not play ({state}, length {length} ms, libVLC: {lib}). VLC said: {why}"
            results.append(f"{label} {length} ms" if length > 0 else f"{label} played ({-length} audio blocks; length unknown to this VLC)")
        inst.release()
        server.shutdown()
        return True, f"played {', '.join(results)} with libVLC {vlc.libvlc_get_version().decode()} from {lib}"
    except Exception:
        return False, traceback.format_exc()


def _smoke_equalizer():
    """The equaliser really changes the sound with the VLC inside the app: a low tone is played with the bass turned
    down and with it flat, and the audio VLC hands out (after its filters) must be much quieter the first time.
    Returns (ok, details)."""
    import ctypes, math, struct, tempfile, wave
    try:
        import vlc
        from core.audio_settings import make_equalizer
        wav = os.path.join(tempfile.mkdtemp(), "bass.wav")
        with wave.open(wav, "wb") as w:
            w.setnchannels(1); w.setsampwidth(2); w.setframerate(44100)
            w.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 60 * i / 44100)))
                                   for i in range(44100 * 3)))

        def loudness(bands):
            inst = vlc.Instance("--no-video", "--quiet")
            p = inst.media_player_new()
            total = [0.0, 0]

            @vlc.CallbackDecorators.AudioPlayCb
            def play(_data, samples, count, _pts):
                buf = ctypes.cast(samples, ctypes.POINTER(ctypes.c_int16 * (count * 2))).contents
                for v in buf[::50]:
                    total[0] += v * v
                    total[1] += 1
            p.audio_set_callbacks(play, None, None, None, None, None)
            p.audio_set_format("S16N", 44100, 2)
            eq = make_equalizer(vlc, bands)
            p.set_equalizer(eq)
            p.set_media(inst.media_new(wav))
            p.play()
            end = time.time() + 6
            while time.time() < end and total[1] < 20000:
                time.sleep(0.05)
            p.stop(); p.release(); inst.release()
            return (total[0] / max(1, total[1])) ** 0.5, total[1]

        flat, n1 = loudness([0.0] * 10)
        low, n2 = loudness([-12.0, -12.0, -6.0] + [0.0] * 7)
        if n1 < 1000 or n2 < 1000:
            return False, f"no audio came out to measure ({n1}, {n2} samples)"
        if not low < flat * 0.5:
            return False, f"turning the bass down made no real difference (loudness {low:.0f} vs {flat:.0f} flat)"
        return True, f"bass -12 dB: loudness {low:.0f} vs {flat:.0f} flat"
    except Exception:
        return False, traceback.format_exc()


def _vlc_log_for(vlc, path):
    """Try `path` again with VLC's own log switched on and return the important lines (for diagnosis)."""
    import tempfile
    log = os.path.join(tempfile.mkdtemp(), "vlc.log")
    try:
        inst = vlc.Instance("--aout=adummy", "--no-video", "--verbose=2", "--file-logging", f"--logfile={log}",
                            "--logmode=text")
        player = inst.media_player_new()
        player.set_media(inst.media_new(path))
        player.play()
        end = time.time() + 10
        while time.time() < end and player.get_state() not in (vlc.State.Ended, vlc.State.Error):
            time.sleep(0.05)
        player.stop(); player.release(); inst.release()
        lines = open(log, encoding="utf-8", errors="replace").read().splitlines()
        lines = [l for l in lines if "does not exist" not in l]          # options of removed video parts
        start = next((i for i, l in enumerate(lines) if "creating access" in l), 0)
        lines = [l.strip() for l in lines[start:] if l.strip() and "lua" not in l]
        # The decoder / error lines say why; the rest is VLC looking for modules.
        key = [l for l in lines if any(w in l.lower() for w in ("decoder", "codec", "error", "fail", "cannot",
                                                                  "opus", "demux", "es out", "unsupported"))]
        return " | ".join((key or lines)[:50])[:3500]
    except Exception as e:
        return f"(no VLC log: {e})"


def _smoke_canvas(window):
    """Play a generated 2-second looping video in the Now playing panel (the Canvas feature), with Qt's
    video player as packaged in the app. Returns (ok, details)."""
    import subprocess, tempfile
    from PyQt6.QtCore import QEventLoop, QTimer, QUrl
    try:
        from ui.now_playing_panel import HAVE_VIDEO
        player = window.now_playing_panel.video_player
        if not HAVE_VIDEO or player is None:
            return False, "Qt's video player (QtMultimedia) is missing from the app"
        from core import downloader
        ff = downloader.engine().ffmpeg_path()
        path = os.path.join(tempfile.mkdtemp(), "canvas.mp4")
        subprocess.run([ff, "-y", "-loglevel", "error", "-f", "lavfi", "-i", "testsrc=size=320x400:rate=24:duration=2",
                        "-c:v", "libx264", "-pix_fmt", "yuv420p", path], timeout=60,
                       creationflags=0x08000000 if os.name == "nt" else 0)
        if not os.path.isfile(path):
            return False, "ffmpeg could not make the test video"
        errors = []
        player.errorOccurred.connect(lambda *a: errors.append(player.errorString()))
        player.setSource(QUrl.fromLocalFile(path))
        player.play()
        loop = QEventLoop()
        deadline = time.time() + 15
        poll = QTimer()
        poll.timeout.connect(lambda: loop.quit() if (errors or player.position() > 300 or time.time() > deadline) else None)
        poll.start(50)
        loop.exec()
        poll.stop()
        pos = player.position()
        player.stop()
        if errors or pos <= 300:
            return False, f"the test video did not play (position {pos} ms, errors: {errors})"
        return True, f"looping video played to {pos} ms (H.264 MP4, Qt video player)"
    except Exception:
        return False, traceback.format_exc()


def install_error_guard():
    """Log unexpected errors instead of letting them close the app.

    By default PyQt6 terminates the whole program if any button/timer handler
    raises an error. With this hook the error is written to error.log (next to
    library.json) and shown once, and the music keeps playing.
    """
    from core.storage import default_data_dir
    log_path = os.path.join(default_data_dir(), "error.log")
    last_shown = [0.0]

    def hook(exc_type, exc, tb):
        details = "".join(traceback.format_exception(exc_type, exc, tb))
        _log_stderr(details)
        try:
            from core.activity_log import log as alog
            alog("crash", details)
        except Exception:
            pass
        try:
            os.makedirs(os.path.dirname(log_path), mode=0o700, exist_ok=True)
            with open(os.open(log_path, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600), "a", encoding="utf-8") as f:
                f.write(f"\n=== {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n{details}")
        except OSError:
            pass
        if SMOKE_TEST:
            _smoke_log("UNEXPECTED ERROR:\n" + details)
            os._exit(3)
        if JOURNEY:
            try:
                with open(os.path.join(JOURNEY_DIR, "errors.txt"), "a", encoding="utf-8") as f:
                    f.write(details + "\n")
            except OSError:
                pass
            return
        if time.time() - last_shown[0] > 10:  # don't flood the user with pop-ups
            last_shown[0] = time.time()
            from PyQt6.QtWidgets import QApplication
            box = QMessageBox(QApplication.activeWindow())
            box.setIcon(QMessageBox.Icon.Warning)
            box.setWindowTitle("Something went wrong")
            # Own colours: without a parent window the text came out white on white (beta.6 test).
            box.setStyleSheet("QMessageBox { background: #282828; } QLabel { color: white; font-size: 13px; }"
                              " QPushButton { color: white; background: #3e3e3e; border: none; border-radius: 14px;"
                              " padding: 6px 18px; } QPushButton:hover { background: #535353; }")
            box.setText("Something went wrong, but Sevbify is still running.")
            box.setInformativeText(f"{exc_type.__name__}: {exc}\n\nDetails were saved to:\n{log_path}\n"
                                   "Please send that file if it keeps happening.")
            box.exec()

    sys.excepthook = hook


APP_ID = "Obamna1234.Sevbify"
ICON_FILE = os.path.join("assets", "branding", "sevbify_icon_512.png")


def set_app_identity(app):
    """Show Sevbify's own logo in the window, taskbar and Alt+Tab (not Python's)."""
    from PyQt6.QtGui import QIcon
    from core.paths import RESOURCE_ROOT
    if os.name == "nt":
        try:
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except Exception:
            pass
    app.setApplicationName("Sevbify")
    icon_path = os.path.join(str(RESOURCE_ROOT), ICON_FILE)
    if os.path.isfile(icon_path):
        app.setWindowIcon(QIcon(icon_path))
    return icon_path


_crash_file = None


def _start_crash_log():
    global _crash_file
    try:
        import faulthandler
        from core.storage import default_data_dir
        path = os.path.join(default_data_dir(), "crash.log")
        if os.path.isfile(path) and os.path.getsize(path) > 256 * 1024:
            os.replace(path, path + ".old")
        _crash_file = open(path, "a", encoding="utf-8")
        _crash_file.write(f"=== started {time.strftime('%Y-%m-%d %H:%M:%S')} ===\n")
        _crash_file.flush()
        faulthandler.enable(file=_crash_file, all_threads=True)
    except Exception:
        pass


def main():
    # Windows: never run a program that happens to sit in the current folder (a planted "ffmpeg.exe" in
    # Downloads, say) instead of the real one.
    os.environ["NoDefaultCurrentDirectoryInExePath"] = "1"
    # Mac/Linux: only you can read Sevbify's data folder (playlists, history, music-server sign-ins).
    try:
        from core.storage import default_data_dir, keep_private
        os.makedirs(default_data_dir(), mode=0o700, exist_ok=True)
        keep_private(default_data_dir())
    except Exception as e:
        _log_stderr(f"Could not lock the data folder: {e}\n")
    # If Sevbify ever crashes outright (inside Qt, VLC or Windows), write where it was to crash.log in the data
    # folder, so the cause can be found. Only on this computer; nothing is sent anywhere.
    _start_crash_log()
    # No black console windows flashing when ffmpeg / yt-dlp run in the background (Windows).
    from core.platform_fixes import hide_console_windows
    hide_console_windows()
    # Settings that must be in place before the window exists: zoom, graphics, proxy.
    try:
        from core.storage import Storage
        from core.startup_settings import apply_env
        apply_env(Storage().load())
    except Exception as e:
        _log_stderr(f"Could not apply start-up settings: {e}\n")
    # 1. Create the QApplication first
    app = QApplication(sys.argv)
    icon_path = set_app_identity(app)
    install_error_guard()
    try:
        from ui.theme import apply_app_behaviour
        apply_app_behaviour(app)
    except Exception as e:
        _log_stderr(f"Could not set menu behaviour: {e}\n")

    # 2. Import and create the main window. Importing loads libVLC, which
    #    fails if VLC is not installed, so show a helpful message instead of
    #    crashing with a traceback.
    try:
        from ui.main_window import MainWindow
        # Test computers have no sound card: the end-to-end check plays through VLC's silent output.
        window = MainWindow(vlc_args=("--aout=adummy",) if JOURNEY else ())
    except Exception as e:
        _log_stderr(traceback.format_exc())
        text = str(e) or e.__class__.__name__
        if SMOKE_TEST:
            _smoke_log("STARTUP FAILED:\n" + traceback.format_exc())
            sys.exit(1)
        if "vlc" in text.lower() or "libvlc" in text.lower() or isinstance(e, (OSError, NameError)):
            QMessageBox.critical(None, "VLC not found", VLC_HELP.format(details=text))
        else:
            QMessageBox.critical(None, "Startup error", f"The app could not start:\n\n{text}")
        sys.exit(1)

    from PyQt6.QtCore import QTimer as _TT
    _TT.singleShot(1000, window.start_taskbar_buttons)     # Windows: taskbar preview buttons, once the window is up
    if "--minimized" in sys.argv and not SMOKE_TEST:
        window.showMinimized()                 # started at login with "Minimized"
    else:
        window.show()
        # After an update: tell the waiting updater this version opened (else it rolls back), and say if the
        # last update had to be rolled back.
        from PyQt6.QtCore import QTimer as _T
        from core import app_update as _au
        _T.singleShot(1500, lambda: _au.confirm_started(window.storage.data_dir))
        _note = _au.take_rollback_note(window.storage.data_dir)
        if _note:
            _T.singleShot(2500, lambda: window.show_status(_note, timeout_ms=15000))
        if not SMOKE_TEST and not JOURNEY and not window.user_data.tour_seen:
            _T.singleShot(1200, window.show_feature_tour)          # first start: what Sevbify can do

    if SMOKE_TEST:
        def loaded():
            _smoke_log(f"OK: window opened, library loaded with {len(window.songs)} songs "
                       f"from {window.user_data.music_folders}")
            if app.windowIcon().isNull():
                _smoke_log(f"FAILED: Sevbify's icon is missing ({icon_path})")
                window.close()
                app.exit(7)
                return
            _smoke_log("OK: Sevbify icon loaded")
            # Downloading needs yt-dlp and ffmpeg inside the packaged app.
            try:
                from core import downloader
                problems = downloader.check_tools()
                e = downloader.engine()
                js = downloader.js_runtime()
                details = f"yt-dlp {e.ytdlp_version()}, ffmpeg at {e.ffmpeg_path()}, JavaScript: {js or 'none'}"
                try:
                    import yt_dlp_ejs  # noqa: F401  (YouTube's challenge scripts, used with Deno)
                    details += ", yt-dlp-ejs bundled"
                except ImportError:
                    problems.append("yt-dlp-ejs is missing from the app (YouTube needs it)")
                try:
                    import curl_cffi  # noqa: F401  (looks like a browser where Bandcamp asks)
                    details += ", curl_cffi bundled"
                except ImportError:
                    problems.append("curl_cffi is missing from the app (Bandcamp needs it)")
                if getattr(sys, "frozen", False) and not js:
                    problems.append("the bundled Deno (YouTube's JavaScript engine) didn't start")
            except Exception:
                problems, details = ["download engine failed to load:\n" + traceback.format_exc()], ""
            # "How to use Sevbify": the tour's pictures are packed with the app, and so is howto.json (what this
            # system's video is and where to download it the first time it's watched).
            try:
                from ui import feature_tour
                missing = [p for p, _t, _x in feature_tour.PAGES if not os.path.isfile(os.path.join(feature_tour.HERE, p))]
                if not (feature_tour.video_path() or feature_tour.video_info()) or missing:
                    problems.append("the How to use Sevbify video details or pictures are missing from the app"
                                    + (f" ({', '.join(missing[:3])})" if missing else ""))
                else:
                    details += ", how-to video and tour pictures packed"
            except Exception:
                problems.append("the feature tour failed to load:\n" + traceback.format_exc())
            # Playback must work with the VLC engine inside the app (no separately installed VLC).
            ok_play, play_details = _smoke_playback()
            ok_eq, eq_details = _smoke_equalizer()
            _smoke_log(("OK" if ok_eq else "FAILED") + ": equaliser check: " + eq_details)
            if not ok_eq:
                window.close()
                app.exit(8)
                return
            ok_video, video_details = _smoke_canvas(window)
            window.close()
            if not ok_video:
                _smoke_log("FAILED: canvas video check: " + video_details)
                app.exit(6)
                return
            _smoke_log("OK: canvas video check: " + video_details)
            if not ok_play:
                _smoke_log("FAILED: playback check: " + play_details)
                app.exit(5)
                return
            _smoke_log("OK: playback check: " + play_details)
            if problems:
                _smoke_log("FAILED: downloads would not work: " + " | ".join(problems))
                app.exit(4)
                return
            _smoke_log("OK: download tools found: " + details)
            app.exit(0)

        def timed_out():
            _smoke_log("FAILED: library did not load within 60 seconds")
            app.exit(2)

        window.library_loaded.connect(loaded)
        QTimer.singleShot(60000, timed_out)

    if JOURNEY:
        def journey():
            from ui.journey import Journey, write_markdown
            j = Journey(window, JOURNEY_DIR)
            try:
                code = j.run() if JOURNEY == "--journey" else j.run_again()
            except Exception:
                j.record("Journey itself", "fail", traceback.format_exc(), shot="")
                code = j.finish("journey" if JOURNEY == "--journey" else "again") or 1
            write_markdown(JOURNEY_DIR, f"Sevbify end-to-end ({sys.platform})")
            window.close()
            app.exit(code)
        QTimer.singleShot(1500, journey)
        QTimer.singleShot(40 * 60 * 1000, lambda: os._exit(9))       # never hang the test computer

    # 3. Run the application event loop
    code = app.exec()
    # Let any online request still in flight finish before Python exits.
    from ui.async_tasks import wait_for_all
    wait_for_all(5000)
    if sys.platform == "win32":
        # Everything is saved by now (the window saves when it closes). Python tearing down Qt and libVLC
        # objects one by one can crash on Windows after a clean run (0xC0000005 at exit, seen in the start
        # check), so leave straight away with the right exit code instead.
        import logging
        try:
            import shutil
            import tempfile
            from core import sevby_engine
            tmp_root = os.path.realpath(tempfile.gettempdir())
            for d in list(getattr(sevby_engine, "_TMP", [])):      # its temporary folder (normally removed at exit)
                d = os.path.realpath(str(d))
                # Only ever its own "sevbify-…" folder straight inside the system's temp folder.
                if os.path.dirname(d) == tmp_root and os.path.basename(d).startswith("sevbify-"):
                    shutil.rmtree(d, True)
        except Exception:
            pass
        logging.shutdown()
        for stream in (sys.stdout, sys.stderr):
            try:
                stream.flush()
            except Exception:
                pass
        os._exit(code)
    sys.exit(code)


if __name__ == "__main__":
    main()
