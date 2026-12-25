"""Photograph the real Android app (the demo build: made-up music, covers and podcast) for each step of the
how-to video and the release pictures. Runs on the emulator in .github/workflows/demo-pictures.yml.

    python tools/demo/android_demo.py <out folder>

Every picture is the app as it really is: the steps tap the same buttons a person would. A step that can't be done
says so in steps.txt and leaves its picture out (nothing is drawn in its place).
"""
import json
import os
import sys
import time

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
sys.path.insert(0, ROOT)
OUT = sys.argv[1] if len(sys.argv) > 1 else "demo-android"
sys.argv = [sys.argv[0], OUT]
import android_screens as ui  # noqa: E402  (adb helpers: tap by text, nodes, screenshots)

PKG = ui.PKG
SONGS = json.load(open(os.path.join(ROOT, "tools", "demo", "songs.json"), encoding="utf-8"))
BY_TITLE = {s[0]: s for s in SONGS}
PLAYLISTS = [
    ("Road Trip", ["Golden Hour Drive", "Summer Static", "Electric Coast", "Coastline", "Afterglow", "Blue Arcade",
                   "Neon Rain", "Level Up"]),
    ("Chill Evenings", ["Low Tide", "Slow Bloom", "Night Garden", "Soft Light", "Moon Garden", "Paper Planes"]),
    ("Focus Flow", ["Polar Signal", "Cold Air", "Paper Satellites", "Static Hearts"]),
    # longer than one screen: for the checks that only go wrong on a long list (dragging, the Add button)
    ("Long Drive", list(dict.fromkeys(s[0] for s in SONGS))),
]
DEEZER = "https://www.deezer.com/playlist/1234567"


def shot(name, wait=2.0):
    time.sleep(wait)
    ui.clear_anr()
    path = os.path.join(OUT, name + ".png")
    with open(path, "wb") as f:
        f.write(ui.adb("exec-out", "screencap", "-p"))
    ui.note(f"picture {name}")


def has(text):
    return text.lower() in ui.texts()


def wait_for(text, seconds=30):
    end = time.time() + seconds
    while time.time() < end:
        if has(text):
            return True
        time.sleep(1.5)
    return False


def home():
    """Back to the Home tab (Back only while the tab bar is hidden: Back on Home would leave the app)."""
    ui.hide_keyboard()
    for _ in range(4):
        if ui.tap("Home", tries=1):
            break
        ui.back()
    if PKG not in ui.sh("dumpsys window | grep mCurrentFocus"):
        ui.sh(f"monkey -p {PKG} -c android.intent.category.LAUNCHER 1")
        time.sleep(4)
    time.sleep(1.5)


def lib_root():
    """Your Library's own first page (the tab remembers the last playlist you opened there)."""
    ui.tap("Your Library")
    time.sleep(1.5)
    for _ in range(4):
        if has("Recents") or has("Playlists"):
            return
        ui.back()
        time.sleep(1)


def open_link(uri, action="android.intent.action.VIEW"):
    if action.endswith("SEND"):
        ui.sh(f"am start -a {action} -t text/plain --es android.intent.extra.TEXT '{uri}' {PKG}")
    else:
        ui.sh(f"am start -a {action} -d '{uri}' {PKG}")
    time.sleep(4)
    dismiss_tips()


def dismiss_tips():
    """One-time tips (e.g. Android Auto, on the second start): a person reads it and taps Later."""
    if has("Sevbify on Android Auto"):
        shot("car_tip", 0.5)
        ui.tap("Later", tries=2)


def step(name, fn):
    ui.note(f"== {name}")
    try:
        fn()
    except Exception as exc:          # one broken step must not lose the others
        ui.note(f"!! {name} failed: {exc}")


def first_start():
    """The small welcome card, then the guide: Quick tour and the video."""
    ui.sh(f"monkey -p {PKG} -c android.intent.category.LAUNCHER 1")
    time.sleep(18)
    ui.clear_anr()
    if not wait_for("Quick tour", 20):
        ui.note("!! no welcome card on the first start")
        return
    shot("welcome", 1)
    ui.tap("Quick tour")
    shot("tour_1", 2)
    ui.tap("Next")
    shot("tour_2", 1.5)
    ui.tap("Video")
    shot("tour_video_start", 1)
    shot("tour_video_playing", 5)          # the controls have faded away by now
    ui.tap("Close", tries=2)


