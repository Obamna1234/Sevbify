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
