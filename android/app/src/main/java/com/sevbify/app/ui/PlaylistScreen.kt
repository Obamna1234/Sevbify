package com.sevbify.app.ui

import androidx.compose.material3.TextButton
import com.sevbify.app.OrderLogic
import androidx.compose.material.icons.filled.AddCircleOutline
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
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Search
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.ArrowCircleDown
import androidx.compose.material.icons.filled.MoreVert
import androidx.compose.material.icons.filled.Shuffle
import androidx.compose.material.icons.filled.AutoAwesome
import androidx.compose.material.icons.outlined.ArrowCircleDown
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.sevbify.app.Bridge
import com.sevbify.app.Downloads
import com.sevbify.app.Library
import com.sevbify.app.Player
import com.sevbify.app.Track
import com.sevbify.app.toJsonArray
import org.json.JSONObject
import kotlinx.coroutines.launch

/** "1 song", "8 songs". */
fun songCount(n: Int) = if (n == 1) "1 song" else "$n songs"

fun totalTime(tracks: List<Track>): String {
    // A song from a shared link or Blend may have no length of its own: your copy on the phone has one.
    val s = tracks.sumOf { t -> t.durationMs.takeIf { it > 0 } ?: Library.localFor(t)?.durationMs ?: 0L } / 1000
    val h = s / 3600; val m = (s % 3600) / 60
    // Spotify's phone app: "2h 48min", or "23min 5s" under an hour.
    return if (h > 0) "${h}h ${m}min" else "${m}min ${s % 60}s"
}