def show_origins():
    """Settings → Content and display → Show where playlists came from (a person turns it on to see the colours)."""
    home()
    ui.open_settings("Content and display")
    time.sleep(1.5)
    shot("origins_setting", 1)
    found = ui.nodes()
    row = next((n for n in found if n[0] == "Show where playlists came from"), None)
    if row:
        sw = [n for n in found if abs(n[3] - row[3]) < 80 and n[2] > row[2] and not n[0]]
        x, y = (sw[-1][2], sw[-1][3]) if sw else (1000, row[3])
        ui.sh(f"input tap {x} {y}")
        time.sleep(1)
        shot("origins_setting_on", 1)
    home()


def playlists():
    """A friend's shared playlists (sevbify:// links, opened like a person taps one), each saved with Import."""
    from core import share_playlist
    for k, (name, titles) in enumerate(PLAYLISTS):
        songs = [{"title": t, "artist": BY_TITLE[t][1], "album": BY_TITLE[t][2]} for t in titles]
        open_link(share_playlist.playlist_link(name, songs))
        if k == 0:
            shot("shared_link", 1)
        # the page is titled "Import" too: the button is the second one
        if not ui.tap("Import", index=1, tries=3):
            ui.tap("Import", tries=1)
        time.sleep(4)
        if k == 0:
            shot("playlist_saved", 1)
    home()


def search():
    ui.tap("Search")
    shot("search_a", 2)
    ui.tap("What do you want to listen to?", tries=2)
    time.sleep(1)
    ui.sh("input text golden%shour")
    time.sleep(6)
    ui.hide_keyboard()
    shot("search_b", 2)


def preview():
    """A song that isn't on the phone yet (from the imported Deezer playlist): ⋮ → Preview (30 s)."""
    lib_root()
    if not ui.tap("Neon Nights", tries=3):
        return
    time.sleep(3)
    if not ui.tap("More", index=1, tries=3):            # index 0 is the playlist's own ⋮
        return
    shot("preview_menu", 1)
    if ui.tap("Preview (30 s)", tries=3):
        shot("preview_a", 4)
        shot("preview_b", 6)
        ui.tap("Close", tries=2)
    home()


def now_playing():
    home()
    lib_root()
    ui.tap("Road Trip", tries=3)
    shot("nowplaying_a", 3)
    ui.tap("Play", tries=3)
    time.sleep(4)
    shot("playing_playlist", 2)
    ui.open_now_playing()
    shot("nowplaying_b", 4)
    ui.back()


def saved():
    home()
    if not has("Add to Liked Songs") and not has("Saved in…"):
        ui.open_now_playing()                     # the same ⊕ is on Now playing
        time.sleep(2)
    if ui.tap("Add to Liked Songs", tries=3):
        time.sleep(2)
        shot("saved_a", 1)
    if ui.tap("Saved in…", tries=3):
        shot("saved_b", 2)
        ui.tap("Done", tries=2)


def listen_a_while():
    """Play through Road Trip for a few minutes (Made for you is made from what you play)."""
    for _ in range(8):
        time.sleep(35)
        ui.sh("input keyevent 87")             # next song


def discover():
    home()
    time.sleep(3)
    shot("home", 1)
    for _ in range(3):
        if has("Made for you"):
            break
        ui.swipe_up()
        time.sleep(1)
    if not has("Made for you"):
        ui.note("!! no Made for you yet (it needs more listening than this run has)")
        return
    shot("discover_a", 1)
    if ui.tap("Discover Weekly", exact=False, tries=2):
        shot("discover_b", 4)
        ui.back()


def import_deezer():
    """Share a Deezer playlist link to Sevbify (as from the Deezer app): Import, filled in."""
    open_link(DEEZER, "android.intent.action.SEND")
    wait_for("Found", 30)                    # the link is looked at first: what it is, before anything is imported
    shot("import_a", 2)
    ui.tap("Import", tries=3, below=400)     # the green button, not the page's title of the same name
    if wait_for("Neon Nights", 40):
        shot("import_b", 3)
    home()


