package com.sevbify.app.ui

import com.sevbify.app.tr

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.layout.height
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.ui.unit.sp
import androidx.compose.ui.focus.focusRequester
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Sort
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.automirrored.filled.List
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.GridView
import androidx.compose.material.icons.filled.ArrowCircleDown
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.FolderOpen
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.material.icons.filled.KeyboardArrowDown
import androidx.compose.material.icons.filled.KeyboardArrowRight
import androidx.compose.material.icons.filled.PushPin
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import com.sevbify.app.Library
import com.sevbify.app.Playlist

/** Your Library like Spotify's on Android: chips, Recents sort, Your Songs, To download, folders, playlists, shows. */
@Composable
fun LibraryScreen() {
    @Suppress("UNUSED_VARIABLE") val tick = Library.changes
    var chip by rememberSaveable { mutableStateOf("") }
    var filter by rememberSaveable { mutableStateOf<String?>(null) }
    var open by remember { mutableStateOf(setOf<String>()) }
    var createOpen by remember { mutableStateOf(false) }
    val sort = Library.settings.librarySort
    val q = filter?.trim()?.lowercase() ?: ""
    // Choosing several playlists (the pencil): Back leaves it, and so does leaving Your Library.
    androidx.activity.compose.BackHandler(enabled = LibraryPick.on) { LibraryPick.stop() }
    androidx.compose.runtime.DisposableEffect(Unit) { onDispose { LibraryPick.stop() } }

    fun sorted(list: List<Playlist>) = when (sort) {
        "alpha" -> list.sortedBy { it.name.lowercase() }
        "added" -> list.sortedByDescending { it.created }
        else -> list.sortedByDescending { maxOf(it.lastPlayed, it.created) }
    }.sortedByDescending { it.pinned }

    var sortOpen by remember { mutableStateOf(false) }
    val grid = Library.settings.libraryView == "grid"
    val chipKeys = listOf("", "playlists", "albums", "podcasts", "audiobooks", "downloaded")       // every chip has a page
    Column {
    // Header, chips and Sort stay put; the list under them swipes between the filters (like Spotify).
    Column {
            Row(Modifier.statusBarsPadding().padding(start = 16.dp, end = 4.dp, top = 10.dp),
                verticalAlignment = Alignment.CenterVertically) {
                val picked = LibraryPick.ids
                if (picked != null) {
                    IconButton(onClick = { LibraryPick.stop() }) { Icon(Icons.Filled.Close, "Stop choosing") }
                    Text(if (picked.isEmpty()) tr("Choose playlists") else "${picked.size} selected",
                         style = MaterialTheme.typography.titleLarge, modifier = Modifier.weight(1f).padding(start = 4.dp))
                    // "Select all" means everything this list is showing now (the filter and the search count)
                    // and playlists inside a closed folder don't: they aren't on screen)
                    val foldersShown = q.isEmpty() && chip != "downloaded"
                    val every = Library.playlists.filter { LibraryPick.canPick(it) && (q.isEmpty() || q in it.name.lowercase()) &&
                        when (chip) { "albums" -> it.kind == "album"; "playlists" -> it.kind != "album"; "" -> true
                                      "downloaded" -> it.tracks.isNotEmpty() && it.tracks.all { t -> Library.localFor(t) != null }
                                      else -> false } &&
                        (!foldersShown || it.folder.isEmpty() || it.folder !in Library.folders || it.folder in open) }.map { it.id }.toSet()
                    val all = every.isNotEmpty() && picked.containsAll(every)
                    // A tick that the list stopped showing (another filter, a search, a folder closed) is dropped
                    androidx.compose.runtime.SideEffect { LibraryPick.keepOnly(every) }
                    Text(tr(if (all) "Select none" else "Select all"), color = C.Green, style = MaterialTheme.typography.labelLarge,
                         modifier = Modifier.clip(RoundedCornerShape(20.dp)).clickable { LibraryPick.ids = if (all) emptySet() else every }
                             .padding(horizontal = 12.dp, vertical = 12.dp))
                } else {
                SettingsBadge()
                Spacer(Modifier.width(12.dp))
                Text(tr("Your Library"), style = MaterialTheme.typography.headlineMedium, modifier = Modifier.weight(1f))
                IconButton(onClick = { filter = if (filter == null) "" else null }) { Icon(Icons.Filled.Search, "Search Your Library") }
                IconButton(onClick = { LibraryPick.start() }) { Icon(Icons.Filled.Edit, "Choose playlists") }
                IconButton(onClick = { createOpen = true }) { Icon(Icons.Filled.Add, "Create") }
                }
            }
        if (filter != null) {
                // The same search box as the Search tab's: dark grey, rounded, a green cursor, an X to clear.
                val focus = remember { androidx.compose.ui.focus.FocusRequester() }
                LaunchedEffect(Unit) { runCatching { focus.requestFocus() } }
                Row(Modifier.fillMaxWidth().padding(horizontal = 16.dp).height(44.dp).clip(RoundedCornerShape(6.dp))
                        .background(C.Card).padding(start = 12.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Filled.Search, null, tint = C.Sub, modifier = Modifier.size(20.dp))
                    Spacer(Modifier.width(10.dp))
                    Box(Modifier.weight(1f)) {
                        if (filter.isNullOrEmpty()) Text(tr("Search in Your Library"), color = C.Sub,
                                                         style = MaterialTheme.typography.bodyLarge)
                        androidx.compose.foundation.text.BasicTextField(filter ?: "", { filter = it }, singleLine = true,
                            cursorBrush = androidx.compose.ui.graphics.SolidColor(C.Green),
                            textStyle = androidx.compose.ui.text.TextStyle(color = C.Text, fontSize = 16.sp, fontFamily = Figtree),
                            modifier = Modifier.fillMaxWidth().focusRequester(focus))
                    }
                    if (!filter.isNullOrEmpty()) IconButton(onClick = { filter = "" }, modifier = Modifier.size(32.dp)) {
                        Icon(Icons.Filled.Close, "Clear", tint = C.Text)
                    }
                }
        }
            LazyRow(Modifier.padding(vertical = 10.dp), contentPadding = androidx.compose.foundation.layout.PaddingValues(horizontal = 16.dp),
                    horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (chip.isNotEmpty()) item {
                    Box(Modifier.size(32.dp).clip(CircleShape).background(C.Card).clickable { chip = "" },
                        contentAlignment = Alignment.Center) { Icon(Icons.Filled.Close, "Show everything", Modifier.size(18.dp)) }
                }
                items(listOf("playlists" to tr("Playlists"), "albums" to tr("Albums"), "podcasts" to tr("Podcasts"), "audiobooks" to tr("Audiobooks"),
                             "downloaded" to tr("Downloaded")).filter { chip.isEmpty() || chip == it.first }) { (k, l) ->
                    Chip(l, chip == k) { chip = if (chip == k) "" else k }
                }
            }
            Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                Row(Modifier.weight(1f).clickable { sortOpen = true }.padding(vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.AutoMirrored.Filled.Sort, null, tint = C.Text, modifier = Modifier.size(16.dp))
                    Spacer(Modifier.width(6.dp))
                    Text(tr(when (sort) { "alpha" -> "Alphabetical"; "added" -> "Recently added"; else -> "Recents" }),
                         style = MaterialTheme.typography.labelLarge)
                }
                // List / grid, like Spotify's button on the right.
                IconButton(onClick = { Library.settings.libraryView = if (grid) "list" else "grid"; Library.changed() }) {
                    Icon(if (grid) Icons.AutoMirrored.Filled.List else Icons.Filled.GridView,
                         if (grid) "Show as list" else "Show as grid", tint = C.Text, modifier = Modifier.size(20.dp))
                }
            }
    }
    SwipePages(chipKeys.indexOf(chip).coerceAtLeast(0), chipKeys.size, { chip = chipKeys[it] }) { page ->
    val chip = chipKeys[page]
    LazyColumn {
        val showYourSongs = (chip == "" || chip == "playlists" || chip == "downloaded") && (q.isEmpty() || "your songs".contains(q))
        val showToDownload = (chip == "") && (q.isEmpty() || "to download".contains(q))
        val showPlaylists = chip == "" || chip == "playlists" || chip == "albums" || chip == "downloaded"
        // Albums saved from a link are kept like playlists but listed as albums (Spotify's Albums filter).
        val all = if (showPlaylists) Library.playlists.filter { (q.isEmpty() || q in it.name.lowercase()) &&
                                                                 (chip != "albums" || it.kind == "album") &&
                                                                 (chip != "playlists" || it.kind != "album") }
            .filter { chip != "downloaded" || (it.tracks.isNotEmpty() && it.tracks.all { t -> Library.localFor(t) != null }) }
            else emptyList()
        val inFolders = if (showPlaylists && q.isEmpty() && chip != "downloaded") Library.folders.toList() else emptyList()
        val loose = sorted(all.filter { inFolders.isEmpty() || it.folder.isEmpty() || it.folder !in inFolders })
        if (grid) {
            // Spotify's grid view: everything is a tile, Your Songs and folders too (a folder opens in place).
            val tiles = mutableListOf<Any>()          // "your" / "todl" / LibFolder / Playlist
            if (showYourSongs) tiles += "your"
            if (showToDownload) tiles += "todl"
            for (f in inFolders) {
                val kids = sorted(all.filter { it.folder == f })
                tiles += LibFolder(f, kids.size)
                if (f in open) tiles.addAll(kids)
            }
            tiles.addAll(loose)
            fun keyOf(t: Any) = when (t) { is LibFolder -> "folder:" + t.name; is Playlist -> "p" + t.id; else -> t.toString() }
            items(tiles.chunked(3), key = { row -> "g" + keyOf(row.first()) }) { row ->
                Row(Modifier.padding(horizontal = 16.dp, vertical = 6.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    row.forEach { t ->
                        val m = Modifier.weight(1f)
                        when (t) {
                            "your" -> SpecialTile("Your Songs", songCount(Library.localSongs.size),
                                Brush.linearGradient(listOf(Color(0xFF450AF5), Color(0xFFC4EFD9))), "♥", m) { Nav.go(Screen.YourSongs) }
                            "todl" -> SpecialTile("To download", songCount(Library.toDownload().size),
                                Brush.linearGradient(listOf(Color(0xFF1ED760), Color(0xFF0E7A36))), "⬇", m) { Nav.go(Screen.ToDownload) }
                            is LibFolder -> FolderTile(t.name, t.count, t.name in open, m,
                                onClick = { open = if (t.name in open) open - t.name else open + t.name },
                                onLongClick = { Nav.folderMenu = t.name })
                            is Playlist -> PlaylistTile(t, m)
                        }
                    }
                    repeat(3 - row.size) { Spacer(Modifier.weight(1f)) }
                }
            }
        } else {
        if (showYourSongs) {
            item {
                LibRow("Your Songs", "Songs on your phone • ${Library.localSongs.size}", null,
                       Brush.linearGradient(listOf(Color(0xFF450AF5), Color(0xFFC4EFD9))), "♥") { Nav.go(Screen.YourSongs) }
            }
        }
        if (showToDownload) {
            val n = Library.toDownload().size
            item {
                LibRow("To download", "Not downloaded yet • $n songs", null,
                       Brush.linearGradient(listOf(Color(0xFF1ED760), Color(0xFF0E7A36))), "⬇") { Nav.go(Screen.ToDownload) }
            }
        }
        if (showPlaylists) {
            for (f in inFolders) {
                val kids = sorted(all.filter { it.folder == f })
                item {
                    Row(Modifier.fillMaxWidth().combinedClickableCompat(onClick = { open = if (f in open) open - f else open + f },
                                                                        onLongClick = { Nav.folderMenu = f })
                            .padding(horizontal = 16.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.size(64.dp).clip(RoundedCornerShape(4.dp)).background(C.Card), contentAlignment = Alignment.Center) {
                            Icon(Icons.Filled.Folder, null, tint = C.Sub, modifier = Modifier.size(30.dp))
                        }
                        Spacer(Modifier.width(12.dp))
                        Column(Modifier.weight(1f)) {
                            Text(f, style = MaterialTheme.typography.bodyLarge)
                            Text("${kids.size} playlist${if (kids.size == 1) "" else "s"}", style = MaterialTheme.typography.bodySmall)
                        }
                        Icon(if (f in open) Icons.Filled.KeyboardArrowDown else Icons.Filled.KeyboardArrowRight, null, tint = C.Sub)
                    }
                }
                if (f in open) items(kids, key = { "f" + it.id }) { pl -> PlaylistRow(pl, indent = true) }
            }
            items(loose, key = { it.id }) { pl -> PlaylistRow(pl) }
        }
        }
        if (chip == "" || chip == "podcasts" || chip == "audiobooks") {
            val eps = Library.savedEpisodes.toList()
            if (chip != "audiobooks" && eps.isNotEmpty() && (q.isEmpty() || q in "your episodes")) item(key = "your-episodes") {
                LibRow("Your Episodes", "Saved episodes • ${eps.size}", null,
                       Brush.linearGradient(listOf(Color(0xFF006450), Color(0xFF1ED760))), "⊕") {
                    Nav.go(Screen.Collection("Playlist", "Your Episodes", eps, "", saveable = false))
                }
            }
            val shows = Library.shows.filter { (chip == "" || (chip == "audiobooks") == it.isBook) && (q.isEmpty() || q in it.title.lowercase()) }
            items(shows, key = { "s" + it.key }) { s ->
                LibRow(s.title, (if (s.isBook) "Audiobook" else "Podcast") + " • ${s.author}", s.image) { Nav.go(Screen.ShowPage(s)) }
            }
        }
        item { Gap(24.dp) }
    }
    }
    }
    if (createOpen) CreateSheet { createOpen = false }
    if (sortOpen) SortSheet(sort) { picked -> sortOpen = false; if (picked != null) { Library.settings.librarySort = picked; Library.changed() } }
}

