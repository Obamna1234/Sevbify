package com.sevbify.app.ui

import com.sevbify.app.tr

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.filled.Close
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.ChevronRight
import androidx.compose.material.icons.filled.ErrorOutline
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedButton
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.sevbify.app.Bridge
import com.sevbify.app.ImportJob
import com.sevbify.app.Library
import com.sevbify.app.tracks
import kotlinx.coroutines.launch
import org.json.JSONObject

private fun minutes(seconds: Int) = if (seconds <= 0) "" else if (seconds >= 3600) " · ${seconds / 3600} h ${seconds % 3600 / 60} min"
                                    else " · ${maxOf(1, seconds / 60)} min"
private fun songs(n: Int) = "$n song${if (n == 1) "" else "s"}"

/** The big green button of a page (Spotify's main action). */
@Composable
private fun MainButton(text: String, enabled: Boolean = true, modifier: Modifier = Modifier, onClick: () -> Unit) {
    Button(onClick = onClick, enabled = enabled, modifier = modifier.fillMaxWidth().height(50.dp),
           shape = RoundedCornerShape(50),
           colors = ButtonDefaults.buttonColors(containerColor = C.Green, contentColor = C.Black,
                                                disabledContainerColor = C.Green.copy(alpha = 0.35f),
                                                disabledContentColor = C.Black)) {
        // Spotify's button text: 16 sp bold (extra bold looked clumsy)
        Text(text, style = MaterialTheme.typography.labelLarge.copy(color = C.Black, fontWeight = FontWeight.Bold,
                                                                    fontSize = androidx.compose.ui.unit.TextUnit(16f, androidx.compose.ui.unit.TextUnitType.Sp)))
    }
}

/**
 * Import from a link (or a file), one clear purpose per page: Profile, Playlist, Album, Song link or Files, as
 * chosen in Create. Whatever is pasted is looked at first ("Found: SoundCloud playlist · 15 songs") and nothing
 * is imported until you tap Import. Problems are written under the box, above the keyboard. Nobody signs in.
 */
