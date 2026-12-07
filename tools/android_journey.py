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
    """The app's own "Playback status" (Settings → About and updates): why the release build says a song didn't play."""
    back_to_home()
    ui.open_settings("About and updates")
    time.sleep(2)
    seen = []
    for _ in range(15):                # "Playback status" is near the bottom of the page, above its Copy button
        found = ui.nodes()
        for n in found:
            if n[0] and n[0] not in seen:
                seen.append(n[0])
        if "Copy" in {n[0] for n in found} and "Playback status" in seen:
            break
        ui.swipe_up()
        time.sleep(1)
    back_to_home()
    if "Playback status" not in seen:
        return "(couldn't reach Playback status in Settings → About and updates)"
    after = seen[seen.index("Playback status") + 1:]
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
        ui.sh("input keyevent 126")                             # and carry on, for the next steps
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
        if per_hour <= 144 and idle <= 5:
            return "pass", detail
        # Over the limit counting every app: not proof against Sevbify (other apps may have used the data).
        return ("fail" if whose == "Sevbify" else "blocked"), detail

    run("Data used while streaming", data_use, needs=["Pause and resume"])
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
