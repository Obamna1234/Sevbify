package com.sevbify.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectDragGestures
import androidx.compose.foundation.gestures.scrollBy
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.Redo
import androidx.compose.material.icons.automirrored.filled.Undo
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.DragHandle
import androidx.compose.material.icons.filled.Edit
import androidx.compose.material.icons.filled.SwapVert
import androidx.compose.material.icons.outlined.CheckCircle
import androidx.compose.material.icons.outlined.RemoveCircleOutline
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.zIndex
import com.sevbify.app.Library
import com.sevbify.app.OrderLogic
import com.sevbify.app.Playlist
import com.sevbify.app.tr
import kotlinx.coroutines.launch

/** The row of small buttons under a playlist's header, like Spotify's: Add, Edit, Name and details, Sort, Select.
 *  On a phone too narrow for all five (or with large text) they wrap onto a second line: none is ever off screen. */
@OptIn(androidx.compose.foundation.layout.ExperimentalLayoutApi::class)
@Composable
fun PlaylistChips(sorted: Boolean, onAdd: () -> Unit, onEdit: () -> Unit, onDetails: () -> Unit, onSort: () -> Unit,
                  onSelect: () -> Unit) {
    androidx.compose.foundation.layout.FlowRow(Modifier.fillMaxWidth().padding(horizontal = 16.dp, vertical = 4.dp),
            horizontalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(8.dp),
            verticalArrangement = androidx.compose.foundation.layout.Arrangement.spacedBy(8.dp)) {
        Chip(Icons.Filled.Add, tr("Add"), onClick = onAdd)
        Chip(Icons.Filled.Edit, tr("Edit"), onClick = onEdit)
        Chip(null, tr("Name and details"), onClick = onDetails)
        Chip(Icons.Filled.SwapVert, tr("Sort"), lit = sorted, onClick = onSort)
        Chip(Icons.Outlined.CheckCircle, tr("Select"), onClick = onSelect)
    }
}

@Composable
private fun Chip(icon: ImageVector?, text: String, lit: Boolean = false, onClick: () -> Unit) {
    Row(Modifier.clip(RoundedCornerShape(18.dp)).background(C.Card).clickable(onClick = onClick)
            .padding(horizontal = 12.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
        if (icon != null) {
            Icon(icon, null, tint = if (lit) C.Green else C.Text, modifier = Modifier.size(16.dp))
            Spacer(Modifier.width(6.dp))
        }
        Text(text, maxLines = 1, style = MaterialTheme.typography.bodyMedium.copy(color = if (lit) C.Green else C.Text))
    }
}

/** "Sort by": Custom order, Recently added, Title, Artist, Album. The one in use has a tick. */
@OptIn(androidx.compose.material3.ExperimentalMaterial3Api::class)
@Composable
fun SortSheet(current: String, onPick: (String) -> Unit, onDismiss: () -> Unit) {
    ModalBottomSheet(onDismissRequest = onDismiss, containerColor = C.Elevated,
                     sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.fillMaxWidth().navigationBarsPadding().padding(bottom = 12.dp)) {
            Text(tr("Sort by"), style = MaterialTheme.typography.titleMedium, textAlign = TextAlign.Center,
                 modifier = Modifier.fillMaxWidth().padding(bottom = 8.dp))
            val now = OrderLogic.sortOrCustom(current)
            for (by in OrderLogic.SORTS) {
                val name = tr(OrderLogic.SORT_NAMES[by] ?: by)
                Row(Modifier.fillMaxWidth().clickable { onPick(by) }.padding(horizontal = 20.dp, vertical = 14.dp)
                        .semantics { contentDescription = if (by == now) "$name, in use" else name },
                    verticalAlignment = Alignment.CenterVertically) {
                    Text(name, modifier = Modifier.weight(1f),
                         style = MaterialTheme.typography.bodyLarge.copy(color = if (by == now) C.Green else C.Text))
                    if (by == now) Icon(Icons.Filled.Check, null, tint = C.Green, modifier = Modifier.size(22.dp))
                }
            }
        }
    }
}

/** Edit playlist, like Spotify's: drag a song by its handle, take one out with the circle, Undo and Redo, Save.
 *  Nothing touches the real playlist until Save; leaving with changes asks first. */