@Composable
fun ImportScreen(start: String, kind: String = "") {
    val choice = IMPORT_CHOICES.firstOrNull { it.kind == kind }
    var link by remember { mutableStateOf(start) }
    var busy by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf("") }
    var found by remember { mutableStateOf<JSONObject?>(null) }
    var mergeAsk by remember { mutableStateOf<Triple<com.sevbify.app.Playlist, List<com.sevbify.app.Track>, List<com.sevbify.app.Track>>?>(null) }
    val scope = rememberCoroutineScope()
    val keyboard = androidx.compose.ui.platform.LocalSoftwareKeyboardController.current

    // A playlist or a taste a friend shared (sevbify://…), or several Spotify song links pasted together: these
    // are read the way they always were.
    fun legacy(text: String) = text.contains("sevbify://") || text.trimStart().startsWith("{") ||
        Regex("/track/|spotify:track:").findAll(text).count() > 1

    fun importShared() {
        busy = true; problem = ""
        scope.launch {
            try {
                val many = Regex("/track/|spotify:track:").findAll(link).count() > 1
                val o = Bridge.obj("import_link", if (many) "" else link, if (many) link else "", Library.settings.jamendoId,
                                   true, Library.listensJson())
                val tracks = o.getJSONArray("tracks").tracks()
                // A shared playlist with the name of one you have: merge (add the songs you don't have). Never into
                // Liked Songs; and you're asked first, so a link opened from a website can't add songs by itself.
                val same = if (o.optString("shared") == "playlist")
                    Library.playlists.firstOrNull { it.name == o.optString("name") && it.origin != "liked" } else null
                if (same != null) {
                    val have = same.tracks.map { it.matchKey }.toSet()
                    val add = tracks.filter { it.matchKey !in have }
                    if (add.isEmpty()) { problem = "You already have every song in “${same.name}”."; return@launch }
                    mergeAsk = Triple(same, add, tracks)
                    return@launch
                }
                val pl = Library.newPlaylist(o.optString("name", "Imported playlist"), tracks)
                pl.coverUrl = o.optString("cover_url").takeIf { it.startsWith("https://") } ?: ""
                pl.origin = o.optString("origin", "spotify")
                Library.changed()
                Nav.back(); Nav.go(Screen.PlaylistPage(pl.id))
                Nav.say("Imported “${pl.name}”: ${songs(tracks.size)}")
            } catch (e: Exception) {
                if (e is kotlinx.coroutines.CancellationException) throw e
                problem = e.message ?: "That couldn't be imported."
            } finally { busy = false }
        }
    }

    fun look() {
        if (link.isBlank() || busy) return
        if (legacy(link)) { importShared(); return }
        busy = true; problem = ""; found = null
        keyboard?.hide()
        scope.launch {
            try { found = Bridge.obj("import_look", link.trim(), Library.settings.jamendoId) }
            catch (e: Exception) {
                if (e is kotlinx.coroutines.CancellationException) throw e
                problem = e.message ?: "That link couldn't be read."
            } finally { busy = false }
        }
    }
    // Opened with a link already (Share → Sevbify from another app): look at it straight away.
    LaunchedEffect(start) { if (start.isNotBlank() && !legacy(start)) look() }

    mergeAsk?.let { (same, add, all) ->
        androidx.compose.material3.AlertDialog(
            onDismissRequest = { mergeAsk = null }, containerColor = C.Card,
            title = { Text("Add to “${same.name}”?") },
            text = { Text("This shared playlist has ${songs(add.size)} you don't have in “${same.name}”. " +
                          "Add them, or keep it as a separate playlist.") },
            confirmButton = { TextButton(onClick = {
                mergeAsk = null; same.tracks.addAll(add); Library.changed()
                Nav.back(); Nav.go(Screen.PlaylistPage(same.id)); Nav.say("Added ${songs(add.size)} to “${same.name}”")
            }) { Text("Add ${songs(add.size)}", color = C.Green) } },
            dismissButton = { TextButton(onClick = {
                mergeAsk = null
                val pl = Library.newPlaylist(same.name, all); Library.changed()
                Nav.back(); Nav.go(Screen.PlaylistPage(pl.id))
            }) { Text("Keep separate", color = C.Text) } })
    }

    val f = found
    if (f != null && f.has("items")) { ChoosePlaylists(f) { found = null }; return }

    Column(Modifier.statusBarsPadding().verticalScroll(rememberScrollState()).padding(bottom = 24.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = { Nav.back() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") }
            Text(tr(when (kind) { "profile" -> "Import a profile"; "playlist" -> "Import a playlist"; "album" -> "Import an album"
                                  "song" -> "Import a song"; "files" -> "Import a file"; else -> "Import" }),
                 style = MaterialTheme.typography.headlineMedium)
        }
        if (kind != "files") {
            Muted(tr(when (kind) {
                "profile" -> "Paste a profile link to bring in every public playlist on it. You don't sign in, and private playlists are never seen."
                "playlist" -> "Paste a playlist link. The whole playlist comes in, in the same order. You don't sign in."
                "album" -> "Paste an album link. It is saved in Your Library as an album. You don't sign in."
                "song" -> "Paste a song's link, then choose the playlist it goes in. You don't sign in."
                else -> "Paste a profile, playlist, album or song link. Sevbify shows what it is before anything is imported. You don't sign in."
            }))
            if (choice != null && choice.takes.isNotEmpty())
                Text(choice.takes, style = MaterialTheme.typography.bodySmall.copy(color = C.Text, fontWeight = FontWeight.SemiBold),
                     modifier = Modifier.padding(horizontal = 16.dp))
            OutlinedTextField(link, { link = it; problem = ""; found = null }, singleLine = true, isError = problem.isNotEmpty(),
                              placeholder = { Text(tr("Paste the link here")) },
                              colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = C.Green, cursorColor = C.Green,
                                                                        errorBorderColor = C.Red),
                              modifier = Modifier.fillMaxWidth().padding(start = 16.dp, end = 16.dp, top = 12.dp))
            if (problem.isNotEmpty()) {
                Row(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
                    Icon(Icons.Filled.ErrorOutline, null, tint = C.Red, modifier = Modifier.size(18.dp))
                    Spacer(Modifier.width(8.dp))
                    Text(problem, style = MaterialTheme.typography.bodySmall.copy(color = C.Red))
                }
            }
            if ("jamendo.com" in link.lowercase()) {
                var jid by remember { mutableStateOf(Library.settings.jamendoId) }
                Muted(tr("Jamendo needs a free client ID (make one at devportal.jamendo.com). It's kept on this phone only."))
                OutlinedTextField(jid, { jid = it.trim(); Library.settings.jamendoId = jid; Library.changed() }, singleLine = true,
                                  placeholder = { Text(tr("Jamendo client ID")) },
                                  modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp))
            }
            if (link.startsWith("sevbify://")) {
                Muted(if (link.startsWith("sevbify://taste"))
                    "A friend's taste for a Blend: Import makes a playlist mixing your favourites and theirs. Nothing is sent anywhere."
                    else "A playlist a friend shared: Import adds it (or, if you have one with the same name, adds the songs you " +
                         "don't have yet). Nothing plays or downloads by itself.")
            }
            if (f == null) {
                MainButton(if (busy) "Looking…" else if (legacy(link)) "Import" else if (kind == "profile") "Find playlists" else "Find",
                           enabled = !busy && link.isNotBlank(), modifier = Modifier.padding(16.dp)) { look() }
            } else {
                FoundCard(f)
                MainButton(if (busy) "Importing…" else if (f.optString("kind") == "song") "Add to a playlist" else "Import",
                           enabled = !busy, modifier = Modifier.padding(16.dp)) {
                    busy = true
                    scope.launch {
                        try {
                            val got = Bridge.obj("import_take", f.optString("token"))
                            got.optJSONObject("song")?.let { song ->
                                Nav.addTo = listOf(com.sevbify.app.Track.fromJson(song))
                                found = null; link = ""
                                return@launch
                            }
                            val pl = Library.addImported(got.getJSONObject("playlist"))
                            Nav.back(); Nav.go(Screen.PlaylistPage(pl.id))
                            Nav.say("Imported “${pl.name}”: ${songs(pl.tracks.size)}" +
                                    if (got.getJSONObject("playlist").optBoolean("truncated")) ". It came in short: the site didn't share every song." else "")
                        } catch (e: Exception) {
                            if (e is kotlinx.coroutines.CancellationException) throw e
                            problem = e.message ?: "That couldn't be imported."; found = null
                        } finally { busy = false }
                    }
                }
                Text(tr("You see what the link is before anything is imported."), textAlign = TextAlign.Center,
                     style = MaterialTheme.typography.bodySmall, modifier = Modifier.fillMaxWidth().padding(horizontal = 16.dp))
            }
            if (kind.isNotEmpty()) {
                Text(tr("Looking for something else?"), style = MaterialTheme.typography.labelLarge.copy(color = C.Sub),
                     modifier = Modifier.padding(start = 16.dp, top = 28.dp, bottom = 4.dp))
                for (c in IMPORT_CHOICES.filter { it.kind != kind }) {
                    Row(Modifier.fillMaxWidth().clickable { Nav.back(); Nav.go(Screen.Import(kind = c.kind)) }
                            .padding(horizontal = 16.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text(tr(when (c.kind) { "profile" -> "Import a whole profile"; "playlist" -> "Import one playlist"
                                                "album" -> "Import an album"; "song" -> "Import one song"; else -> "Import a file" }),
                             style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
                        Icon(Icons.Filled.ChevronRight, null, tint = C.Sub)
                    }
                }
            }
        }
        if (kind == "files" || kind.isEmpty()) {
            // A file: Exportify / TuneMyMusic / Soundiiz .csv, a .txt list ("Artist - Title" per line), .m3u / .m3u8.
            if (kind.isEmpty()) Text(tr("Or import a file"), style = MaterialTheme.typography.titleMedium,
                                     modifier = Modifier.padding(start = 16.dp, top = 16.dp))
            Muted("A .csv spreadsheet from a playlist export site (this is how your Liked Songs come across: a profile " +
                  "link can't see them), a .txt with one \"Artist - Title\" per line, or an .m3u / .m3u8 playlist.")
            val context = androidx.compose.ui.platform.LocalContext.current
            val picker = androidx.activity.compose.rememberLauncherForActivityResult(
                androidx.activity.result.contract.ActivityResultContracts.OpenDocument()) { uri ->
                if (uri != null) {
                    busy = true
                    scope.launch {
                        try {
                            val (fileName, tracks) = readPlaylistFile(context, uri)
                            // Name it (the file's name is filled in), then every song is checked for typos.
                            askName(fileName, tr("Playlist name"), tr("Import")) { name ->
                                val pl = Library.newPlaylist(name.ifBlank { fileName }, tracks)
                                pl.origin = "file"
                                Library.changed()
                                Nav.back()
                                Nav.go(Screen.PlaylistPage(pl.id))
                                Nav.say("Imported “${pl.name}”: ${songs(pl.tracks.size)}. Checking them…")
                                com.sevbify.app.ImportCheck.start(pl)
                            }
                        } catch (e: Exception) {
                            if (e is kotlinx.coroutines.CancellationException) throw e
                            problem = e.message ?: "That file couldn't be read."
                            if (kind == "files") Nav.say("Couldn't import: $problem")
                        } finally { busy = false }
                    }
                }
            }
            if (kind == "files") MainButton(tr("Choose a file"), enabled = !busy, modifier = Modifier.padding(16.dp)) { picker.launch(arrayOf("*/*")) }
            else OutlinedButton(onClick = { picker.launch(arrayOf("*/*")) }, enabled = !busy, shape = RoundedCornerShape(50),
                                modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) { Text(tr("Choose a file"), color = C.Text) }
        }
    }
}

