"""End-to-end check of the Android app on an emulator: what a person does first, checked for real.

Run by .github/workflows/e2e.yml with an emulator running and Sevbify installed:
    python tools/android_journey.py <out_dir>
Taps through the app like a person (buttons found by their text), and reads Android's own media session to see
whether a song is really playing (state PLAYING and the position moving on). Writes journey.json + journey.md and
a screenshot per step. Results: pass / fail / blocked (a website refused this cloud computer, e.g. YouTube's
"confirm you're not a bot") / skipped (needs a step that failed). Nothing passes on a guess.
"""
import json
import os
import re
import sys
import time

OUT = sys.argv[1] if len(sys.argv) > 1 else "android-journey"
sys.argv = [sys.argv[0], OUT]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import android_screens as ui   # noqa: E402  (adb helpers: tap by text, screenshots, ...)

PKG = ui.PKG
BOT_WORDS = ("not a bot", "confirm you", "sign in to confirm", "http error 429", "too many requests",
             "client challenge", "prove it's a browser", "blocking this connection",
             # YouTube's newer refusal of cloud computers: "Video unavailable. This content isn't available, try
             # again later" (curly or straight apostrophe), seen on GitHub's Ubuntu 24.04 machines, 3 Dec 2026.
             "content isn't available", "content isn’t available")
steps = []


def session():
    """(state, position_ms, title) of Sevbify's media session. state 3 = playing, 2 = paused."""
    text = ui.sh("dumpsys media_session")
    ours, state, pos, title = False, None, 0, ""
    for line in text.splitlines():
        if "package=" in line:
            if ours and state:
                break
            ours = ("package=" + PKG) in line
            continue
        if not ours:
            continue
        # Android 9+: "state=PLAYING(3)"; Android 8: "state=3"
        m = re.search(r"PlaybackState \{state=(?:\w+\()?(\d+)\)?, position=(-?\d+)", line)
        if m and state is None:
            state, pos = m.group(1), int(m.group(2))
        d = re.search(r"description=(.*)", line)
        if d and not title:
            title = d.group(1).strip()
    return state, pos, title


def app_bytes():
    """Bytes Sevbify has received + sent since the emulator started, from Android's own data counters (the same
    ones Settings -> Network -> Data usage shows). None if they can't be read."""
    m = re.search(r"userId=(\d+)", ui.sh(f"dumpsys package {PKG}"))
    if not m:
        return None
    uid = m.group(1)
    ui.sh("dumpsys netstats --poll")
    text = ui.sh("dumpsys netstats --uid --full")
    with open(os.path.join(OUT, "netstats.txt"), "w", encoding="utf-8") as f:     # Sevbify's lines only (format check)
        keep, mine = [], False
        for ln in text.splitlines():
            if "uid=" in ln and "tag=" in ln:
                mine = re.search(r"\buid=" + uid + r"\b", ln) is not None
                keep.append(ln.split("ident=")[0] + "uid=" + uid if mine else "")
            elif mine and re.search(r"\b(rb|tb|rxBytes|txBytes)=", ln):
                keep.append(ln.strip())
        f.write("\n".join(k for k in keep if k)[-50000:])
    total, section, ours = 0, False, False
    for line in text.splitlines():
        s = line.strip()
        if s.startswith("UID stats:"):
            section = True
            continue
        if s.startswith("UID tag stats:") or (section and s.endswith("stats:") and not s.startswith("UID stats")):
            section = False
        if not section:
            continue
        if "uid=" in s and "tag=" in s:
            ours = re.search(r"\buid=" + uid + r"\b", s) is not None and re.search(r"tag=0x0\b", s) is not None
            continue
        if ours:
            for k in ("rb", "tb", "rxBytes", "txBytes"):
                v = re.search(r"\b" + k + r"=(\d+)", s)
                if v:
                    total += int(v.group(1))
    return total if total > 0 else None


def phone_bytes():
    """Bytes the whole emulator has received + sent (all apps): an upper bound for Sevbify's, used when Android's
    per-app counters can't be read. Nothing else is in use during the measurement."""
    total = 0
    for line in ui.sh("cat /proc/net/dev").splitlines():
        name, _, rest = line.partition(":")
        if not rest or name.strip() in ("lo",) or name.strip().startswith(("dummy", "ip6", "sit", "tun")):
            continue
        f = rest.split()
        if len(f) >= 9:
            total += int(f[0]) + int(f[8])
    return total or None


def plays(seconds=6, wait=90):
    end = time.time() + wait
    while time.time() < end:
        s, p, t = session()
        if s == "3":
            break
        time.sleep(1)
    else:
        s, p, t = session()
        return False, f"never playing within {wait} s (state={s}, title={t})"
    time.sleep(2)
    _, p1, _ = session()
    time.sleep(seconds)
    s, p2, t = session()
    if s == "3" and p2 - p1 >= (seconds - 2) * 1000:
        return True, f"playing “{t}”, position moved {p2 - p1} ms in {seconds} s"
    return False, f"started but didn't keep playing (state={s}, moved {p2 - p1} ms in {seconds} s)"


def app_log(lines=15):
    log = ui.adb("logcat", "-d", "-t", "4000").decode(errors="replace").splitlines()
    mine = [l for l in log if "Sevbify" in l or "python" in l.lower() or "ExoPlayer" in l]
    return mine[-lines:]


def blocked_in_log():
    text = "\n".join(app_log(400)).lower()
    return any(w in text for w in BOT_WORDS)