/** The page shared by playlists, albums, artist songs, genre playlists...: Spotify's Android layout. */
@OptIn(androidx.compose.foundation.ExperimentalFoundationApi::class)
@Composable
fun SongsPage(title: String, kind: String, cover: String, tracks: List<Track>, source: String,
              onMore: (() -> Unit)? = null, onSave: (() -> Unit)? = null, playlist: com.sevbify.app.Playlist? = null,
              limit: Int = 0, bottom: androidx.compose.foundation.lazy.LazyListScope.() -> Unit = {},
              scrollToKey: String? = null, scrollAsk: Int = 0, moveNote: String = "",
              placeOf: (Int) -> Int = { it },
              chips: (@Composable (select: () -> Unit) -> Unit)? = null,
              onRemoveRows: ((Set<Int>) -> Unit)? = null, onMoveRows: ((Set<Int>, Int) -> Unit)? = null,
              extraTop: @Composable () -> Unit = {}) {       // stays last: callers pass it as the trailing block
    var showAll by remember(title) { mutableStateOf(false) }
    var find by remember(source) { mutableStateOf("") }             // "Find in playlist", like Spotify's
    @Suppress("UNUSED_VARIABLE") val tick = Library.changes + Downloads.doneCount
    val colour = rememberCoverColour(cover, Color(0xFF404040))
    val pending = tracks.filter { !it.isItem && !it.isLocal && Library.localFor(it) == null }
    LaunchedEffect(title, tracks.size) { Player.warmUp(tracks) }       // find the first songs' streams while you look
    val playingHere = Player.sourceName == source && Player.current != null
    // Choosing songs: hold a song (or Download → Choose songs) to tick several, then download / queue / add them.
    var selection by remember(source) { mutableStateOf(setOf<Int>()) }
    var selecting by remember(source) { mutableStateOf(false) }
    var askDownload by remember(source) { mutableStateOf(false) }
    if (askDownload) DownloadChoiceSheet(title, cover, pending.size, onAll = {
        askDownload = false
        val n = Downloads.request(pending); Nav.say(if (n > 0) "Downloading $n songs" else "Already downloading")
    }, onChoose = {
        askDownload = false
        selection = tracks.indices.filter { tracks[it] in pending }.toSet(); selecting = true
    }, onDismiss = { askDownload = false })
    // Move (a playlist's own songs): after "Move", the next song tapped is where the ticked ones go (above it).
    var moving by remember(source) { mutableStateOf(false) }
    var askRemove by remember(source) { mutableStateOf(false) }
    val stop = { selecting = false; moving = false; selection = emptySet() }
    androidx.activity.compose.BackHandler(enabled = selecting) { if (moving) moving = false else stop() }
    // Ticks are row numbers: if the songs on the page change underneath (an import finishing, a new song landing in a
    // sorted list), they would point at other songs, so they are dropped rather than risk removing the wrong ones.
    val rowKeys = tracks.map { it.matchKey }
    val ticksFor = remember(source) { mutableStateOf(rowKeys) }
    if (ticksFor.value != rowKeys) {
        ticksFor.value = rowKeys
        if (selection.isNotEmpty()) { selection = emptySet(); Nav.say(tr("The list changed, so the ticks were cleared.")) }
        moving = false; askRemove = false
    }
    var askMove by remember(source) { mutableStateOf(false) }
    if (askMove) {
        androidx.compose.material3.AlertDialog(onDismissRequest = { askMove = false }, containerColor = C.Elevated,
            title = { Text(tr("Move in a sorted playlist?")) }, text = { Text(moveNote, color = C.Sub) },
            confirmButton = { TextButton(onClick = { askMove = false; moving = selection.isNotEmpty() }) { Text(tr("Continue"), color = C.Green) } },
            dismissButton = { TextButton(onClick = { askMove = false }) { Text(tr("Cancel"), color = C.Text) } })
    }
    if (askRemove && onRemoveRows != null) {
        val n = selection.size
        androidx.compose.material3.AlertDialog(onDismissRequest = { askRemove = false }, containerColor = C.Elevated,
            title = { Text(if (n == 1) "Remove 1 song from this playlist?" else "Remove $n songs from this playlist?") },
            text = { Text(tr("The songs stay in your library and on this phone."), color = C.Sub) },
            confirmButton = { TextButton(onClick = { askRemove = false; onRemoveRows(selection); stop() }) { Text(tr("Remove"), color = C.Red) } },
            dismissButton = { TextButton(onClick = { askRemove = false }) { Text(tr("Cancel"), color = C.Text) } })
    }
    val listState = androidx.compose.foundation.lazy.rememberLazyListState()
    // Something opened further down the page (Find more): bring it to the top, so what it shows is in view.
    val topRoom = with(androidx.compose.ui.platform.LocalDensity.current) { 64.dp.roundToPx() }   // clear of the status bar
    val pageScope = androidx.compose.runtime.rememberCoroutineScope()
    val selectBarRoom = with(androidx.compose.ui.platform.LocalDensity.current) { 170.dp.roundToPx() }   // the selection bar's height, about
    var askSeen by remember(source) { mutableStateOf(scrollAsk) }
    var keySeen by remember(source) { mutableStateOf(scrollToKey) }
    LaunchedEffect(scrollToKey, scrollAsk) {
        // Only when it was just opened or asked for. Merely arriving on (or redrawing) a page whose Find more was left
        // open must never move the page: that pulled it back down every time you scrolled away.
        val asked = scrollAsk != askSeen
        val wanted = scrollToKey != null && (asked || scrollToKey != keySeen)
        askSeen = scrollAsk
        keySeen = scrollToKey
        if (wanted) {
            kotlinx.coroutines.delay(150)
            fun seen() = listState.layoutInfo.visibleItemsInfo.firstOrNull { it.key == scrollToKey }
            // Asked for from the top of a long playlist (the Add button), it isn't on screen yet: it sits below the
            // songs, so look from the end of the page upwards, a screenful at a time.
            var at = listState.layoutInfo.totalItemsCount - 1
            var tries = 0
            while (asked && seen() == null && at >= 0 && tries++ < 60) {
                listState.scrollToItem(at)
                kotlinx.coroutines.delay(30)
                at -= listState.layoutInfo.visibleItemsInfo.size.coerceAtLeast(1)
            }
            seen()?.let { listState.animateScrollToItem(it.index, -topRoom) }
        }
    }
    FastScrollBox(listState) {
    LazyColumn(state = listState, modifier = Modifier.coverStatusBar(listState, !selecting)) {
        if (selecting) {
            stickyHeader {
                SelectionBar(selection.size, tracks.size,
                    onAll = { selection = tracks.indices.toSet() }, onNone = { selection = emptySet() },
                    onDownload = {
                        val chosen = selection.sorted().map { tracks[it] }
                        val n = Downloads.request(chosen)
                        Nav.say(if (n > 0) "Downloading $n songs" else "Those songs are downloaded already")
                        selecting = false; selection = emptySet()
                    },
                    onQueue = { selection.sorted().forEach { Player.addToQueue(tracks[it]) }; Nav.say("Added ${selection.size} to queue")
                                selecting = false; selection = emptySet() },
                    onAddTo = { Nav.addTo = selection.sorted().map { tracks[it] }; selecting = false; selection = emptySet() },
                    onCancel = { stop() },
                    moving = moving,
                    onMove = if (onMoveRows != null) ({ if (!moving && moveNote.isNotEmpty()) askMove = true else moving = !moving }) else null,
                    onMoveTo = { to -> onMoveRows?.invoke(selection, to); stop() },
                    onRemove = if (onRemoveRows != null) ({ askRemove = true }) else null)
            }
        }
        item {
            Column(Modifier.fillMaxWidth().background(Brush.verticalGradient(listOf(colour, C.Bg)))
                       .statusBarsPadding().padding(bottom = 8.dp)) {
                IconButton(onClick = { Nav.back() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") }
                Box(Modifier.fillMaxWidth(), contentAlignment = Alignment.Center) {
                    when {
                        playlist != null -> PlaylistCover(playlist, 230.dp)
                        kind == "Radio" -> RadioCover(title, cover, 230.dp)
                        else -> Cover(cover, 230.dp)
                    }
                }
                Gap(16.dp)
                Text(title, style = MaterialTheme.typography.headlineMedium, modifier = Modifier.padding(horizontal = 16.dp))
                if (kind == "Radio") {
                    // Like Spotify: "With Turboslash, Isidor, Nightstop and more"
                    val seedArtist = tracks.firstOrNull()?.artist ?: ""
                    val others = tracks.map { it.artist }.filter { it.isNotBlank() && it != seedArtist }.distinct().take(3)
                    if (others.isNotEmpty()) {
                        Text("With ${others.joinToString(", ")} and more", style = MaterialTheme.typography.bodySmall,
                             modifier = Modifier.padding(horizontal = 16.dp, vertical = 2.dp))
                    }
                }
                Gap(6.dp)
                Text(listOf(kind, songCount(tracks.size), totalTime(tracks)).filter { it.isNotEmpty() }.joinToString(" • "),
                     style = MaterialTheme.typography.bodySmall, modifier = Modifier.padding(horizontal = 16.dp))
                extraTop()
                Row(Modifier.fillMaxWidth().padding(start = 8.dp, end = 16.dp, top = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    if (pending.isEmpty() && tracks.isNotEmpty()) {
                        IconButton(onClick = { Nav.say(tr("Every song is downloaded")) }) {
                            Icon(Icons.Filled.ArrowCircleDown, "Downloaded", tint = C.Green, modifier = Modifier.size(30.dp))
                        }
                    } else {
                        IconButton(onClick = { askDownload = true }) {
                            Icon(Icons.Outlined.ArrowCircleDown, "Download", tint = C.Sub, modifier = Modifier.size(30.dp))
                        }
                    }
                    if (onSave != null) {
                        IconButton(onClick = onSave) { Icon(Icons.Filled.Add, "Save to Your Library", tint = C.Sub, modifier = Modifier.size(28.dp)) }
                    }
                    if (onMore != null) IconButton(onClick = onMore) { Icon(Icons.Filled.MoreVert, "More", tint = C.Sub) }
                    Spacer(Modifier.weight(1f))
                    IconButton(onClick = { Player.toggleShuffle() }) {
                        Icon(if (Player.smartShuffle) Icons.Filled.AutoAwesome else Icons.Filled.Shuffle, if (Player.smartShuffle) "Smart Shuffle" else "Shuffle", tint = if (Player.shuffle) C.Green else C.Sub, modifier = Modifier.size(28.dp))
                    }
                    Spacer(Modifier.width(8.dp))
                    GreenPlay(onClick = {
                        if (playingHere) Player.playPause() else Player.playAll(tracks, source, shuffled = Player.shuffle)
                    }, playing = playingHere && Player.showPlaying)
                }
            }
        }
        if (playlist != null && (tracks.size > 5 || find.isNotEmpty())) {      // never hide the box while it is filtering
            item(key = "find-in-playlist") {
                Row(Modifier.padding(horizontal = 16.dp, vertical = 8.dp).fillMaxWidth().clip(RoundedCornerShape(6.dp))
                        .background(C.Card).padding(horizontal = 12.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Filled.Search, null, tint = C.Text, modifier = Modifier.size(20.dp))
                    Spacer(Modifier.width(10.dp))
                    Box(Modifier.weight(1f)) {
                        if (find.isEmpty()) Text(tr("Find in playlist"), style = MaterialTheme.typography.bodyMedium.copy(color = C.Sub))
                        androidx.compose.foundation.text.BasicTextField(find, { find = it.take(80) }, singleLine = true,
                            textStyle = MaterialTheme.typography.bodyMedium.copy(color = C.Text),
                            cursorBrush = androidx.compose.ui.graphics.SolidColor(C.Green), modifier = Modifier.fillMaxWidth())
                    }
                    if (find.isNotEmpty()) Icon(Icons.Filled.Close, tr("Clear"), tint = C.Sub,
                                                modifier = Modifier.size(20.dp).clickable { find = "" })
                }
            }
        }
        if (chips != null && !selecting) item(key = "playlist-chips") {
            chips {
                // Select: the bar of buttons takes the top of the screen, so bring the songs up under it (otherwise
                // on a small phone only the cover is left in view and there is nothing to tick).
                val at = listState.layoutInfo.visibleItemsInfo.firstOrNull { it.key == "playlist-chips" }?.index
                selecting = true; selection = emptySet()
                if (at != null) pageScope.launch {
                    kotlinx.coroutines.delay(150)
                    // the first song (after the buttons' place and the "Add to this playlist" row), just under the bar,
                    // whose real height is read from the page (it grows with the phone's text size)
                    val bar = listState.layoutInfo.visibleItemsInfo.firstOrNull { it.index == 0 }?.size ?: selectBarRoom
                    listState.animateScrollToItem(at + 2, -bar)
                }
            }
        }
        if (playlist != null) {
            item {
                Row(Modifier.fillMaxWidth().clickable { Nav.switch(Tab.SEARCH) }.padding(horizontal = 16.dp, vertical = 8.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Box(Modifier.size(48.dp).clip(RoundedCornerShape(4.dp)).background(C.Card), contentAlignment = Alignment.Center) {
                        Icon(Icons.Filled.Add, null, tint = C.Sub)
                    }
                    Spacer(Modifier.width(12.dp))
                    Text(tr("Add to this playlist"), style = MaterialTheme.typography.bodyLarge)
                }
            }
        }
        if (tracks.isEmpty()) item { Muted(tr("No songs here yet. Search for songs and use ••• → Add to playlist.")) }
        // Artist pages show the top 5 with "See more", like Spotify.
        // What is listed: every song, the first few (artist pages), or the ones "Find in playlist" matches. Each
        // row keeps its place in the whole list, so playing, ticking and removing still act on the right song.
        val needle = find.trim().lowercase()
        val shownAt = if (needle.isNotEmpty()) tracks.indices.filter { k -> tracks[k].let { needle in it.title.lowercase() ||
                                                                         needle in it.artist.lowercase() || needle in it.album.lowercase() } }
                      else if (limit > 0 && !showAll && !selecting) tracks.indices.take(limit) else tracks.indices.toList()
        if (needle.isNotEmpty() && shownAt.isEmpty()) item { Muted("No songs in this playlist match “${find.trim()}”.") }
        items(shownAt.size) { n ->
            val i = shownAt[n]
            val t = tracks[i]
            val toggle = {
                if (moving) { onMoveRows?.invoke(selection, i); stop() }          // "put them above this one"
                else selection = if (i in selection) selection - i else selection + i
            }
            if (selecting) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    androidx.compose.material3.Checkbox(i in selection, { toggle() },
                        colors = androidx.compose.material3.CheckboxDefaults.colors(checkedColor = C.Green, checkmarkColor = Color.Black))
                    Box(Modifier.weight(1f)) {
                        TrackRow(t, onClick = toggle, onMore = toggle, selected = i in selection, onLongClick = toggle)
                    }
                }
            } else {
                TrackRow(t, onClick = { Player.play(t, tracks, source) },
                         onMore = { Nav.songMenu = SongMenu(t, playlist, if (playlist != null) placeOf(i) else -1, tracks, source) },
                         onLongClick = { selecting = true; selection = setOf(i) })
            }
        }
        if (limit > 0 && tracks.size > limit && !selecting) {
            item {
                androidx.compose.material3.TextButton(onClick = { showAll = !showAll }, modifier = Modifier.padding(start = 8.dp)) {
                    Text(if (showAll) "Show less" else "See more", color = C.Sub, fontWeight = FontWeight.Bold)
                }
            }
        }
        bottom()
        item { Gap(24.dp) }
    }
    }
}

@Composable
fun PlaylistScreen(id: String) {
    @Suppress("UNUSED_VARIABLE") val tick = Library.changes
    val pl = Library.playlists.firstOrNull { it.id == id }
    if (pl == null) { Muted(tr("This playlist was deleted.")); return }
    LaunchedEffect(pl.id) {
        pl.lastPlayed = System.currentTimeMillis()
        // Imported songs often have no cover yet: look them up (a few at a time, like Windows). A file that's
        // being checked for typos gets its covers from that check instead.
        if (com.sevbify.app.ImportCheck.checking == pl.name) return@LaunchedEffect
        val bare = pl.tracks.withIndex().filter { !it.value.isLocal && it.value.coverUrl.isEmpty() }
        for (chunk in bare.chunked(8)) {
            try {
                val fixed = Bridge.arr("enrich", chunk.map { it.value }.toJsonArray().toString())
                chunk.forEachIndexed { j, iv ->
                    if (iv.index < pl.tracks.size && pl.tracks[iv.index].matchKey == iv.value.matchKey) {
                        val f = Track.fromJson(fixed.getJSONObject(j))
                        pl.tracks[iv.index] = iv.value.copy(coverUrl = f.coverUrl, album = iv.value.album.ifEmpty { f.album },
                                                            previewUrl = iv.value.previewUrl.ifEmpty { f.previewUrl },
                                                            durationMs = if (iv.value.durationMs > 0) iv.value.durationMs else f.durationMs)
                    }
                }
                Library.changed()
            } catch (_: Exception) { break }
        }
    }
    val check = com.sevbify.app.ImportCheck
    val subtitle = if (check.checking == pl.name) "Checking the songs… ${check.done} of ${check.total}" else pl.description.ifEmpty { "Playlist" }
    // Recommended songs, like Spotify's: song radio from a few of this playlist's songs, none already in it.
    var recs by remember(pl.id) { mutableStateOf<List<Track>>(emptyList()) }
    // "Refresh" asks again. refreshTick is part of the effect's keys: before, Refresh only emptied the list, nothing the
    // effect watched had changed so it never asked again, and the empty list hid the Refresh button too.
    var refreshTick by remember(pl.id) { mutableStateOf(0) }
    var recsFor by remember(pl.id) { mutableStateOf("") }
    var saidFor by remember(pl.id) { mutableStateOf(0) }       // the Refresh press that was already answered
    LaunchedEffect(pl.id, pl.tracks.size, Library.settings.online, refreshTick) {
        val want = "${pl.tracks.size}/$refreshTick"
        if (!Library.settings.online || pl.tracks.isEmpty() || recsFor == want) return@LaunchedEffect
        recsFor = want
        val json = org.json.JSONArray().also { a -> pl.tracks.forEach { a.put(it.toJson()) } }
        val fresh = try { Bridge.tracks("recommend", json.toString(), 10).filter { Library.settings.explicitOk || !it.explicit } }
                    catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e; emptyList() }
        // the songs on screen stay until new ones arrive; if none come (offline, nothing new), keep them and say so
        if (fresh.isNotEmpty()) recs = fresh
        else if (refreshTick > saidFor) Nav.say("No new recommendations right now")   // only as the answer to a Refresh press
        saidFor = refreshTick
    }
    // "Find more" (like Spotify's): a search under the songs, each result with an Add button.
    var findOpen by remember(pl.id) { mutableStateOf(false) }
    var findQ by remember(pl.id) { mutableStateOf("") }
    var found by remember(pl.id) { mutableStateOf<List<Track>>(emptyList()) }
    LaunchedEffect(findQ) {
        val q = findQ.trim()
        if (q.length < 2) { found = emptyList(); return@LaunchedEffect }
        kotlinx.coroutines.delay(400)
        val words = q.lowercase().split(" ").filter { it.isNotBlank() }
        val mine = Library.localSongs.filter { t -> words.all { "${t.title} ${t.artist} ${t.album}".lowercase().contains(it) } }.take(5)
        found = mine
        if (!Library.settings.online) return@LaunchedEffect
        val web = try { Bridge.tracks("search", q, 20).filter { Library.settings.explicitOk || !it.explicit } }
                  catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e; emptyList() }
        val known = mine.map { it.matchKey }.toSet()
        if (findQ.trim() == q) found = mine + web.filter { it.matchKey !in known }.take(15)
    }
    // The songs in the order the playlist is set to show them ("Sort by"); `places` says where each row's song
    // stands in the playlist itself, so removing and the song menu still act on the right one.
    var sortOpen by remember(pl.id) { mutableStateOf(false) }
    var findAsk by remember(pl.id) { mutableStateOf(0) }       // each tap on "Add" asks again for Find more to be brought up
    val all = pl.tracks.toList()
    val places = remember(pl.id, pl.sort, Library.changes, all.size) { pl.shownPlaces(all) }    // sorting once per change, not per redraw
        .let { if (it.size == all.size) it else all.indices.toList() }
    val shown = places.map { all[it] }
    val sorted = OrderLogic.sortOrCustom(pl.sort) != "custom"
    if (sortOpen) SortSheet(pl.sort, onPick = { by ->
        sortOpen = false
        val next = if (by == "custom") "" else by
        if (pl.sort != next) { pl.sort = next; Library.changed() }
    }, onDismiss = { sortOpen = false })
    SongsPage(pl.name, subtitle, playlistCover(pl), shown, pl.name, onMore = { Nav.playlistMenu = pl }, playlist = pl,
              placeOf = { places.getOrElse(it) { -1 } },
              chips = { select ->
                  PlaylistChips(sorted = sorted,
                      onAdd = { findOpen = true; findAsk++ }, onEdit = { if (pl.tracks.isEmpty()) Nav.say(tr("No songs to edit yet")) else Nav.editing = pl },
                      onDetails = { askName(pl.name) { Library.rename(pl, it) } },
                      onSort = { sortOpen = true }, onSelect = { if (pl.tracks.isEmpty()) Nav.say(tr("No songs to select yet")) else select() })
              },
              onRemoveRows = { rows -> Library.removeAt(pl, rows.mapNotNull { places.getOrNull(it) }) },
              onMoveRows = { rows, to ->
                  // Moving makes the order your own: what is on screen, with the ticked songs moved, becomes Custom order.
                  if (rows.isNotEmpty() && pl.tracks.size == all.size) {
                      val e = OrderLogic.EditList(shown.size); e.moveMany(rows, to)
                      if (e.changed || OrderLogic.sortOrCustom(pl.sort) != "custom") {
                          val next = e.items.map { shown[it] }
                          pl.tracks.clear(); pl.tracks.addAll(next); pl.sort = ""; Library.changed()
                      }
                  }
              },
              moveNote = if (sorted) tr("Moving songs makes the order on screen this playlist's Custom order. The Custom order it has now will be replaced.") else "",
              scrollToKey = if (findOpen) "find-more" else null, scrollAsk = findAsk,
              bottom = {
                  item(key = "find-more") {
                      if (!findOpen) {
                          Row(Modifier.fillMaxWidth().padding(end = 8.dp), horizontalArrangement = Arrangement.End) {
                              TextButton(onClick = { findOpen = true }) { Text(tr("Find more"), color = C.Sub) }
                          }
                      } else {
                          Column(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
                              Row(verticalAlignment = Alignment.CenterVertically) {
                                  Text(tr("Let's find something for your playlist"), style = MaterialTheme.typography.titleMedium,
                                       modifier = Modifier.weight(1f))
                                  IconButton(onClick = { findOpen = false; findQ = "" }) {
                                      Icon(Icons.Filled.Close, tr("Close"), tint = C.Sub)
                                  }
                              }
                              androidx.compose.material3.OutlinedTextField(findQ, { findQ = it }, singleLine = true,
                                  placeholder = { Text(tr("Search for songs"), color = C.Sub) },
                                  modifier = Modifier.fillMaxWidth())
                          }
                      }
                  }
                  if (findOpen) {
                      items(found.size) { i ->
                          val t = found[i]
                          val inIt = pl.tracks.any { it.matchKey == t.matchKey }
                          Row(verticalAlignment = Alignment.CenterVertically) {
                              Box(Modifier.weight(1f)) {
                                  TrackRow(t, onClick = { Player.play(t, listOf(t), "Search: $findQ") }, onMore = { Nav.songMenu = SongMenu(t) })
                              }
                              androidx.compose.material3.OutlinedButton(
                                  onClick = { Library.add(pl, listOf(t)); Nav.say("Added to ${pl.name}") }, enabled = !inIt,
                                  modifier = Modifier.padding(end = 12.dp)) { Text(if (inIt) tr("Added") else tr("Add")) }
                          }
                      }
                  }
                  if (recs.isNotEmpty()) {
                      item {
                          Text("Recommended songs", style = MaterialTheme.typography.titleMedium,
                               modifier = Modifier.padding(start = 16.dp, top = 24.dp, bottom = 4.dp))
                          Text("Based on what's in this playlist", style = MaterialTheme.typography.bodySmall,
                               modifier = Modifier.padding(start = 16.dp, bottom = 8.dp))
                      }
                      items(recs.size) { i ->
                          val t = recs[i]
                          Row(verticalAlignment = Alignment.CenterVertically) {
                              Box(Modifier.weight(1f)) {
                                  TrackRow(t, onClick = { Player.play(t, recs, "Recommended") }, onMore = { Nav.songMenu = SongMenu(t) })
                              }
                              IconButton(onClick = {
                                  Library.add(pl, listOf(t)); recs = recs - t; Nav.say("Added to ${pl.name}")
                              }) { Icon(Icons.Filled.AddCircleOutline, "Add to this playlist", tint = C.Text) }
                          }
                      }
                      item {
                          TextButton(onClick = { refreshTick++ }, modifier = Modifier.padding(start = 8.dp)) {
                              Text("Refresh", color = C.Text)
                          }
                      }
                  }
              })
}