/** What a link turned out to be, like a search result: cover, name, "SoundCloud playlist · 15 songs · 56 min". */
@Composable
private fun FoundCard(f: JSONObject) {
    Text(tr("Found"), style = MaterialTheme.typography.labelLarge.copy(color = C.Sub),
         modifier = Modifier.padding(start = 16.dp, top = 12.dp, bottom = 6.dp))
    Row(Modifier.padding(horizontal = 16.dp).fillMaxWidth().clip(RoundedCornerShape(10.dp)).background(C.Elevated).padding(12.dp),
        verticalAlignment = Alignment.CenterVertically) {
        Cover(f.optString("cover_url"), 56.dp)
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text(f.optString("name"), maxLines = 2, overflow = TextOverflow.Ellipsis,
                 style = MaterialTheme.typography.bodyLarge.copy(fontWeight = FontWeight.Bold))
            val song = f.optString("kind") == "song"
            Text(f.optString("label") + (if (song) " · " + f.optString("artist") else " · " + songs(f.optInt("songs"))) +
                 minutes(f.optInt("seconds")) + if (f.optBoolean("truncated")) " · the site didn't share every song" else "",
                 style = MaterialTheme.typography.bodySmall)
        }
    }
}

/** A profile's public playlists (or an artist's albums): all ticked to start, like Spotify's "Add to playlist". */
@Composable
private fun ChoosePlaylists(f: JSONObject, onBack: () -> Unit) {
    val items = remember(f) {
        val a = f.optJSONArray("items") ?: org.json.JSONArray()
        (0 until a.length()).map { a.getJSONObject(it) }.map {
            ImportJob.Row(it.optString("link"), it.optString("name"), it.optInt("songs"), it.optString("kind", "playlist"),
                          cover = it.optString("cover_url").takeIf { c -> c.startsWith("https://") } ?: "") }
    }
    var chosen by remember(f) { mutableStateOf(items.indices.toSet()) }
    val albums = f.optString("kind") == "artist"
    val what = if (albums) "album" else "playlist"
    androidx.activity.compose.BackHandler { onBack() }
    Box(Modifier.fillMaxSize()) {
        LazyColumn(Modifier.fillMaxSize().statusBarsPadding(), contentPadding = androidx.compose.foundation.layout.PaddingValues(bottom = 96.dp)) {
            item {
                IconButton(onClick = onBack) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") }
                Column(Modifier.fillMaxWidth().padding(bottom = 8.dp), horizontalAlignment = Alignment.CenterHorizontally) {
                    val name = f.optString("name")
                    // The profile's own picture when the service gives one (round, like Spotify's profiles), else its letter
                    val picture = f.optString("picture").takeIf { it.startsWith("https://") }
                    Box(Modifier.size(96.dp).clip(CircleShape).background(C.Highlight), contentAlignment = Alignment.Center) {
                        Text(name.trim().take(1).uppercase().ifEmpty { "♪" },
                             style = MaterialTheme.typography.headlineLarge.copy(fontWeight = FontWeight.Bold))
                        if (picture != null) Cover(picture, 96.dp, CircleShape)
                    }
                    Text(name.ifEmpty { f.optString("label") }, style = MaterialTheme.typography.headlineMedium.copy(fontWeight = FontWeight.ExtraBold),
                         maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 12.dp, start = 16.dp, end = 16.dp))
                    Text(if (items.isEmpty()) "No public ${what}s" else "${items.size} ${if (albums) "" else "public "}$what${if (items.size == 1) "" else "s"}",
                         style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(top = 4.dp))
                }
            }
            if (items.isNotEmpty()) item {
                val all = chosen.size == items.size
                TickRow("Select all", "${chosen.size} of ${items.size} chosen", null, all, bold = true) {
                    chosen = if (all) emptySet() else items.indices.toSet()
                }
                androidx.compose.material3.HorizontalDivider(color = C.Card, modifier = Modifier.padding(horizontal = 16.dp))
            }
            itemsIndexed(items) { i, r ->
                TickRow(r.name, if (r.songs > 0) songs(r.songs) else what.replaceFirstChar { it.uppercase() }, r.cover, i in chosen) {
                    chosen = if (i in chosen) chosen - i else chosen + i
                }
            }
        }
        if (items.isNotEmpty()) {
            Box(Modifier.align(Alignment.BottomCenter).fillMaxWidth()
                    .background(androidx.compose.ui.graphics.Brush.verticalGradient(listOf(Color.Transparent, C.Bg, C.Bg)))
                    .padding(start = 48.dp, end = 48.dp, top = 28.dp, bottom = 16.dp)) {
                MainButton(if (ImportJob.running) "Another import is running" else "Import ${chosen.size} $what${if (chosen.size == 1) "" else "s"}",
                           enabled = chosen.isNotEmpty() && !ImportJob.running) {
                    ImportJob.start(f.optString("name"), items.filterIndexed { i, _ -> i in chosen })
                    Nav.back(); Nav.go(Screen.ImportProgress)
                }
            }
        }
    }
}