/** Spotify's "Sort by" sheet. */
@OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)
@Composable
private fun SortSheet(current: String, done: (String?) -> Unit) {
    androidx.compose.material3.ModalBottomSheet(onDismissRequest = { done(null) }, containerColor = C.Elevated,
        sheetState = androidx.compose.material3.rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.androidxNavPadding()) {
            Text(tr("Sort by"), style = MaterialTheme.typography.titleMedium,
                 modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp), textAlign = androidx.compose.ui.text.style.TextAlign.Center)
            listOf("recents" to "Recents", "added" to "Recently added", "alpha" to "Alphabetical").forEach { (k, l) ->
                Row(Modifier.fillMaxWidth().clickable { done(k) }.padding(horizontal = 20.dp, vertical = 16.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Text(tr(l), style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
                    if (current == k) Icon(Icons.Filled.Check, null, tint = C.Green)
                }
            }
        }
    }
}

private fun Modifier.androidxNavPadding() = this.then(Modifier.padding(bottom = 24.dp))

private data class LibFolder(val name: String, val count: Int)

/** A grid tile with a coloured square and a glyph (Your Songs, To download), like Spotify's Liked Songs tile. */
@Composable
private fun SpecialTile(title: String, subtitle: String, brush: Brush, glyph: String, modifier: Modifier, onClick: () -> Unit) {
    Column(modifier.clickable(onClick = onClick)) {
        Box(Modifier.fillMaxWidth().aspectRatio(1f).clip(RoundedCornerShape(4.dp)).background(brush),
            contentAlignment = Alignment.Center) {
            Text(glyph, color = Color.White, style = MaterialTheme.typography.headlineMedium)
        }
        Text(title, maxLines = 2, overflow = TextOverflow.Ellipsis,
             style = MaterialTheme.typography.bodyMedium.copy(color = if (playingFrom(title)) C.Green else C.Text),
             modifier = Modifier.padding(top = 6.dp))
        Text(subtitle, style = MaterialTheme.typography.bodySmall, maxLines = 1)
    }
}

