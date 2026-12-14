package com.sevbify.app.ui

import com.sevbify.app.tr

import androidx.compose.foundation.clickable
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Check
import androidx.compose.ui.unit.sp
import androidx.compose.foundation.gestures.awaitFirstDown
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.ui.draw.clip
import androidx.compose.material.icons.automirrored.filled.KeyboardArrowRight
import androidx.compose.material.icons.automirrored.filled.HelpOutline
import androidx.compose.material.icons.filled.CloudDownload
import androidx.compose.material.icons.filled.DirectionsCar
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Computer
import androidx.compose.material.icons.filled.GraphicEq
import androidx.compose.material.icons.filled.Info
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Palette
import androidx.compose.material.icons.filled.PlayCircleOutline
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.border
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.TextButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Switch
import androidx.compose.material3.SwitchDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import com.sevbify.app.Bridge
import com.sevbify.app.Library
import com.sevbify.app.Player
import kotlinx.coroutines.launch

/** Settings like Spotify's on Android: two quick switches on top, then one page per category instead of one
 *  long list. Only what Sevbify actually has is shown. */
@Composable
fun SettingsScreen() {
    val s = Library.settings
    // kept outside the rebuild below: inside it, every switch you flipped sent the page back to the top
    val settingsList1 = androidx.compose.foundation.lazy.rememberLazyListState()
    key(Library.changes) {                 // rebuild the list on any settings change so controls redraw live
    LazyColumn(state = settingsList1, modifier = Modifier.coverStatusBar(settingsList1)) {
        item {
            Row(Modifier.statusBarsPadding(), verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = { Nav.back() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") }
                Text(tr("Settings"), style = MaterialTheme.typography.headlineMedium)
            }
        }
        item {
            Row(Modifier.padding(horizontal = 16.dp, vertical = 8.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                QuickTile(tr("Data saver"), "Smaller downloads, lower video quality", dataSaverOn(), Modifier.weight(1f)) { setDataSaver(it) }
                QuickTile(tr("Private session"), "Nothing added to Recently played", Library.privateSession, Modifier.weight(1f)) {
                    Library.privateSession = it; Library.changed(save = false)
                }
            }
        }
        // Grouped like Spotify's settings: a heading, then its rows; each row opens its own page.
        val groups = listOf(
            "Listening" to listOf(
                Triple("playback", Icons.Filled.PlayCircleOutline, "Playback" to "Equaliser, autoplay, lyrics, sponsor skipping"),
                Triple("quality", Icons.Filled.GraphicEq, "Media quality" to "Song, audiobook and video quality"),
                Triple("content", Icons.Filled.Palette, "Content and display" to "Explicit content, playlist borders, language")),
            "Your music" to listOf(
                Triple("offline", Icons.Filled.CloudDownload, "Data-saving and offline" to "Where songs come from, downloads, music folders"),
                Triple("car", Icons.Filled.DirectionsCar, "Car" to "Android Auto, Bluetooth"),
                Triple("computer", Icons.Filled.Computer, "Your computer" to "Pair with Sevbify on a computer, send music")),
            "Privacy" to listOf(
                Triple("privacy", Icons.Filled.Lock, "Privacy and profile" to "Online, private session, your Sevbify profile")),
            "Help" to listOf(
                Triple("help", Icons.AutoMirrored.Filled.HelpOutline, "Help and troubleshooting" to "How to use Sevbify, activity log, debug log"),
                Triple("about", Icons.Filled.Info, "About and updates" to "Version, updates, yt-dlp")),
        )
        for ((heading, pages) in groups) {
            item {
                Text(tr(heading), style = MaterialTheme.typography.titleMedium.copy(fontWeight = androidx.compose.ui.text.font.FontWeight.Bold),
                     modifier = Modifier.padding(start = 16.dp, top = 20.dp, bottom = 4.dp))
            }
            items(pages.size) { i ->
                val (key, icon, text) = pages[i]
                Row(Modifier.fillMaxWidth().clickable { Nav.go(Screen.SettingsPage(key)) }.padding(horizontal = 16.dp, vertical = 14.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Icon(icon, null, tint = C.Text, modifier = Modifier.size(26.dp))
                    Spacer(Modifier.width(16.dp))
                    Column(Modifier.weight(1f)) {
                        Text(tr(text.first), style = MaterialTheme.typography.bodyLarge)
                        Text(tr(text.second), style = MaterialTheme.typography.bodySmall, maxLines = 1)
                    }
                    Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, tint = C.Sub)
                }
            }
        }
        item { Gap(32.dp) }
    }
    }
}

/** Data saver: the smaller download quality and 360p video. */
private fun dataSaverOn() = Library.settings.songQuality == "small"
private fun setDataSaver(on: Boolean) {
    val s = Library.settings
    s.songQuality = if (on) "small" else "best"
    s.videoQuality = if (on) "360" else "auto"
    if (on) s.bookQuality = "standard"
    Library.changed()
}

@Composable
private fun QuickTile(name: String, desc: String, on: Boolean, modifier: Modifier, onChange: (Boolean) -> Unit) {
    // The name gets its own line; the switch sits beside the description with room around it (it used to share the
    // name's line and crowd it in these half-width tiles).
    Column(modifier.clip(RoundedCornerShape(10.dp)).background(if (on) C.Green.copy(alpha = 0.18f) else C.Elevated)
               .clickable { onChange(!on) }.padding(horizontal = 14.dp, vertical = 12.dp)) {
        Text(name, style = MaterialTheme.typography.titleSmall, maxLines = 1,
             overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis)
        Spacer(Modifier.height(6.dp))
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(tr(desc), style = MaterialTheme.typography.bodySmall, color = C.Sub, maxLines = 3, modifier = Modifier.weight(1f))
            Spacer(Modifier.width(12.dp))
            Switch(on, onChange, colors = SwitchDefaults.colors(checkedThumbColor = C.Text, checkedTrackColor = C.Green))
        }
    }
}

/** The colour key under "Show where playlists came from": one line per colour, easy to read at a glance. */
@Composable
private fun OriginKey(on: Boolean) {
    val rows = listOf("sevbify" to "Made in Sevbify", "spotify" to "From a Spotify link", "apple" to "From an Apple Music link",
                      "deezer" to "From a Deezer link", "soundcloud" to "From a SoundCloud link", "jamendo" to "From a Jamendo link", "file" to "Imported from a file")
    Column(Modifier.fillMaxWidth().padding(start = 16.dp, end = 16.dp, bottom = 8.dp)) {
        rows.forEach { (origin, label) ->
            Row(Modifier.padding(vertical = 3.dp), verticalAlignment = Alignment.CenterVertically) {
                Box(Modifier.size(14.dp).border(2.dp, originColour(origin).copy(alpha = if (on) 1f else 0.4f), RoundedCornerShape(3.dp)))
                Spacer(Modifier.width(10.dp))
                Text(tr(label), style = MaterialTheme.typography.bodySmall, color = if (on) C.Text else C.Sub)
            }
        }
    }
}

/** One Settings category. */
@Composable
fun SettingsPageScreen(key: String) {
    // These two keep their own state: the other pages are rebuilt on every settings change, which is what used to
    // close the equaliser's window the moment a slider was let go.
    if (key == "equaliser") { EqualiserPage(); return }
    if (key == "help") { HelpPage(); return }
    @Suppress("UNUSED_VARIABLE") val tick = Library.changes
    val s = Library.settings
    val scope = rememberCoroutineScope()
    val context = LocalContext.current
    var update by remember { mutableStateOf("") }
    // Your Sevbify profile: Export / Import through Android's own file picker (any folder, Drive, a USB stick...).
    val exporter = androidx.activity.compose.rememberLauncherForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.CreateDocument("application/octet-stream")) { uri ->
        if (uri != null) scope.launch {
            try { val n = com.sevbify.app.Profile.exportTo(context, uri); Nav.say("Profile saved (${n / 1024 + 1} KB)") }
            catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e; Nav.say("⚠ Couldn't save: ${e.message}") }
        }
    }
    val importer = androidx.activity.compose.rememberLauncherForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.OpenDocument()) { uri ->
        if (uri != null) scope.launch {
            try { Nav.say(com.sevbify.app.Profile.importFrom(context, uri)) }
            catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e; Nav.say("⚠ ${e.message}") }
        }
    }
    val title = mapOf("content" to "Content and display", "privacy" to "Privacy and profile", "playback" to "Playback",
                      "offline" to "Data-saving and offline", "quality" to "Media quality", "car" to "Car", "computer" to "Your computer",
                      "about" to "About and updates")[key] ?: "Settings"
    val settingsList2 = androidx.compose.foundation.lazy.rememberLazyListState()   // outside the rebuild: see above
    key(Library.changes) {                 // rebuild on any settings change so pills/toggles redraw live
    LazyColumn(state = settingsList2, modifier = Modifier.coverStatusBar(settingsList2)) {
        item {
            Row(Modifier.statusBarsPadding(), verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = { Nav.back() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") }
                Text(tr(title), style = MaterialTheme.typography.headlineSmall)
            }
        }
        when (key) {
        "content" -> {
        item { Toggle(tr("Allow explicit content"), "When off, songs marked explicit are left out of search and radios.", s.explicitOk) {
            s.explicitOk = it; Library.changed() } }
        item {
            Toggle(tr("Show where playlists came from"), tr("A coloured border around each playlist picture shows where it came from."),
                   s.showPlaylistOrigin) { s.showPlaylistOrigin = it; Library.changed() }
            OriginKey(s.showPlaylistOrigin)
        }
        item {
            Column(Modifier.fillMaxWidth().clickable { openAppLanguage(context) }.padding(horizontal = 16.dp, vertical = 10.dp)) {
                Text(tr("Language"), style = MaterialTheme.typography.bodyLarge)
                Text(tr("Sevbify follows your phone's language. To use another one just for Sevbify, tap here (Android 13+: ") +
                     "Settings → Apps → Sevbify → Language). Search works in every language either way.",
                     style = MaterialTheme.typography.bodySmall)
            }
        }
        }
        "privacy" -> {
        item {
            Toggle(tr("Online"), "Search, radio, streaming, podcasts and downloads. Off: Sevbify contacts nothing; your own " +
                   "and downloaded music still plays.", s.online) {
                s.online = it; Library.changed(); scope.launch { try { Bridge.call("set_online", it) } catch (_: Exception) {} }
            }
        }
        item {
            Toggle(tr("Private session"), "What you play and search isn't remembered (Recently played, recent searches, " +
                   "podcast positions) until you turn it off or close Sevbify.", Library.privateSession) {
                Library.privateSession = it; Library.changed(save = false) }
        }
        item {
            Muted(tr("No account, no ads, no tracking, nothing sold. Online, Sevbify only contacts what each feature needs: ") +
                  "Deezer (search, radio, genres), Wikipedia (artist info), DuckDuckGo (only a finished search whose results look wrong, for “Did you mean”), Apple (podcast directory), the podcasts' own " +
                  "feeds, the Internet Archive (audiobooks), Bandcamp and YouTube (full songs, downloads), Spotify or Apple " +
                  "Music only when you import a link, LRCLIB for lyrics, song.link when you share a song, SponsorBlock for YouTube episodes, and GitHub for updates.")
        }
        item { Heading(tr("Your Sevbify profile")) }
        item {
            Column(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
                Text(tr("One small file with your playlists, folders, podcasts, audiobooks, where you stopped, recently ") +
                     "played, recent searches and settings. Open it in Sevbify on any device: Android, iPhone, " +
                     "Windows, Mac or Linux. It stays where you save it; Sevbify never uploads it.",
                     style = MaterialTheme.typography.bodySmall)
                Row(Modifier.padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = { exporter.launch(com.sevbify.app.Profile.FILE_NAME) }) { Text(tr("Export"), color = C.Text) }
                    OutlinedButton(onClick = { importer.launch(arrayOf("*/*")) }) { Text(tr("Import"), color = C.Text) }
                }
            }
        }
        item {
            Toggle(tr("Keep a copy in Downloads"), "Saves your profile to Download/Sevbify whenever you leave Sevbify, so " +
                   "it's still there if the app is uninstalled (then: Import, and pick it). Only on this phone.",
                   s.profileBackup) { s.profileBackup = it; Library.changed() }
        }
        }
        "playback" -> {
        item { EqualiserSection() }
        item {
            Choice(tr("Fade between songs"), "The end of a song fades out and the next fades in (like the PC's).",
                   listOf(0, 3, 6, 9, 12).map { "$it" to if (it == 0) "Off" else "$it s" }, "${s.fadeSeconds}") {
                s.fadeSeconds = it.toInt(); Library.changed()
            }
        }
        item { HiddenSection() }
        item {
            val ctx = androidx.compose.ui.platform.LocalContext.current
            var mb by remember { mutableStateOf(com.sevbify.app.CanvasLoop.sizeMb(ctx)) }
            Column {
                Toggle(tr("Canvas from music videos"), "When a song has an official music video on YouTube, a silent " +
                       "8-second loop of it plays in Now playing (about 1 MB; only those seconds are fetched). Found with " +
                       "the same YouTube search Sevbify uses for songs.", s.canvasOn) {
                    s.canvasOn = it; Library.changed(); com.sevbify.app.CanvasLoop.songChanged(com.sevbify.app.Player.current)
                }
                Toggle(tr("Keep Canvas with downloaded songs"), "So it loops offline too.", s.canvasKeepDownloads) {
                    s.canvasKeepDownloads = it; Library.changed()
                }
                Choice(tr("Canvas storage limit"), "Using ${"%.0f".format(mb)} MB. The loops played longest ago go first.",
                       listOf(50, 100, 200, 500).map { "$it" to "$it MB" }, "${s.canvasCacheMb}") {
                    s.canvasCacheMb = it.toInt(); Library.changed(); com.sevbify.app.CanvasLoop.trim(ctx, s.canvasCacheMb)
                    mb = com.sevbify.app.CanvasLoop.sizeMb(ctx)
                }
                androidx.compose.material3.OutlinedButton(onClick = { com.sevbify.app.CanvasLoop.clear(ctx); mb = 0.0 },
                    modifier = Modifier.padding(horizontal = 16.dp)) { Text(tr("Clear Canvas storage"), color = C.Text) }
            }
        }
        item { Toggle(tr("Autoplay"), "When your music ends, keep playing similar songs.", s.autoplay) { s.autoplay = it; Library.changed() } }
        item {
            Toggle(tr("Lyrics"), "Show lyrics under Now playing: from a .lrc file next to your song, or from LRCLIB (a free lyrics " +
                   "database; only the song's name and length are sent).", s.lyrics) { s.lyrics = it; Library.changed() }
        }
        item {
            Toggle(tr("Skip sponsor segments in YouTube episodes"), "Jumps over ad reads, \"like and subscribe\" reminders " +
                   "and self-promotion that viewers marked on SponsorBlock. Private: the episode isn't named, only a " +
                   "4-character code shared by many videos is sent. YouTube's own ads never play in Sevbify.",
                   s.skipSponsors) { s.skipSponsors = it; Library.changed() }
        }
        item {
            Toggle(tr("Ad-free podcasts"), "Plays a podcast episode from its YouTube version when there is one, because the " +
                   "audio in the podcast's own feed has ads stitched in by podcast networks. The hosts' own sponsor reads stay, " +
                   "downloads are ad-free too, and Audio ↔ Video keeps your place. Episodes with no YouTube version play " +
                   "from the feed as before. Needs the notice about full songs to be accepted.",
                   s.adFreePodcasts) { s.adFreePodcasts = it; if (it) Library.adFreeMiss.clear(); Library.changed() }
        }
        item {
            Toggle(tr("Gapless songs (experimental)"),
                   "Hands the next song to the player while this one plays, so songs change with no gap. Off by default: " +
                   "if songs ever seem stuck at 0:00 or skip ahead, leave it off.",
                   s.gapless) { s.gapless = it; Library.changed(); Player.gaplessChanged() }
        }
        item {
            Toggle(tr("Audio cache (experimental)"),
                   "Keeps up to 256 MB of streamed songs in a private cache so seeking back and replaying don't download " +
                   "them again. Off by default: if streamed songs seem stuck at 0:00, leave it off. Takes effect for the " +
                   "next song.",
                   s.audioCache) { s.audioCache = it; Library.changed() }
        }
        }
        "offline" -> {
        item { Toggle(tr("Data saver"), "Smaller song downloads and 360p video podcasts.", dataSaverOn()) { setDataSaver(it) } }
        item {
            var smart by remember { mutableStateOf(s.smartDownloads) }
            Toggle(tr("Smart downloads"), "Songs in your playlists that you keep playing (3 times in a month) are downloaded " +
                   "for you on Wi-Fi, so they play offline too. At most 20 a day.", smart) {
                smart = it; s.smartDownloads = it; Library.changed()
                if (it) com.sevbify.app.SmartDownloads.check(com.sevbify.app.SevbifyApp.instance, force = true)
            }
        }
        item {
            Text(tr("Download and stream from"), style = MaterialTheme.typography.titleMedium,
                 modifier = Modifier.padding(start = 16.dp, top = 12.dp))
            val bandcamp = s.source != "YouTube only"
            val youtube = s.source != "Bandcamp only"
            fun set(bc: Boolean, yt: Boolean) {
                val o = if (bc && yt) "Bandcamp + YouTube" else if (bc) "Bandcamp only" else "YouTube only"
                s.source = o; Library.changed(); scope.launch { try { Bridge.call("set_source", o) } catch (_: Exception) {} }
            }
            // At least one stays on: switching the last one off switches the other one on.
            Toggle(tr("Bandcamp"), tr("Tried first. Artists get paid there."), bandcamp) { on -> set(on, youtube || !on) }
            Toggle(tr("YouTube"), tr("Used when a song isn't on Bandcamp."), youtube) { on -> set(bandcamp || !on, on) }
            Muted(tr("At least one stays on."))
        }
        item {
            Muted(tr("Songs are saved in your phone's Music folder under Sevbify/<Artist>, so other apps and your PC see them. ") +
                  "Podcast episodes and audiobook chapters stay inside Sevbify.")
        }
        item {
            Row(Modifier.padding(horizontal = 16.dp)) { OutlinedButton(onClick = { Nav.go(Screen.Downloads) }) { Text(tr("Downloads"), color = C.Text) } }
        }
        item { Heading(tr("Your music")) }
        item {
            var folders by remember { mutableStateOf(s.musicFolders.joinToString(", ")) }
            // Browse: pick a folder in the file explorer instead of typing its name.
            val folderPicker = androidx.activity.compose.rememberLauncherForActivityResult(
                androidx.activity.result.contract.ActivityResultContracts.OpenDocumentTree()) { uri ->
                if (uri != null) {
                    val rel = com.sevbify.app.LocalMusic.relativePathFromTree(uri)
                    if (rel == null) {
                        Nav.say(tr("Pick a folder on this phone's storage. For an SD card or a cloud app, use \"Add a folder\" below."))
                    } else {
                        val cur = folders.split(",").map { it.trim() }.filter { it.isNotEmpty() }.toMutableList()
                        if (cur.none { it.trim('/').equals(rel, ignoreCase = true) }) cur.add(rel)
                        folders = cur.joinToString(", ")
                        s.musicFolders = cur
                        Library.changed()
                        (context as? com.sevbify.app.MainActivity)?.rescan()
                        Nav.say(tr("Music folder added") + ": $rel")
                    }
                }
            }
            Column(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
                Text(tr("Music folders"), style = MaterialTheme.typography.bodyLarge)
                Text(tr("Folders on the phone Sevbify plays music from (separate with commas). Only these are read."),
                     style = MaterialTheme.typography.bodySmall)
                OutlinedTextField(folders, { folders = it }, singleLine = true, modifier = Modifier.fillMaxWidth().padding(top = 6.dp))
                Row(Modifier.padding(top = 6.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedButton(onClick = {
                        s.musicFolders = folders.split(",").map { it.trim() }.filter { it.isNotEmpty() }.toMutableList()
                        Library.changed()
                        (context as? com.sevbify.app.MainActivity)?.rescan()
                        Nav.say(tr("Music folders saved"))
                    }) { Text(tr("Save"), color = C.Text) }
                    OutlinedButton(onClick = { folderPicker.launch(null) }) { Text(tr("Browse…"), color = C.Text) }
                }
            }
        }
        item {
            val treePicker = androidx.activity.compose.rememberLauncherForActivityResult(
                androidx.activity.result.contract.ActivityResultContracts.OpenDocumentTree()) { uri ->
                if (uri != null) {
                    if (com.sevbify.app.CloudFolders.add(context, uri)) {
                        (context as? com.sevbify.app.MainActivity)?.rescan()
                        Nav.say("Folder added: its songs appear in Your Songs")
                    } else Nav.say("⚠ That app didn't allow Sevbify to read the folder")
                }
            }
            Column(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
                Text(tr("Folders from other apps"), style = MaterialTheme.typography.bodyLarge)
                Text("An SD card, or a cloud app that offers folders in Android's file picker: Nextcloud, OneDrive, " +
                     "Dropbox, Proton Drive and others. Sevbify can only read the folders you pick, and your sign-in " +
                     "stays in that app. Cloud songs need the internet unless that app keeps them offline. (Google " +
                     "Drive's picker only allows single files, not folders.)", style = MaterialTheme.typography.bodySmall)
                s.cloudFolders.toList().forEach { f ->
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Text(com.sevbify.app.CloudFolders.name(context, f), maxLines = 1,
                             style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
                        IconButton(onClick = {
                            com.sevbify.app.CloudFolders.remove(context, f)
                            (context as? com.sevbify.app.MainActivity)?.rescan()
                        }) { Icon(Icons.Filled.Close, "Remove", tint = C.Sub) }
                    }
                }
                OutlinedButton(onClick = { treePicker.launch(null) }, modifier = Modifier.padding(top = 6.dp)) {
                    Text(tr("Add a folder"), color = C.Text)
                }
            }
        }
        item { ServersSection() }
        }
        "car" -> {
        item { CarSettings() }
        }
        "computer" -> {
        item { PairSection() }
        item { RemoteControl() }
        }
        "quality" -> {
        item {
            Choice(tr("Download quality"),
                   if (s.songQuality == "small") "Save space: a lower-bitrate original, about half the size. Slightly less " +
                       "detail with good headphones."
                   else "Best: the original audio with nothing lost (.m4a). A song can't be better than its source " +
                       "(YouTube ~128-160 kbps, Bandcamp 128 kbps), so this is also the smallest full-quality file. " +
                       "Plays in Samsung Music, VLC and on your PC.",
                   listOf("best" to tr("Best quality"), "small" to tr("Save space")), s.songQuality) { s.songQuality = it; Library.changed() }
        }
        item {
            Choice(tr("Audiobook quality"), "LibriVox records every chapter at both; speech sounds the same at 64 kbps.",
                   listOf("standard" to "Standard (64 kbps)", "high" to "High (128 kbps)"), s.bookQuality) {
                s.bookQuality = it; Library.changed()
            }
        }
        item {
            Choice(tr("Video podcast quality"), "When watching. Higher uses more data; the best YouTube has up to your choice is used.",
                   listOf("auto" to "Auto", "360" to "360p", "480" to "480p", "720" to "720p", "1080" to "1080p"), s.videoQuality) {
                s.videoQuality = it; Library.changed()
            }
        }
        }
        else -> {
        item {
            Muted("Sevbify ${Library.coreVersion} for Android. Built with AI help. Not affiliated with Spotify, YouTube, " +
                  "Bandcamp, Apple, Deezer or Sevby LLC.")
        }
        item {
            Row(Modifier.fillMaxWidth().clickable { Nav.go(Screen.SettingsPage("help")) }.padding(horizontal = 16.dp, vertical = 12.dp),
                verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) {
                    Text(tr("Help and troubleshooting"), style = MaterialTheme.typography.bodyLarge)
                    Text(tr("How to use Sevbify, the activity log, the debug log and the playback check are there now."),
                         style = MaterialTheme.typography.bodySmall)
                }
                Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, tint = C.Sub)
            }
        }
        item {
            Row(Modifier.padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
                OutlinedButton(onClick = {
                    scope.launch {
                        update = try { com.sevbify.app.Updater.check(manual = true) }
                                 catch (e: Exception) {
                                     if (e is kotlinx.coroutines.CancellationException) throw e
                                     "Couldn't check: ${e.message}"
                                 }
                    }
                }) { Text(tr("Check for updates"), color = C.Text) }
                Spacer(Modifier.width(12.dp))
                Text(update, style = MaterialTheme.typography.bodySmall)
            }
        }
        item {
            Toggle(tr("Beta (test) updates"),
                   "Get pre-release test builds as soon as they're out. Off = only full, official releases — fewer updates and " +
                   "less chance of a rough one. You're on a beta now, so leave this on until there's an official release.",
                   s.betaUpdates) {
                s.betaUpdates = it; Library.changed()
                scope.launch {
                    update = try { com.sevbify.app.Updater.check(manual = true) }
                             catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e; "Couldn't check: ${e.message}" }
                }
            }
        }
        item {
            Toggle(tr("Keep yt-dlp up to date"), "yt-dlp is what finds and downloads songs on YouTube; YouTube changes often. " +
                   "Once a week, when online, the newest official release is fetched and checked against its published " +
                   "checksum. Used from the next start.", s.autoUpdateYtdlp) { s.autoUpdateYtdlp = it; Library.changed() }
        }
        item {
            var ytdlp by remember { mutableStateOf("") }
            Row(Modifier.padding(horizontal = 16.dp), verticalAlignment = Alignment.CenterVertically) {
                OutlinedButton(onClick = {
                    ytdlp = "Checking…"
                    scope.launch {
                        ytdlp = try { Bridge.obj("update_ytdlp").optString("message") } catch (e: Exception) { "Couldn't update: ${e.message}" }
                    }
                }) { Text(tr("Update yt-dlp now"), color = C.Text) }
                Spacer(Modifier.width(12.dp))
                Text(ytdlp, style = MaterialTheme.typography.bodySmall)
            }
        }
        }
        }
        item { Gap(32.dp) }
    }
    }
}