@Composable
fun CollectionScreen(s: Screen.Collection) {
    SongsPage(s.title, s.kind, s.cover, s.tracks, s.title,
              onSave = if (s.saveable) ({
                  val pl = Library.newPlaylist(s.title, s.tracks)
                  if (s.cover.isNotEmpty()) { pl.coverUrl = s.cover; Library.changed() }
                  Nav.say("Saved “${pl.name}” to Your Library")
              }) else null)
}

@Composable
fun YourSongsScreen() {
    @Suppress("UNUSED_VARIABLE") val tick = Library.changes
    SongsPage("Your Songs", "On your phone", "", Library.localSongs, "Your Songs") {
        if (Library.localSongs.isEmpty()) {
            Muted(tr("No songs found. Sevbify reads the Music folder (and the folders you add in Settings) once you allow ") +
                  "access to music. Downloads land in Music/Sevbify.")
        }
    }
}

@Composable
fun ToDownloadScreen() {
    @Suppress("UNUSED_VARIABLE") val tick = Library.changes + Downloads.doneCount
    SongsPage("To download", "Not downloaded yet", "", Library.toDownload(), "To download") {
        Muted(tr("Every song in your playlists that isn't on the phone yet. When one arrives it fills its place in every playlist."))
    }
}

@Composable
fun DownloadsScreen() {
    val items = Downloads.states.toList()
    LazyColumn(Modifier.statusBarsPadding()) {
        item {
            Row(verticalAlignment = Alignment.CenterVertically) {
                IconButton(onClick = { Nav.back() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") }
                Text(tr("Downloads"), style = MaterialTheme.typography.headlineMedium)
            }
        }
        item {
            Row(Modifier.padding(16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                if (Downloads.paused) Chip(tr("Resume"), false) { Downloads.resume() } else Chip(tr("Pause"), false) { Downloads.pause() }
                Chip(tr("Stop all"), false) { Downloads.stopAll() }
                if (Downloads.states.values.any { it == Downloads.State.STOPPED }) Chip(tr("Resume stopped"), false) { Downloads.resume() }
            }
        }
        if (items.isEmpty()) item { Muted(tr("Nothing is downloading.")) }
        items(items) { (key, state) ->
            val t = Downloads.trackFor(key)
            val title = t?.title?.takeIf { it.isNotBlank() } ?: key.substringAfter('|').ifEmpty { key }
            val artist = t?.artist?.takeIf { it.isNotBlank() && it != "Unknown Artist" }
            val status = when (state) {
                Downloads.State.QUEUED -> tr("Queued")
                Downloads.State.DOWNLOADING -> tr("Downloading…")
                Downloads.State.FAILED -> tr("Failed")
                Downloads.State.STOPPED -> tr("Stopped")
            } + (Downloads.notes[key]?.let { " · $it" } ?: "")
            Column(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 8.dp)) {
                Row(verticalAlignment = Alignment.CenterVertically) {
                    Cover(t?.art ?: "", 48.dp)
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)) {
                        Text(title, style = MaterialTheme.typography.bodyLarge, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        Text(listOfNotNull(artist, status).joinToString(" · "), color = C.Sub,
                             style = MaterialTheme.typography.bodySmall, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                    if (state == Downloads.State.FAILED || state == Downloads.State.STOPPED) {
                        Chip(tr("Try again"), false) { Downloads.retry(key) }; Spacer(Modifier.width(8.dp))
                    }
                    Chip(tr("Cancel"), false) { Downloads.cancel(key) }
                }
                // No per-file percentage is reported by the downloader, so show a moving bar while it's active.
                if (state == Downloads.State.DOWNLOADING)
                    LinearProgressIndicator(color = C.Green, trackColor = C.Elevated,
                                            modifier = Modifier.fillMaxWidth().padding(top = 10.dp))
            }
        }
    }
}

@Composable
fun ArtistScreen(name: String) {
    var tracks by remember { mutableStateOf<List<Track>>(emptyList()) }
    var picture by remember { mutableStateOf("") }
    var about by remember { mutableStateOf("") }
    var releases by remember { mutableStateOf<JSONObject?>(null) }
    val mine = Library.localSongs.filter { it.artist.equals(name, true) || it.artist.startsWith("$name ", true) }
    LaunchedEffect(name) {
        if (!Library.settings.online) return@LaunchedEffect
        try {
            val o = Bridge.obj("artist_top", name, 50)
            o.optJSONObject("artist")?.let { picture = it.optString("picture_xl") }
            val a = o.optJSONArray("tracks")
            if (a != null) tracks = (0 until a.length()).map { Track.fromJson(a.getJSONObject(it)) }
            about = Bridge.obj("artist_card", name).optString("summary")
        } catch (_: Exception) {}
        try { releases = Bridge.obj("artist_releases", name) } catch (_: Exception) {}
    }
    val all = tracks + mine.filter { m -> tracks.none { it.matchKey == m.matchKey } }
    SongsPage(name, "Artist", picture, all, "$name", limit = 5, bottom = {
        // Spotify's artist page: the newest releases, then albums, singles & EPs and compilations.
        val r = releases
        fun list(key: String) = r?.optJSONArray(key)?.let { a -> (0 until a.length()).map { a.getJSONObject(it) } } ?: emptyList()
        fun year(o: JSONObject) = o.optString("release_date").take(4)
        val albums = list("albums"); val singles = list("singles"); val comps = list("compilations")
        val latest = (albums + singles).maxByOrNull { it.optString("release_date") }
        if (latest != null) {
            item { SectionTitle(tr("Latest release")) }
            item {
                Row(Modifier.fillMaxWidth().clickable { openWebAlbum(latest) }.padding(horizontal = 16.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Cover(latest.optString("cover_xl"), 72.dp)
                    Spacer(Modifier.width(12.dp))
                    Column {
                        Text(latest.optString("title"), style = MaterialTheme.typography.bodyLarge, maxLines = 2)
                        Text("${kindOf(latest)} • ${year(latest)}", style = MaterialTheme.typography.bodySmall)
                    }
                }
            }
        }
        for ((heading, group) in listOf("Albums" to albums, "Singles and EPs" to singles, "Compilations" to comps)) {
            if (group.isEmpty()) continue
            item { SectionTitle(heading) }
            item {
                LazyRow(Modifier.padding(start = 16.dp)) {
                    items(group) { a -> ShelfCard(a.optString("title"), year(a), a.optString("cover_xl")) { openWebAlbum(a) } }
                }
            }
        }
    }) {
        Row(Modifier.padding(horizontal = 16.dp, vertical = 6.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Chip(tr("Artist radio"), false) { (mine + tracks).firstOrNull()?.let { Player.startRadio(it) } }
        }
        if (about.isNotEmpty()) Text(about, style = MaterialTheme.typography.bodySmall, maxLines = 4,
                                     modifier = Modifier.padding(horizontal = 16.dp))
    }
}

/** A Browse genre: Spotify's coloured page, from Deezer's daily charts for that genre (shared core). */
@Composable
fun GenreScreen(g: Screen.Genre) {
    var data by remember { mutableStateOf<JSONObject?>(null) }
    var error by remember { mutableStateOf("") }
    LaunchedEffect(g.id) {
        try { data = Bridge.obj("genre_overview", g.id, g.name) } catch (e: Exception) { error = e.message ?: "" }
    }
    LaunchedEffect(data) {
        data?.optJSONArray("tracks")?.let { a -> Player.warmUp((0 until a.length()).map { Track.fromJson(a.getJSONObject(it)) }) }
    }
    val genreList = androidx.compose.foundation.lazy.rememberLazyListState()
    LazyColumn(state = genreList, modifier = Modifier.coverStatusBar(genreList)) {
        item {
            Box(Modifier.fillMaxWidth().background(Brush.verticalGradient(listOf(Color(g.colour), C.Bg))).statusBarsPadding()) {
                Column {
                    IconButton(onClick = { Nav.back() }) { Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back") }
                    Text(g.name, fontSize = 44.sp, fontWeight = FontWeight.ExtraBold, fontFamily = Figtree, color = C.Text,
                         modifier = Modifier.padding(start = 16.dp, top = 40.dp, bottom = 16.dp))
                }
            }
        }
        val d = data
        if (d == null) { item { Muted(if (error.isNotEmpty()) "Couldn't load ${g.name}: $error" else "Loading…") }; return@LazyColumn }
        val songs = d.optJSONArray("tracks")?.let { a -> (0 until a.length()).map { Track.fromJson(a.getJSONObject(it)) } } ?: emptyList()
        if (songs.isNotEmpty()) {
            item {
                // Play / shuffle the genre's popular songs, like Spotify's genre pages.
                val source = "${g.name}: popular songs"
                val playingHere = Player.current != null && Player.sourceName == source
                Row(Modifier.fillMaxWidth().padding(start = 8.dp, end = 16.dp), verticalAlignment = Alignment.CenterVertically) {
                    Spacer(Modifier.weight(1f))
                    IconButton(onClick = { Player.toggleShuffle() }) {
                        Icon(if (Player.smartShuffle) Icons.Filled.AutoAwesome else Icons.Filled.Shuffle, if (Player.smartShuffle) "Smart Shuffle" else "Shuffle", tint = if (Player.shuffle) C.Green else C.Sub, modifier = Modifier.size(28.dp))
                    }
                    Spacer(Modifier.width(8.dp))
                    GreenPlay(onClick = {
                        if (playingHere) Player.playPause() else Player.playAll(songs, source, shuffled = Player.shuffle)
                    }, playing = playingHere && Player.showPlaying)
                }
            }
            item { SectionTitle(tr("Popular songs")) }
            items(songs.take(10)) { t ->
                TrackRow(t, onClick = { Player.play(t, songs, "${g.name}: popular songs") },
                         onMore = { Nav.songMenu = SongMenu(t, queue = songs, source = g.name) })
            }
            if (songs.size > 10) item {
                androidx.compose.material3.TextButton(onClick = {
                    Nav.go(Screen.Collection("${g.name}: popular songs", "${g.name} · ${songs.size} popular songs", songs,
                                             songs.first().art))
                }, modifier = Modifier.padding(start = 8.dp)) {
                    Text("See all ${songs.size} songs", color = C.Sub, fontWeight = FontWeight.Bold)
                }
            }
        }
        fun shelf(title: String, key: String, image: (JSONObject) -> String, sub: (JSONObject) -> String,
                  open: (JSONObject) -> Unit, round: Boolean = false) {
            val arr = d.optJSONArray(key) ?: return
            if (arr.length() == 0) return
            val list = (0 until arr.length()).map { arr.getJSONObject(it) }
            item { SectionTitle(title) }
            item {
                LazyRow(Modifier.padding(start = 16.dp)) {
                    items(list) { o -> ShelfCard(o.optString("title", o.optString("name")), sub(o), image(o), round) { open(o) } }
                }
            }
        }
        shelf("${g.name} playlists", "playlists", { it.optString("picture_xl") }, { "${it.optInt("nb_tracks")} songs" }, { p -> openWebPlaylist(p) })
        // More playlists, like Spotify's long genre pages (the same as the computer's page)
        val more = d.optJSONObject("more")
        fun moreShelf(title: String, key: String) {
            val arr = more?.optJSONArray(key) ?: return
            if (arr.length() == 0) return
            val list = (0 until arr.length()).map { arr.getJSONObject(it) }
            item { SectionTitle(title) }
            item {
                LazyRow(Modifier.padding(start = 16.dp)) {
                    items(list) { o -> ShelfCard(o.optString("title"), "${o.optInt("nb_tracks")} songs", o.optString("picture_xl"), false) { openWebPlaylist(o) } }
                }
            }
        }
        moreShelf("Featured ${g.name}", "featured")
        moreShelf("Popular ${g.name} playlists", "popular")
        moreShelf("${g.name} for every mood", "moods")
        shelf("New releases", "releases", { it.optString("cover_xl") }, { it.optJSONObject("artist")?.optString("name") ?: "" }, { a -> openWebAlbum(a) })
        shelf("Popular albums", "albums", { it.optString("cover_xl") }, { it.optJSONObject("artist")?.optString("name") ?: "" }, { a -> openWebAlbum(a) })
        shelf("Popular artists", "artists", { it.optString("picture_xl") }, { "Artist" }, { a -> Nav.go(Screen.Artist(a.optString("name"))) }, round = true)
        item { Muted(tr("Popular right now, from Deezer's charts for this genre (they change every day).")) }
        item { Gap(24.dp) }
    }
}

fun openWebPlaylist(p: JSONObject) {
    com.sevbify.app.SevbifyApp.instance.scope.launchSafely {
        val t = Bridge.tracks("playlist_tracks", p.optLong("id"))
        Nav.go(Screen.Collection("Playlist", p.optString("title"), t, p.optString("picture_xl")))
    }
}

fun openWebAlbum(a: JSONObject) {
    com.sevbify.app.SevbifyApp.instance.scope.launchSafely {
        val t = Bridge.tracks("album_tracks", a.toString())
        Nav.go(Screen.Collection("Album", a.optString("title"), t, a.optString("cover_xl")))
    }
}

fun kotlinx.coroutines.CoroutineScope.launchSafely(block: suspend () -> Unit) {
    launch {
        try { block() } catch (e: Exception) { Nav.say("⚠ ${e.message}") }
    }
}


/** Spotify's "Want to download …?" sheet, without the Premium part: everything at once, or pick the songs. */
@OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)
@Composable
private fun DownloadChoiceSheet(title: String, cover: String, count: Int, onAll: () -> Unit, onChoose: () -> Unit, onDismiss: () -> Unit) {
    androidx.compose.material3.ModalBottomSheet(onDismissRequest = onDismiss, containerColor = C.Elevated,
        sheetState = androidx.compose.material3.rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 24.dp, vertical = 8.dp).navigationBarsPadding(),
               horizontalAlignment = Alignment.CenterHorizontally) {
            Cover(cover, 150.dp)
            Gap(16.dp)
            Text("Download $title?", style = MaterialTheme.typography.headlineSmall, textAlign = androidx.compose.ui.text.style.TextAlign.Center)
            Gap(6.dp)
            Muted("$count songs aren't on your phone yet. They're saved to Music/Sevbify so they play without internet " +
                  "(and in other music apps).")
            Gap(16.dp)
            androidx.compose.material3.Button(onClick = onAll, colors = androidx.compose.material3.ButtonDefaults.buttonColors(
                containerColor = C.Green, contentColor = Color.Black), modifier = Modifier.fillMaxWidth()) { Text("Download all $count") }
            Gap(8.dp)
            androidx.compose.material3.OutlinedButton(onClick = onChoose, modifier = Modifier.fillMaxWidth()) {
                Text(tr("Choose songs"), color = C.Text)
            }
            Gap(16.dp)
        }
    }
}

/** Shown while choosing songs: how many, select all / none, and what to do with them. */
@Composable
private fun SelectionBar(count: Int, total: Int, onAll: () -> Unit, onNone: () -> Unit, onDownload: () -> Unit,
                         onQueue: () -> Unit, onAddTo: () -> Unit, onCancel: () -> Unit, moving: Boolean = false,
                         onMove: (() -> Unit)? = null, onMoveTo: (Int) -> Unit = {}, onRemove: (() -> Unit)? = null) {
    Column(Modifier.fillMaxWidth().background(C.Elevated).statusBarsPadding().padding(horizontal = 8.dp, vertical = 6.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = onCancel) { Icon(Icons.Filled.Close, "Stop choosing") }
            Text("$count selected", style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
            androidx.compose.material3.TextButton(onClick = if (count == total) onNone else onAll) {
                Text(if (count == total) "Select none" else "Select all", color = C.Green)
            }
        }
        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            androidx.compose.material3.Button(onClick = onDownload, enabled = count > 0,
                colors = androidx.compose.material3.ButtonDefaults.buttonColors(containerColor = C.Green, contentColor = Color.Black),
                modifier = Modifier.weight(1f)) { Text(tr("Download")) }
            androidx.compose.material3.OutlinedButton(onClick = onQueue, enabled = count > 0, modifier = Modifier.weight(1f)) {
                Text(tr("Queue"), color = C.Text, maxLines = 1)
            }
            androidx.compose.material3.OutlinedButton(onClick = onAddTo, enabled = count > 0, modifier = Modifier.weight(1f)) {
                Text(tr("Add to…"), color = C.Text, maxLines = 1)
            }
        }
        // A playlist's own songs can also be moved together or taken out.
        if (onMove != null && onRemove != null) {
            if (moving) {
                Text(tr("Tap the song they should go above, or:"), style = MaterialTheme.typography.bodySmall,
                     modifier = Modifier.padding(start = 8.dp, top = 6.dp))
                // short words and narrow padding: three buttons must fit a small phone with large text
                val tight = androidx.compose.foundation.layout.PaddingValues(horizontal = 6.dp)
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    androidx.compose.material3.OutlinedButton(onClick = { onMoveTo(0) }, modifier = Modifier.weight(1f), contentPadding = tight) {
                        Text(tr("Top"), color = C.Text, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                    androidx.compose.material3.OutlinedButton(onClick = { onMoveTo(total) }, modifier = Modifier.weight(1f), contentPadding = tight) {
                        Text(tr("Bottom"), color = C.Text, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                    androidx.compose.material3.OutlinedButton(onClick = onMove, modifier = Modifier.weight(1f), contentPadding = tight) {
                        Text(tr("Cancel"), color = C.Text, maxLines = 1, overflow = TextOverflow.Ellipsis)
                    }
                }
            } else {
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    androidx.compose.material3.OutlinedButton(onClick = onMove, enabled = count in 1 until total, modifier = Modifier.weight(1f)) {
                        Text(tr("Move"), color = C.Text, maxLines = 1)
                    }
                    androidx.compose.material3.OutlinedButton(onClick = onRemove, enabled = count > 0, modifier = Modifier.weight(1f)) {
                        Text(tr("Remove"), color = C.Text, maxLines = 1)
                    }
                }
            }
        }
    }
}

/** A song radio's picture, like Spotify's: the song's cover darkened, with RADIO and the song's name on it. */
@Composable
fun RadioCover(title: String, cover: String, size: Dp) {
    Box(Modifier.size(size).clip(RoundedCornerShape(4.dp))) {
        Cover(cover, size, RoundedCornerShape(0.dp))
        Box(Modifier.matchParentSize().background(Brush.verticalGradient(listOf(Color(0x33000000), Color(0xCC000000)))))
        Column(Modifier.align(Alignment.BottomStart).padding(14.dp)) {
            Text(tr("RADIO"), fontSize = 13.sp, fontWeight = FontWeight.ExtraBold, color = C.Green, letterSpacing = 2.sp)
            Text(title.removeSuffix(" Radio"), fontSize = 26.sp, fontWeight = FontWeight.ExtraBold, fontFamily = Figtree,
                 color = Color.White, maxLines = 2, overflow = TextOverflow.Ellipsis)
        }
    }
}

private fun kindOf(a: JSONObject) = when (a.optString("record_type")) {
    "single" -> "Single"; "ep" -> "EP"; "compile" -> "Compilation"; else -> "Album"
}