def library():
    lib_root()
    shot("origins_a", 3)
    ui.tap("On this phone", tries=2)
    shot("offline_a", 2)
    ui.tap("On this phone", tries=1)
    ui.tap("Road Trip", tries=2)
    shot("offline_b", 3)
    home()


def change_source():
    """Playlist ••• → Change source link: the sheet, and a link that isn't a music site being refused."""
    lib_root()
    if not ui.tap("Neon Nights", tries=3):
        ui.note("!! no imported playlist to change the link of")
        return
    time.sleep(2)
    if not (ui.tap("More", tries=3) and ui.tap("Change source link", tries=3)):
        ui.note("!! no Change source link")
        home()
        return
    shot("change_source_a", 2)
    ui.tap("https://…", tries=2)             # the box (its hint), wherever the sheet put it
    ui.sh("input text 'https://example.com/list.txt'")
    time.sleep(1)
    ui.hide_keyboard()
    if ui.tap("Check link", tries=3):
        shot("change_source_refused", 3)
    ui.tap("Cancel", tries=2)
    home()


def wrapped():
    """Your Wrapped: the first card and the last one (its button above the phone's own buttons)."""
    home()
    if not (ui.tap("Settings", tries=2) and ui.tap("Your Wrapped", tries=3)):
        ui.note("!! no Your Wrapped")
        return
    shot("wrapped_a", 3)
    ui.tap("All time", tries=2)
    time.sleep(2)
    w, h = ui.screen_size()
    for _ in range(14):
        if any(n[0] == "SEVBIFY" for n in ui.nodes()):
            break
        ui.sh(f"input tap {int(w * 0.8)} {int(h * 0.5)}")
        time.sleep(1.2)
    shot("wrapped_last", 1)
    ui.back()
    home()


def playlist_order():
    """The playlist's own buttons: the chips, Sort by, Edit playlist (a song taken out, then the Discard question)
    and Select with one song ticked. Nothing is saved."""
    lib_root()
    ui.tap("Chill Evenings", tries=3)
    shot("playlist_chips", 2)
    if ui.tap("Sort", tries=3):
        shot("playlist_sort", 2)
        ui.tap("Title", tries=2)
        shot("playlist_sorted", 2)
        if ui.tap("Sort", tries=3):
            ui.tap("Custom order", tries=2)
            time.sleep(1.5)
    if ui.tap("Edit", tries=3):
        shot("playlist_edit", 2)
        ui.tap("Remove Low Tide", tries=2)
        shot("playlist_edit_removed", 1.5)
        ui.sh("input keyevent 4")
        shot("playlist_discard", 1.5)
        ui.tap("Discard", tries=2)
        time.sleep(1.5)
    if ui.tap("Select", tries=3):
        time.sleep(1)
        ui.sh("input swipe 540 1500 540 900 300")          # the songs sit below the cover: bring them up
        time.sleep(1)
        ui.tap("Slow Bloom", tries=2)
        shot("playlist_select", 1.5)
        if ui.tap("Move", tries=2):
            shot("playlist_select_move", 1.5)
        ui.sh("input keyevent 4")
        time.sleep(1)
        ui.sh("input keyevent 4")
        time.sleep(1)
    long_playlist()
    home()