/** Android 13+: the system's per-app language page for Sevbify; older Android: the phone's language settings. */
private fun openAppLanguage(context: android.content.Context) {
    val i = if (android.os.Build.VERSION.SDK_INT >= 33)
        android.content.Intent(android.provider.Settings.ACTION_APP_LOCALE_SETTINGS, android.net.Uri.parse("package:${context.packageName}"))
    else android.content.Intent(android.provider.Settings.ACTION_LOCALE_SETTINGS)
    try { context.startActivity(i.addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK)) } catch (_: Exception) {
        Nav.say(tr("Change Sevbify's language in your phone's Settings → Apps → Sevbify → Language"))
    }
}

/** Settings → Playback → Hidden songs and artists (Hidden.kt): a switch for each, and Remove. */
@Composable
private fun HiddenSection() {
    val list = com.sevbify.app.Hidden.entries
    Column(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
        Text(tr("Hidden songs and artists"), style = MaterialTheme.typography.bodyLarge)
        if (list.isEmpty()) {
            Text("Nothing hidden. A song's ⋮ menu has Hide song and Don't play this artist: they're then skipped in " +
                 "playlists, albums, radio and mixes, and come back here with one switch.", style = MaterialTheme.typography.bodySmall)
        } else {
            Text("On = skipped when music plays by itself (you can still pick it yourself).", style = MaterialTheme.typography.bodySmall)
            list.toList().asReversed().take(300).forEach { e ->
                Row(verticalAlignment = Alignment.CenterVertically, modifier = Modifier.padding(top = 4.dp)) {
                    Text(if (e.kind == "song") "${e.title} · ${e.artist}" else "${e.artist} (artist)",
                         style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
                    androidx.compose.material3.Switch(checked = e.on, onCheckedChange = { on ->
                        com.sevbify.app.Hidden.set(e.kind, e.artist, e.title, on) })
                    androidx.compose.material3.TextButton(onClick = { com.sevbify.app.Hidden.remove(e) }) {
                        Text("Remove", color = C.Sub)
                    }
                }
            }
        }
    }
}

/** Settings → Playback → Equaliser (Eq.kt): on/off, the phone's presets or Custom with a slider per band. */
@Composable
private fun EqualiserSection() {
    val s = Library.settings
    Column {
        Row(Modifier.fillMaxWidth().clickable { Nav.go(Screen.SettingsPage("equaliser")) }.padding(horizontal = 16.dp, vertical = 12.dp),
            verticalAlignment = Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) {
                Text(tr("Equaliser"), style = MaterialTheme.typography.bodyLarge)
                Text(if (!s.eqOn) tr("Off") else s.eqPreset.ifEmpty { tr("Custom") }, style = MaterialTheme.typography.bodySmall)
            }
            Icon(Icons.AutoMirrored.Filled.KeyboardArrowRight, null, tint = C.Sub)
        }
        var level by remember { mutableStateOf(s.levelOn) }
        Toggle(tr("Volume levelling"), if (com.sevbify.app.Eq.levelAvailable) "Plays songs at a similar loudness."
               else "Needs Android 9 or later.", level) {
            level = it; s.levelOn = it; Library.changed(); com.sevbify.app.Eq.applyLevel()
        }
        var mono by remember { mutableStateOf(s.monoOn) }
        Toggle(tr("Mono audio"), "The same sound in both ears. Starts from the next song. Left/right balance is in " +
               "Android Settings ▸ Accessibility ▸ Audio.", mono) {
            mono = it; s.monoOn = it; Library.changed()
        }
    }
}

