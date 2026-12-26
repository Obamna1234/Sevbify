# End-to-end reports

Build run 51879361813, checked 2026-12-26 03:00 UTC

## e2e-android-8
### Sevbify end-to-end (Android emulator)

| Step | Result | Details |
|---|---|---|
| Update from the last release keeps your library | ⏭ skipped | this build is debug-signed (not main), so it can't update the released app; checked on main builds |
| App opens | ✅ pass | on screen: Settings, All, Music, Podcasts, Audiobooks, ♪, Your Songs, Popular right now, Christmas Time Is Here, Vince Guaraldi Trio, All I Want for Christmas Is You, Mariah Carey, Blue Christmas, Elvis Presley, Welcome to Sevbify. Search for a song, make a playlist with Create (+), or import one from Spotify under Your Library. Songs on your phone show up in Your Songs., Home, Home, Search, Searc |
| Stream a song (Bandcamp) | 🚫 blocked here | the website refused this cloud computer; never playing within 90 s (state=0, title=null) / connected=true  playing=false  playWhenReady=false  state=IDLE  out=This phone&#10;02:18:25  full song not found: YouTube is blocking this connection for now (try again later or on another network) / Candlepower / Chris Zabriskie / Home / Search / Your Library / Create |
| Stream a song (YouTube) | ✅ pass | playing “Monkeys Spinning Monkeys, Kevin MacLeod, Monkeys Spinning Monkeys”, position moved 5997 ms in 6 s |
| Pause and resume | ✅ pass | paused: state=2, held=True; resumed: playing “Monkeys Spinning Monkeys, Kevin MacLeod, Monkeys Spinning Monkeys”, position moved 6097 ms in 4 s |
| Next song from another app (car / Bluetooth) | ✅ pass | 'Monkeys Spinning Monkeys, Kevin MacLeod, Monkeys Spinning Monkeys' → 'Monkeys Spinning Monkeys, Kevin MacLeod, 25 Years (Volume 2)'; playing “Monkeys Spinning Monkeys, Kevin MacLeod, 25 Years (Volume 2)”, position moved 6101 ms in 5 s |
| Close Sevbify and open it again: the song is still there | ✅ pass | 'Monkeys Spinning Monkeys' shown again, silent until asked; Play carried on with it: playing “Monkeys Spinning Monkeys, Kevin MacLeod, 25 Years (Volume 2)”, position moved 6223 ms in 4 s |
| The song from last time is shown again, not playing | ⏭ skipped | this build doesn't let the test write into the app's folder: run-as: package not debuggable: com.obamna1234.sevbify
 |
