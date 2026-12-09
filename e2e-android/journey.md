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