/** Settings → Playback → Equaliser, on a page of its own (it was a pop-up that closed when a slider was let go).
 *  Sevbify's own equaliser: it shapes only Sevbify's sound, never other apps'. Like Spotify's: a curve with a dot
 *  per band to drag, and the presets as a list. */
@Composable
private fun EqualiserPage() {
    val s = Library.settings
    val eq = com.sevbify.app.Eq
    var on by remember { mutableStateOf(s.eqOn) }
    var preset by remember { mutableStateOf(s.eqPreset) }
    val levels = remember { androidx.compose.runtime.mutableStateListOf<Int>().apply { addAll(eq.levels()) } }
    Column(Modifier.statusBarsPadding().verticalScroll(rememberScrollState())) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = { Nav.back() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") }
            Text(tr("Equaliser"), style = MaterialTheme.typography.headlineMedium, modifier = Modifier.weight(1f))
            Switch(on, { on = it; s.eqOn = it; Library.changed(); eq.apply(); levels.clear(); levels.addAll(eq.levels()) },
                   colors = SwitchDefaults.colors(checkedThumbColor = C.Text, checkedTrackColor = C.Green),
                   modifier = Modifier.padding(end = 16.dp))
        }
        if (!eq.available) {
            Muted("Play a song once, then come back here: Android connects the equaliser to the player when it starts. " +
                  "(A few phones don't offer one to apps.)")
        } else {
            EqCurve(levels, on, onChange = { b, v ->
                while (levels.size <= b) levels.add(0)
                levels[b] = v
                preset = ""; s.eqPreset = ""
                s.eqBands = levels.toMutableList()
                eq.apply()
            }, onDone = { Library.changed() })
            Muted(if (on) tr("Drag a dot up or down. This shapes only Sevbify's sound, not other apps'.")
                  else tr("Switch the equaliser on to shape the sound."))
            if (on) {
                for (p in listOf("") + eq.presets) {
                    val picked = preset == p
                    Row(Modifier.fillMaxWidth().clickable {
                            preset = p; s.eqPreset = p
                            eq.apply()
                            if (p.isEmpty() && s.eqBands.size != eq.bands.size) s.eqBands = eq.levels().toMutableList()
                            levels.clear(); levels.addAll(eq.levels())
                            Library.changed()
                        }.padding(horizontal = 16.dp, vertical = 14.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text(if (p.isEmpty()) tr("Custom") else p, modifier = Modifier.weight(1f),
                             style = MaterialTheme.typography.bodyLarge.copy(color = if (picked) C.Green else C.Text,
                                 fontWeight = if (picked) androidx.compose.ui.text.font.FontWeight.Bold else androidx.compose.ui.text.font.FontWeight.Normal))
                        if (picked) Icon(Icons.Filled.Check, tr("Chosen"), tint = C.Green, modifier = Modifier.size(20.dp))
                    }
                }
                OutlinedButton(onClick = {
                    preset = ""; s.eqPreset = ""
                    s.eqBands = MutableList(eq.bands.size) { 0 }
                    eq.apply(); levels.clear(); levels.addAll(s.eqBands)
                    Library.changed()
                }, shape = RoundedCornerShape(50), modifier = Modifier.padding(16.dp)) { Text(tr("Reset to flat"), color = C.Text) }
            }
        }
        Gap(32.dp)
    }
}

