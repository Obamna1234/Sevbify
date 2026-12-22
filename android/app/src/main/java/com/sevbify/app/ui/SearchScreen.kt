package com.sevbify.app.ui

import com.sevbify.app.tr

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.material.icons.filled.History
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyRow
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.BasicTextField
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.material.icons.automirrored.filled.ArrowBack
import kotlinx.coroutines.withContext
import kotlinx.coroutines.Dispatchers
import androidx.compose.ui.focus.focusRequester
import androidx.compose.runtime.produceState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.rotate
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.SolidColor
import androidx.compose.ui.text.TextStyle
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.sevbify.app.Bridge
import com.sevbify.app.Connection
import com.sevbify.app.OfflineLogic
import com.sevbify.app.Library
import com.sevbify.app.Player
import com.sevbify.app.Show
import com.sevbify.app.Track
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONObject

val TileColours = listOf(0xFFE13300, 0xFF1E3264, 0xFF8400E7, 0xFF148A08, 0xFFE8115B, 0xFF477D95, 0xFFBA5D07,
                         0xFF503750, 0xFF0D73EC, 0xFF8D67AB, 0xFF27856A, 0xFFAF2896)

/** The Search tab's state, kept for as long as the app runs (not just while the tab is on screen). */
object SearchState {
    var query by mutableStateOf("")
    var chip by mutableStateOf("all")
    var web by mutableStateOf<List<Track>>(emptyList())
    var artists by mutableStateOf<List<JSONObject>>(emptyList())
    var albums by mutableStateOf<List<JSONObject>>(emptyList())
    var playlists by mutableStateOf<List<JSONObject>>(emptyList())
    var shows by mutableStateOf<List<Show>>(emptyList())
    var books by mutableStateOf<List<Show>>(emptyList())
    var note by mutableStateOf("")
    var genres by mutableStateOf<List<JSONObject>>(emptyList())
    var better by mutableStateOf("")
    var correctedFrom by mutableStateOf("")
    var asTyped by mutableStateOf("")
    /** Spotify's two-step search: the Search tab shows a bar and Browse all; tapping the bar opens the search page. */
    var active by mutableStateOf(false)
    /** Set when the page was just opened by a tap (show the keyboard); not when coming back to the tab. */
    var wantFocus by mutableStateOf(false)
    /** "chip|query" of the search whose results are on show (empty while one is running or failed). */
    var doneKey = ""
}