@Composable
private fun TickRow(title: String, line: String, cover: String?, on: Boolean, bold: Boolean = false, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = 16.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically) {
        if (cover != null) { Cover(cover, 48.dp); Spacer(Modifier.width(12.dp)) }
        Column(Modifier.weight(1f)) {
            Text(title, maxLines = 1, overflow = TextOverflow.Ellipsis,
                 style = MaterialTheme.typography.bodyLarge.copy(fontWeight = if (bold) FontWeight.Bold else FontWeight.Normal))
            Text(line, style = MaterialTheme.typography.bodySmall)
        }
        Box(Modifier.size(24.dp).clip(CircleShape).background(if (on) C.Green else Color.Transparent)
                .then(if (on) Modifier else Modifier.padding(0.dp)), contentAlignment = Alignment.Center) {
            if (on) Icon(Icons.Filled.Check, "Chosen", tint = C.Black, modifier = Modifier.size(16.dp))
            else Box(Modifier.size(24.dp).clip(CircleShape).background(C.Dim).padding(2.dp).clip(CircleShape).background(C.Bg))
        }
    }
}

/** A profile import while it runs ("Importing 12 of 43 playlists"), and its summary when it is done. */
@Composable
fun ImportProgressScreen() {
    val rows = ImportJob.rows
    var askCancel by remember { mutableStateOf(false) }
    if (askCancel) {
        androidx.compose.material3.AlertDialog(
            onDismissRequest = { askCancel = false }, containerColor = C.Card,
            title = { Text("Cancel import?") },
            text = { Text("The ${ImportJob.imported} already imported stay. The rest are left out; you can try them again from the summary.") },
            confirmButton = { TextButton(onClick = { askCancel = false; ImportJob.cancel() }) { Text("Cancel import", color = C.Red) } },
            dismissButton = { TextButton(onClick = { askCancel = false }) { Text("Keep importing", color = C.Text) } })
    }
    val running = ImportJob.running
    val left = rows.filter { it.state == "skipped" || it.state == "cancelled" }
    LazyColumn(Modifier.fillMaxSize().statusBarsPadding(), contentPadding = androidx.compose.foundation.layout.PaddingValues(bottom = 32.dp)) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = { Nav.back() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") }
                Text(if (running) "Importing" else "Import finished", style = MaterialTheme.typography.headlineMedium)
            }
        }
        if (rows.isEmpty()) {
            item { Muted("No import is running.") }
        } else if (running) {
            item {
                Column(Modifier.padding(horizontal = 16.dp)) {
                    Text("Importing ${minOf(ImportJob.finished + 1, ImportJob.total)} of ${ImportJob.things(ImportJob.total)}",
                         style = MaterialTheme.typography.titleMedium.copy(fontWeight = FontWeight.Bold))
                    val bar by androidx.compose.animation.core.animateFloatAsState(
                        ImportJob.finished.toFloat() / maxOf(1, ImportJob.total), label = "import")
                    LinearProgressIndicator(progress = { bar }, color = C.Green, trackColor = C.Highlight,
                                            modifier = Modifier.fillMaxWidth().padding(top = 12.dp, bottom = 8.dp).height(6.dp).clip(RoundedCornerShape(6.dp)))
                    Text("Now: " + (ImportJob.reading?.name ?: "…") + if (ImportJob.waitingFor.isNotEmpty()) " · " + ImportJob.waitingFor else "",
                         style = MaterialTheme.typography.bodySmall)
                }
            }
            items(rows) { r -> ProgressRow(r) }
            item {
                Muted("You can leave this screen or switch apps. The import carries on and tells you when it is done.")
                OutlinedButton(onClick = { askCancel = true }, shape = RoundedCornerShape(50), modifier = Modifier.padding(horizontal = 16.dp)) {
                    Text("Cancel import", color = C.Text, fontWeight = FontWeight.Bold)
                }
            }
        } else {
            item {
                Column(Modifier.padding(horizontal = 16.dp)) {
                    Text("Imported ${ImportJob.imported} of ${ImportJob.total}", style = MaterialTheme.typography.headlineMedium.copy(fontWeight = FontWeight.ExtraBold))
                    Text(if (left.isEmpty()) "Everything came in." else
                         "${left.size} ${if (left.size == 1) "was" else "were"} left out. Here is why for each one.",
                         style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(top = 4.dp, bottom = 8.dp))
                }
            }
            items(left) { r ->
                Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Filled.ErrorOutline, null, tint = Color(0xFFFFA42B), modifier = Modifier.size(24.dp))
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)) {
                        Text(r.name, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyLarge)
                        Text(r.note.ifEmpty { "Couldn't be read" }, style = MaterialTheme.typography.bodySmall.copy(color = Color(0xFFFFA42B)))
                    }
                }
            }
            item {
                Column(Modifier.padding(16.dp)) {
                    if (left.isNotEmpty()) MainButton("Try the ${left.size} again") { ImportJob.retry() }
                    Spacer(Modifier.height(10.dp))
                    OutlinedButton(onClick = { ImportJob.clear(); Nav.back() }, shape = RoundedCornerShape(50),
                                   modifier = Modifier.align(Alignment.CenterHorizontally)) {
                        Text("Done", color = C.Text, fontWeight = FontWeight.Bold)
                    }
                }
                if (ImportJob.imported > 0) Text("Imported", style = MaterialTheme.typography.labelLarge.copy(color = C.Sub),
                                                 modifier = Modifier.padding(start = 16.dp, top = 8.dp, bottom = 4.dp))
            }
            items(rows.filter { it.state == "done" }) { r ->
                Row(Modifier.fillMaxWidth().clickable { Nav.go(Screen.PlaylistPage(r.playlistId)) }.padding(horizontal = 16.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Cover(Library.playlists.firstOrNull { it.id == r.playlistId }?.let { playlistCover(it) }, 48.dp)
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)) {
                        Text(r.name, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyLarge)
                        Text(songs(r.got), style = MaterialTheme.typography.bodySmall)
                    }
                    Icon(Icons.Filled.Check, null, tint = C.Green, modifier = Modifier.size(20.dp))
                }
            }
        }
    }
}