/** The curve: one upright line per band with a white dot to drag, the line between the dots in green with a soft
 *  green fill under it. Touching anywhere in a band's column grabs that band. */
@Composable
private fun EqCurve(levels: List<Int>, enabled: Boolean, onChange: (Int, Int) -> Unit, onDone: () -> Unit) {
    val bands = com.sevbify.app.Eq.bands
    if (bands.isEmpty()) return
    val lo = bands.minOf { it.min }.toFloat()
    val hi = bands.maxOf { it.max }.toFloat().let { if (it <= lo) lo + 1f else it }
    var grabbed by remember { mutableStateOf(-1) }
    Column(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
        Row {
            Text("+${(hi / 100).toInt()} dB", style = MaterialTheme.typography.labelSmall.copy(color = C.Dim))
        }
        androidx.compose.foundation.Canvas(Modifier.fillMaxWidth().height(200.dp)
            .pointerInput(bands.size, enabled) {
                if (!enabled) return@pointerInput
                val pad = 12.dp.toPx()
                awaitEachGesture {
                    val down = awaitFirstDown()
                    val b = (down.position.x / (size.width / bands.size.toFloat())).toInt().coerceIn(0, bands.size - 1)
                    fun put(y: Float) {
                        val f = 1f - ((y - pad) / (size.height - 2 * pad)).coerceIn(0f, 1f)
                        onChange(b, (bands[b].min + f * (bands[b].max - bands[b].min)).toInt())
                    }
                    grabbed = b
                    put(down.position.y); down.consume()
                    while (true) {
                        val c = awaitPointerEvent().changes.firstOrNull { it.id == down.id } ?: break
                        if (!c.pressed) break
                        put(c.position.y); c.consume()
                    }
                    grabbed = -1
                    onDone()
                }
            }) {
            val pad = 12.dp.toPx()
            val step = size.width / bands.size
            val pts = bands.indices.map { i ->
                val v = (levels.getOrNull(i) ?: 0).toFloat().coerceIn(lo, hi)
                androidx.compose.ui.geometry.Offset(step * (i + 0.5f), pad + (1f - (v - lo) / (hi - lo)) * (size.height - 2 * pad))
            }
            val colour = if (enabled) C.Green else C.Dim
            for (p in pts) drawLine(C.Highlight, androidx.compose.ui.geometry.Offset(p.x, pad),
                                    androidx.compose.ui.geometry.Offset(p.x, size.height - pad), strokeWidth = 2.dp.toPx())
            val line = androidx.compose.ui.graphics.Path().apply {
                moveTo(pts.first().x, pts.first().y); pts.drop(1).forEach { lineTo(it.x, it.y) }
            }
            val fill = androidx.compose.ui.graphics.Path().apply {
                addPath(line); lineTo(pts.last().x, size.height - pad); lineTo(pts.first().x, size.height - pad); close()
            }
            drawPath(fill, androidx.compose.ui.graphics.Brush.verticalGradient(
                listOf(colour.copy(alpha = 0.40f), colour.copy(alpha = 0f)), startY = pad, endY = size.height - pad))
            drawPath(line, colour, style = androidx.compose.ui.graphics.drawscope.Stroke(width = 2.5.dp.toPx()))
            pts.forEachIndexed { i, p -> drawCircle(if (enabled) C.Text else C.Sub, (if (i == grabbed) 11.dp else 8.dp).toPx(), p) }
        }
        Text("−${(-lo / 100).toInt()} dB", style = MaterialTheme.typography.labelSmall.copy(color = C.Dim))
        Row(Modifier.fillMaxWidth().padding(top = 4.dp)) {
            bands.forEachIndexed { i, band ->
                Column(Modifier.weight(1f), horizontalAlignment = Alignment.CenterHorizontally) {
                    Text(band.label.replace(" ", ""), style = MaterialTheme.typography.labelSmall.copy(color = C.Sub), maxLines = 1)
                    Text("${(levels.getOrNull(i) ?: 0) / 100}", style = MaterialTheme.typography.labelSmall.copy(
                        color = if (i == grabbed) C.Green else C.Dim), maxLines = 1)
                }
            }
        }
    }
}