/** Search like Spotify's on Android: Browse all while empty; your songs first, then the web, artists, podcasts. */
@Composable
fun SearchScreen() {
    @Suppress("UNUSED_VARIABLE") val tick = Library.changes
    // Kept outside the screen so leaving Search and coming back (Home <-> Search) shows what you left, instead of
    // an empty page that searches again ("flicker").
    var query by SearchState::query
    var chip by SearchState::chip
    var web by SearchState::web
    var artists by SearchState::artists
    var shows by SearchState::shows
    var albums by SearchState::albums
    var playlists by SearchState::playlists
    var books by SearchState::books
    var note by SearchState::note
    var genres by SearchState::genres
    var better by SearchState::better                           // the corrected spelling being shown
    var correctedFrom by SearchState::correctedFrom             // what was typed (for "Search instead for")
    var asTyped by SearchState::asTyped                         // searched exactly as typed: don't correct again
    // The web parts need the setting AND a real connection (Wi-Fi can drop while the app is open).
    val online = OfflineLogic.webOn(Library.settings.online, Connection.connected)

    LaunchedEffect(online) {
        if (online && genres.isEmpty()) {
            try { val a = Bridge.arr("genres"); genres = (0 until a.length()).map { a.getJSONObject(it) } } catch (_: Exception) {}
        }
    }
    // Recent searches, like Spotify's: a search you stay on for a moment is remembered (only on this phone).
    LaunchedEffect(query) {
        if (better.isNotEmpty() && query.trim() != better) { better = ""; correctedFrom = "" }
        if (query.trim().length < 2) return@LaunchedEffect
        delay(2500)
        Library.rememberSearch(query)
        // Only the finished search, and only when its results look unrelated, is checked for a typo (DuckDuckGo).
        // Like Google: the results for the right spelling are shown straight away.
        val q = query.trim()
        if (online && q.length >= 3 && q != asTyped && correctedFrom.isEmpty()) {
            val b = try { (Bridge.call("did_you_mean", q) as? String).orEmpty() } catch (e: Exception) {
                if (e is kotlinx.coroutines.CancellationException) throw e
                ""
            }
            if (b.isNotEmpty() && query.trim() == q) { better = b; correctedFrom = q; query = b }
        }
    }
    LaunchedEffect(query, chip, online) {
        val key = "$chip|${query.trim()}"
        if (key == SearchState.doneKey) return@LaunchedEffect       // already showing this search's results
        SearchState.doneKey = ""
        web = emptyList(); artists = emptyList(); albums = emptyList(); playlists = emptyList(); shows = emptyList()
        books = emptyList(); note = ""
        val q = query.trim()
        if (q.length < 2 || !online) return@LaunchedEffect
        delay(450)                                    // wait until typing pauses
        note = "Searching…"
        try {
            if (chip == "all" || chip == "songs") web = Bridge.tracks("search", q, 30).filter { Library.settings.explicitOk || !it.explicit }
            if ((chip == "all" || chip == "songs") && Library.settings.source == "Bandcamp + YouTube") {
                // Music that's only on SoundCloud joins the end of the songs (like the PC).
                val known = org.json.JSONArray().also { a -> web.forEach { a.put(org.json.JSONArray(listOf(it.artist, it.title))) } }
                val before = web
                launch {                              // cancelled with this search when you type on
                    val sc = try { Bridge.tracks("search_soundcloud", q, known.toString(), 10) }
                             catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e; emptyList() }
                    if (sc.isNotEmpty() && query.trim() == q && web === before) web = before + sc
                }
            }
            if (chip == "all" || chip == "artists") {
                val a = Bridge.arr("search_artists", q, 10); artists = (0 until a.length()).map { a.getJSONObject(it) }
            }
            if (chip == "all" || chip == "albums") {
                val a = Bridge.arr("search_albums", q, 20); albums = (0 until a.length()).map { a.getJSONObject(it) }
            }
            if (chip == "all" || chip == "playlists") {
                val a = Bridge.arr("search_playlists", q, 20); playlists = (0 until a.length()).map { a.getJSONObject(it) }
            }
            if (chip == "all" || chip == "podcasts") {
                val a = Bridge.arr("search_podcasts", q, "us", chip == "podcasts"); shows = (0 until a.length()).map { Show(a.getJSONObject(it)) }
            }
            if (chip == "audiobooks") {
                val a = Bridge.arr("books", "search", q); books = (0 until a.length()).map { Show(a.getJSONObject(it)) }
            }
            note = ""
            SearchState.doneKey = key
        } catch (e: Exception) {
            if (e is kotlinx.coroutines.CancellationException) throw e   // replaced by a newer request: not an error
            note = "Web search isn't available right now (${e.message})."
        }
    }

    // Found songs: look up the first few streams while you read the results, so tapping one starts quickly.
    LaunchedEffect(web) { Player.warmUp(web) }

    // Your own songs matching what's typed. Searched on a background thread once typing pauses, so typing
    // stays smooth even with thousands of songs.
    val local by produceState(emptyList<Track>(), query, Library.localSongs, tick) {
        val typed = query
        if (typed.isBlank()) { value = emptyList(); return@produceState }
        delay(120)
        val songs = Library.localSongs
        value = withContext(Dispatchers.Default) {
            // Any language: case and accents don't matter ("beyonce" finds "Beyoncé").
            val q = fold(typed.trim())
            val exact = if (q.isEmpty()) emptyList() else songs.filter {
                q in fold(it.title) || q in fold(it.artist) || q in fold(it.album)
            }.take(50)
            // Nothing exact: small typos still find your own songs ("hustory" → "History").
            if (exact.isNotEmpty() || q.replace(" ", "").length < 4) exact
            else songs.filter { closeMatch(q, fold("${it.title} ${it.artist} ${it.album}")) }.take(50)
        }
    }
    val active = SearchState.active
    val focus = remember { androidx.compose.ui.focus.FocusRequester() }
    val keyboard = androidx.compose.ui.platform.LocalSoftwareKeyboardController.current
    LaunchedEffect(active, SearchState.wantFocus) {
        if (active && SearchState.wantFocus) {
            SearchState.wantFocus = false
            try { focus.requestFocus() } catch (_: Exception) {}
            keyboard?.show()
        }
    }
    val searchList = androidx.compose.foundation.lazy.rememberLazyListState()
    LazyColumn(state = searchList, modifier = Modifier.coverStatusBar(searchList)) {
        item {
            if (!active) {
                Column(Modifier.statusBarsPadding().padding(16.dp)) {
                    // The Sevbify logo opens the side menu (profile, settings, Wrapped…), like on Home and Your Library.
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        SettingsBadge()
                        Spacer(Modifier.width(12.dp))
                        Text(tr("Search"), style = MaterialTheme.typography.headlineMedium)
                    }
                    Gap(12.dp)
                    // Looks like the search box, but is a button: tapping opens the search page (like Spotify).
                    Row(Modifier.fillMaxWidth().height(48.dp).clip(RoundedCornerShape(6.dp)).background(Color.White)
                            .clickable { SearchState.active = true; SearchState.wantFocus = true }.padding(horizontal = 12.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        Icon(Icons.Filled.Search, null, tint = Color(0xFF121212))
                        Spacer(Modifier.width(10.dp))
                        Text(tr(OfflineLogic.searchHint(online)), color = Color(0xFF535353),
                             style = MaterialTheme.typography.bodyLarge.copy(fontWeight = FontWeight.SemiBold))
                    }
                }
            } else {
                Row(Modifier.statusBarsPadding().padding(horizontal = 4.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                    IconButton(onClick = { SearchState.active = false; query = ""; keyboard?.hide() }) {
                        Icon(Icons.AutoMirrored.Filled.ArrowBack, "Back", tint = C.Text)
                    }
                    Row(Modifier.weight(1f).height(44.dp).clip(RoundedCornerShape(6.dp)).background(C.Card)
                            .padding(horizontal = 12.dp).padding(end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                        Box(Modifier.weight(1f)) {
                            if (query.isEmpty()) Text(tr(OfflineLogic.searchHint(online)), color = C.Sub,
                                                      style = MaterialTheme.typography.bodyLarge)
                            BasicTextField(query, { query = it }, singleLine = true, cursorBrush = SolidColor(C.Green),
                                           textStyle = TextStyle(color = C.Text, fontSize = 16.sp, fontFamily = Figtree),
                                           modifier = Modifier.fillMaxWidth().focusRequester(focus))
                        }
                        if (query.isNotEmpty()) IconButton(onClick = { query = "" }, modifier = Modifier.size(32.dp)) {
                            Icon(Icons.Filled.Close, "Clear", tint = C.Text)
                        }
                    }
                }
            }
        }
        // Offline on the search page: say so at the top (not below a long list), whatever is shown under it.
        if (active && !online) item {
            Muted(tr(OfflineLogic.reason(Library.settings.online, Connection.connected)))
        }
        if (active && query.isBlank() && Library.searches.isNotEmpty()) {
            item {
                Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                    Text(tr("Recent searches"), style = MaterialTheme.typography.titleMedium, modifier = Modifier.weight(1f))
                    androidx.compose.material3.TextButton(onClick = { Library.searches.clear(); Library.changed() }) {
                        Text(tr("Clear recent searches"), color = C.Sub)
                    }
                }
            }
            // Like Spotify's Recents: one row each, with an X to remove just that one.
            items(Library.searches.take(10).toList()) { q ->
                Row(Modifier.fillMaxWidth().clickable { query = q }.padding(start = 16.dp, end = 4.dp, top = 2.dp, bottom = 2.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Icon(Icons.Filled.History, null, tint = C.Sub, modifier = Modifier.size(22.dp))
                    Spacer(Modifier.width(14.dp))
                    Text(q, maxLines = 1, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
                    IconButton(onClick = { Library.searches.remove(q); Library.changed() }) {
                        Icon(Icons.Filled.Close, "Remove", tint = C.Sub, modifier = Modifier.size(20.dp))
                    }
                }
            }
            item { Gap(12.dp) }
        }
        if (!active && !online) {
            // Offline (or online features off): Search is still useful, for your own music. No Podcasts/Audiobooks tiles.
            item {
                Column {
                    Muted(tr(OfflineLogic.reason(Library.settings.online, Connection.connected)))
                    OfflineRow("Your Songs") { Nav.go(Screen.YourSongs) }
                    OfflineRow("Downloads") { Nav.go(Screen.Downloads) }
                    if (Library.recent.isNotEmpty()) OfflineRow("Recently played") {
                        val l = Library.recent.toList(); Player.play(l.first(), l, "Recently played")
                    }
                    if (OfflineLogic.canTryAgain(Library.settings.online, Connection.connected)) {
                        Gap(12.dp)
                        androidx.compose.material3.OutlinedButton(onClick = { Connection.recheck() }, modifier = Modifier.padding(horizontal = 16.dp)) { Text(tr("Try again"), color = C.Text) }
                    }
                }
            }
            item { Gap(24.dp) }
            return@LazyColumn
        }
        if (!active) {
            item { Text(tr("Browse all"), style = MaterialTheme.typography.titleMedium, modifier = Modifier.padding(start = 16.dp, bottom = 8.dp)) }
            val tiles = listOf(Triple("Podcasts", 0xFF006450L, -1), Triple("Audiobooks", 0xFF1E3264L, -2)) +
                genres.mapIndexed { i, g -> Triple(g.optString("name"), TileColours[i % TileColours.size], g.optInt("id")) }
            items(tiles.chunked(2)) { pair ->
                Row(Modifier.padding(horizontal = 16.dp, vertical = 4.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    pair.forEach { (name, colour, id) ->
                        val g = genres.firstOrNull { it.optInt("id") == id }
                        BrowseTile(name, Color(colour), g?.optString("picture"), Modifier.weight(1f)) {
                            when (id) {
                                -1 -> Nav.go(Screen.Podcasts)
                                -2 -> Nav.go(Screen.Audiobooks)
                                else -> Nav.go(Screen.Genre(id, name, colour))
                            }
                        }
                    }
                    if (pair.size == 1) Spacer(Modifier.weight(1f))
                }
            }
            item { Gap(24.dp) }
            return@LazyColumn
        }
        if (query.isBlank()) return@LazyColumn            // the search page with nothing typed yet: just Recents
        item {
            LazyRow(Modifier.padding(horizontal = 16.dp), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                items(listOf("all" to tr("All"), "songs" to tr("Songs"), "artists" to tr("Artists"), "albums" to tr("Albums"),
                             "playlists" to tr("Playlists"), "podcasts" to tr("Podcasts"),
                             "audiobooks" to tr("Audiobooks"))) { (k, l) -> Chip(l, chip == k) { chip = k } }
            }
        }
        if (correctedFrom.isNotEmpty() && better == query.trim()) {
            item {
                Column(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
                    Text(tr("Showing results for") + " “$better”", color = C.Text, style = MaterialTheme.typography.bodyLarge)
                    Text(tr("Search instead for") + " “$correctedFrom”", color = C.Sub,
                         style = MaterialTheme.typography.bodyMedium,
                         modifier = Modifier.clickable { asTyped = correctedFrom; val o = correctedFrom
                                                         correctedFrom = ""; better = ""; query = o }
                             .padding(top = 2.dp))
                }
            }
        }
        if (local.isNotEmpty() && (chip == "all" || chip == "songs")) {
            item { SectionTitle(tr("In your library")) }
            items(local) { t ->
                TrackRow(t, onClick = { Player.play(t, local, "Search: $query") },
                         onMore = { Nav.songMenu = SongMenu(t, queue = local, source = "Search: $query") })
            }
        }
        if (artists.isNotEmpty()) {
            item { SectionTitle(tr("Artists")) }
            item {
                LazyRow(Modifier.padding(start = 16.dp)) {
                    items(artists) { a ->
                        ShelfCard(a.optString("name"), "Artist", a.optString("picture_xl"), round = true) {
                            Nav.go(Screen.Artist(a.optString("name")))
                        }
                    }
                }
            }
        }
        if (web.isNotEmpty()) {
            // Like Spotify's "All": a few songs, then Albums and Playlists; "Show all songs" (or Songs) lists them all.
            val shown = if (chip == "all") web.take(8) else web
            item { SectionTitle(tr("Songs")) }
            items(shown) { t ->
                TrackRow(t, onClick = { Player.play(t, web, "Search: $query") },
                         onMore = { Nav.songMenu = SongMenu(t, queue = web, source = "Search: $query") })
            }
            if (chip == "all" && web.size > shown.size) {
                item {
                    TextButton(onClick = { chip = "songs" }, modifier = Modifier.padding(start = 8.dp)) {
                        Text(tr("Show all songs"), color = C.Text)
                    }
                }
            }
        }
        if (albums.isNotEmpty()) {
            item { SectionTitle(tr("Albums")) }
            item {
                LazyRow(Modifier.padding(start = 16.dp)) {
                    items(albums) { a ->
                        ShelfCard(a.optString("title"), a.optJSONObject("artist")?.optString("name") ?: "",
                                  a.optString("cover_xl")) { openWebAlbum(a) }
                    }
                }
            }
        }
        if (playlists.isNotEmpty()) {
            item { SectionTitle(tr("Playlists")) }
            item {
                LazyRow(Modifier.padding(start = 16.dp)) {
                    items(playlists) { p ->
                        ShelfCard(p.optString("title"), "${p.optInt("nb_tracks")} songs", p.optString("picture_xl")) {
                            openWebPlaylist(p)
                        }
                    }
                }
            }
        }
        if (shows.isNotEmpty()) {
            item { SectionTitle(tr("Podcasts")) }
            item {
                LazyRow(Modifier.padding(start = 16.dp)) {
                    items(shows) { s -> ShelfCard(s.title, s.author, s.image) { Nav.go(Screen.ShowPage(s)) } }
                }
            }
        }
        if (books.isNotEmpty()) {
            item { SectionTitle(tr("Audiobooks")) }
            items(books) { b ->
                Row(Modifier.fillMaxWidth().clickable { Nav.go(Screen.ShowPage(b)) }.padding(horizontal = 16.dp, vertical = 6.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    Cover(b.image, 56.dp)
                    Spacer(Modifier.width(12.dp))
                    Column { Text(b.title, style = MaterialTheme.typography.bodyLarge); Text(b.author, style = MaterialTheme.typography.bodySmall) }
                }
            }
        }
        if (note.isNotEmpty()) item { Muted(note) }
        item { Gap(24.dp) }
    }
}

/** One shortcut row on the offline Search page. */
@Composable
private fun OfflineRow(label: String, onClick: () -> Unit) {
    Row(Modifier.fillMaxWidth().clickable(onClick = onClick).padding(horizontal = 16.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(tr(label), style = MaterialTheme.typography.bodyLarge)
    }
}

/** Spotify's Browse tile: a coloured box, the name top-left, a picture tilted in the corner. */
@Composable
fun BrowseTile(name: String, colour: Color, picture: String?, modifier: Modifier, onClick: () -> Unit) {
    Box(modifier.height(100.dp).clip(RoundedCornerShape(6.dp)).background(colour).clickable(onClick = onClick)) {
        Text(name, style = MaterialTheme.typography.titleMedium.copy(fontWeight = FontWeight.Bold),
             modifier = Modifier.padding(12.dp))
        if (!picture.isNullOrEmpty()) {
            Cover(picture, 64.dp, RoundedCornerShape(4.dp),
                  Modifier.align(Alignment.BottomEnd).offset(x = 14.dp, y = 4.dp).rotate(25f))
        }
    }
}

/** Lower-case without accents, for searching in any language. */
fun fold(text: String): String =
    java.text.Normalizer.normalize(text, java.text.Normalizer.Form.NFKD).replace(Regex("\\p{Mn}+"), "").lowercase()

/** Every word of the query is in the text, or differs from one of its words by a small typo. */
fun closeMatch(query: String, text: String): Boolean {
    val words = text.split(' ').filter { it.isNotEmpty() }
    return query.split(' ').filter { it.isNotEmpty() }.all { w ->
        w in text || (w.length >= 3 && words.any { similar(w, it) >= 0.78 })
    }
}

private fun similar(a: String, b: String): Double {
    if (kotlin.math.abs(a.length - b.length) > 3) return 0.0
    val d = Array(a.length + 1) { IntArray(b.length + 1) }
    for (i in 0..a.length) d[i][0] = i
    for (j in 0..b.length) d[0][j] = j
    for (i in 1..a.length) for (j in 1..b.length) {
        d[i][j] = minOf(d[i - 1][j] + 1, d[i][j - 1] + 1, d[i - 1][j - 1] + if (a[i - 1] == b[j - 1]) 0 else 1)
    }
    return 1.0 - d[a.length][b.length].toDouble() / maxOf(a.length, b.length)
}