/** A folder as a grid tile; tapping it shows its playlists right after it. */
@Composable
private fun FolderTile(name: String, count: Int, isOpen: Boolean, modifier: Modifier, onClick: () -> Unit, onLongClick: () -> Unit) {
    Column(modifier.combinedClickableCompat(onClick = onClick, onLongClick = onLongClick)) {
        Box(Modifier.fillMaxWidth().aspectRatio(1f).clip(RoundedCornerShape(4.dp)).background(C.Card),
            contentAlignment = Alignment.Center) {
            Icon(if (isOpen) Icons.Filled.FolderOpen else Icons.Filled.Folder, null, tint = C.Sub, modifier = Modifier.size(40.dp))
        }
        Text(name, maxLines = 2, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyMedium,
             modifier = Modifier.padding(top = 6.dp))
        Text("$count playlist${if (count == 1) "" else "s"}", style = MaterialTheme.typography.bodySmall, maxLines = 1)
    }
}

@Composable
private fun PlaylistTile(pl: Playlist, modifier: Modifier) {
    @Suppress("UNUSED_VARIABLE") val tick = Library.changes
    val picked = LibraryPick.ids
    Column(modifier.combinedClickableCompat(
               onClick = { if (picked != null) LibraryPick.toggle(pl) else Nav.go(Screen.PlaylistPage(pl.id)) },
               onLongClick = { if (picked == null) Nav.playlistMenu = pl })) {
        androidx.compose.foundation.layout.BoxWithConstraints(Modifier.fillMaxWidth()) {
            PlaylistCover(pl, maxWidth)
            if (picked != null && LibraryPick.canPick(pl)) PickTick(pl.id in picked, Modifier.align(Alignment.TopEnd).padding(6.dp))
        }
        Text(pl.name, maxLines = 2, overflow = TextOverflow.Ellipsis,
             style = MaterialTheme.typography.bodyMedium.copy(color = if (playingFrom(pl.name)) C.Green else C.Text),
             modifier = Modifier.padding(top = 6.dp))
        val origin = Library.settings.showPlaylistOrigin && pl.origin != "liked"
        Text(if (origin) tr(originLabel(pl.origin)) else songCount(pl.tracks.size), style = MaterialTheme.typography.bodySmall,
             color = if (origin && pl.origin.isNotEmpty()) originColour(pl.origin) else C.Sub, maxLines = 1,
             overflow = TextOverflow.Ellipsis)
    }
}