def long_playlist():
    """On a playlist longer than the screen: "Add" brings Find more into view; in Edit, a song dragged to the very
    top lands there, one dragged down five places lands there, and one held at the bottom edge makes the list roll.
    Each check writes OK or !! (nothing is saved)."""
    def rows():
        return [n[1][len("Remove "):] for n in sorted(ui.nodes(), key=lambda n: n[4]) if n[1].startswith("Remove ")]

    def handles():
        return sorted((n for n in ui.nodes() if n[1].startswith("Move ")), key=lambda n: n[4])

    def check(what, ok, detail=""):
        ui.note(("OK " if ok else "!! ") + what + (": " + str(detail) if detail and not ok else ""))

    lib_root()
    if not ui.tap("Long Drive", tries=3):
        ui.note("!! no Long Drive playlist")
        return
    time.sleep(2)
    ui.tap("Add", tries=2)
    time.sleep(3)
    check("Add on a long playlist brings Find more into view", has("search for songs"))
    shot("playlist_add_long", 1)
    lib_root()
    ui.tap("Long Drive", tries=3)
    time.sleep(2)
    check("coming back to the playlist starts at its top (buttons in view)", has("name and details"))
    for _ in range(8):
        if has("name and details"):
            break
        ui.sh("input swipe 540 700 540 1900 250")
        time.sleep(1.2)
    if not ui.tap("Edit", tries=3):
        ui.note("!! no Edit on the long playlist")
        return
    time.sleep(2)
    v, h = rows(), handles()
    if len(v) < 8 or len(h) != len(v):
        ui.note(f"!! the long playlist shows {len(v)} rows and {len(h)} handles")
        return
    # the second song, dragged above the first (and beyond the top of the list)
    ui.sh(f"input swipe {h[1][2]} {h[1][3]} {h[0][2]} {h[0][3] - 120} 1200")
    time.sleep(1.5)
    want = [v[1], v[0]] + v[2:]
    got = rows()
    check("a song dragged to the very top lands first", got[:6] == want[:6], got[:6])
    shot("playlist_long_drag_top", 0.5)
    # the first song, dragged down five places
    v, h = rows(), handles()
    ui.sh(f"input swipe {h[0][2]} {h[0][3]} {h[5][2]} {h[5][3] + 10} 1500")
    time.sleep(1.5)
    want = v[1:6] + [v[0]] + v[6:]
    got = rows()
    check("a song dragged down five places lands there", got[:8] == want[:8], got[:8])
    # held at the bottom edge: the list rolls on by itself
    v, h = rows(), handles()
    low = h[-1][3]
    ui.sh(f"input motionevent DOWN {h[2][2]} {h[2][3]}")
    for step in range(1, 9):
        ui.sh(f"input motionevent MOVE {h[2][2]} {h[2][3] + (low - h[2][3]) * step // 8}")
    time.sleep(2.5)
    shot("playlist_long_drag_edge", 0)
    ui.sh(f"input motionevent UP {h[2][2]} {low}")
    time.sleep(1.5)
    got = rows()
    check("held at the bottom edge, the list rolled", bool(got) and got[0] != v[0], got[:3])
    check("the held song left its old place", v[2] not in got[:3], got[:4])
    shot("playlist_long_after_edge", 0.5)
    ui.tap("Close", tries=2)
    time.sleep(1.5)
    check("leaving after dragging asks Discard changes?", has("discard changes?"))
    ui.tap("Discard", tries=2)
    time.sleep(1.5)


def energy():
    lib_root()
    ui.tap("Chill Evenings", tries=3)
    time.sleep(2)
    if not (ui.tap("More", tries=3) and ui.tap("Sort by energy…", tries=3)):
        ui.note("!! no Sort by energy…")
        return
    shot("energy_a", 2)
    ui.tap("Create sorted playlist", tries=3)
    if wait_for("Measure now", 20):
        shot("energy_ask", 1)
        ui.tap("Measure now", tries=2)
    shot("energy_running", 6)
    end = time.time() + 240
    while time.time() < end and not has("energetic to calm"):
        time.sleep(4)
    lib_root()
    if has("energetic to calm"):
        ui.tap("Chill Evenings · Energetic to calm", tries=2)
        shot("energy_b", 3)
    home()


def blend():
    """A friend's Blend link (their taste) opened on this phone: the Blend of both of you."""
    from core import share_playlist
    listens = [[s[1], s[0], 1764000000 + i * 600] for i, s in enumerate(SONGS) for _ in range(1 + i % 3)]
    open_link(share_playlist.taste_link(listens, "Sam"))
    shot("blend_a", 2)
    ui.tap("Import", tries=2) or ui.tap("Blend", exact=False, tries=2)
    shot("blend_b", 4)
    home()
    ui.tap("Create", tries=2)
    shot("create_sheet", 1)
    ui.back()