/** Settings → Help and troubleshooting: how to use Sevbify, then the three things to look at (or send) when
 *  something goes wrong, each with Copy so no file has to be opened. Everything stays on this phone. */
@Composable
private fun HelpPage() {
    val context = LocalContext.current
    val scope = rememberCoroutineScope()
    var rows by remember { mutableStateOf<List<Pair<String, String>>>(emptyList()) }
    var reload by remember { mutableStateOf(0) }
    androidx.compose.runtime.LaunchedEffect(reload) {
        rows = try {
            val a = Bridge.arr("activity_recent", 8)
            (0 until a.length()).map { a.getJSONObject(it) }.map { it.optString("when").drop(5) to it.optString("text") }
        } catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e; emptyList() }
    }
    fun copy(label: String, text: String) {
        val cm = context.getSystemService(android.content.Context.CLIPBOARD_SERVICE) as android.content.ClipboardManager
        cm.setPrimaryClip(android.content.ClipData.newPlainText(label, text))
        Nav.say(tr("Copied"))
    }
    fun head() = "Sevbify ${Library.coreVersion} on Android ${android.os.Build.VERSION.RELEASE} " +
                 "(${android.os.Build.MANUFACTURER} ${android.os.Build.MODEL})\n\n"
    val saveActivity = androidx.activity.compose.rememberLauncherForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.CreateDocument("text/plain")) { uri ->
        if (uri != null) com.sevbify.app.SevbifyApp.instance.scope.launch {
            try {
                val text = head() + (Bridge.call("activity_text") as? String ?: "")
                kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                    context.contentResolver.openOutputStream(uri, "wt")?.use { it.write(text.toByteArray()) }
                        ?: throw java.io.IOException("the file couldn't be opened")
                }
                Nav.say("Activity log saved")
            } catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e; Nav.say("Couldn't save the activity log: ${e.message}") }
        }
    }
    Column(Modifier.statusBarsPadding().verticalScroll(rememberScrollState())) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = { Nav.back() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") }
            Text(tr("Help and troubleshooting"), style = MaterialTheme.typography.headlineMedium)
        }
        Row(Modifier.padding(horizontal = 16.dp, vertical = 8.dp).fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(C.Elevated)
                .clickable { Tour.showAgain() }.padding(14.dp), verticalAlignment = Alignment.CenterVertically) {
            Box(Modifier.size(44.dp).background(C.Green, androidx.compose.foundation.shape.CircleShape), contentAlignment = Alignment.Center) {
                Icon(Icons.Filled.PlayArrow, null, tint = C.Black)
            }
            Spacer(Modifier.width(12.dp))
            Column {
                Text(tr("How to use Sevbify"), style = MaterialTheme.typography.bodyLarge.copy(fontWeight = androidx.compose.ui.text.font.FontWeight.Bold))
                Text(tr("A short video and a picture tour."), style = MaterialTheme.typography.bodySmall)
            }
        }
        HelpHeading(tr("Activity log"), tr("Imports, in plain words: what came in, what didn't and why."))
        LogBox(if (rows.isEmpty()) tr("Nothing yet. Your next import is written here.") else rows.joinToString("\n") { it.first + "  " + it.second })
        Row(Modifier.padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Pill(tr("Copy"), main = true) {
                scope.launch { try { copy("Sevbify activity", head() + (Bridge.call("activity_text") as? String ?: "")) } catch (e: Exception) {
                    if (e is kotlinx.coroutines.CancellationException) throw e; Nav.say("Couldn't copy: ${e.message}") } }
            }
            Pill(tr("Save as .txt")) { saveActivity.launch("sevbify-activity-log.txt") }
            Pill(tr("Clear")) {
                scope.launch { try { Bridge.call("activity_clear"); reload++ } catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e } }
            }
        }
        HelpHeading(tr("Debug log"), tr("The technical details to send when something breaks. Links are shortened and email addresses removed. Nothing is sent anywhere."))
        Row(Modifier.padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
            Pill(tr("Copy"), main = true) {
                scope.launch { try { copy("Sevbify debug log", head() + (Bridge.call("debug_log_text") as? String ?: "")) } catch (e: Exception) {
                    if (e is kotlinx.coroutines.CancellationException) throw e; Nav.say("Couldn't copy: ${e.message}") } }
            }
            DebugLogRow()
        }
        @Suppress("UNUSED_VARIABLE") val tick = Player.diag
        HelpHeading(tr("Playback check"), tr("What the player last did. If a song won't play: tap it, come back here and tap Copy."))
        LogBox(Player.diagSnapshot() + "\n" + Player.diag.ifBlank { "(no playback yet)" })
        Row(Modifier.padding(horizontal = 16.dp)) {
            Pill(tr("Copy"), main = true) { copy("Sevbify playback", head() + Player.diagSnapshot() + "\n" + Player.diag) }
        }
        Gap(32.dp)
    }
}