/** Spotify's green name: the playlist (or Your Songs / To download) the music is playing from. */
private fun playingFrom(name: String) =
    com.sevbify.app.Player.current != null && name.isNotEmpty() && com.sevbify.app.Player.sourceName == name

@Composable
private fun PlaylistRow(pl: Playlist, indent: Boolean = false) {
    // Playlists are edited in place (rename, pin, covers): read the change counter so this row redraws at once.
    @Suppress("UNUSED_VARIABLE") val tick = Library.changes
    val playing = playingFrom(pl.name)
    val picked = LibraryPick.ids
    Row(Modifier.fillMaxWidth()
            .background(if (picked != null && pl.id in picked) Color(0xFF1F2A22) else Color.Transparent)
            .combinedClickableCompat(onClick = { if (picked != null) LibraryPick.toggle(pl) else Nav.go(Screen.PlaylistPage(pl.id)) },
                                     onLongClick = { if (picked == null) Nav.playlistMenu = pl })
            .padding(start = if (indent) 32.dp else 16.dp, end = 16.dp, top = 8.dp, bottom = 8.dp),
        verticalAlignment = Alignment.CenterVertically) {
        PlaylistCover(pl, 64.dp)
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text(pl.name, maxLines = 1, overflow = TextOverflow.Ellipsis,
                 style = MaterialTheme.typography.bodyLarge.copy(color = if (playing) C.Green else C.Text))
            Row(verticalAlignment = Alignment.CenterVertically) {
                if (pl.pinned) { Icon(Icons.Filled.PushPin, "Pinned", tint = C.Green, modifier = Modifier.size(13.dp)); Spacer(Modifier.width(4.dp)) }
                if (pl.tracks.isNotEmpty() && pl.tracks.all { Library.localFor(it) != null }) {
                    Icon(Icons.Filled.ArrowCircleDown, "Downloaded", tint = C.Green, modifier = Modifier.size(13.dp)); Spacer(Modifier.width(4.dp))
                }
                // With "Show where playlists came from" on: "From a Spotify link • 8 songs" in the border's colour
                val origin = Library.settings.showPlaylistOrigin && pl.origin != "liked"
                val what = if (pl.kind == "album") tr("Album") + (pl.tracks.firstOrNull()?.artist?.let { " • $it" } ?: "")
                           else (if (origin) tr(originLabel(pl.origin)) else tr("Playlist")) + " • " + songCount(pl.tracks.size)
                Text(what,
                     style = MaterialTheme.typography.bodySmall,
                     color = if (origin && pl.origin.isNotEmpty()) originColour(pl.origin) else C.Sub, maxLines = 1,
                     overflow = TextOverflow.Ellipsis)
            }
        }
        if (picked != null && LibraryPick.canPick(pl)) { Spacer(Modifier.width(12.dp)); PickTick(pl.id in picked) }
    }
}

@Composable
private fun LibRow(title: String, subtitle: String, image: String?, brush: Brush? = null, glyph: String = "", onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = 16.dp, vertical = 8.dp),
        verticalAlignment = Alignment.CenterVertically) {
        if (brush != null) {
            Box(Modifier.size(64.dp).clip(RoundedCornerShape(4.dp)).background(brush), contentAlignment = Alignment.Center) {
                Text(glyph, color = Color.White, style = MaterialTheme.typography.titleLarge)
            }
        } else Cover(image, 64.dp)
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text(title, maxLines = 1, overflow = TextOverflow.Ellipsis,
                 style = MaterialTheme.typography.bodyLarge.copy(color = if (playingFrom(title)) C.Green else C.Text))
            Text(subtitle, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall)
        }
    }
}

@Suppress("unused")
private val unusedIcon: ImageVector = Icons.Filled.Folder