@Composable
private fun ProgressRow(r: ImportJob.Row) {
    Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 9.dp), verticalAlignment = Alignment.CenterVertically) {
        Box(Modifier.width(24.dp)) {
            when (r.state) {
                "done" -> Icon(Icons.Filled.Check, null, tint = C.Green, modifier = Modifier.size(18.dp))
                "skipped" -> Icon(Icons.Filled.ErrorOutline, null, tint = Color(0xFFFFA42B), modifier = Modifier.size(18.dp))
                "reading" -> androidx.compose.material3.CircularProgressIndicator(color = C.Green, strokeWidth = 2.dp, modifier = Modifier.size(16.dp))
                else -> Text("·", style = MaterialTheme.typography.bodySmall)
            }
        }
        Text(r.name, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
        Spacer(Modifier.width(8.dp))
        Text(when (r.state) { "done" -> songs(r.got); "skipped" -> r.note; "reading" -> ImportJob.waitingFor.ifEmpty { "reading…" }
                              "cancelled" -> "cancelled"; else -> "waiting" },
             style = MaterialTheme.typography.bodySmall, maxLines = 2, textAlign = TextAlign.End, modifier = Modifier.width(150.dp))
    }
}

/** While a profile import runs (or its summary hasn't been read) and you are elsewhere in the app: a small bar
 *  above the player. Tap it to come back. */