@Composable
private fun HelpHeading(title: String, line: String) {
    Text(title, style = MaterialTheme.typography.titleMedium.copy(fontWeight = androidx.compose.ui.text.font.FontWeight.Bold),
         modifier = Modifier.padding(start = 16.dp, top = 22.dp))
    Text(line, style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp))
}

@Composable
private fun LogBox(text: String) {
    Text(text, style = MaterialTheme.typography.bodySmall.copy(fontFamily = androidx.compose.ui.text.font.FontFamily.Monospace,
                                                              fontSize = 11.sp),
         maxLines = 10, overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis,
         modifier = Modifier.padding(horizontal = 16.dp, vertical = 6.dp).fillMaxWidth().clip(RoundedCornerShape(8.dp)).background(C.Elevated).padding(10.dp))
}

/** A small rounded button: green for the main one of a row (Copy), grey for the others. */
@Composable
private fun Pill(text: String, main: Boolean = false, onClick: () -> Unit) {
    Text(text, style = MaterialTheme.typography.labelLarge.copy(color = if (main) C.Black else C.Text),
         modifier = Modifier.clip(RoundedCornerShape(50)).background(if (main) C.Green else C.Card).clickable(onClick = onClick)
             .padding(horizontal = 16.dp, vertical = 9.dp))
}