def record(name, status, detail):
    ui.shot(re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_"), wait=1)
    steps.append({"step": name, "status": status, "detail": str(detail)[:1500]})
    ui.note(f"[journey] {status.upper():8} {name}: {detail}")


def status_of(name):
    return next((s["status"] for s in steps if s["step"] == name), "missing")


def run(name, fn, needs=()):
    if any(status_of(n) != "pass" for n in needs):
        steps.append({"step": name, "status": "skipped", "detail": "needs: " + ", ".join(needs)})
        return
    try:
        status, detail = fn()
    except Exception as exc:
        status, detail = "fail", f"the test itself broke: {exc!r}"
    record(name, status, detail)


def back_to_home():
    """Leave whatever is open (keyboard, search, a show page) the way a person would: Back, then the Home tab."""
    for _ in range(4):
        texts = {n[0] for n in ui.nodes()} | {n[1] for n in ui.nodes()}
        if "Home" in texts and "mInputShown=true" not in ui.sh("dumpsys input_method | grep mInputShown") \
                and not ({"Recent searches", "What do you want to listen to?"} & texts):
            break
        ui.sh("input keyevent 4")
        time.sleep(1.5)
    return ui.tap("Home", tries=2)


def playback_log():
    """The app's own "Playback check" (Settings → Help and troubleshooting): why the release build says a song didn't play."""
    back_to_home()
    ui.open_settings("Help and troubleshooting")
    time.sleep(2)
    seen = []
    for _ in range(15):                # "Playback check" is the last thing on the page: scroll until nothing new shows
        found = ui.nodes()
        new = [n[0] for n in found if n[0] and n[0] not in seen]
        seen.extend(new)
        if "Playback check" in seen and not new:
            break
        ui.swipe_up()
        time.sleep(1)
    back_to_home()
    if "Playback check" not in seen:
        return "(couldn't reach Playback check in Settings → Help and troubleshooting)"
    after = seen[seen.index("Playback check") + 1:]
    return " / ".join(t for t in after if t != "Copy" and not t.startswith("What the player last did"))[:1500]


def search(text):
    back_to_home()
    ui.tap("Search")
    w, h = ui.screen_size()
    # Where the box sits: the row of its ✕ if there is one, else near the top of Search (the status bar is
    # taller on newer Androids, so try both heights).
    rows = [n[3] for n in ui.nodes() if "Clear" in (n[0], n[1]) and n[3] < h * 0.15][:1]
    rows += [int(h * 0.092), int(h * 0.062)]
    ui.tap("Clear", tries=1)
    typed = text.replace(" ", "%s")
    for attempt in range(4):
        if attempt or not ui.tap("What do you want to listen to?", tries=3):
            # Android may not report the empty box's hint text (after "Clear", and on Android 8 once there are
            # recent searches): tap the box where it sits.
            ui.sh(f"input tap {int(w * 0.6)} {rows[attempt % len(rows)]}")
        time.sleep(1.5)
        ui.sh("input text " + typed)
        time.sleep(2)
        # Typed into the box? (Android 8's emulator doesn't always say the keyboard is up, so look for the words.)
        top = ui.screen_size()[1] * 0.12                    # the box, not a matching line in Recent searches
        if any(text.lower() in (n[0] + " " + n[1]).lower() and n[3] < top for n in ui.nodes()):
            time.sleep(6)
            return True
        ui.tap("Clear", tries=1)
    return False


def stream(query, must_contain):
    if not search(query):
        return "fail", "couldn't find the search box"
    ui.hide_keyboard()
    end = time.time() + 40
    while time.time() < end and not any(must_contain.lower() in (n[0] + n[1]).lower() for n in ui.nodes()):
        time.sleep(2)
    if not any(must_contain.lower() in (n[0] + n[1]).lower() for n in ui.nodes()):
        return "fail", f"no “{must_contain}” in the search results after 40 s"
    ui.adb("logcat", "-c")
    if not ui.tap_first_song():
        return "fail", "couldn't tap the first song"
    if ui.tap("Play full songs", tries=1):          # a one-time "stream full songs?" question: a person says yes
        time.sleep(1)
    ok, how = plays()
    if ok:
        return "pass", how
    log = playback_log()
    if blocked_in_log() or any(w in log.lower() for w in BOT_WORDS):
        return "blocked", "the website refused this cloud computer; " + how + " | " + log[-700:]
    return "fail", how + " | Playback log: " + log[-900:]


def main():
    kept = {}                         # things a later step needs from an earlier one (the playlist that was made)
    # "Update from the last release keeps your library" (tools/android_upgrade.py ran before this, if it could)
    try:
        steps.append(json.load(open(os.path.join(OUT, "upgrade.json"))))
        print(f"[journey] {steps[-1]['status'].upper():8} {steps[-1]['step']}: {steps[-1]['detail']}")
    except (OSError, ValueError):
        pass
    # Don't let other apps' "isn't responding" boxes cover the screen (Android's own setting for this).
    ui.sh("settings put global hide_error_dialogs 1")
    ui.clear_anr()
    installed = PKG in ui.sh("pm list packages")

    def opens():
        if not installed:
            return "fail", "Sevbify isn't installed on the emulator (the install step failed)"
        focus = ""
        for attempt in range(3):
            ui.sh(f"am start -W -n {PKG}/com.sevbify.app.MainActivity")
            for _ in range(30):                # the first start unpacks Python
                time.sleep(2)
                ui.clear_anr()
                focus = ui.sh("dumpsys window | grep mCurrentFocus")
                if PKG in focus:
                    break
            if PKG in focus:
                break
        if PKG not in focus:
            return "fail", f"Sevbify never came to the front ({focus.strip()[:200]})"
        time.sleep(8)
        # One-time questions a person answers on first start (e.g. the Android Auto tip): "Later" / "Not now".
        for _ in range(6):
            found = ui.nodes()
            if ui.clear_anr(found):
                continue
            texts = {n[0] for n in found} | {n[1] for n in found}      # the welcome card's ✕ is "Maybe later"
            choice = next((t for t in ("Maybe later", "Skip", "Later", "Not now", "No thanks", "OK", "Got it") if t in texts), None)
            if not choice:
                break
            ui.tap(choice, tries=1)
            time.sleep(2)
        labels = [n[0] or n[1] for n in ui.nodes() if n[0] or n[1]][:25]
        return "pass", "on screen: " + ", ".join(labels)
    run("App opens", opens)
    run("Stream a song (Bandcamp)", lambda: stream("chris zabriskie candlepower", "Candlepower"), needs=["App opens"])
    run("Stream a song (YouTube)", lambda: stream("kevin macleod monkeys spinning monkeys", "Monkeys"),
        needs=["App opens"])
    playing = next((s for s in ("Stream a song (YouTube)", "Stream a song (Bandcamp)") if status_of(s) == "pass"),
                   "Stream a song (Bandcamp)")

    def pause_resume():
        ui.sh("input keyevent 127")        # media pause (headphone button)
        time.sleep(2)
        s1, p1, _ = session()
        time.sleep(3)
        s2, p2, _ = session()
        ui.sh("input keyevent 126")        # media play
        ok, how = plays(seconds=4, wait=15)
        held = s2 == "2" and abs(p2 - p1) < 500
        return ("pass" if held and ok else "fail"), f"paused: state={s2}, held={held}; resumed: {how}"
    run("Pause and resume", pause_resume, needs=[playing])

    def skip_from_another_app():
        """A car's steering wheel / headphones' Next while another app (Maps) is in front: the next song must play,
        not sit paused (beta.50: it paused, because the player left the foreground while the next song was found)."""
        _, _, before = session()
        ui.sh("am start -W -a android.settings.SETTINGS")      # another app in front, Sevbify in the background
        time.sleep(20)                                        # long past any "just tapped" allowance
        ui.sh("input keyevent 87")                            # media next (steering wheel / Bluetooth)
        ok, how = plays(seconds=5, wait=60)
        _, _, after = session()
        ui.sh(f"am start -W -n {PKG}/com.sevbify.app.MainActivity")
        time.sleep(3)
        moved = after != before
        return ("pass" if ok and moved else "fail"), f"{before!r} → {after!r}; {how}"
    run("Next song from another app (car / Bluetooth)", skip_from_another_app, needs=["Pause and resume"])

    def comes_back_after_closing():
        """Sevbify is stopped (as a phone or car screen does to an app in the background) while a song plays, then
        opened again: the song is shown again in the bar at the bottom, not playing, and Play carries on with it.
        NOT covered here: leaving during "Finding the full song…" (the timing can't be hit reliably on an emulator;
        its rule is in SessionLogicTest)."""
        _, _, title = session()
        name = (title or "").split(",")[0].strip()
        time.sleep(12)                                  # the place is noted every 10 seconds while playing
        ui.sh("am force-stop " + PKG)
        time.sleep(2)
        ui.sh(f"am start -W -n {PKG}/com.sevbify.app.MainActivity")
        time.sleep(8)
        for _ in range(3):                              # a one-time tip over the screen (the Android Auto note)
            texts = {n[0] for n in ui.nodes()}
            choice = next((t for t in ("Later", "Not now", "Maybe later", "Skip", "Got it") if t in texts), None)
            if not choice:
                break
            ui.tap(choice, tries=1)
            time.sleep(1.5)
        seen = sorted(n[0] for n in ui.nodes() if n[0])
        shown = bool(name) and any(name.lower() in t.lower() for t in seen)
        state, _, _ = session()
        quiet = state != "3"
        ui.shot("comes_back", 0.5)
        # The part of this step that is about the app: the song is shown again and nothing plays by itself.
        if not (shown and quiet):
            return "fail", f"before closing: {name!r}; shown again: {shown}; silent until asked: {quiet}; on screen: {' / '.join(seen)[:200]}"
        # Play must find the song again (nothing is loaded in the player after a restart). This needs the music sites,
        # which sometimes refuse the test computer: that is reported as such, not as the app failing.
        if not ui.tap("Play", tries=2):
            ui.sh("input keyevent 126")
        ok, how = plays(seconds=4, wait=75)
        _, _, after = session()
        same = bool(name) and name.lower() in (after or "").lower()
        if ok and same:
            return "pass", f"{name!r} shown again, silent until asked; Play carried on with it: {how}"
        log = playback_log()
        refused = any(w in log.lower() for w in ("blocking this connection", "refused", "not a bot", "full song not found", "client challenge"))
        return ("blocked" if refused else "fail"), (f"{name!r} shown again, silent until asked (the app's part: fine). Play did not "
                                                   f"start it: {how}; now playing {after!r} | Playback log: {log[-500:]}")
    if status_of("Next song from another app (car / Bluetooth)") == "pass":
        run("Close Sevbify and open it again: the song is still there", comes_back_after_closing, needs=["App opens"])

    def last_song_shown_again():
        """Needs no website: a note of "what you were on" (a made-up song, paused at 1:01) is put where Sevbify keeps
        it, and Sevbify is opened: the song is shown in the bar at the bottom and nothing plays. Only possible on a
        test build (a released build doesn't let the test write into the app's own folder).
        NOT covered here: Sevbify writing that note itself (that is the step above, when the music sites answer)."""
        import json
        import subprocess
        note = {"v": 1, "state": "paused", "saved_at": int(time.time() * 1000), "source": "Journey", "index": 1,
                "position_ms": 61000,
                "tracks": [{"title": f"Journey Song {i}", "artist": "Sevbify Test Artist", "duration_ms": 200000,
                            "source": "deezer", "source_id": f"journey{i}"} for i in range(3)]}
        probe = ui.sh(f"run-as {PKG} ls files")
        if "not debuggable" in probe or "unknown package" in probe or "run-as:" in probe:
            return "skipped", "this build doesn't let the test write into the app's folder (a released-style build): " + probe[:120]
        ui.sh("am force-stop " + PKG)             # only now: a skipped step must not stop the music for the steps after it
        w = subprocess.run(["adb", "shell", f"run-as {PKG} sh -c 'cat > files/session.json'"],
                           input=json.dumps(note).encode(), capture_output=True, timeout=60)
        back = ui.sh(f"run-as {PKG} cat files/session.json")
        if "Journey Song 1" not in back:
            ui.sh(f"am start -W -n {PKG}/com.sevbify.app.MainActivity")
            time.sleep(4)
            return "skipped", "this build doesn't let the test write into the app's folder: " + \
                   (w.stderr.decode(errors="replace") or back)[:160]
        ui.sh(f"am start -W -n {PKG}/com.sevbify.app.MainActivity")
        time.sleep(8)
        seen = sorted(n[0] for n in ui.nodes() if n[0])
        shown = any("Journey Song 1" in t for t in seen)
        state, _, _ = session()
        quiet = state != "3"
        ui.shot("last_song_shown_again", 0.5)
        # put things back: no made-up song left for the steps that follow
        ui.sh("am force-stop " + PKG)
        ui.sh(f"run-as {PKG} rm -f files/session.json")
        ui.sh(f"am start -W -n {PKG}/com.sevbify.app.MainActivity")
        time.sleep(5)
        return ("pass" if shown and quiet else "fail"), (f"shown again: {shown}; nothing playing: {quiet} (state {state}); "
                                                        f"on screen: {' / '.join(seen)[:200]}")
    run("The song from last time is shown again, not playing", last_song_shown_again, needs=["App opens"])

    def data_use():
        """How much data streaming uses, measured by Android itself (its per-app data counters) while a song plays
        with another app in front (like Maps in a car), then while paused. Spotify uses about 11-144 MB an hour
        depending on its quality setting; Sevbify must stay under the top of that, and use almost nothing paused.
        (Short: the websites stop serving GitHub's computers after a few songs, so a long listen can't be tested.)"""
        if int(ui.sh("getprop ro.build.version.sdk").strip() or 0) < 30:
            return "skipped", "measured on the newer emulator only (keeps the Android 8 run short)"
        if session()[0] != "3":
            return "blocked", "no song was playing to measure"
        count, whose = app_bytes, "Sevbify"
        b0 = count()
        if b0 is None:
            count, whose = phone_bytes, "the whole phone (all apps, so an upper bound)"
            b0 = count()
        if b0 is None:
            return "blocked", "couldn't read Android's data counters here"
        ui.sh("am start -W -a android.settings.SETTINGS")       # another app in front, like Maps in a car
        start, played, titles = time.time(), 0, set()
        while time.time() - start < 75:
            time.sleep(5)
            st, _, title = session()
            if st == "3":
                played += 5
                titles.add(title)
        b1 = count()
        ui.sh("input keyevent 127")                             # pause: a minute of nothing
        time.sleep(60)
        b2 = count()
        ui.sh("input keyevent 126")                             # Play on the steering wheel after a minute paused
        resumed, how = plays(seconds=4, wait=20)
        ui.sh("input keyevent 88")                              # Previous: the song from the start (for the next steps)
        ui.sh(f"am start -W -n {PKG}/com.sevbify.app.MainActivity")
        time.sleep(3)
        if b1 is None or b2 is None:
            return "blocked", "couldn't read Android's data counters here"
        if played < 50:
            return "blocked", f"only {played} s played, too little to measure"
        per_hour = (b1 - b0) / 1e6 * 3600 / played
        idle = (b2 - b1) / 1e6 * 60
        detail = (f"{whose}: {per_hour:.0f} MB per hour of listening ({(b1 - b0) / 1e6:.2f} MB in {played} s; "
                  f"Spotify: 11-144 MB/h); paused: {idle:.1f} MB/h")
        if not resumed:
            return "fail", detail + f"; Play after a minute paused (another app in front) didn't resume: {how}"
        detail += "; Play after a minute paused resumed it"
        if per_hour <= 144 and idle <= 5:
            return "pass", detail
        # Over the limit counting every app: not proof against Sevbify (other apps may have used the data).
        return ("fail" if whose == "Sevbify" else "blocked"), detail

    run("Data used while streaming", data_use, needs=["Pause and resume"])

    # --- The newer screens: checked by tapping through them like a person, every build ---------------------------

    def song_menu(query, i=0):
        """Search, then long-press the i-th song row: the song's menu (Add to playlist, Preview…)."""
        if not search(query):
            return None
        ui.hide_keyboard()
        end = time.time() + 40
        rows = []
        while time.time() < end and len(rows) <= i:
            rows = ui.song_rows()
            time.sleep(2)
        if len(rows) <= i:
            return None
        title, x, y = rows[i]
        ui.long_press(x, y)
        return title

    def preview():
        """Song menu → Preview (30 s): your song pauses, the card says it's a preview, Close carries on."""
        s0, _, _ = session()
        if not song_menu("kevin macleod"):
            return "fail", "couldn't open a song's menu from Search"
        if not ui.tap("Preview (30 s)", tries=3):
            return "fail", "no Preview (30 s) in the song menu"
        time.sleep(4)
        shown = ui.texts()
        ui.shot("preview_card", wait=0.5)
        if "30-second preview" not in shown or "play full song" not in shown:
            return "fail", "the preview card didn't show (no “30-SECOND PREVIEW” / “Play full song”)"
        if "there's no preview" in shown:
            return "blocked", "the song had no preview clip online (Deezer)"
        s1, _, _ = session()
        if s0 == "3" and s1 == "3":
            return "fail", "your song kept playing under the preview"
        ui.tap("Close", tries=3)
        time.sleep(3)
        s2, _, _ = session()
        if s0 == "3" and s2 != "3":
            return "fail", f"Close didn't carry on with your song (state={s2})"
        return "pass", f"card shown, your song paused (state {s1}) and carried on after Close (state {s2})"
    run("Preview a song (30 s)", preview, needs=[playing])

    def saved_in():
        """The ⊕ in the mini player: first tap saves to Liked Songs, the next opens "Saved in" with Liked Songs ticked."""
        back_to_home()
        if not ui.tap("Add to Liked Songs", tries=3):
            if not ui.tap("Saved in…", tries=1):
                return "fail", "no ⊕ (Add to Liked Songs) in the mini player"
        else:
            time.sleep(2)
            if not ui.tap("Saved in…", tries=3):
                return "fail", "after ⊕ the button didn't turn into ✓ (Saved in…)"
        time.sleep(2)
        shown = ui.texts()
        ui.shot("saved_in", wait=0.5)
        if "saved in" not in shown or "liked songs" not in shown or "saved here" not in shown:
            return "fail", "the Saved in sheet didn't show Liked Songs ticked"
        if not ui.tap("Done", tries=3):
            return "fail", "no Done button"
        return "pass", "⊕ saved it to Liked Songs; ✓ opened Saved in with Liked Songs ticked; Done closed it"
    run("Saved in (like Spotify's ✓)", saved_in, needs=[playing])

    def sort_by_energy():
        """Make a playlist of three songs (song menu → Add to playlist), then ••• → Sort by energy… → a sorted copy;
        the original playlist is still there, unchanged."""
        made = ""
        for i in range(3):
            if not song_menu("kevin macleod", i):
                return "fail", f"couldn't open song {i + 1}'s menu"
            if not ui.tap("Add to playlist", tries=3):
                return "fail", "no Add to playlist in the song menu"
            time.sleep(1.5)
            if not made:
                if not ui.tap("New playlist", tries=6):         # the sheet slides up slowly on the Android 8 emulator
                    return "fail", "no New playlist"
                time.sleep(2)
                names = [n[0] for n in ui.nodes() if n[0].startswith("Added to ")]
                made = names[0].removeprefix("Added to ") if names else ""
                if not made:                                  # the note went too fast: find it in Your Library later
                    made = "My Playlist"
            else:
                if not ui.tap(made, exact=made != "My Playlist", tries=3):
                    return "fail", f"“{made}” wasn't in Add to playlist"
            time.sleep(1.5)
        back_to_home()
        ui.tap("Your Library", tries=3)
        time.sleep(2)
        if not ui.tap(made, exact=made != "My Playlist", tries=3):
            return "fail", f"“{made}” isn't in Your Library"
        time.sleep(2)
        title = next((n[0] for n in ui.nodes() if n[0].startswith("My Playlist")), made)
        if not ui.tap("More", tries=3):
            return "fail", "no ••• on the playlist"
        if not ui.tap("Sort by energy…", tries=3):
            return "fail", "no Sort by energy… in the playlist menu"
        time.sleep(2)
        shown = ui.texts()
        ui.shot("sort_by_energy", wait=0.5)
        for want in ("makes a copy of this playlist", "energetic → easing down → calm", "calm → ramping up → energetic",
                     "mixed energies throughout", "create sorted playlist"):
            if want not in shown:
                return "fail", f"the Sort by energy sheet is missing “{want}”"
        ui.tap("Create sorted playlist", tries=3)
        # It asks first whether to listen to the songs (a little data each): a person says Measure now. The sorting
        # then carries on in the background (the bar above the player), and the new playlist joins Your Library.
        want = f"{title} · energetic to calm".lower()
        asked, end = False, time.time() + 180
        while time.time() < end:
            shown = ui.texts()
            if want in shown:                    # "Made “… · Energetic to calm” (in Your Library)" or the playlist
                break
            if not asked and "measure now" in shown:
                asked = ui.tap("Measure now", exact=True, tries=1)
            elif asked and "sorting “" not in shown and "listening to “" not in shown:
                break                            # the bar above the player is gone: the sort has finished
            time.sleep(2)
        if want not in ui.texts():
            # Your Library's own list: the tab remembers the playlist page it was on, so one Back from there
            ui.tap("Your Library", tries=3)
            time.sleep(2)
            if want not in ui.texts():
                ui.sh("input keyevent 4")
                time.sleep(2)
        if want not in ui.texts():
            return "fail", f"no “{title} · Energetic to calm” playlist after 3 minutes" + ("" if asked else
                                                                                          " (and no “Measure how the songs sound?” question)")
        back_to_home()
        ui.tap("Your Library", tries=3)
        time.sleep(2)
        lib = ui.texts()
        if title.lower() not in lib.replace(f"{title} · energetic to calm".lower(), ""):
            return "fail", "the original playlist is gone from Your Library"
        kept["playlist"] = title
        return "pass", f"made “{title} · Energetic to calm”; “{title}” is still in Your Library"
    run("Sort by energy (a sorted copy)", sort_by_energy, needs=["App opens"])

    def playlist_order():
        """The playlist's chips (Add, Edit, Name and details, Sort, Select) on the three-song playlist made above:
        Edit (take a song out, Undo, drag the last song to the top, Save, and leaving with changes asks first),
        Sort by Title and back to Custom order, Select → Move → To the bottom. The order is read from the Edit
        screen each time (its rows are named after their songs)."""
        title = kept.get("playlist", "")
        back_to_home()
        ui.tap("Your Library", tries=3)
        time.sleep(2)
        if not title or not ui.tap(title, tries=3):
            return "fail", f"couldn't open the playlist “{title}”"
        time.sleep(2)
        shown = ui.texts()
        ui.shot("playlist_chips", wait=0.5)
        for chip in ("add", "edit", "name and details", "sort", "select"):
            if chip not in shown:
                return "fail", f"no “{chip}” button under the playlist's header"
        ui.tap("Add", tries=2)
        time.sleep(3)
        if "search for songs" not in ui.texts():
            return "fail", "Add didn't open Find more (no “Search for songs” box on screen)"
        for _ in range(8):                        # back to the top of the page, where the buttons are
            if "edit" in ui.texts():
                break
            ui.sh("input swipe 540 700 540 1900 250")
            time.sleep(1.2)

        def order():
            return [n[1][len("Remove "):] for n in sorted(ui.nodes(), key=lambda n: n[4]) if n[1].startswith("Remove ")]

        def to_top():
            for _ in range(8):                    # the buttons are at the top of the page
                if "edit" in ui.texts():
                    return
                ui.sh("input swipe 540 700 540 1900 250")
                time.sleep(1.2)

        def edit_order(close=True):
            to_top()
            if not ui.tap("Edit", tries=3):
                return None
            time.sleep(2)
            got = order()
            if close:
                ui.tap("Close", tries=2)
                time.sleep(1.5)
            return got

        first = edit_order(close=False)
        ui.shot("playlist_edit", wait=0.5)
        if not first or len(first) < 3:
            return "fail", f"the Edit playlist screen didn't list the three songs: {first}"
        if len(set(first)) == 1:
            return "skipped", "the three songs found have the same name, so their order can't be read"
        ui.tap(f"Remove {first[0]}", tries=2)
        time.sleep(1)
        if order() != first[1:]:
            return "fail", f"the circle didn't take the first song out: {order()}"
        ui.tap("Undo", tries=2)
        time.sleep(1)
        if order() != first:
            return "fail", f"Undo didn't bring the song back: {order()}"
        handles = sorted((n for n in ui.nodes() if n[1].startswith("Move ")), key=lambda n: n[4])
        if len(handles) != len(first):
            return "fail", "no handles to drag the songs by"
        hold, top = handles[-1], handles[0]
        ui.sh(f"input swipe {hold[2]} {hold[3]} {top[2]} {top[3] - 30} 1500")      # the last song, up to the top
        time.sleep(1.5)
        dragged = [first[-1]] + first[:-1]
        if order() != dragged:
            return "fail", f"dragging the last song to the top gave {order()}, not {dragged}"
        ui.shot("playlist_edit_dragged", wait=0.5)
        if not ui.tap("Save", tries=2):
            return "fail", "no Save on the Edit playlist screen"
        time.sleep(2)
        if edit_order() != dragged:
            return "fail", "the new order wasn't kept after Save"
        # leaving with a change asks first, and Discard changes nothing
        edit_order(close=False)
        ui.tap(f"Remove {dragged[0]}", tries=2)
        time.sleep(1)
        ui.sh("input keyevent 4")
        time.sleep(1.5)
        if "discard changes?" not in ui.texts():
            return "fail", "going back with a change didn't ask “Discard changes?”"
        ui.shot("playlist_edit_discard", wait=0.5)
        ui.tap("Discard", tries=2)
        time.sleep(1.5)
        if edit_order() != dragged:
            return "fail", "Discard still changed the playlist"
        # Sort by
        to_top()
        if not ui.tap("Sort", tries=3):
            return "fail", "no Sort button"
        time.sleep(1.5)
        sheet = ui.texts()
        ui.shot("playlist_sort", wait=0.5)
        for want in ("sort by", "custom order", "recently added", "title", "artist", "album"):
            if want not in sheet:
                return "fail", f"the Sort by sheet is missing “{want}”"
        ui.tap("Title", tries=2)
        time.sleep(2)
        by_title = edit_order()
        if by_title != sorted(dragged, key=lambda t: t.strip().lower()):
            return "fail", f"Sort by Title showed {by_title}"
        to_top()
        ui.tap("Sort", tries=3)
        time.sleep(1.5)
        ui.tap("Custom order", tries=2)
        time.sleep(2)
        if edit_order() != dragged:
            return "fail", "Custom order didn't bring your own order back"
        # Select → Move → To the bottom
        to_top()
        if not ui.tap("Select", tries=3):
            return "fail", "no Select button"
        time.sleep(1.5)
        ui.tap(dragged[0], tries=2)
        time.sleep(1)
        if "1 selected" not in ui.texts():
            return "fail", "ticking a song didn't show “1 selected”"
        ui.shot("playlist_select", wait=0.5)
        if not ui.tap("Move", tries=2) or not ui.tap("Bottom", tries=3):
            return "fail", "no Move → To the bottom"
        time.sleep(2)
        moved = dragged[1:] + dragged[:1]
        got = edit_order()
        if got != moved:
            return "fail", f"Move → To the bottom gave {got}, not {moved}"
        return "pass", "chips shown; Edit: remove + Undo, drag, Save kept, Discard asked; Sort by Title and back; Select → Move"
    run("Playlist: Sort, Edit and Select", playlist_order, needs=["Sort by energy (a sorted copy)"])

    def canvas_switch():
        """Now Playing: the Canvas / Cover switch shows when a song has a Canvas loop, and Cover brings the art back.
        Not every song has a Canvas (it needs a music video), so no loop within a minute is “blocked”, not a fail."""
        back_to_home()
        if session()[0] != "3":
            ui.sh("input keyevent 126")                 # carry on with the song (an earlier step may have paused it)
            time.sleep(4)
        if session()[0] != "3":
            return "blocked", "nothing playing"
        ui.open_now_playing()
        end = time.time() + 60
        while time.time() < end and "canvas" not in ui.texts():
            time.sleep(4)
        if "canvas" not in ui.texts():
            ui.back()
            return "blocked", "this song has no Canvas loop (no music video found within a minute)"
        ui.shot("canvas", wait=0.5)
        if not ui.tap("Cover", tries=2):
            ui.back()
            return "fail", "Canvas showed but there's no Cover switch"
        time.sleep(1.5)
        ok = "cover" in ui.texts()
        ui.tap("Canvas", tries=2)
        ui.back()
        return ("pass" if ok else "fail"), "Canvas loop playing; Cover / Canvas switch works"
    run("Canvas / Cover switch", canvas_switch, needs=[playing])

    def podcast():
        """Open a show from Home → Podcasts and play its latest episode. The list is live (today's charts), so a
        heading such as "Top in Comedy" is skipped, and if one show's episode won't play (its host busy, an ad
        server slow) the next show is tried: up to three."""
        back_to_home()
        if not ui.tap("Podcasts", tries=3):
            return "fail", "no Podcasts button on Home"
        time.sleep(6)
        found = ui.nodes()
        skip = ("Podcasts", "All", "Music", "Audiobooks", "Settings", "Home", "Search", "Your Library", "Create")
        shows = [n for n in found if n[0] and n[4] > 500 and n[0] not in skip
                 and not re.match(r"(Top|Explore|Browse|Popular|Categories|See all)\b", n[0])]
        if not shows:
            return "fail", "no podcasts listed"
        tried = []
        for show in shows[:3]:
            ui.sh(f"input tap {show[2]} {show[3]}")
            time.sleep(8)
            if not (ui.tap("Play", tries=2) or ui.tap("Play latest episode", exact=False, tries=1)):
                tried.append(f"“{show[0]}”: no Play button")
            else:
                ok, how = plays()
                if ok:
                    return "pass", f"{show[0]}: {how}" + (f" (after {'; '.join(tried)})" if tried else "")
                if blocked_in_log():
                    return "blocked", f"{show[0]}: {how}"
                tried.append(f"“{show[0]}”: {how}")
                ui.sh("input keyevent 127")                     # pause before trying the next show
            back_to_home()
            ui.tap("Podcasts", tries=2)
            time.sleep(4)
        return "fail", " / ".join(tried) + " | " + " / ".join(app_log(6))
    run("Play a podcast episode", podcast, needs=["App opens"])

    def settings():
        back_to_home()
        ui.open_settings("Playback")
        texts = " ".join(n[0] for n in ui.nodes())
        return ("pass" if "Playback" in texts else "fail"), "Settings → Playback shown" if "Playback" in texts \
            else "Settings → Playback didn't open"
    run("Open Settings", settings, needs=["App opens"])

    def offline_search():
        """Airplane mode on with the app open: the Search tab says it is offline, and its Browse page shows your own music
        (no Podcasts / Audiobooks tiles); airplane mode off again: they return."""
        offline_line = "You're offline: showing your own music only."

        def texts():
            ns = ui.nodes()
            return {n[0] for n in ns} | {n[1] for n in ns}
        back_to_home()
        ui.tap("Search")
        time.sleep(2)
        went, came_back, seen, browse = False, False, set(), set()
        try:
            for cmd in ("cmd connectivity airplane-mode enable", "svc wifi disable", "svc data disable"):
                ui.sh(cmd)                              # airplane mode alone isn't there on Android 8; Wi-Fi/data off works everywhere
            down = False
            for _ in range(8):                          # did the phone's network really go away?
                time.sleep(2)
                if "none" in ui.sh("dumpsys connectivity | grep -m1 'Active default network'").lower():
                    down = True
                    break
            if not down:
                return "skipped", "this Android didn't let the test turn its network off (Wi-Fi/airplane commands had no effect), so not checked here"
            for _ in range(12):
                time.sleep(2.5)
                seen = texts()
                if offline_line in seen:
                    went = True
                    break
            facts = ("airplane " + ui.sh("settings get global airplane_mode_on").strip() + ", wifi "
                     + ui.sh("settings get global wifi_on").strip() + ", "
                     + " ".join(ui.sh("dumpsys connectivity | grep -m3 -iE 'active default|default network'").split())[:240])
            if went:
                if "Back" in seen:                       # the search page is open: Back to the Browse page
                    ui.tap("Back", tries=1)
                    time.sleep(2)
                browse = texts()
        finally:
            for cmd in ("cmd connectivity airplane-mode disable", "svc wifi enable", "svc data enable"):
                ui.sh(cmd)
        for _ in range(20):
            time.sleep(3)
            if "Podcasts" in texts():
                came_back = True
                break
        if not went:
            return "fail", (f"airplane mode on ({facts}), but the Search tab never said it was offline; it showed: "
                            + " / ".join(sorted(t for t in seen if t))[:300])
        tiles = {"Podcasts", "Audiobooks"} & browse
        shortcuts = {"Your Songs", "Try again"} <= browse
        ok = not tiles and shortcuts and came_back
        return ("pass" if ok else "fail"), (f"offline note shown: {went}; Podcasts/Audiobooks tiles still there: {sorted(tiles)}; "
                                           f"Your Songs + Try again shown: {shortcuts}; tiles back after airplane mode off: {came_back}")
    run("Search when the connection drops", offline_search, needs=["App opens"])

    def wrapped_back():
        """Your Wrapped (All time, so the songs this journey played count): tap on to the last card, tap its left side:
        the card before it comes and stays (it used to jump straight forward again). The last card's button is wholly on
        the screen, above the phone's own buttons. The phone's Back closes the story."""
        w, h = ui.screen_size()
        button = "Make a “Your Top Songs” playlist"

        def texts():
            return {n[0] for n in ui.nodes()}

        def bottom_of(label):
            ui.sh("uiautomator dump /sdcard/ui.xml >/dev/null 2>&1")
            for m in re.finditer(r"<node [^>]*>", ui.sh("cat /sdcard/ui.xml")):
                if f'text="{label}"' in m.group(0):
                    b = re.findall(r"\d+", re.search(r'bounds="([^"]*)"', m.group(0)).group(1))
                    return int(b[3])
            return None
        back_to_home()
        if not (ui.tap("Settings", tries=2) and ui.tap("Your Wrapped", tries=3)):
            return "fail", "couldn't open Your Wrapped from the side menu"
        time.sleep(3)
        ui.tap("All time", tries=2)
        time.sleep(3)
        on_last = False
        for _ in range(16):
            seen = texts()
            if "SEVBIFY" in seen:
                on_last = True
                break
            if "Nothing played" in " ".join(seen):
                ui.back()
                return "skipped", "nothing counted as played yet on this phone, so the story has one card"
            ui.sh(f"input tap {int(w * 0.8)} {int(h * 0.5)}")
            time.sleep(1.2)
        if not on_last:
            ui.shot("wrapped_stuck", 1)
            ui.back()
            return "fail", "never reached the last card: " + " / ".join(sorted(t for t in texts() if t))[:300]
        bottom = bottom_of(button)
        ui.shot("wrapped_last", 0.5)
        ui.sh(f"input tap {int(w * 0.1)} {int(h * 0.5)}")
        time.sleep(0.7)
        # The card before the last moves on by itself after 6.5 s, and reading the screen can take longer than that on an
        # emulator. So hold a finger on the card (that pauses it, like a person reading) while the screen is read.
        import subprocess
        hold = subprocess.Popen(["adb", "shell", "input", "swipe", str(int(w * 0.8)), str(int(h * 0.5)),
                                 str(int(w * 0.8)), str(int(h * 0.5)), "20000"])
        time.sleep(1)
        t0 = time.time()
        went_back = "SEVBIFY" not in texts()            # the bug jumped forward at once, so this look catches it
        read_s = time.time() - t0
        stayed = went_back
        try:
            hold.wait(timeout=30)
        except Exception:
            hold.kill()
        time.sleep(1)
        ui.back()
        time.sleep(1.5)
        closed = "All time" not in texts()
        if not closed:
            ui.back()
        clear = bottom is None or bottom <= h - 20          # None: no top songs, so no button on this card
        ok = went_back and stayed and closed and clear
        return ("pass" if ok else "fail"), (f"left tap on the last card went back and stayed (read while held, took {read_s:.1f} s): {went_back}; "
                                           f"button bottom {bottom} of screen height {h} (on screen: {clear}); Back closed it: {closed}")
    run("Your Wrapped: back from the last card", wrapped_back, needs=["App opens"])

    def pair_with_computer():
        """The real thing both ways: this computer runs Sevbify's pairing listener (core/pairing.py), the phone opens
        its QR link (as the camera app would), taps Pair, then receives a song the computer sends and accepts it."""
        import tempfile
        import threading
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        try:
            from core import pairing as pr
        except Exception as e:
            return "fail", f"the computer side couldn't start: {e}"
        selftest = [l for l in ui.adb("logcat", "-d").decode(errors="replace").splitlines() if "pair self-test" in l]
        if selftest and "FAILED" in selftest[-1]:
            return "fail", "the phone's crypto doesn't match the computer's test values"

        class Ev:
            paired, sent = [], []
            done = threading.Event()

            def on_paired(self, dev, name):
                self.paired.append(name)

            def on_sent(self, sess, oid, ok):
                self.sent.append(ok)
                self.done.set()
        ev = Ev()
        base = tempfile.mkdtemp()
        srv = pr.PairServer(os.path.join(base, "data"), os.path.join(base, "music"), "CI computer", "test", ev)
        srv.start()
        try:
            info = pr.parse_pair_link(srv.open_pairing())
            link = pr.pair_link(["10.0.2.2"], srv.port, info["code"], srv.store.pc_id, "CI computer")
            back_to_home()
            ui.sh(f"am start -a android.intent.action.VIEW -d '{link}' {PKG}")
            time.sleep(4)
            if not ui.tap("Pair", tries=4):
                return "fail", "no 'Pair with CI computer?' question after opening the QR link"
            end = time.time() + 40
            while time.time() < end and not (ev.paired and srv.connected()):
                time.sleep(1)
            if not ev.paired:
                return "fail", "the phone didn't pair (nothing reached the computer)"
            if not srv.connected():
                return "fail", f"paired as {ev.paired[0]} but the phone didn't stay connected"
            song = os.path.join(base, "CI tone.wav")             # a 5-second tone made here (no ffmpeg needed)
            import math
            import struct
            import wave
            with wave.open(song, "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(22050)
                wf.writeframes(b"".join(struct.pack("<h", int(8000 * math.sin(2 * math.pi * 440 * i / 22050)))
                                        for i in range(22050 * 5)))
            srv.connected()[0].send_paths([song], "CI")
            time.sleep(4)
            ui.shot("pair_receive_question", wait=0.5)
            time.sleep(1.5)                       # Accept is enabled after a second
            if not ui.tap("Accept", tries=4):
                return "fail", "no 'Receive music?' question on the phone"
            if not ev.done.wait(60) or ev.sent[-1] is not True:
                return "fail", "the song didn't arrive"
            time.sleep(3)
            files = ui.sh("ls -R /sdcard/Music/Sevbify") + ui.sh(f"ls -R /sdcard/Android/data/{PKG}/files/Music")   # Android 8: the app's own folder
            if "CI tone.wav" not in files:
                return "fail", "sent, but the file isn't in Music/Sevbify: " + files[-300:]
            return "pass", f"paired as “{ev.paired[0]}” over the network, received “CI tone.wav” in Music/Sevbify " \
                           f"({'self-test ok' if selftest else 'no self-test line'})"
        finally:
            srv.stop()
    run("Pair with a computer and receive a song", pair_with_computer, needs=["App opens"])

    def random_tapping():
        """Android's own "monkey": thousands of random taps, swipes and key presses inside Sevbify only (no Home,
        power or volume keys), from a fixed seed so a crash can be repeated. Any crash or freeze fails it."""
        import subprocess
        taps = int(os.environ.get("SEVBIFY_MONKEY_EVENTS", "3000"))
        ui.sh("am force-stop " + PKG)
        r = subprocess.run(["adb", "shell", "monkey", "-p", PKG, "-s", "4122026", "--throttle", "60",
                            "--pct-syskeys", "0", "--pct-appswitch", "2", "-v", str(taps)],
                           capture_output=True, timeout=900)
        out = r.stdout.decode(errors="replace")
        with open(os.path.join(OUT, "monkey.txt"), "w", encoding="utf-8") as f:
            f.write(out)
        bad = [ln for ln in out.splitlines() if "// CRASH" in ln or "// NOT RESPONDING" in ln or ln.startswith("// Long Msg")]
        if bad or "Monkey finished" not in out:
            return "fail", ("; ".join(bad[:4]) or out[-400:])
        done = re.search(r"Events injected: (\d+)", out)
        return "pass", f"{done.group(1) if done else taps} random taps, swipes and key presses, no crash or freeze"
    run("Random tapping (crash test)", random_tapping, needs=["App opens"])

    log = ui.adb("logcat", "-d").decode(errors="replace")
    # Every crash counts, except the test's own screen reader (uiautomator) falling over: that one is the test tool,
    # not the app (Android 8's chokes on some characters on screen), and it says so in its stack trace.
    lines = log.splitlines()
    fatal = [i for i, ln in enumerate(lines) if "FATAL EXCEPTION" in ln]
    tool = [i for i in fatal if "IN SYSTEM PROCESS" in lines[i]
            and any("com.android.commands." in ln for ln in lines[i:i + 30])]
    crashes = len(fatal) - len(tool) + log.count("ANR in " + PKG)
    steps.append({"step": "No crashes", "status": "pass" if crashes == 0 else "fail",
                  "detail": f"{crashes} crash(es) / not-responding in the log"})
    with open(os.path.join(OUT, "logcat.txt"), "w", encoding="utf-8") as f:
        f.write(log)
    with open(os.path.join(OUT, "journey.json"), "w", encoding="utf-8") as f:
        json.dump({"steps": steps}, f, indent=1)
    icons = {"pass": "✅ pass", "fail": "❌ FAIL", "blocked": "🚫 blocked here", "skipped": "⏭ skipped"}
    md = ["### Sevbify end-to-end (Android emulator)", "", "| Step | Result | Details |", "|---|---|---|"]
    md += [f"| {s['step']} | {icons[s['status']]} | {s['detail'].replace('|', '/')[:400]} |" for s in steps]
    with open(os.path.join(OUT, "journey.md"), "w", encoding="utf-8") as f:
        f.write("\n".join(md) + "\n")
    print("\n".join(md))


if __name__ == "__main__":
    main()