@Composable
fun ImportBar() {
    if (ImportJob.rows.isEmpty() || Nav.top == Screen.ImportProgress) return
    val running = ImportJob.running
    Column(Modifier.fillMaxWidth().background(C.Black).padding(horizontal = 8.dp, vertical = 4.dp).clip(RoundedCornerShape(8.dp))
               .background(C.Card).clickable { Nav.go(Screen.ImportProgress) }.padding(horizontal = 12.dp, vertical = 9.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(if (running) "Importing ${minOf(ImportJob.finished + 1, ImportJob.total)} of ${ImportJob.things(ImportJob.total)}"
                 else "Imported ${ImportJob.imported} of ${ImportJob.things(ImportJob.total)}",
                 style = MaterialTheme.typography.bodySmall.copy(color = C.Text, fontWeight = FontWeight.Bold))
            Text(" · tap to see", style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f))
            // A finished import's bar can be put away here (it used to stay until "Done" on the summary was tapped)
            if (!running) Icon(Icons.Filled.Close, "Hide", tint = C.Sub,
                               modifier = Modifier.size(18.dp).clip(CircleShape).clickable { ImportJob.clear() })
        }
        if (running) LinearProgressIndicator(progress = { ImportJob.finished.toFloat() / maxOf(1, ImportJob.total) }, color = C.Green,
                                             trackColor = C.Highlight, modifier = Modifier.fillMaxWidth().padding(top = 7.dp).height(3.dp).clip(RoundedCornerShape(3.dp)))
    }
}