| Data used while streaming | ⏭ skipped | measured on the newer emulator only (keeps the Android 8 run short) |
| Preview a song (30 s) | ✅ pass | card shown, your song paused (state 0) and carried on after Close (state 0) |
| Saved in (like Spotify's ✓) | ✅ pass | ⊕ saved it to Liked Songs; ✓ opened Saved in with Liked Songs ticked; Done closed it |
| Sort by energy (a sorted copy) | ✅ pass | made “My Playlist #2 · Energetic to calm”; “My Playlist #2” is still in Your Library |
| Playlist: Sort, Edit and Select | ✅ pass | chips shown; Edit: remove + Undo, drag, Save kept, Discard asked; Sort by Title and back; Select → Move |
| Canvas / Cover switch | 🚫 blocked here | nothing playing |
| Play a podcast episode | ✅ pass | The Daily: playing “A Start-Up Brought Prehistoric Wolves Back to Life. Or Did It?, The Daily, The Daily”, position moved 6100 ms in 6 s |
| Open Settings | ✅ pass | Settings → Playback shown |
| Search when the connection drops | ⏭ skipped | this Android didn't let the test turn its network off (Wi-Fi/airplane commands had no effect), so not checked here |
| Your Wrapped: back from the last card | ✅ pass | left tap on the last card went back and stayed (read while held, took 1.2 s): True; button bottom 2217 of screen height 2400 (on screen: True); Back closed it: True |
| Pair with a computer and receive a song | ✅ pass | paired as “Android SDK built for x86_64” over the network, received “CI tone.wav” in Music/Sevbify (no self-test line) |
| Random tapping (crash test) | ✅ pass | 3000 random taps, swipes and key presses, no crash or freeze |
| No crashes | ✅ pass | 0 crash(es) / not-responding in the log |

## e2e-android
### Sevbify end-to-end (Android emulator)

| Step | Result | Details |
|---|---|---|
| Update from the last release keeps your library | ⏭ skipped | this build is debug-signed (not main), so it can't update the released app; checked on main builds |
| App opens | ✅ pass | on screen: Settings, All, Music, Podcasts, Audiobooks, ♪, Your Songs, Popular right now, Christmas Time Is Here, Vince Guaraldi Trio, All I Want for Christmas Is You, Mariah Carey, Blue Christmas, Elvis Presley, Welcome to Sevbify. Search for a song, make a playlist with Create (+), or import one from Spotify under Your Library. Songs on your phone show up in Your Songs., Home, Home, Search, Searc |
| Stream a song (Bandcamp) | 🚫 blocked here | the website refused this cloud computer; never playing within 90 s (state=0, title=) / connected=true  playing=false  playWhenReady=false  state=IDLE  out=This phone&#10;02:41:26  full song not found: YouTube is blocking this connection for now (try again later or on another network)&#10;&#10;YouTube doesn't seem to be working with Sevbify right now. It may have changed something on its side; an u |
| Stream a song (YouTube) | ✅ pass | playing “Monkeys Spinning Monkeys, Kevin MacLeod, Monkeys Spinning Monkeys”, position moved 6059 ms in 6 s |
| Pause and resume | ✅ pass | paused: state=2, held=True; resumed: playing “Monkeys Spinning Monkeys, Kevin MacLeod, Monkeys Spinning Monkeys”, position moved 6110 ms in 4 s |
| Next song from another app (car / Bluetooth) | ✅ pass | 'Monkeys Spinning Monkeys, Kevin MacLeod, Monkeys Spinning Monkeys' → 'Monkeys Spinning Monkeys, Kevin MacLeod, 25 Years (Volume 2)'; playing “Monkeys Spinning Monkeys, Kevin MacLeod, 25 Years (Volume 2)”, position moved 6069 ms in 5 s |
| Close Sevbify and open it again: the song is still there | ✅ pass | 'Monkeys Spinning Monkeys' shown again, silent until asked; Play carried on with it: playing “Monkeys Spinning Monkeys, Kevin MacLeod, 25 Years (Volume 2)”, position moved 6110 ms in 4 s |
| The song from last time is shown again, not playing | ⏭ skipped | this build doesn't let the test write into the app's folder: run-as: package not debuggable: com.obamna1234.sevbify
 |
| Data used while streaming | 🚫 blocked here | no song was playing to measure |
| Preview a song (30 s) | ✅ pass | card shown, your song paused (state 0) and carried on after Close (state 0) |
| Saved in (like Spotify's ✓) | ✅ pass | ⊕ saved it to Liked Songs; ✓ opened Saved in with Liked Songs ticked; Done closed it |
| Sort by energy (a sorted copy) | ✅ pass | made “My Playlist #2 · Energetic to calm”; “My Playlist #2” is still in Your Library |
| Playlist: Sort, Edit and Select | ✅ pass | chips shown; Edit: remove + Undo, drag, Save kept, Discard asked; Sort by Title and back; Select → Move |
| Canvas / Cover switch | 🚫 blocked here | nothing playing |
| Play a podcast episode | ✅ pass | The Daily: playing “A Start-Up Brought Prehistoric Wolves Back to Life. Or Did It?, The Daily, The Daily”, position moved 6139 ms in 6 s |
| Open Settings | ✅ pass | Settings → Playback shown |
| Search when the connection drops | ✅ pass | offline note shown: True; Podcasts/Audiobooks tiles still there: []; Your Songs + Try again shown: True; tiles back after airplane mode off: True |
| Your Wrapped: back from the last card | ✅ pass | left tap on the last card went back and stayed (read while held, took 2.0 s): True; button bottom 2280 of screen height 2400 (on screen: True); Back closed it: True |
| Pair with a computer and receive a song | ✅ pass | paired as “sdk_gphone64_x86_64” over the network, received “CI tone.wav” in Music/Sevbify (no self-test line) |
| Random tapping (crash test) | ✅ pass | 3000 random taps, swipes and key presses, no crash or freeze |
| No crashes | ✅ pass | 0 crash(es) / not-responding in the log |

## e2e-macos-latest
### macOS

| Step | Result | Details |
|---|---|---|
| App opens | ✅ pass | window open, 0 songs in the library |
| Search the web | ✅ pass | 1 results, first: Chris Zabriskie - Candlepower |
| Stream a song (Bandcamp) | 🚫 blocked here | refused by the website: not found on Bandcamp, YouTube or SoundCloud (Bandcamp link search failed: Bandcamp refused this connection for now; YouTube link search failed: ERROR: [youtube] iTvbUtT8Ivk: Sign in to confirm you’re not a bot. This helps protect our community. Use --cookies-from-browser or  |
| Stream a song (YouTube) | 🚫 blocked here | YouTube refused this computer (ERROR: [youtube] LrM_Y39Gmhk: Sign in to confirm you’re not a bot. This helps protect our community. Use --cookies-from-browser or --cookies for the authenticat); played from SoundCloud instead |
| Pause, resume and seek | ✅ pass | pause held, resumed, seek to 1:00 worked |
| Make a playlist | ✅ pass | playlist “Journey playlist” with 1 song(s) |
| Download a song | 🚫 blocked here | refused by the website (Bandcamp asked this test computer to prove it's a browser; home connections aren't asked):  /   Bandcamp download failed: Bandcamp page: Bandcamp asked this connection to prove it's a browser (a Client Challenge); yt-dlp: ERROR: [Bandcamp] candlepower: Got client challenge we |
| Find, follow and play a podcast | ✅ pass | NPR News Now: 4 episodes, followed: True, latest episode: position moved 5903 ms in 6 s |
| Podcast filter, search and sort | ✅ pass | 4 episodes; in progress: 0; '9pm' finds 1; oldest-first sort: True |
| Download a podcast episode | ✅ pass | “9pm ET, December 25 / The latest headlines from NPR” saved as 2026-12-26 - 9pm ET, December 25  The latest headlines from NPR.opus (1661 KB), in the Podcasts folder: True |
| Your own music plays | ✅ pass | Chris Zabriskie - Candlepower: position moved 4998 ms in 5 s |
| Open Settings | ✅ pass | settings page shown |
| Search when the connection drops | ✅ pass | when the connection dropped: tiles hidden True, shortcuts ['Clear recent searches', 'Candlepower Chris Zabriskie Chris Zabriskie', 'Your Songs', 'Recently played']; when it came back: tiles shown True |
| Change a playlist's source link | ✅ pass | bad text refused 8/8; share text accepted True; link in use refused True; changed and kept every song True ['One', 'Three', 'Four', 'Two']; menu entries True; undo True. Not covered here: reading a real site. |
| Playlist: Recently added | ✅ pass | sort box ['Custom order', 'Recently added', 'Title', 'Artist', 'Album', 'Duration']; Recently added showed ['Dogwood', 'Cedar', 'Birch', 'Alder']; own order kept True; times saved True; Custom order back True |
| Your Wrapped: back from the last card | ✅ pass | back from the last card, per time span: [('4 weeks', True), ('6 months', True), ('This year', True), ('All time', True)] |
| Zoom instantly | ✅ pass | zoomed live to 110% (pixel ratio 1.1) and back; window size kept |
| Leave a song on for next time | ✅ pass | Sevbify Test Artist - Kept Song: position moved 7018 ms in 7 s; noted for next time: True |
| Activity log is written | ✅ pass | 60 lines, links shortened: True |
| No windows flashing up | ✅ pass | none |
| App opens again | ✅ pass | window open, 1 songs in the library |
| The song from last time is shown again, not playing | ✅ pass | saved state 'paused', 1 songs, entry {'path': '/Users/runner/work/Sevbify/Sevbify/report/my music/kept song.wav'}; shown again: 'Kept Song', queue 1, playing: False; will carry on from: ('/Users/runner/work/Sevbify/Sevbify/report/my music/kept song.wav', 7018) |
| Everything is still there after a restart | ✅ pass | playlists ['Journey playlist', 'Journey mine'], podcasts ['NPR News Now'], 1 songs in the library |
| Play the downloaded song | ✅ pass | Kept Song: position moved 6006 ms in 6 s |
| Play the downloaded episode | ✅ pass | “9pm ET, December 25 / The latest headlines from NPR”: position moved 5896 ms in 6 s; played from the downloaded file |
| A deleted song is remembered and can be downloaded again | ✅ pass | shown as “Candlepower   ⬇” (missing), remembered as Chris Zabriskie - Candlepower, Download again queued 1 |
| No windows flashing up | ✅ pass | none |

Darwin 25.6.0 (Darwin Kernel Version 25.6.0: Mon Oct 12 00:39:04 PDT 2026; root:xnu-12377.161.15.701.48~2/RELEASE_ARM64_VMAPPLE)

## e2e-ubuntu-22.04
### Linux (Ubuntu 22.04)

| Step | Result | Details |
|---|---|---|
| App opens | ✅ pass | window open, 0 songs in the library |
| Search the web | ✅ pass | 1 results, first: Chris Zabriskie - Candlepower |
| Stream a song (Bandcamp) | 🚫 blocked here | refused by the website: not found on Bandcamp, YouTube or SoundCloud (Bandcamp search failed: HTTP 200: Client Challenge JavaScript is disabled in your browser. Please enable JavaScript to proceed. A required part of this site couldn’t load. Th (Bandcamp is showing a JavaScript bot check); YouTube l |
| Stream a song (YouTube) | 🚫 blocked here | YouTube refused this computer (ERROR: [youtube] LrM_Y39Gmhk: Sign in to confirm you’re not a bot. This helps protect our community. Use --cookies-from-browser or --cookies for the authenticat); played from SoundCloud instead |
| Pause, resume and seek | ✅ pass | pause held, resumed, seek to 1:00 worked |
| Make a playlist | ✅ pass | playlist “Journey playlist” with 1 song(s) |
| Download a song | 🚫 blocked here | refused by the website (Bandcamp asked this test computer to prove it's a browser; home connections aren't asked): Bandcamp search: {'found': False, 'error': 'HTTP 200: Client Challenge JavaScript is disabled in your browser. Please enable JavaScript to proceed. A required part of this site couldn’t |
| Find, follow and play a podcast | ✅ pass | NPR News Now: 4 episodes, followed: True, latest episode: position moved 5849 ms in 6 s |
| Podcast filter, search and sort | ✅ pass | 4 episodes; in progress: 1; '9pm' finds 1; oldest-first sort: True |
| Download a podcast episode | ✅ pass | “9pm ET, December 25 / The latest headlines from NPR” saved as 2026-12-26 - 9pm ET, December 25  The latest headlines from NPR.opus (1663 KB), in the Podcasts folder: True |
| Your own music plays | ✅ pass | Chris Zabriskie - Candlepower: position moved 5097 ms in 5 s |
| Open Settings | ✅ pass | settings page shown |
| Search when the connection drops | ✅ pass | when the connection dropped: tiles hidden True, shortcuts ['Clear recent searches', 'Candlepower Chris Zabriskie Chris Zabriskie', 'Your Songs', 'Recently played']; when it came back: tiles shown True |
| Change a playlist's source link | ✅ pass | bad text refused 8/8; share text accepted True; link in use refused True; changed and kept every song True ['One', 'Three', 'Four', 'Two']; menu entries True; undo True. Not covered here: reading a real site. |
| Playlist: Recently added | ✅ pass | sort box ['Custom order', 'Recently added', 'Title', 'Artist', 'Album', 'Duration']; Recently added showed ['Dogwood', 'Cedar', 'Birch', 'Alder']; own order kept True; times saved True; Custom order back True |
| Your Wrapped: back from the last card | ✅ pass | back from the last card, per time span: [('4 weeks', True), ('6 months', True), ('This year', True), ('All time', True)] |
| Zoom instantly | ✅ pass | zoomed live to 110% (pixel ratio 1.1) and back; window size kept |
| Leave a song on for next time | ✅ pass | Sevbify Test Artist - Kept Song: position moved 6896 ms in 7 s; noted for next time: True |
| Activity log is written | ✅ pass | 60 lines, links shortened: True |
| No windows flashing up | ✅ pass | none |
| App opens again | ✅ pass | window open, 1 songs in the library |
| The song from last time is shown again, not playing | ✅ pass | saved state 'paused', 1 songs, entry {'path': '/home/runner/work/Sevbify/Sevbify/report/my music/kept song.wav'}; shown again: 'Kept Song', queue 1, playing: False; will carry on from: ('/home/runner/work/Sevbify/Sevbify/report/my music/kept song.wav', 6896) |
| Everything is still there after a restart | ✅ pass | playlists ['Journey playlist', 'Journey mine'], podcasts ['NPR News Now'], 1 songs in the library |
| Play the downloaded song | ✅ pass | Kept Song: position moved 5997 ms in 6 s |
| Play the downloaded episode | ✅ pass | “9pm ET, December 25 / The latest headlines from NPR”: position moved 5447 ms in 6 s; played from the downloaded file |
| A deleted song is remembered and can be downloaded again | ✅ pass | shown as “Candlepower   ⬇” (missing), remembered as Chris Zabriskie - Candlepower, Download again queued 1 |
| No windows flashing up | ✅ pass | none |

Linux 6.8.0-1077-azure (#86~22.04.1-Ubuntu SMP Thu Dec  3 01:05:53 UTC 2026)

## e2e-ubuntu-24.04
### Linux (Ubuntu 24.04)

| Step | Result | Details |
|---|---|---|
| App opens | ✅ pass | window open, 0 songs in the library |
| Search the web | ✅ pass | 1 results, first: Chris Zabriskie - Candlepower |
| Stream a song (Bandcamp) | 🚫 blocked here | refused by the website: not found on Bandcamp, YouTube or SoundCloud (Bandcamp search failed: HTTP 200: Client Challenge JavaScript is disabled in your browser. Please enable JavaScript to proceed. A required part of this site couldn’t load. Th (Bandcamp is showing a JavaScript bot check); YouTube l |
| Stream a song (YouTube) | 🚫 blocked here | YouTube refused this computer (ERROR: [youtube] LrM_Y39Gmhk: Sign in to confirm you’re not a bot. This helps protect our community. Use --cookies-from-browser or --cookies for the authenticat); played from SoundCloud instead |
| Pause, resume and seek | ✅ pass | pause held, resumed, seek to 1:00 worked |
| Make a playlist | ✅ pass | playlist “Journey playlist” with 1 song(s) |
| Download a song | 🚫 blocked here | refused by the website (Bandcamp asked this test computer to prove it's a browser; home connections aren't asked): Bandcamp search: {'found': False, 'error': 'HTTP 200: Client Challenge JavaScript is disabled in your browser. Please enable JavaScript to proceed. A required part of this site couldn’t |
| Find, follow and play a podcast | ✅ pass | NPR News Now: 4 episodes, followed: True, latest episode: position moved 5849 ms in 6 s |
| Podcast filter, search and sort | ✅ pass | 4 episodes; in progress: 1; '9pm' finds 1; oldest-first sort: True |
| Download a podcast episode | ✅ pass | “9pm ET, December 25 / The latest headlines from NPR” saved as 2026-12-26 - 9pm ET, December 25  The latest headlines from NPR.opus (1670 KB), in the Podcasts folder: True |
| Your own music plays | ✅ pass | Chris Zabriskie - Candlepower: position moved 5097 ms in 5 s |
| Open Settings | ✅ pass | settings page shown |
| Search when the connection drops | ✅ pass | when the connection dropped: tiles hidden True, shortcuts ['Clear recent searches', 'Candlepower Chris Zabriskie Chris Zabriskie', 'Your Songs', 'Recently played']; when it came back: tiles shown True |
| Change a playlist's source link | ✅ pass | bad text refused 8/8; share text accepted True; link in use refused True; changed and kept every song True ['One', 'Three', 'Four', 'Two']; menu entries True; undo True. Not covered here: reading a real site. |
| Playlist: Recently added | ✅ pass | sort box ['Custom order', 'Recently added', 'Title', 'Artist', 'Album', 'Duration']; Recently added showed ['Dogwood', 'Cedar', 'Birch', 'Alder']; own order kept True; times saved True; Custom order back True |
| Your Wrapped: back from the last card | ✅ pass | back from the last card, per time span: [('4 weeks', True), ('6 months', True), ('This year', True), ('All time', True)] |
| Zoom instantly | ✅ pass | zoomed live to 110% (pixel ratio 1.1) and back; window size kept |
| Leave a song on for next time | ✅ pass | Sevbify Test Artist - Kept Song: position moved 7146 ms in 7 s; noted for next time: True |
| Activity log is written | ✅ pass | 60 lines, links shortened: True |
| No windows flashing up | ✅ pass | none |
| App opens again | ✅ pass | window open, 1 songs in the library |
| The song from last time is shown again, not playing | ✅ pass | saved state 'paused', 1 songs, entry {'path': '/home/runner/work/Sevbify/Sevbify/report/my music/kept song.wav'}; shown again: 'Kept Song', queue 1, playing: False; will carry on from: ('/home/runner/work/Sevbify/Sevbify/report/my music/kept song.wav', 7146) |
| Everything is still there after a restart | ✅ pass | playlists ['Journey playlist', 'Journey mine'], podcasts ['NPR News Now'], 1 songs in the library |
| Play the downloaded song | ✅ pass | Kept Song: position moved 5997 ms in 6 s |
| Play the downloaded episode | ✅ pass | “9pm ET, December 25 / The latest headlines from NPR”: position moved 5588 ms in 6 s; played from the downloaded file |
| A deleted song is remembered and can be downloaded again | ✅ pass | shown as “Candlepower   ⬇” (missing), remembered as Chris Zabriskie - Candlepower, Download again queued 1 |
| No windows flashing up | ✅ pass | none |

Linux 7.0.0-1020-azure (#21~24.04.2-Ubuntu SMP PREEMPT Tue Nov 10 01:36:36 UTC 2026)

## e2e-windows-2022
### Windows 10 (Server 2022)

| Step | Result | Details |
|---|---|---|
| App opens | ✅ pass | window open, 0 songs in the library |
| Search the web | ✅ pass | 1 results, first: Chris Zabriskie - Candlepower |
| Stream a song (Bandcamp) | 🚫 blocked here | refused by the website: not found on Bandcamp, YouTube or SoundCloud (Bandcamp link search failed: Bandcamp refused this connection for now; YouTube link search failed: ERROR: [youtube] iTvbUtT8Ivk: Sign in to confirm you’re not a bot. This helps protect our community. Use --cookies-from-browser or  |
| Stream a song (YouTube) | 🚫 blocked here | YouTube refused this computer (ERROR: [youtube] LrM_Y39Gmhk: Sign in to confirm you’re not a bot. This helps protect our community. Use --cookies-from-browser or --cookies for the authenticat); played from SoundCloud instead |
| Pause, resume and seek | ✅ pass | pause held, resumed, seek to 1:00 worked |
| Make a playlist | ✅ pass | playlist “Journey playlist” with 1 song(s) |
| Download a song | 🚫 blocked here | refused by the website (Bandcamp asked this test computer to prove it's a browser; home connections aren't asked):  /   Bandcamp download failed: Bandcamp page: Bandcamp asked this connection to prove it's a browser (a Client Challenge); yt-dlp: ERROR: [Bandcamp] candlepower: Got client challenge we |
| Find, follow and play a podcast | ✅ pass | NPR News Now: 4 episodes, followed: True, latest episode: position moved 5850 ms in 6 s |
| Podcast filter, search and sort | ✅ pass | 4 episodes; in progress: 1; '9pm' finds 1; oldest-first sort: True |
| Download a podcast episode | ✅ pass | “9pm ET, December 25 / The latest headlines from NPR” saved as 2026-12-26 - 9pm ET, December 25  The latest headlines from NPR.opus (1577 KB), in the Podcasts folder: True |
| Your own music plays | ✅ pass | Chris Zabriskie - Candlepower: position moved 4998 ms in 5 s |
| Open Settings | ✅ pass | settings page shown |
| Search when the connection drops | ✅ pass | when the connection dropped: tiles hidden True, shortcuts ['Clear recent searches', 'Candlepower Chris Zabriskie Chris Zabriskie', 'Your Songs', 'Recently played']; when it came back: tiles shown True |
| Change a playlist's source link | ✅ pass | bad text refused 8/8; share text accepted True; link in use refused True; changed and kept every song True ['One', 'Three', 'Four', 'Two']; menu entries True; undo True. Not covered here: reading a real site. |
| Playlist: Recently added | ✅ pass | sort box ['Custom order', 'Recently added', 'Title', 'Artist', 'Album', 'Duration']; Recently added showed ['Dogwood', 'Cedar', 'Birch', 'Alder']; own order kept True; times saved True; Custom order back True |
| Your Wrapped: back from the last card | ✅ pass | back from the last card, per time span: [('4 weeks', True), ('6 months', True), ('This year', True), ('All time', True)] |
| Zoom instantly | ✅ pass | zoomed live to 110% (pixel ratio 1.1) and back; window size kept |
| Leave a song on for next time | ✅ pass | Sevbify Test Artist - Kept Song: position moved 6998 ms in 7 s; noted for next time: True |
| Activity log is written | ✅ pass | 60 lines, links shortened: True |
| No windows flashing up | ✅ pass | none |
| App opens again | ✅ pass | window open, 1 songs in the library |
| The song from last time is shown again, not playing | ✅ pass | saved state 'paused', 1 songs, entry {'path': 'D:\\a\\Sevbify\\Sevbify\\report\\my music\\kept song.wav'}; shown again: 'Kept Song', queue 1, playing: False; will carry on from: ('d:\\a\\sevbify\\sevbify\\report\\my music\\kept song.wav', 6998) |
| Everything is still there after a restart | ✅ pass | playlists ['Journey playlist', 'Journey mine'], podcasts ['NPR News Now'], 1 songs in the library |
| Play the downloaded song | ✅ pass | Kept Song: position moved 5848 ms in 6 s |
| Play the downloaded episode | ✅ pass | “9pm ET, December 25 / The latest headlines from NPR”: position moved 5687 ms in 6 s; played from the downloaded file |
| A deleted song is remembered and can be downloaded again | ✅ pass | shown as “Candlepower   ⬇” (missing), remembered as Chris Zabriskie - Candlepower, Download again queued 1 |
| No windows flashing up | ✅ pass | none |

Windows 2022Server (10.0.20348)

## e2e-windows-2025
### Windows 11 (Server 2025)

| Step | Result | Details |
|---|---|---|
| App opens | ✅ pass | window open, 0 songs in the library |
| Search the web | ✅ pass | 1 results, first: Chris Zabriskie - Candlepower |
| Stream a song (Bandcamp) | 🚫 blocked here | refused by the website: not found on Bandcamp, YouTube or SoundCloud (Bandcamp link search failed: Bandcamp refused this connection for now; YouTube link search failed: ERROR: [youtube] iTvbUtT8Ivk: Sign in to confirm you’re not a bot. This helps protect our community. Use --cookies-from-browser or  |
| Stream a song (YouTube) | 🚫 blocked here | YouTube refused this computer (ERROR: [youtube] LrM_Y39Gmhk: Sign in to confirm you’re not a bot. This helps protect our community. Use --cookies-from-browser or --cookies for the authenticat); played from SoundCloud instead |
| Pause, resume and seek | ✅ pass | pause held, resumed, seek to 1:00 worked |
| Make a playlist | ✅ pass | playlist “Journey playlist” with 1 song(s) |
| Download a song | 🚫 blocked here | refused by the website (Bandcamp asked this test computer to prove it's a browser; home connections aren't asked):  /   Bandcamp download failed: Bandcamp page: Bandcamp asked this connection to prove it's a browser (a Client Challenge); yt-dlp: ERROR: [Bandcamp] candlepower: Got client challenge we |
| Find, follow and play a podcast | ✅ pass | NPR News Now: 4 episodes, followed: True, latest episode: position moved 5850 ms in 6 s |
| Podcast filter, search and sort | ✅ pass | 4 episodes; in progress: 1; '9pm' finds 1; oldest-first sort: True |
| Download a podcast episode | ✅ pass | “9pm ET, December 25 / The latest headlines from NPR” saved as 2026-12-26 - 9pm ET, December 25  The latest headlines from NPR.opus (1652 KB), in the Podcasts folder: True |
| Your own music plays | ✅ pass | Chris Zabriskie - Candlepower: position moved 4949 ms in 5 s |
| Open Settings | ✅ pass | settings page shown |
| Search when the connection drops | ✅ pass | when the connection dropped: tiles hidden True, shortcuts ['Clear recent searches', 'Candlepower Chris Zabriskie Chris Zabriskie', 'Your Songs', 'Recently played']; when it came back: tiles shown True |
| Change a playlist's source link | ✅ pass | bad text refused 8/8; share text accepted True; link in use refused True; changed and kept every song True ['One', 'Three', 'Four', 'Two']; menu entries True; undo True. Not covered here: reading a real site. |
| Playlist: Recently added | ✅ pass | sort box ['Custom order', 'Recently added', 'Title', 'Artist', 'Album', 'Duration']; Recently added showed ['Dogwood', 'Cedar', 'Birch', 'Alder']; own order kept True; times saved True; Custom order back True |
| Your Wrapped: back from the last card | ✅ pass | back from the last card, per time span: [('4 weeks', True), ('6 months', True), ('This year', True), ('All time', True)] |
| Zoom instantly | ✅ pass | zoomed live to 110% (pixel ratio 1.1) and back; window size kept |
| Leave a song on for next time | ✅ pass | Sevbify Test Artist - Kept Song: position moved 6948 ms in 7 s; noted for next time: True |
| Activity log is written | ✅ pass | 60 lines, links shortened: True |
| No windows flashing up | ✅ pass | none |
| App opens again | ✅ pass | window open, 1 songs in the library |
| The song from last time is shown again, not playing | ✅ pass | saved state 'paused', 1 songs, entry {'path': 'D:\\a\\Sevbify\\Sevbify\\report\\my music\\kept song.wav'}; shown again: 'Kept Song', queue 1, playing: False; will carry on from: ('d:\\a\\sevbify\\sevbify\\report\\my music\\kept song.wav', 6948) |
| Everything is still there after a restart | ✅ pass | playlists ['Journey playlist', 'Journey mine'], podcasts ['NPR News Now'], 1 songs in the library |
| Play the downloaded song | ✅ pass | Kept Song: position moved 6049 ms in 6 s |
| Play the downloaded episode | ✅ pass | “9pm ET, December 25 / The latest headlines from NPR”: position moved 5950 ms in 6 s; played from the downloaded file |
| A deleted song is remembered and can be downloaded again | ✅ pass | shown as “Candlepower   ⬇” (missing), remembered as Chris Zabriskie - Candlepower, Download again queued 1 |
| No windows flashing up | ✅ pass | none |

Windows 2025Server (10.0.26100)