@Composable
private fun Choice(name: String, desc: String, options: List<Pair<String, String>>, value: String, onPick: (String) -> Unit) {
    Column(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
        Text(name, style = MaterialTheme.typography.bodyLarge)
        Row(Modifier.horizontalScroll(rememberScrollState()).padding(top = 8.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            options.forEach { (key, label) -> Chip(label, value == key) { onPick(key) } }
        }
        if (desc.isNotEmpty()) Text(desc, style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(top = 6.dp))
    }
}

@Composable
private fun Heading(text: String) {
    Text(text, style = MaterialTheme.typography.titleMedium, modifier = Modifier.padding(start = 16.dp, top = 20.dp, bottom = 4.dp))
}

@Composable
private fun Toggle(name: String, desc: String, value: Boolean, onChange: (Boolean) -> Unit) {
    Row(Modifier.fillMaxWidth().clickable { onChange(!value) }.padding(horizontal = 16.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Column(Modifier.weight(1f)) {
            Text(name, style = MaterialTheme.typography.bodyLarge)
            if (desc.isNotEmpty()) Text(desc, style = MaterialTheme.typography.bodySmall)
        }
        Spacer(Modifier.width(12.dp))
        Switch(value, onChange, colors = SwitchDefaults.colors(checkedThumbColor = C.Text, checkedTrackColor = C.Green))
    }
}

/** The debug log: a text file on this phone. "Save debug log" writes a copy wherever you choose (links shortened,
 *  no email addresses), to look at or send yourself if something goes wrong. Nothing is uploaded. */
@Composable
private fun DebugLogRow() {
    val ctx = androidx.compose.ui.platform.LocalContext.current
    val save = androidx.activity.compose.rememberLauncherForActivityResult(
        androidx.activity.result.contract.ActivityResultContracts.CreateDocument("text/plain")) { uri ->
        if (uri == null) return@rememberLauncherForActivityResult
        // The app's own scope, not this row's: coming back from the file picker can close this part of the screen,
        // which used to cancel the save and leave an empty file.
        com.sevbify.app.SevbifyApp.instance.scope.launch {
            val app = com.sevbify.app.SevbifyApp.instance
            val tmp = java.io.File(app.cacheDir, "sevbify-debug-log.txt")
            val problem = try { com.sevbify.app.Bridge.call("problem_report", tmp.absolutePath); null }
                          catch (e: Exception) { e.message ?: e.toString() }
            try {
                kotlinx.coroutines.withContext(kotlinx.coroutines.Dispatchers.IO) {
                    app.contentResolver.openOutputStream(uri, "wt")?.use { out ->
                        val head = "Sevbify ${runCatching { app.packageManager.getPackageInfo(app.packageName, 0).versionName }.getOrNull() ?: ""} " +
                            "on Android ${android.os.Build.VERSION.RELEASE} (${android.os.Build.MANUFACTURER} ${android.os.Build.MODEL})\n" +
                            (if (problem != null) "The full log couldn't be made: ${tidyLog(problem)}\n" else "") + "\n"
                        out.write(head.toByteArray())
                        if (problem == null && tmp.exists()) tmp.inputStream().use { it.copyTo(out) }
                        else app.filesDir.resolve("core/crash.txt").takeIf { it.exists() }?.let { f ->
                            // Without the full report's tidying, tidy it here: no link details, emails or file paths.
                            out.write(("===== crash.txt =====\n" + tidyLog(f.readText().takeLast(60_000))).toByteArray())
                        }
                    } ?: throw java.io.IOException("the file couldn't be opened")
                    tmp.delete()
                }
                Nav.say("Debug log saved")
            } catch (e: Exception) {
                if (e is kotlinx.coroutines.CancellationException) throw e
                Nav.say("Couldn't save the debug log: ${e.message}")
            }
        }
    }
    Pill(tr("Save as .txt")) { save.launch("sevbify-debug-log.txt") }
}


/** For the debug log's fallback copy (when the full report can't be made): links lose everything after the address
 *  (signatures, tokens), emails and your folders' names are hidden. */
internal fun tidyLog(text: String): String = text
    .replace(Regex("""(https?://[^\s/?#]+)[^\s]*"""), "$1/…")
    .replace(Regex("""content://[^\s]+"""), "content://…")
    .replace(Regex("""[\w.+-]+@[\w-]+(\.[\w-]+)+"""), "(email)")
    .replace(Regex("""/storage/emulated/\d+/[^\s:]+"""), "/storage/…")
