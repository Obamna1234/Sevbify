"""Walk through the Android app on an emulator and save a screenshot of each screen (plus screen recordings).

Run by .github/workflows/android-screens.yml (needs adb and a running emulator with Sevbify installed).
Finds buttons by their text / description (uiautomator), so it keeps working when layouts move.
Usage: python tools/android_screens.py <out_dir>
"""
import os
import re
import subprocess
import sys
import time

OUT = sys.argv[1] if len(sys.argv) > 1 else "screens"
PKG = "com.obamna1234.sevbify"
os.makedirs(OUT, exist_ok=True)
log = open(os.path.join(OUT, "steps.txt"), "w")


def adb(*args, check=False):
    r = subprocess.run(["adb", *args], capture_output=True, timeout=120)
    return r.stdout


def sh(cmd):
    return adb("shell", cmd).decode(errors="replace")


def note(text):
    print(text, flush=True)
    log.write(text + "\n")
    log.flush()


n = [0]


def shot(name, wait=2.5):
    time.sleep(wait)
    clear_anr()
    n[0] += 1
    path = os.path.join(OUT, f"{n[0]:02d}_{name}.png")
    with open(path, "wb") as f:
        f.write(adb("exec-out", "screencap", "-p"))
    note(f"screenshot {path}")


def nodes():
    sh("uiautomator dump /sdcard/ui.xml >/dev/null 2>&1")
    xml = sh("cat /sdcard/ui.xml")
    out = []
    for m in re.finditer(r"<node [^>]*>", xml):
        a = dict(re.findall(r'(\w[\w-]*)="([^"]*)"', m.group(0)))
        b = re.findall(r"\d+", a.get("bounds", ""))
        if len(b) == 4:
            x1, y1, x2, y2 = map(int, b)
            out.append((a.get("text", ""), a.get("content-desc", ""), (x1 + x2) // 2, (y1 + y2) // 2, y1))
    return out


def clear_anr(found=None):
    """The emulator is slow on GitHub's machines; Android may show "System UI isn't responding". Wait it out."""
    found = found if found is not None else nodes()
    # Sevbify's own "YouTube isn't working" question (core/engine_fix.py): YouTube refuses GitHub's computers, so it
    # can pop up over any step. It's answered the way a person who doesn't want to download anything would.
    titles = [nd[0] for nd in found if nd[0].startswith(("A fix for ", "The fix for "))
              or nd[0].endswith(" isn't working right now")]
    if titles:
        for button in ("Not now", "Later", "OK"):
            hit = next((nd for nd in found if nd[0] == button), None)
            if hit:
                sh(f"input tap {hit[2]} {hit[3]}")
                note(f"answered '{button}' to: {titles[0]}")
                time.sleep(2)
                return True
    box = next((nd[0] for nd in found if "isn't responding" in nd[0]), None)
    if box:
        # Another app (on GitHub's emulator, usually Pixel Launcher in the background) keeps freezing: close it,
        # it isn't what's being tested. Sevbify itself gets "Wait", so a slow start isn't counted as a crash.
        button = "Wait" if "Sevbify" in box else "Close app"
        for nd in found:
            if nd[0] == button:
                sh(f"input tap {nd[2]} {nd[3]}")
                note(f"answered '{button}' to: {box}")
                time.sleep(2)
                return True
    return False


def tap(label, exact=True, index=0, below=0, tries=4):
    for _ in range(tries):
        found = nodes()
        if clear_anr(found):
            found = nodes()
        hits = [nd for nd in found
                if (nd[0] == label or nd[1] == label if exact else label.lower() in (nd[0] + " " + nd[1]).lower())
                and nd[4] >= below]
        if len(hits) > index:
            _, _, x, y, _ = hits[index]
            sh(f"input tap {x} {y}")
            note(f"tap '{label}' at {x},{y}")
            return True
        time.sleep(2)
    note(f"!! couldn't find '{label}'")
    return False


def back():
    sh("input keyevent 4")
    time.sleep(1.5)


def type_text(text):
    sh("input text " + text.replace(" ", "%s"))
    time.sleep(0.5)
    sh("input keyevent 66")


def open_settings(page=None):
    """Logo → profile menu (slides in) → Settings and privacy → a category page."""
    tap("Home"); tap("Settings", tries=2)
    tap("Settings and privacy", tries=2)
    if page and not tap(page, tries=2):
        swipe_up()                    # the last groups (Help and troubleshooting, About) are below the fold
        time.sleep(1)
        tap(page, tries=2)


def swipe_up():
    sh("input swipe 540 1700 540 700 300")


def step(name, fn):
    try:
        fn()
    except Exception as exc:          # one broken step must not lose the other screenshots
        note(f"!! step {name} failed: {exc}")


def hide_keyboard():
    if "mInputShown=true" in sh("dumpsys input_method | grep mInputShown"):
        back()


def screen_size():
    size = re.findall(r"(\d+)x(\d+)", sh("wm size"))
    return tuple(map(int, size[-1])) if size else (1080, 2400)


def tap_first_song():
    """The first song under the "Songs" heading of the search results."""
    found = nodes()
    heads = [nd for nd in found if nd[0] == "Songs" and nd[4] > 400]
    if not heads:
        note("!! no Songs heading")
        return False
    y0 = heads[-1][4] + 60
    rows = [nd for nd in found if nd[0] and nd[4] > y0 and nd[0] not in ("Songs", "More")]
    if not rows:
        note("!! no song rows")
        return False
    _, _, x, y, _ = rows[0]
    sh(f"input tap {x} {y}")
    note(f"tap first song '{rows[0][0]}'")
    return True


def song_rows():
    """The song rows under the "Songs" heading of the search results: [(title, x, y)]."""
    found = nodes()
    heads = [nd for nd in found if nd[0] == "Songs" and nd[4] > 400]
    if not heads:
        return []
    y0 = heads[-1][4] + 60
    return [(nd[0], nd[2], nd[3]) for nd in found if nd[0] and nd[4] > y0 and nd[0] not in ("Songs", "More")]


def long_press(x, y, ms=900):
    sh(f"input swipe {x} {y} {x} {y} {ms}")
    time.sleep(1.5)


def texts():
    """Every text and description on screen, as one lower-case string (for "is X showing?")."""
    clear_anr()
    return " | ".join(f"{n[0]} {n[1]}" for n in nodes()).lower()


def open_now_playing():
    w, h = screen_size()
    found = nodes()
    bar = [nd for nd in found if nd[0] == "Home" and nd[4] > h * 0.8]
    top = bar[0][4] if bar else int(h * 0.92)
    mini = [nd for nd in found if nd[0] and top - 260 < nd[4] < top - 20]
    if mini:
        m = max(mini, key=lambda nd: nd[4])        # the mini player sits right above the bar (not a tile above it)
        sh(f"input tap {m[2]} {m[3]}")
        note(f"open now playing via '{m[0]}'")
    else:
        sh(f"input tap {w // 2} {top - 110}")
        note("open now playing (no mini player text found)")


def main():
    clear_anr()
    sh(f"monkey -p {PKG} -c android.intent.category.LAUNCHER 1")
    time.sleep(15)                    # first start unpacks Python
    clear_anr()
    if any(nd[0] == "Quick tour" for nd in nodes()):          # first start: the small welcome card above the player
        shot("welcome", 1)
        tap("Quick tour", tries=1)                                  # the guide, on its Quick tour
        time.sleep(2)
        shot("tour", 1)
        tap("Next", tries=1)
        shot("tour_2", 1)
        tap("Video", tries=1)                                       # the how-to video; its controls fade away
        time.sleep(5)
        shot("tour_video", 1)
        tap("Close", tries=2)                                       # ✕: back to the app, not in every screenshot after this
        time.sleep(1)
    shot("home", 4)

    def podcasts_chip():
        if tap("Podcasts"):
            shot("home_podcasts", 6)
        tap("Audiobooks")
        shot("home_audiobooks", 8)
        tap("All")
    step("home_chips", podcasts_chip)

    def search_and_play():
        tap("Search")
        shot("search_browse")
        tap("What do you want to listen to?")
        time.sleep(2)
        sh("input text monkeys%sspinning%smonkeys")   # openly licensed music only (Kevin MacLeod), song covers not people
        time.sleep(10)
        hide_keyboard()
        shot("search_results", 3)
        if tap_first_song():
            shot("after_tapping_song", 5)
            if tap("Play full songs", tries=2):
                note("accepted full songs")
            shot("playing_mini_player", 15)
    step("search_and_play", search_and_play)

    def now_playing():
        open_now_playing()
        shot("now_playing", 5)
        shot("now_playing_later", 15)          # does the time move? (playback really running)
        swipe_up()
        shot("now_playing_scrolled")
        if tap("Queue"):
            shot("queue")
            back()
        if tap("More"):
            shot("now_playing_menu")
            back()
        if tap("Share", tries=2):
            shot("share_sheet", 8)
            back()
        if tap("Connect to a device", tries=2):
            shot("connect_sheet", 3)
            back()
        swipe_up(); swipe_up()
        shot("lyrics_card", 6)
        if tap("Show lyrics", tries=1):
            shot("lyrics_full", 3)
            back()
        back()
        shot("after_closing_now_playing")
    step("now_playing", now_playing)

    def download_song():
        tap("Search")
        found = nodes()
        mores = [nd for nd in found if nd[1] == "More"]
        if mores:
            sh(f"input tap {mores[0][2]} {mores[0][3]}")
            shot("song_menu")
            if tap("Download", tries=2):
                shot("downloading", 10)
                shot("download_later", 60)
    step("download", download_song)

    def artist():
        tap("Search")
        if tap("Chris Zabriskie", tries=2):
            shot("artist_page", 8)
            back()
    step("artist", artist)

    def genre():
        tap("Clear", tries=1)
        hide_keyboard()
        tap("Rock", tries=2)
        shot("genre_page", 10)
        back()
    step("genre", genre)

    def library():
        tap("Your Library")
        shot("library")
        tap("Your Songs")
        shot("your_songs", 3)
        if tap("More", index=1, tries=1):
            shot("your_songs_menu")
            back()
        back()
        tap("To download", tries=1) and (shot("to_download"), back())
    step("library", library)

    def create_playlist():
        tap("Create", below=1500)
        shot("create_sheet")
        if tap("Playlist", tries=1):
            shot("name_playlist")
            sh("input text Road%strip")
            time.sleep(1)
            tap("Save", tries=1) or tap("Create", tries=1)
            shot("new_playlist", 3)
            back()
    step("create", create_playlist)

    def cc_album_link():
        """A Deezer album of openly licensed music (Chris Zabriskie), looked up now (only CC music in screenshots)."""
        import json as _json
        import urllib.parse as _up
        import urllib.request as _ur
        try:
            q = _up.quote("Chris Zabriskie")
            with _ur.urlopen(f"https://api.deezer.com/search/album?q={q}&limit=10", timeout=20) as r:
                data = _json.loads(r.read())
            for a in data.get("data") or []:
                if (a.get("artist") or {}).get("name", "").lower() == "chris zabriskie" and a.get("nb_tracks", 0) >= 5:
                    return a["link"]
        except Exception as e:
            note(f"!! Deezer album lookup failed: {e}")
        return ""

    def import_link():
        link = cc_album_link()
        if not link:
            return
        sh(f"am start -a android.intent.action.SEND -t text/plain --es android.intent.extra.TEXT "
           f"{link} {PKG}")
        shot("import_from_share", 6)
        tap("Import", tries=2)
        shot("import_result", 20)
        if tap("Download", tries=2):
            shot("download_choice", 3)
            if tap("Choose songs", tries=2):
                shot("choose_songs", 3)
                back()
        back()
    step("import", import_link)

    def podcast():
        tap("Home")
        tap("Podcasts")
        time.sleep(4)
        if tap("The Daily", tries=2):
            shot("podcast_show", 10)
            found = [nd for nd in nodes() if nd[1] == "Play"]
            if found:
                sh(f"input tap {found[0][2]} {found[0][3]}")
                shot("podcast_playing", 12)
            back()
        tap("All")
    step("podcast", podcast)

    def settings():
        tap("Home")
        tap("Settings")
        shot("profile_menu", 2)                      # the profile menu sliding in
        tap("Settings and privacy", tries=2)
        shot("settings")
        tap("Privacy and profile", tries=2)
        shot("settings_privacy")
        back()
        tap("Playback", tries=2)
        shot("settings_playback")
        back()
        back()
    step("settings", settings)

    def offline():
        open_settings("Privacy and profile")
        found = [nd for nd in nodes() if nd[0] == "Online"]
        if found:
            w, _ = screen_size()
            sh(f"input tap {int(w * 0.9)} {found[0][3] + 30}")
            back(); back()
            tap("Search")
            sh("input text radiohead")
            time.sleep(6)
            hide_keyboard()
            shot("offline_search", 2)
            open_settings("Privacy and profile")
            sh(f"input tap {int(w * 0.9)} {found[0][3] + 30}")
            back(); back()
    step("offline", offline)

    def background_and_return():
        sh("input keyevent 3")             # Home button: app goes to the background, music keeps playing
        time.sleep(5)
        sh("cmd statusbar expand-notifications")
        shot("notification_controls", 3)
        sh("cmd statusbar collapse")
        sh(f"am kill {PKG}")               # Android reclaims the app's memory (it's in the background)
        time.sleep(3)
        sh(f"monkey -p {PKG} -c android.intent.category.LAUNCHER 1")
        shot("reopened_after_kill", 12)
    step("background", background_and_return)

    def podcast_search_order():
        tap("Search")
        tap("Clear", tries=1)
        tap("What do you want to listen to?", tries=2)
        sh("input text bad%sfriends")
        time.sleep(8)
        hide_keyboard()
        tap("Podcasts", below=300, tries=2)
        shot("podcast_search_bad_friends", 8)
    # (No screenshot of podcast search results: show covers are often photos of real people.)

    def audiobook_open():
        tap("Home")
        tap("Audiobooks")
        time.sleep(8)
        found = [nd for nd in nodes() if nd[0] and nd[4] > 300 and nd[0] not in
                 ("All", "Music", "Podcasts", "Audiobooks", "Popular free audiobooks", "Find free audiobooks")]
        if found:
            sh(f"input tap {found[0][2]} {found[0][3]}")
            note(f"open book '{found[0][0]}'")
            shot("audiobook_page", 12)
            back()
        tap("All")
    step("audiobook_open", audiobook_open)

    def watch_video_button():
        tap("Home")
        tap("Podcasts")
        time.sleep(4)
        if tap("The Daily", tries=2):
            time.sleep(6)
            if tap("Watch video", tries=2):
                shot("watch_video_result", 25)
            back()
        tap("All")
    step("watch_video", watch_video_button)

    def settings_quality():
        open_settings("Media quality")
        shot("settings_quality")
        back()
        tap("Data-saving and offline", tries=2)
        shot("settings_offline")
        back(); back()
    step("settings_quality", settings_quality)

    def new_features():
        # Song radio page (••• → Go to song radio)
        tap("Search"); tap("Clear", tries=1)
        tap("What do you want to listen to?", tries=2)
        sh("input text zabriskie"); time.sleep(8); hide_keyboard()
        mores = [nd for nd in nodes() if nd[1] == "More" and nd[4] > 400]
        if mores:
            sh(f"input tap {mores[0][2]} {mores[0][3]}")
            shot("song_menu_radio", 3)
            if tap("Go to song radio", tries=2):
                shot("radio_page", 12)
                swipe_up(); shot("radio_page_songs", 3)
                back()
        # Recent searches (the search above was remembered)
        tap("Search"); tap("Clear", tries=1); hide_keyboard()
        shot("recent_searches", 3)
        # Artist page with releases
        tap("What do you want to listen to?", tries=2)
        sh("input text zabriskie"); time.sleep(8); hide_keyboard()
        if tap("Chris Zabriskie", tries=2):
            shot("artist_top", 10)
            tap("See more", tries=1) and shot("artist_see_more", 3)
            for i in range(4):
                swipe_up()
            shot("artist_releases", 4)
            back()
        # Genre page play button
        tap("Search"); tap("Clear", tries=1); hide_keyboard()
        if tap("Rock", tries=2):
            shot("genre_play", 10)
            back()
        # Podcasts and audiobooks explore
        tap("Home"); tap("Podcasts")
        time.sleep(8); swipe_up(); shot("podcasts_explore", 6); swipe_up(); shot("podcasts_explore_more", 6)
        tap("Audiobooks"); time.sleep(8); swipe_up(); shot("audiobooks_explore", 6)
        tap("All")
        # Create a folder: name first, then hold it for its menu
        tap("Create", below=1500)
        if tap("Folder", tries=2):
            shot("name_folder", 3)
            sh("input text Mixes"); time.sleep(1)
            tap("Create", tries=2)
            time.sleep(2)
        tap("Your Library")
        found = [nd for nd in nodes() if nd[0] == "Mixes"]
        if found:
            sh(f"input swipe {found[0][2]} {found[0][3]} {found[0][2]} {found[0][3]} 900")   # long press
            shot("folder_menu", 3)
            back()
        # Settings: profile section
        open_settings("Privacy and profile")
        swipe_up()
        shot("settings_profile", 3)
        back(); back()
        # Spotify-style motion: swipe between Home's filters, Library grid and Sort by
        tap("Home")
        w, h = screen_size()
        sh(f"input swipe {int(w * 0.8)} {int(h * 0.5)} {int(w * 0.15)} {int(h * 0.5)} 250")
        shot("home_swiped_to_music", 3)
        sh(f"input swipe {int(w * 0.15)} {int(h * 0.5)} {int(w * 0.8)} {int(h * 0.5)} 250")
        tap("Your Library")
        tap("Show as grid", tries=2)
        shot("library_grid", 2)
        tap("Show as list", tries=2)
        tap("Recents", tries=2)
        shot("sort_by_sheet", 2)
        back()
    step("new_features", new_features)

    def rotate():
        sh("settings put system accelerometer_rotation 0")
        sh("settings put system user_rotation 1")
        shot("landscape", 4)
        sh("settings put system user_rotation 0")
        time.sleep(2)
    step("rotate", rotate)

    def tour_extras():
        # Pictures for the feature tour: Support the artist, and pairing with a computer.
        tap("Search")
        found = nodes()
        mores = [nd for nd in found if nd[1] == "More"]
        if mores:
            sh(f"input tap {mores[0][2]} {mores[0][3]}")
            time.sleep(1.5)
            if tap("Support the artist", tries=2):
                shot("support_sheet", 10)
            back()
        open_settings("Your computer")
        shot("settings_computer", 3)
        back(); back()
    step("tour_extras", tour_extras)


if __name__ == "__main__":
    main()
    log.close()