def podcast():
    ui.tap("Search")
    clear = next((n for n in ui.nodes() if n[1] == "Clear"), None)
    ui.tap("Clear", tries=1)                              # the box empties
    time.sleep(1)
    if clear:                                             # the box itself, left of its ✕
        ui.sh(f"input tap {max(200, clear[2] - 420)} {clear[3]}")
    else:
        ui.tap("What do you want to listen to?", tries=2)
    time.sleep(1)
    ui.sh("input text the%squiet%shour")
    time.sleep(5)
    ui.hide_keyboard()
    if not has("Podcasts"):                               # the row of chips is longer than the screen: slide it along
        chips = [n for n in ui.nodes() if "Songs" in (n[0], n[1])]
        chip = min(chips, key=lambda n: n[3]) if chips else None          # the chip is above the "Songs" heading
        if chip:
            ui.sh(f"input swipe 900 {chip[3]} 200 {chip[3]} 400")
            time.sleep(1)
    ui.tap("Podcasts", tries=2)
    time.sleep(3)
    shot("podcast_search", 1)
    if ui.tap("The Quiet Hour", tries=3):
        shot("podcast_a", 4)
        ui.tap("Follow", tries=2)
        time.sleep(1)
        shot("podcast_followed", 1)
    home()
    lib_root()
    ui.tap("Podcasts", tries=2)
    shot("podcast_b", 2)
    ui.tap("Podcasts", tries=1)
    home()


def pair_and_profile():
    ui.open_settings("Your computer")
    shot("pair_a", 3)
    home()
    ui.open_settings("Privacy and profile")
    shot("profile_a", 2)
    for _ in range(3):
        if has("Export"):
            break
        ui.swipe_up()
        time.sleep(1)
    shot("profile_b", 1)
    home()


def swipe_up():
    w, h = ui.screen_size()
    ui.sh(f"input swipe {w // 2} {int(h * .72)} {w // 2} {int(h * .30)} 350")
    time.sleep(1.2)


def search_rows():
    """Further down a search, like Spotify's: Show all songs, then the Albums and Playlists rows; an album opens."""
    ui.tap("Search")
    time.sleep(1.5)
    for _ in range(4):                                   # the tab remembers the last page opened in it (a podcast)
        if has("What do you want to listen to?") or has("golden hour"):
            break
        ui.back()
    if not has("golden hour"):
        ui.tap("What do you want to listen to?", tries=2)
        time.sleep(1)
        ui.sh("input text golden%shour")
        time.sleep(6)
        ui.hide_keyboard()
    ui.tap("All", tries=2)                               # the chip chosen last time (Podcasts) is remembered
    time.sleep(3)
    for _ in range(6):
        if has("Summer Static (Deluxe)") and has("Neon Nights"):
            break
        swipe_up()
    shot("search_rows", 1)
    if ui.tap("Summer Static (Deluxe)", tries=2):
        shot("search_album", 4)
        ui.back()
    if ui.tap("Neon Nights", tries=2):
        shot("search_playlist", 4)
        ui.back()
    home()


def find_more():
    """Under a playlist's songs: Find more → search → Add (like Spotify's "Find more")."""
    lib_root()
    if not ui.tap("Road Trip", tries=3):
        return
    time.sleep(3)
    for _ in range(8):
        if has("Find more"):
            break
        swipe_up()
    if not ui.tap("Find more", tries=2):
        home()
        return
    shot("find_more_open", 1.5)                          # the page brings the search to the top by itself
    ui.tap("Search for songs", tries=2)
    time.sleep(1)
    ui.sh("input text low")
    shot("find_more_typing", 6)                          # with the keyboard up
    ui.hide_keyboard()
    shot("find_more", 2)
    if ui.tap("Add", tries=2):
        shot("find_more_added", 2)
    home()


def import_profile():
    """Create → Import → Profile: every public playlist on a (made-up) Deezer profile, with progress and a summary."""
    home()
    ui.tap("Create", tries=2)
    shot("import_menu", 1.5)
    if not ui.tap("Profile", tries=2):
        ui.back()
        return
    shot("import_profile_a", 1.5)
    ui.tap("Paste the link here", tries=2)
    ui.sh("input text 'https://www.deezer.com/profile/4242'")
    ui.hide_keyboard()
    ui.tap("Find playlists", tries=2)
    if not wait_for("Select all", 30):
        shot("import_profile_problem", 1)
        home()
        return
    shot("import_profile_b", 1.5)
    ui.tap("Import 6 playlists", tries=2)
    shot("import_progress", 0.4)
    if wait_for("Import finished", 90):
        shot("import_summary", 1.5)
        ui.tap("Done", tries=2)
    lib_root()
    shot("import_profile_library", 2)
    home()