@Composable
fun EditPlaylistScreen(pl: Playlist, onClose: () -> Unit) {
    val base = remember(pl.id) { pl.shown().toList() }                 // the songs as they stood when editing began
    val wasSorted = remember(pl.id) { OrderLogic.sortOrCustom(pl.sort) != "custom" }
    val edit = remember(pl.id) { OrderLogic.EditList(base.size) }
    var drawn by remember { mutableIntStateOf(0) }                     // EditList isn't Compose state: count its changes
    var preview by remember { mutableStateOf<List<Int>?>(null) }       // the order while a row is being dragged
    var dragged by remember { mutableIntStateOf(-1) }                  // which song (its place in `base`) is held
    var lift by remember { mutableStateOf(0f) }                        // how far the held row is from its slot
    var askDiscard by remember { mutableStateOf(false) }
    var scrolledAt by remember { mutableStateOf(0L) }
    val rowPx = with(LocalDensity.current) { 64.dp.toPx() }
    val listState = rememberLazyListState()
    val scope = rememberCoroutineScope()
    @Suppress("UNUSED_EXPRESSION") drawn
    val items = preview ?: edit.items
    val leave = { if (edit.changed) askDiscard = true else onClose() }
    androidx.activity.compose.BackHandler { leave() }

    fun save() {
        // The playlist must still be what was being edited (an import or "Check for new songs" may have changed it).
        val still = pl.shown()
        if (still.size != base.size || still.indices.any { still[it].matchKey != base[it].matchKey }) {
            Nav.say(tr("This playlist changed while you were editing, so nothing was saved."))
            onClose(); return
        }
        val next = edit.items.map { still[it] }                        // the songs as they are now (a cover may have been filled in)
        pl.tracks.clear(); pl.tracks.addAll(next)
        pl.sort = ""                                                   // the order you made is now its Custom order
        Library.changed()
        Nav.say(tr("Saved"))
        onClose()
    }

    Column(Modifier.fillMaxSize().background(C.Bg).statusBarsPadding().navigationBarsPadding()) {
        Row(Modifier.fillMaxWidth().padding(horizontal = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = leave) { Icon(Icons.Filled.Close, tr("Close")) }
            Text(tr("Edit playlist"), style = MaterialTheme.typography.titleMedium, textAlign = TextAlign.Center,
                 maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
            TextButton(onClick = { save() }, enabled = edit.changed) {
                Text(tr("Save"), color = if (edit.changed) C.Green else C.Dim, fontWeight = FontWeight.Bold)
            }
        }
        Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(if (wasSorted) tr("Saving keeps this order as the playlist's Custom order.") else songCount(items.size),
                 style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f))
            IconButton(onClick = { edit.undo(); drawn++ }, enabled = edit.canUndo) {
                Icon(Icons.AutoMirrored.Filled.Undo, tr("Undo"), tint = if (edit.canUndo) C.Text else C.Dim)
            }
            IconButton(onClick = { edit.redo(); drawn++ }, enabled = edit.canRedo) {
                Icon(Icons.AutoMirrored.Filled.Redo, tr("Redo"), tint = if (edit.canRedo) C.Text else C.Dim)
            }
        }
        if (items.isEmpty()) Muted(tr("No songs left. Save to empty the playlist, or Undo."))
        LazyColumn(state = listState, modifier = Modifier.fillMaxSize()) {
            items(items.size, key = { items[it] }) { n ->
                val song = items[n]
                val t = base[song]
                val held = dragged == song
                Row(Modifier.fillMaxWidth().height(64.dp).zIndex(if (held) 1f else 0f)
                        .graphicsLayer { translationY = if (held) lift else 0f }
                        .background(if (held) C.Highlight else C.Bg).padding(start = 4.dp),
                    verticalAlignment = Alignment.CenterVertically) {
                    IconButton(onClick = { if (preview == null) { edit.remove(edit.items.indexOf(song)); drawn++ } }) {
                        Icon(Icons.Outlined.RemoveCircleOutline, "Remove ${t.title}", tint = C.Sub)
                    }
                    Cover(t.art, 44.dp)
                    Spacer(Modifier.width(12.dp))
                    Column(Modifier.weight(1f)) {
                        Text(t.title, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyLarge)
                        Text(t.artist, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall)
                    }
                    Box(Modifier.size(56.dp).semantics { contentDescription = "Move ${t.title}" }
                            .pointerInput(song) {
                                detectDragGestures(
                                    onDragStart = { preview = edit.items; dragged = song; lift = 0f },
                                    onDragCancel = { preview = null; dragged = -1; lift = 0f },
                                    onDragEnd = {
                                        val from = edit.items.indexOf(song)
                                        val to = preview?.indexOf(song) ?: from
                                        preview = null; dragged = -1; lift = 0f
                                        if (from >= 0 && to >= 0 && to != from) { edit.move(from, to); drawn++ }
                                    },
                                    onDrag = { change, amount ->
                                        change.consume()
                                        lift += amount.y
                                        var list = preview ?: edit.items
                                        var at = list.indexOf(song)
                                        // Each half row passed: swap places with the neighbour (the slot moves, the
                                        // finger doesn't, so the lift is taken back by one row).
                                        var went = 0
                                        while (lift > rowPx / 2 && at in 0 until list.size - 1) {
                                            list = list.toMutableList().also { it.add(at + 1, it.removeAt(at)) }; at++; lift -= rowPx; went = 1
                                        }
                                        while (lift < -rowPx / 2 && at > 0) {
                                            list = list.toMutableList().also { it.add(at - 1, it.removeAt(at)) }; at--; lift += rowPx; went = -1
                                        }
                                        if (at == 0) lift = lift.coerceAtLeast(-rowPx / 2)
                                        if (at == list.size - 1) lift = lift.coerceAtMost(rowPx / 2)
                                        preview = list
                                        // Near the edge of what is on screen: bring the next rows into view.
                                        val seen = listState.layoutInfo.visibleItemsInfo
                                        val first = seen.firstOrNull()?.index ?: 0
                                        val last = seen.lastOrNull()?.index ?: 0
                                        val now = System.currentTimeMillis()
                                        if (went != 0 && now - scrolledAt > 150 &&
                                            ((went > 0 && at >= last - 1 && last < list.size - 1) || (went < 0 && at <= first + 1 && first > 0))) {
                                            // one row at a time, and the held row keeps its place under the finger
                                            scrolledAt = now
                                            scope.launch { lift += listState.scrollBy(went * rowPx) }
                                        }
                                    })
                            }, contentAlignment = Alignment.Center) {
                        Icon(Icons.Filled.DragHandle, null, tint = if (held) C.Text else C.Sub)
                    }
                }
            }
        }
    }
    if (askDiscard) {
        AlertDialog(onDismissRequest = { askDiscard = false }, containerColor = C.Elevated,
            title = { Text(tr("Discard changes?")) },
            text = { Text(tr("If you go back now, the changes you made to this playlist won't be saved."), color = C.Sub) },
            confirmButton = { TextButton(onClick = { askDiscard = false; onClose() }) { Text(tr("Discard"), color = C.Red) } },
            dismissButton = { TextButton(onClick = { askDiscard = false }) { Text(tr("Keep editing"), color = C.Text) } })
    }
}
