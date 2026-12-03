## What's new in beta.49

Everything below is on Windows, macOS, Linux, Android and iPhone unless it says otherwise.

**Listening**
- **Full songs from the start:** no more "play full songs?" question when you first play something.
- **Preview (30 s):** right-click a song on the computer (or use the song's ••• menu on phones) and choose
  **Preview (30 s)**. Your song pauses and a small player opens with a clear "Preview" badge, a slider you can drag,
  Restart, Add to queue, Save, **Play full song** and **Close**. Close picks your song up where it was.
- **Canvas on phones** fills the screen properly (no more stretched video), and you can switch between Canvas and
  the album cover.
- **Saved in:** the green ✓ next to a liked song now lets you add it to, or remove it from, any of your playlists,
  like Spotify.
- **Ad-free podcasts:** if the ad-free copy of an episode stalls, Sevbify carries on with the podcast's own
  recording (computer and Android).

**Sort by energy** (a playlist's ••• menu → Sort by energy…)
- Choose **Energetic → Easing down → Calm**, **Calm → Ramping up → Energetic** or **Mixed energies throughout**.
- Sevbify makes a sorted copy (for example "Road trip · Energetic to calm"). Your original playlist stays exactly
  as it is, and you can still move songs around in the copy.

**When YouTube or SoundCloud stop working**
- Sevbify checks straight away for a newer download engine (yt-dlp), tells you what it found, and offers to
  install it. Your own music files and downloaded songs keep playing as normal, and so do songs from Bandcamp.

**Phones**
- A shorter first-start guide, smoother swipes, and a debug log you can save from Settings.
- **Android:** this version is signed with a new security key as well as the original one. Update as usual: your
  phone accepts it, and your music, playlists and settings are kept (Android 8 included).

**Computer**
- Fixed: Sevbify could freeze when you started something new while an online song had stalled loading.

Before release, every version is now tested automatically end to end on Windows, macOS, Ubuntu, an Android 14
emulator, the oldest supported Android (8.0), and updating from the last release with your library kept.

## Install

**Windows**
1. Under **Assets** below, download **Sevbify-Windows-Setup.exe** and open it. If Windows says "Windows protected
   your PC", click **More info** → **Run anyway** (the app isn't signed yet). No admin password is needed.
2. To remove it later: Settings → Apps → Sevbify → Uninstall (it asks whether to keep your playlists and settings).
   Prefer no installer? **Sevbify-Windows.zip** still works: extract it and double-click **Sevbify.exe**.

**macOS** (Apple Silicon)
1. Download **Sevbify-Mac.dmg**, open it and drag **Sevbify** onto **Applications** (or use
   **Sevbify-macOS.zip**). To remove it, drag it from Applications to the Bin.
2. The first time, right-click Sevbify → **Open** → **Open** (or System Settings → Privacy & Security → Open Anyway).

**Linux** (64-bit, Ubuntu 22.04 or newer, or similar)
1. Install VLC: `sudo apt install vlc` (Fedora: `sudo dnf install vlc`, Arch: `sudo pacman -S vlc`).
2. Download **Sevbify-Linux.tar.gz**, extract it, and run `./Sevbify` in the `Sevbify` folder. `./install.sh` adds
   it to your app menu.

**Android**
1. On your phone, download **Sevbify-Android.apk** from Assets and open it. Allow your browser to install apps if
   asked, then tap **Install** (if Play Protect warns about an unknown app, tap **Install anyway**).
2. Open Sevbify and allow **Music and audio** and **Notifications**.

**iPhone / iPad** (iOS 16 or newer, free with SideStore or AltStore)
1. Install SideStore (sidestore.io) or AltStore (altstore.io).
2. On your iPhone, download **Sevbify-iOS.ipa** from Assets in Safari, then in SideStore / AltStore: **My Apps → +**
   and choose it. Turn on Developer Mode if iOS asks.
3. For updates: Sevbify's Settings → Sevbify updates → **Add Sevbify to SideStore**.
4. With a free Apple ID, SideStore / AltStore refreshes the app every 7 days.

After installing, Sevbify offers new versions itself. Your playlists, settings and music are kept.

The first time you pair a phone, your computer may ask whether Sevbify may use the network (Windows firewall,
macOS), and your iPhone asks about devices on your local network: choose **Allow**.

## Please use it responsibly

Only download music you have the right to download, for example songs you've bought, that the artist offers for
free, or that are openly licensed. Sevbify isn't affiliated with any music service it works with.