def bad_link():
    """A link Sevbify can't use: the reason is written under the box, above the keyboard."""
    home()
    ui.tap("Create", tries=2)
    if not ui.tap("Playlist", index=1, tries=2):
        ui.back()
        return
    ui.tap("Paste the link here", tries=2)
    ui.sh("input text 'https://example.com/not-music'")
    ui.tap("Find", tries=2)
    wait_for("doesn't know that link", 15)
    shot("import_problem", 1)
    home()


def settings_pages():
    """Settings grouped like Spotify's; Help and troubleshooting; the equaliser's own page; the two source switches."""
    home()
    ui.open_settings()
    shot("settings", 1.5)
    swipe_up()
    if ui.tap("Help and troubleshooting", tries=2):
        shot("settings_help", 2)
        ui.back()
    ui.sh("input swipe 500 600 500 1700 300")                  # back to the top of Settings
    time.sleep(1)
    if ui.tap("Playback", tries=2):
        if ui.tap("Equaliser", tries=2):
            shot("equaliser", 1.5)
            w, h = ui.screen_size()
            ui.sh(f"input swipe {int(w * 0.3)} {int(h * 0.30)} {int(w * 0.3)} {int(h * 0.22)} 400")     # drag one dot up
            shot("equaliser_dragged", 1)
            ui.back()
        ui.back()
    if ui.tap("Data-saving and offline", tries=2):
        for _ in range(4):
            if has("Download and stream from"):
                break
            swipe_up()
        shot("settings_sources", 1)
        ui.back()
    home()


def pick_playlists():
    """Your Library's pencil: tick two playlists, the bar, More, and the delete question (answered Cancel)."""
    home()
    lib_root()
    if not ui.tap("Choose playlists", tries=3):
        return
    shot("pick_a", 2)
    for name in ("Cold Mornings", "Arcade Hours"):
        ui.tap(name, tries=2)
    shot("pick_b", 2)
    if ui.tap("More", tries=2):
        shot("pick_more", 3)
        ui.back()
    if ui.tap("Add to folder", tries=2):
        shot("pick_folder", 3)
        ui.back()
    if ui.tap("Delete", tries=2):
        shot("pick_delete", 3)
        ui.tap("Cancel", tries=2)
    ui.tap("Stop choosing", tries=2)


def share():
    """Share a song: the card, which link, Copy link, the phone's own apps, More."""
    home()
    lib_root()
    for _ in range(4):
        if has("Neon Nights"):
            break
        swipe_up()
    if ui.tap("Neon Nights", tries=2):
        time.sleep(1.5)
        ui.tap("Play", tries=3)
        time.sleep(5)
        ui.open_now_playing()
        time.sleep(2)
        if ui.tap("Share", tries=3):
            shot("share", 4)
            ui.back()
        ui.back()
    home()


def main():
    os.makedirs(OUT, exist_ok=True)
    step("first start", first_start)
    step("playlists", playlists)
    step("show origins", show_origins)
    step("search", search)
    step("now playing", now_playing)
    step("saved", saved)
    step("listen", listen_a_while)
    step("discover", discover)
    step("import", import_deezer)
    step("preview", preview)
    step("library", library)
    step("change source link", change_source)
    step("wrapped", wrapped)
    step("playlist order", playlist_order)
    step("energy", energy)
    step("blend", blend)
    step("podcast", podcast)
    step("pair and profile", pair_and_profile)
    step("search rows", search_rows)
    step("find more", find_more)
    step("import profile", import_profile)
    step("bad link", bad_link)
    step("settings pages", settings_pages)
    step("share", share)
    step("pick", pick_playlists)
    ui.note("done")


if __name__ == "__main__":
    main()
