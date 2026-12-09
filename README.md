# End-to-end reports

Build run 48366041599, checked 2026-12-09 19:39 UTC

## e2e-android-8
### Sevbify end-to-end (Android emulator)

| Step | Result | Details |
|---|---|---|
| Update from the last release keeps your library | ✅ pass | made “My Playlist #1” with “Monkeys Spinning Monkeys” in the last release; still there after installing this build over it |
| App opens | ✅ pass | on screen: Settings, All, Music, Podcasts, Audiobooks, ♪, Your Songs, Popular right now, Dracula (with JENNIE), Tame Impala, All I Want for Christmas Is You, Mariah Carey, Choosin' Texas, Ella Langley, Welcome to Sevbify. Search for a song, make a playlist with Create (+), or import one from Spotify under Your Library. Songs on your phone show up in Your Songs., Home, Home, Search, Search, Your Li |
| Stream a song (Bandcamp) | 🚫 blocked here | the website refused this cloud computer; never playing within 90 s (state=0, title=null) / connected=true  playing=false  playWhenReady=false  state=IDLE  out=This phone&#10;18:51:32  full song not found: YouTube is blocking this connection for now (try again later or on another network) / Candlepower / Chris Zabriskie / Home / Search / Your Library / Create |
| Stream a song (YouTube) | ✅ pass | playing “Monkeys Spinning Monkeys, Kevin MacLeod, Monkeys Spinning Monkeys”, position moved 6007 ms in 6 s |
| Pause and resume | ✅ pass | paused: state=2, held=True; resumed: playing “Monkeys Spinning Monkeys, Kevin MacLeod, Monkeys Spinning Monkeys”, position moved 6082 ms in 4 s |
| Next song from another app (car / Bluetooth) | ✅ pass | 'Monkeys Spinning Monkeys, Kevin MacLeod, Monkeys Spinning Monkeys' → 'Monkeys Spinning Monkeys, Kevin MacLeod, 25 Years (Volume 2)'; playing “Monkeys Spinning Monkeys, Kevin MacLeod, 25 Years (Volume 2)”, position moved 6199 ms in 5 s |
| Data used while streaming | ⏭ skipped | measured on the newer emulator only (keeps the Android 8 run short) |
| Preview a song (30 s) | ✅ pass | card shown, your song paused (state 2) and carried on after Close (state 3) |
| Saved in (like Spotify's ✓) | ✅ pass | ⊕ saved it to Liked Songs; ✓ opened Saved in with Liked Songs ticked; Done closed it |
| Sort by energy (a sorted copy) | ✅ pass | made “My Playlist #2 · Energetic to calm”; “My Playlist #2” is still in Your Library |
| Canvas / Cover switch | 🚫 blocked here | this song has no Canvas loop (no music video found within a minute) |
| Play a podcast episode | ✅ pass | The Daily: playing “Inside the Freakout Over Encryption, The Daily, The Daily”, position moved 6159 ms in 6 s |
| Open Settings | ✅ pass | Settings → Playback shown |
| Pair with a computer and receive a song | ✅ pass | paired as “Android SDK built for x86_64” over the network, received “CI tone.wav” in Music/Sevbify (no self-test line) |
| Random tapping (crash test) | ✅ pass | 3000 random taps, swipes and key presses, no crash or freeze |
| No crashes | ✅ pass | 0 crash(es) / not-responding in the log |

## e2e-android
### Sevbify end-to-end (Android emulator)

| Step | Result | Details |
|---|---|---|
| Update from the last release keeps your library | ✅ pass | made “My Playlist #1” with “Monkeys Spinning Monkeys” in the last release; still there after installing this build over it |
| App opens | ✅ pass | on screen: Settings, All, Music, Podcasts, Audiobooks, ♪, Your Songs, Popular right now, Dracula (with JENNIE), Tame Impala, All I Want for Christmas Is You, Mariah Carey, Choosin' Texas, Ella Langley, Welcome to Sevbify. Search for a song, make a playlist with Create (+), or import one from Spotify under Your Library. Songs on your phone show up in Your Songs., Home, Home, Search, Search, Your Li |
| Stream a song (Bandcamp) | 🚫 blocked here | the website refused this cloud computer; never playing within 90 s (state=0, title=) / connected=true  playing=false  playWhenReady=false  state=IDLE  out=This phone&#10;18:53:01  full song not found: YouTube is blocking this connection for now (try again later or on another network)&#10;&#10;YouTube doesn't seem to be working with Sevbify right now. It may have changed something on its side; an u |
| Stream a song (YouTube) | ✅ pass | playing “Monkeys Spinning Monkeys, Kevin MacLeod, Monkeys Spinning Monkeys”, position moved 6008 ms in 6 s |
| Pause and resume | ✅ pass | paused: state=2, held=True; resumed: playing “Monkeys Spinning Monkeys, Kevin MacLeod, Monkeys Spinning Monkeys”, position moved 6122 ms in 4 s |
| Next song from another app (car / Bluetooth) | ✅ pass | 'Monkeys Spinning Monkeys, Kevin MacLeod, Monkeys Spinning Monkeys' → 'Monkeys Spinning Monkeys, Kevin MacLeod, 25 Years (Volume 2)'; playing “Monkeys Spinning Monkeys, Kevin MacLeod, 25 Years (Volume 2)”, position moved 6009 ms in 5 s |
| Data used while streaming | 🚫 blocked here | the whole phone (all apps, so an upper bound): 513 MB per hour of listening (10.69 MB in 75 s; Spotify: 11-144 MB/h); paused: 0.0 MB/h; Play after a minute paused resumed it |
| Preview a song (30 s) | ✅ pass | card shown, your song paused (state 2) and carried on after Close (state 3) |
| Saved in (like Spotify's ✓) | ✅ pass | ⊕ saved it to Liked Songs; ✓ opened Saved in with Liked Songs ticked; Done closed it |
| Sort by energy (a sorted copy) | ✅ pass | made “My Playlist #2 · Energetic to calm”; “My Playlist #2” is still in Your Library |
| Canvas / Cover switch | 🚫 blocked here | this song has no Canvas loop (no music video found within a minute) |
| Play a podcast episode | ✅ pass | The Daily: playing “Inside the Freakout Over Encryption, The Daily, The Daily”, position moved 5958 ms in 6 s |
| Open Settings | ✅ pass | Settings → Playback shown |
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
| Find, follow and play a podcast | ✅ pass | NPR News Now: 4 episodes, followed: True, latest episode: position moved 6073 ms in 6 s |
| Podcast filter, search and sort | ✅ pass | 4 episodes; in progress: 0; '2pm' finds 2; oldest-first sort: True |
| Download a podcast episode | ✅ pass | “2pm ET, December 09 / The latest headlines from NPR” saved as 2026-12-09 - 2pm ET, December 09  The latest headlines from NPR.opus (1529 KB), in the Podcasts folder: True |
| Your own music plays | ✅ pass | Chris Zabriskie - Candlepower: position moved 4959 ms in 5 s |
| Open Settings | ✅ pass | settings page shown |
| Zoom instantly | ✅ pass | zoomed live to 110% (pixel ratio 1.1) and back; window size kept |
| Activity log is written | ✅ pass | 47 lines, links shortened: True |
| No windows flashing up | ✅ pass | none |
| App opens again | ✅ pass | window open, 0 songs in the library |
| Everything is still there after a restart | ✅ pass | playlists ['Journey playlist', 'Journey mine'], podcasts ['NPR News Now'], 0 songs in the library |
| Play the downloaded song | ⏭ skipped | no downloaded song to play |
| Play the downloaded episode | ✅ pass | “2pm ET, December 09 / The latest headlines from NPR”: position moved 5769 ms in 6 s; played from the downloaded file |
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
| Podcast filter, search and sort | ✅ pass | 4 episodes; in progress: 0; '1pm' finds 1; oldest-first sort: True |
| Download a podcast episode | ✅ pass | “1pm ET, December 09 / The latest headlines from NPR” saved as 2026-12-09 - 1pm ET, December 09  The latest headlines from NPR.opus (1525 KB), in the Podcasts folder: True |
| Your own music plays | ✅ pass | Chris Zabriskie - Candlepower: position moved 5097 ms in 5 s |
| Open Settings | ✅ pass | settings page shown |
| Zoom instantly | ✅ pass | zoomed live to 110% (pixel ratio 1.1) and back; window size kept |
| Activity log is written | ✅ pass | 47 lines, links shortened: True |
| No windows flashing up | ✅ pass | none |
| App opens again | ✅ pass | window open, 0 songs in the library |
| Everything is still there after a restart | ✅ pass | playlists ['Journey playlist', 'Journey mine'], podcasts ['NPR News Now'], 0 songs in the library |
| Play the downloaded song | ⏭ skipped | no downloaded song to play |
| Play the downloaded episode | ✅ pass | “1pm ET, December 09 / The latest headlines from NPR”: position moved 5022 ms in 6 s; played from the downloaded file |
| A deleted song is remembered and can be downloaded again | ✅ pass | shown as “Candlepower   ⬇” (missing), remembered as Chris Zabriskie - Candlepower, Download again queued 1 |
| No windows flashing up | ✅ pass | none |

Linux 6.8.0-1073-azure (#82~22.04.1-Ubuntu SMP Tue Oct 27 22:13:07 UTC 2026)

## e2e-ubuntu-24.04
### Linux (Ubuntu 24.04)

| Step | Result | Details |
|---|---|---|
| App opens | ✅ pass | window open, 0 songs in the library |
| Search the web | ✅ pass | 1 results, first: Chris Zabriskie - Candlepower |
| Stream a song (Bandcamp) | 🚫 blocked here | refused by the website: not found on Bandcamp, YouTube or SoundCloud (Bandcamp search failed: HTTP 200: Client Challenge JavaScript is disabled in your browser. Please enable JavaScript to proceed. A required part of this site couldn’t load. Th (Bandcamp is showing a JavaScript bot check); YouTube l |
| Stream a song (YouTube) | 🚫 blocked here | YouTube refused this computer (ERROR: [youtube] LrM_Y39Gmhk: Sign in to confirm you’re not a bot. Use --cookies-from-browser or --cookies for the authentication. See  https://github.com/yt-dl); played from SoundCloud instead |
| Pause, resume and seek | ✅ pass | pause held, resumed, seek to 1:00 worked |
| Make a playlist | ✅ pass | playlist “Journey playlist” with 1 song(s) |
| Download a song | 🚫 blocked here | refused by the website (Bandcamp asked this test computer to prove it's a browser; home connections aren't asked): Bandcamp search: {'found': False, 'error': 'HTTP 200: Client Challenge JavaScript is disabled in your browser. Please enable JavaScript to proceed. A required part of this site couldn’t |
| Find, follow and play a podcast | ✅ pass | NPR News Now: 4 episodes, followed: True, latest episode: position moved 5849 ms in 6 s |
| Podcast filter, search and sort | ✅ pass | 4 episodes; in progress: 1; '1pm' finds 1; oldest-first sort: True |
| Download a podcast episode | ✅ pass | “1pm ET, December 09 / The latest headlines from NPR” saved as 2026-12-09 - 1pm ET, December 09  The latest headlines from NPR.opus (1434 KB), in the Podcasts folder: True |
| Your own music plays | ✅ pass | Chris Zabriskie - Candlepower: position moved 5047 ms in 5 s |
| Open Settings | ✅ pass | settings page shown |
| Zoom instantly | ✅ pass | zoomed live to 110% (pixel ratio 1.1) and back; window size kept |
| Activity log is written | ✅ pass | 45 lines, links shortened: True |
| No windows flashing up | ✅ pass | none |
| App opens again | ✅ pass | window open, 0 songs in the library |
| Everything is still there after a restart | ✅ pass | playlists ['Journey playlist', 'Journey mine'], podcasts ['NPR News Now'], 0 songs in the library |
| Play the downloaded song | ⏭ skipped | no downloaded song to play |
| Play the downloaded episode | ✅ pass | “1pm ET, December 09 / The latest headlines from NPR”: position moved 5828 ms in 6 s; played from the downloaded file |
| A deleted song is remembered and can be downloaded again | ✅ pass | shown as “Candlepower   ⬇” (missing), remembered as Chris Zabriskie - Candlepower, Download again queued 1 |
| No windows flashing up | ✅ pass | none |

Linux 7.0.0-1018-aws (#19~24.04.1-Ubuntu SMP PREEMPT Thu Nov 12 17:17:32 UTC 2026)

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
| Find, follow and play a podcast | ✅ pass | NPR News Now: 4 episodes, followed: True, latest episode: position moved 5849 ms in 6 s |
| Podcast filter, search and sort | ✅ pass | 4 episodes; in progress: 1; '1pm' finds 1; oldest-first sort: True |
| Download a podcast episode | ✅ pass | “1pm ET, December 09 / The latest headlines from NPR” saved as 2026-12-09 - 1pm ET, December 09  The latest headlines from NPR.opus (1526 KB), in the Podcasts folder: True |
| Your own music plays | ✅ pass | Chris Zabriskie - Candlepower: position moved 4999 ms in 5 s |
| Open Settings | ✅ pass | settings page shown |
| Zoom instantly | ✅ pass | zoomed live to 110% (pixel ratio 1.1) and back; window size kept |
| Activity log is written | ✅ pass | 47 lines, links shortened: True |
| No windows flashing up | ✅ pass | none |
| App opens again | ✅ pass | window open, 0 songs in the library |
| Everything is still there after a restart | ✅ pass | playlists ['Journey playlist', 'Journey mine'], podcasts ['NPR News Now'], 0 songs in the library |
| Play the downloaded song | ⏭ skipped | no downloaded song to play |
| Play the downloaded episode | ✅ pass | “1pm ET, December 09 / The latest headlines from NPR”: position moved 5948 ms in 6 s; played from the downloaded file |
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
| Podcast filter, search and sort | ✅ pass | 4 episodes; in progress: 0; '1pm' finds 1; oldest-first sort: True |
| Download a podcast episode | ✅ pass | “1pm ET, December 09 / The latest headlines from NPR” saved as 2026-12-09 - 1pm ET, December 09  The latest headlines from NPR.opus (1575 KB), in the Podcasts folder: True |
| Your own music plays | ✅ pass | Chris Zabriskie - Candlepower: position moved 5149 ms in 5 s |
| Open Settings | ✅ pass | settings page shown |
| Zoom instantly | ✅ pass | zoomed live to 110% (pixel ratio 1.1) and back; window size kept |
| Activity log is written | ✅ pass | 47 lines, links shortened: True |
| No windows flashing up | ✅ pass | none |
| App opens again | ✅ pass | window open, 0 songs in the library |
| Everything is still there after a restart | ✅ pass | playlists ['Journey playlist', 'Journey mine'], podcasts ['NPR News Now'], 0 songs in the library |
| Play the downloaded song | ⏭ skipped | no downloaded song to play |
| Play the downloaded episode | ✅ pass | “1pm ET, December 09 / The latest headlines from NPR”: position moved 5829 ms in 6 s; played from the downloaded file |
| A deleted song is remembered and can be downloaded again | ✅ pass | shown as “Candlepower   ⬇” (missing), remembered as Chris Zabriskie - Candlepower, Download again queued 1 |
| No windows flashing up | ✅ pass | none |

Windows 2025Server (10.0.26100)

