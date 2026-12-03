package com.sevbify.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.grid.GridCells
import androidx.compose.foundation.lazy.grid.LazyVerticalGrid
import androidx.compose.foundation.lazy.grid.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AutoAwesomeMosaic
import androidx.compose.material.icons.filled.PhotoLibrary
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.OutlinedTextFieldDefaults
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.RectangleShape
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import com.sevbify.app.Library
import com.sevbify.app.Playlist
import com.sevbify.app.Track
import com.sevbify.app.tr

/** Playlist ••• → Cover picture…: everything about the cover in one place.
 *  - Previous covers: the last 3 (one tap puts one back; no time limit). An imported playlist's own cover is one.
 *  - From your photos: Android's photo picker.
 *  - From songs in this playlist: every album cover in it, with a search box (artist, album or song).
 *  - Automatic: Spotify's 2x2 of song covers. */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CoverSheet(pl: Playlist) {
    @Suppress("UNUSED_VARIABLE") val tick = Library.changes
    val close = { Nav.coverSheetFor = null }
    var query by remember { mutableStateOf("") }
    fun use(url: String, what: String) {
        pl.setCover(url); Library.changed(); close()
        Nav.say(what)
    }
    // One picture per album (the same album's songs share it), with what to search it by.
    val arts = remember(pl.tracks.size, Library.changes) {
        pl.tracks.filter { it.art.isNotEmpty() }.distinctBy { it.art }.distinctBy { "${it.artist}|${it.album}".lowercase() }
    }
    val shown = if (query.isBlank()) arts else arts.filter { t ->
        listOf(t.artist, t.album, t.title).any { it.contains(query.trim(), ignoreCase = true) } }

    ModalBottomSheet(onDismissRequest = close, containerColor = C.Elevated,
        sheetState = androidx.compose.material3.rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.navigationBarsPadding().padding(horizontal = 16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                PlaylistCover(pl, 56.dp)
                Spacer(Modifier.width(12.dp))
                Column {
                    Text(tr("Cover picture"), style = MaterialTheme.typography.titleLarge)
                    Text(pl.name, style = MaterialTheme.typography.bodySmall, color = C.Sub, maxLines = 1, overflow = TextOverflow.Ellipsis)
                }
            }
            val previous = pl.coverHistory.filter { it != pl.coverUrl }
            if (previous.isNotEmpty()) {
                Text(tr("Previous covers"), style = MaterialTheme.typography.titleSmall, modifier = Modifier.padding(top = 16.dp, bottom = 8.dp))
                Row(horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                    previous.forEach { url ->
                        Column(Modifier.width(84.dp).clickable { use(url, "Previous cover put back") }) {
                            CoverChoice(pl, url, 84.dp)
                            Text(if (url.isEmpty()) tr("Automatic") else tr("Earlier"), style = MaterialTheme.typography.labelSmall,
                                 color = C.Sub, modifier = Modifier.padding(top = 4.dp))
                        }
                    }
                }
            }
            Row(Modifier.padding(top = 16.dp), horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                ChoiceButton(Icons.Filled.PhotoLibrary, tr("From your photos"), Modifier.weight(1f)) {
                    close(); Nav.coverFor = pl                       // CoverPicker (AppRoot) opens the photo picker
                }
                ChoiceButton(Icons.Filled.AutoAwesomeMosaic, tr("Automatic"), Modifier.weight(1f), on = pl.coverUrl.isEmpty()) {
                    use("", "Using the playlist's song covers")
                }
            }
            if (arts.isNotEmpty()) {
                Text(tr("From songs in this playlist"), style = MaterialTheme.typography.titleSmall, modifier = Modifier.padding(top = 18.dp, bottom = 6.dp))
                if (arts.size > 9) OutlinedTextField(query, { query = it }, singleLine = true,
                    placeholder = { Text(tr("Search artist, album or song"), color = C.Sub) },
                    leadingIcon = { Icon(Icons.Filled.Search, null, tint = C.Sub) },
                    colors = OutlinedTextFieldDefaults.colors(focusedBorderColor = C.Green, unfocusedBorderColor = C.Sub),
                    modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp))
                LazyVerticalGrid(GridCells.Fixed(3), Modifier.fillMaxWidth().heightIn(max = 420.dp),
                                 horizontalArrangement = Arrangement.spacedBy(8.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
                    items(shown, key = { it.art }) { t ->
                        Column(Modifier.clickable { use(t.art, "Cover changed to “${t.album.ifEmpty { t.title }}”") }) {
                            val on = pl.coverUrl == t.art
                            androidx.compose.foundation.layout.BoxWithConstraints(Modifier.fillMaxWidth()) {
                                val side = maxWidth
                                Box(Modifier.size(side).clip(RoundedCornerShape(6.dp))
                                        .then(if (on) Modifier.border(3.dp, C.Green, RoundedCornerShape(6.dp)) else Modifier)) {
                                    Cover(t.art, side, RoundedCornerShape(6.dp))
                                }
                            }
                            Text(t.album.ifEmpty { t.title }, style = MaterialTheme.typography.labelSmall, maxLines = 1,
                                 overflow = TextOverflow.Ellipsis, modifier = Modifier.padding(top = 3.dp))
                            Text(t.artist, style = MaterialTheme.typography.labelSmall, color = C.Sub, maxLines = 1, overflow = TextOverflow.Ellipsis)
                        }
                    }
                }
                if (shown.isEmpty()) Text(tr("No covers match “$query”."), color = C.Sub, style = MaterialTheme.typography.bodySmall)
            }
            Spacer(Modifier.height(16.dp))
        }
    }
}

/** How a cover choice looks: a picture, or the 2x2 of song covers for "automatic" (""). */
@Composable
private fun CoverChoice(pl: Playlist, url: String, size: Dp) {
    if (url.isNotEmpty()) { Cover(url, size, RoundedCornerShape(6.dp)); return }
    val covers = playlistCovers(pl)
    Box(Modifier.size(size).clip(RoundedCornerShape(6.dp)).background(C.Bg)) {
        if (covers.size == 4) Column {
            Row { Cover(covers[0], size / 2, RectangleShape); Cover(covers[1], size / 2, RectangleShape) }
            Row { Cover(covers[2], size / 2, RectangleShape); Cover(covers[3], size / 2, RectangleShape) }
        } else Cover(covers.firstOrNull(), size, RoundedCornerShape(6.dp))
    }
}

@Composable
private fun ChoiceButton(icon: androidx.compose.ui.graphics.vector.ImageVector, label: String, modifier: Modifier,
                         on: Boolean = false, onClick: () -> Unit) {
    Row(modifier.clip(RoundedCornerShape(10.dp)).background(if (on) C.Green.copy(alpha = 0.18f) else androidx.compose.ui.graphics.Color(0xFF2A2A2A))
            .clickable(onClick = onClick).padding(horizontal = 14.dp, vertical = 14.dp), verticalAlignment = Alignment.CenterVertically) {
        Icon(icon, null, tint = if (on) C.Green else C.Text, modifier = Modifier.size(22.dp))
        Spacer(Modifier.width(10.dp))
        Text(label, style = MaterialTheme.typography.bodyMedium)
    }
}
