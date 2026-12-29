# Security

Sevbify is reviewed by an independent security review before each release. This page explains how the parts that
touch your data or your network are protected, and what is still planned.

## Reporting a problem

Please open an issue on GitHub (leave out personal details). For something that shouldn't be public until it's
fixed, use GitHub's **Report a vulnerability** button on the Security tab.

## Updates

- New versions come only from this repository's releases, over HTTPS.
- Every download is checked against GitHub's SHA-256 before it's installed. Archives are checked for unsafe paths
  and links before they're unpacked. The Android app is signed with the same key every time (the key is not in
  this repository).
- Every update, on the computer and on Android, must also be signed with Sevbify's own release key (Ed25519; the
  public half is in `core/update_sign.py`). A file that only matches the download page's checksum is not
  installed. The update must be the release that was offered and newer than the app you have: an older release
  is never installed as an "update".
- The optional "fix for YouTube" (a newer yt-dlp) is installed only if yt-dlp's checksum list is signed with
  yt-dlp's own release key (pinned in `core/pgp_verify.py`), the file matches that list, and the file is the
  version asked for and not older than the one in use.
- Files handed to Sevbify by another Android app ("Open with", "Share") are opened only from shared storage or
  from another app's provider, never from Sevbify's own private files.
- When Sevbify itself runs ffmpeg (covers, tags, loudness, Canvas loops), ffmpeg may only open the file or link
  it was given. (yt-dlp starts ffmpeg by its own rules.)
- Links that come from outside (a podcast episode or picture from a feed, an audiobook chapter, a preview, a
  link in an imported file or profile) are never given to the player as they are. The player is fed through
  Sevbify itself, on the computer and on both phones (an address on the device, 127.0.0.1, with a random secret):
  Sevbify fetches the sound, checks the address it really connects to and every redirect, and hands on only
  what begins like a sound file (MP3, AAC, M4A, Ogg, FLAC, WAV and the like). Anything else is refused: a list of
  other addresses (HLS, DASH, M3U and so on, in any disguise) would be followed by the player on its own. The
  same check is made on an episode before it is saved as a download and before a saved one is opened, and on
  Android an episode is always played as one plain file whatever its name ends in. Only a stream Sevbify worked
  out itself (YouTube, SoundCloud) and your own music server go to the player directly.
  Pictures: on Android every picture is loaded through a check of the address really connected to. On iPhone a
  picture link must be https with a named host on the open internet, and so must every address it is passed on
  to; a name that secretly points at a home device can still receive the start of an encrypted connection from
  the iPhone (never a request). The same is true of the short preview samples on iPhone; on Android they go
  through the same connection check as pictures.
  A sound file can also say "my sound is at another address" (a QuickTime reference). The players are set up
  not to follow that: the computer's player never opens what a file lists inside itself, the iPhone's is told to
  forbid references, Android's ignores them. On top of that Sevbify refuses the usual forms of such files.
- The packages Sevbify ships are checked daily against the public list of known security problems.

## Pairing a phone with a computer

- **Local network only.** Your phone connects straight to your computer. Only private, link-local and loopback
  addresses can connect. Nothing goes through the internet or any server.
- **Encrypted and authenticated.** P-256 key agreement with a fresh key each time (forward secrecy), HKDF-SHA256 and
  AES-256-GCM. The keys depend on a one-time code that is only in the QR code (or, later, on the phone's own key),
  and on the exact opening messages, so nobody else on the network can read, change, replay or downgrade the
  connection.
- **The QR code** works once, for 5 minutes, and only while the pairing window is open.
- **Paired phones** each have their own key. Remove a phone in Settings → Your phone and its key stops working
  straight away.
- **Transfers** need your OK each time (Decline is the default). Only music, cover pictures, lyrics and playlist
  files are saved, with safe file names, inside a "From <device>" folder. Nothing is overwritten, never more than was
  offered, and only when there is room on the disk.
- **Denial of service:** a connection has 10 seconds in all to prove it has the key. There are at most two unproven
  connections per address, and they never take paired phones' places.
- **Planned:** keeping the paired-phone keys in the system keychain (Windows DPAPI, macOS Keychain, Linux Secret
  Service). Today they're in a file in Sevbify's data folder that only your user account can read.

## Music servers (Jellyfin, Nextcloud)

- Sign-ins are only sent to the server's own address. Redirects to another address drop them. Plain http is only
  allowed on private networks.
- Sign-ins are kept on your device (never in playlists, profiles or logs). Planned: system keychain storage, as
  above.

## Other

- TLS certificate checks are never turned off.
- Profile files are plain JSON (gzip), size-limited, with only safe link types allowed.
- Remembered song pages are re-checked when loaded: only https pages on known music sites are used.
- Streamed audio is only cached in Sevbify's own cache folder (off by default), never your own files or sign-ins.
- The activity log shortens links to their site, keeps nothing about songs during a Private Session, and is never
  sent anywhere. You can save it and choose to share it.
