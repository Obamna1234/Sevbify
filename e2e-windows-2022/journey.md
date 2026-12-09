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