/** A playlist file picked in Android's file picker: copied to the app's cache under its own name (Python reads
 *  paths, and the file name becomes the playlist's name), read by the shared core, then removed.
 *  Returns (the file's name, its songs). */
suspend fun readPlaylistFile(context: android.content.Context, uri: android.net.Uri): Pair<String, List<com.sevbify.app.Track>> {
    var name = "Imported playlist.txt"
    context.contentResolver.query(uri, arrayOf(android.provider.OpenableColumns.DISPLAY_NAME), null, null, null)?.use { c ->
        if (c.moveToFirst()) c.getString(0)?.let { n -> name = n.replace(Regex("[\\\\/:*?\"<>|]"), "_").take(120) }
    }
    val ext = name.substringAfterLast('.', "").lowercase()
    if (ext !in listOf("txt", "csv", "m3u", "m3u8", "tsv"))
        throw com.sevbify.app.CoreError("choose a .txt, .csv or .m3u file")
    val dir = java.io.File(context.cacheDir, "import").apply { mkdirs() }
    val file = java.io.File(dir, name)
    try {
        context.contentResolver.openInputStream(uri)?.use { input ->
            file.outputStream().use { out ->
                val buf = ByteArray(64 * 1024); var total = 0L
                while (true) {
                    val n = input.read(buf); if (n < 0) break
                    total += n
                    if (total > 10L * 1024 * 1024) throw com.sevbify.app.CoreError("that file is too big for a playlist")
                    out.write(buf, 0, n)
                }
            }
        } ?: throw com.sevbify.app.CoreError("couldn't open the file")
        val o = Bridge.obj("import_file", file.path)
        val items = o.optJSONArray("items") ?: org.json.JSONArray()
        val tracks = (0 until items.length()).mapNotNull { i ->
            val it = items.getJSONObject(i)
            it.optJSONObject("track")?.let { t -> com.sevbify.app.Track.fromJson(t) }
        }
        if (tracks.isEmpty()) throw com.sevbify.app.CoreError("no songs found in that file")
        return o.optString("name").ifEmpty { name.substringBeforeLast('.') } to tracks
    } finally { file.delete() }
}
