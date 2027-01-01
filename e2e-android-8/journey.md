### Sevbify end-to-end (Android emulator)

| Step | Result | Details |
|---|---|---|
| Update from the last release keeps your library | ⏭ skipped | this build is debug-signed (not main), so it can't update the released app; checked on main builds |
| App opens | ✅ pass | on screen: Settings, All, Music, Podcasts, Audiobooks, ♪, Your Songs, Popular right now, Dracula (with JENNIE), Tame Impala, Boston, STELLA LEFTY, Choosin' Texas, Ella Langley, Welcome to Sevbify. Search for a song, make a playlist with Create (+), or import one from Spotify under Your Library. Songs on your phone show up in Your Songs., Home, Home, Search, Search, Your Library, Your Library, Crea |
| Stream a song (Bandcamp) | 🚫 blocked here | the website refused this cloud computer; never playing within 90 s (state=0, title=null) / connected=true  playing=false  playWhenReady=false  state=IDLE  out=This phone&#10;08:08:08  full song not found: YouTube is blocking this connection for now (try again later or on another network) / Candlepower / Chris Zabriskie / Home / Search / Your Library / Create |
| Stream a song (YouTube) | ✅ pass | playing “Monkeys Spinning Monkeys, Kevin MacLeod, Monkeys Spinning Monkeys”, position moved 6010 ms in 6 s |
| Pause and resume | ✅ pass | paused: state=2, held=True; resumed: playing “Monkeys Spinning Monkeys, Kevin MacLeod, Monkeys Spinning Monkeys”, position moved 6062 ms in 4 s |
| Next song from another app (car / Bluetooth) | ❌ FAIL | 'Monkeys Spinning Monkeys, Kevin MacLeod, Monkeys Spinning Monkeys' → 'Monkeys Spinning Monkeys, Kevin MacLeod, Monkeys Spinning Monkeys'; never playing within 60 s (state=2, title=Monkeys Spinning Monkeys, Kevin MacLeod, Monkeys Spinning Monkeys) / Playback log: Sneaky Snitch / Kevin MacLeod / Home / Search / Your Library / Create |
| The song from last time is shown again, not playing | ⏭ skipped | this build doesn't let the test write into the app's folder: run-as: package not debuggable: com.obamna1234.sevbify
 |
| Data used while streaming | ⏭ skipped | measured on the newer emulator only (keeps the Android 8 run short) |
| Preview a song (30 s) | ✅ pass | card shown, your song paused (state 0) and carried on after Close (state 0) |
| Saved in (like Spotify's ✓) | ✅ pass | ⊕ saved it to Liked Songs; ✓ opened Saved in with Liked Songs ticked; Done closed it |
| Sort by energy (a sorted copy) | ✅ pass | made “My Playlist #2 · Energetic to calm”; “My Playlist #2” is still in Your Library |
| Playlist: Sort, Edit and Select | ✅ pass | chips shown; Edit: remove + Undo, drag, Save kept, Discard asked; Sort by Title and back; Select → Move |
| Canvas / Cover switch | 🚫 blocked here | nothing playing |
| Play a podcast episode | ✅ pass | Crime Junkie: playing “MURDERED: Cathy Swartz, Crime Junkie, Crime Junkie”, position moved 6020 ms in 6 s |
| Open Settings | ✅ pass | Settings → Playback shown |
| Search when the connection drops | ⏭ skipped | this Android didn't let the test turn its network off (Wi-Fi/airplane commands had no effect), so not checked here |
| Your Wrapped: back from the last card | ✅ pass | left tap on the last card went back and stayed (read while held, took 1.2 s): True; button bottom 2217 of screen height 2400 (on screen: True); Back closed it: True |
| Pair with a computer and receive a song | ✅ pass | paired as “Android SDK built for x86_64” over the network, received “CI tone.wav” in Music/Sevbify (no self-test line) |
| Random tapping (crash test) | ✅ pass | 3000 random taps, swipes and key presses, no crash or freeze |
| No crashes | ✅ pass | 0 crash(es) / not-responding in the log |
