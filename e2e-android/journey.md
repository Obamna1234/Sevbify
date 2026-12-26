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
