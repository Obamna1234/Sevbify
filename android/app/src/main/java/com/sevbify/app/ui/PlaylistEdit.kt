package com.sevbify.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.awaitEachGesture
import androidx.compose.foundation.gestures.awaitFirstDown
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
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.PointerEventPass
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.paneTitle
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.IntOffset
import androidx.compose.foundation.layout.offset
import com.sevbify.app.Track
import com.sevbify.app.Library
import com.sevbify.app.OrderLogic
import com.sevbify.app.Playlist
import com.sevbify.app.tr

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
 *  Nothing touches the real playlist until Save; leaving with changes asks first. Drawn over the whole app
 *  (AppRoot), so the tab bar can't take you away from unsaved changes.
 *
 *  Dragging: the list itself is NOT reordered while a row is held (a lazy list follows its first row when rows
 *  swap, which made the held row vanish on a long playlist). The held row is drawn on top, following the finger;
 *  the rows it passes slide one place aside; the move is made once, when the finger lifts. One gesture handler on
 *  the list (not on the row), so scrolling a held row's own place off screen can't end the drag. */
@Composable
fun EditPlaylistScreen(pl: Playlist, onClose: () -> Unit) {
    val base = remember(pl.id) { pl.shown().toList() }                 // the songs as they stood when editing began
    val wasSorted = remember(pl.id) { OrderLogic.sortOrCustom(pl.sort) != "custom" }
    val edit = remember(pl.id) { OrderLogic.EditList(base.size) }
    var drawn by remember { mutableIntStateOf(0) }                     // EditList isn't Compose state: count its changes
    var heldAt by remember { mutableIntStateOf(-1) }                   // the row being dragged (its place in the list), or -1
    var fingerY by remember { mutableStateOf(0f) }                     // where the finger is, in the list's own space
    var grabY by remember { mutableStateOf(0f) }                       // where in the row it was taken hold of
    var listHeight by remember { mutableIntStateOf(0) }
    var askDiscard by remember { mutableStateOf(false) }
    var armed by remember { mutableStateOf(false) }                    // the finger has really moved: only then may the list roll
    val rtl = androidx.compose.ui.platform.LocalLayoutDirection.current == androidx.compose.ui.unit.LayoutDirection.Rtl
    val slop = androidx.compose.ui.platform.LocalViewConfiguration.current.touchSlop
    val density = LocalDensity.current
    // Rows are all the same height (the arithmetic of a drag depends on it); taller when the phone's text is larger.
    val rowDp = (64f * maxOf(1f, density.fontScale * 0.9f)).dp
    val rowPx = with(density) { rowDp.toPx() }
    val handlePx = with(density) { 64.dp.toPx() }
    val listState = rememberLazyListState()
    @Suppress("UNUSED_EXPRESSION") drawn
    val items = edit.items
    val canSave = edit.changed || wasSorted                            // a sorted view can be kept as it is
    val leave = { if (edit.changed) askDiscard = true else onClose() }
    androidx.activity.compose.BackHandler { leave() }

    // Where the held row would land if let go now.
    val heldTop = fingerY - grabY                                      // top of the held row, in the list's space
    val target = if (heldAt < 0) -1 else {                             // (the scroll position is only read while a row is held)
        val scrolled = listState.firstVisibleItemIndex * rowPx + listState.firstVisibleItemScrollOffset
        (((heldTop + scrolled) / rowPx) + 0.5f).toInt().coerceIn(0, (items.size - 1).coerceAtLeast(0))
    }

    // Held near the top or bottom edge: the list rolls by itself, faster the nearer the edge, finger still or not.
    LaunchedEffect(heldAt >= 0) {
        while (heldAt >= 0) {
            val edge = rowPx * 1.2f
            val push = when {
                fingerY < edge -> -((edge - fingerY) / edge).coerceIn(0f, 1f)
                fingerY > listHeight - edge -> ((fingerY - (listHeight - edge)) / edge).coerceIn(0f, 1f)
                else -> 0f
            }
            // never from a mere touch: a tap on the handle of a row near the edge must not send the song anywhere
            if (push != 0f && armed) listState.scrollBy(push * rowPx * 0.35f)
            kotlinx.coroutines.delay(16)
        }
    }

    // A lazy list follows its first visible ROW when rows change places (so a song dropped at the very top would
    // slip out of sight above it). Before an order change, tell it to stay at the same PLACE instead.
    fun stay() = listState.requestScrollToItem(listState.firstVisibleItemIndex, listState.firstVisibleItemScrollOffset)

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

    Column(Modifier.fillMaxSize().background(C.Bg).pointerInput(Unit) { awaitEachGesture { awaitFirstDown() } }   // nothing underneath is touched
            .semantics { paneTitle = "Edit playlist" }                 // ...nor reached by a screen reader
            .statusBarsPadding().navigationBarsPadding()) {
        Row(Modifier.fillMaxWidth().padding(horizontal = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            IconButton(onClick = leave) { Icon(Icons.Filled.Close, tr("Close")) }
            Text(tr("Edit playlist"), style = MaterialTheme.typography.titleMedium, textAlign = TextAlign.Center,
                 maxLines = 1, overflow = TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
            TextButton(onClick = { if (heldAt < 0) save() }, enabled = canSave) {
                Text(tr("Save"), color = if (canSave) C.Green else C.Dim, fontWeight = FontWeight.Bold, maxLines = 1)
            }
        }
        Row(Modifier.fillMaxWidth().padding(start = 16.dp, end = 4.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(if (wasSorted) tr("Saving keeps this order as the playlist's Custom order.") else songCount(items.size),
                 style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f))
            IconButton(onClick = { if (heldAt < 0) { stay(); edit.undo(); drawn++ } }, enabled = edit.canUndo) {
                Icon(Icons.AutoMirrored.Filled.Undo, tr("Undo"), tint = if (edit.canUndo) C.Text else C.Dim)
            }
            IconButton(onClick = { if (heldAt < 0) { stay(); edit.redo(); drawn++ } }, enabled = edit.canRedo) {
                Icon(Icons.AutoMirrored.Filled.Redo, tr("Redo"), tint = if (edit.canRedo) C.Text else C.Dim)
            }
        }
        if (items.isEmpty()) Muted(tr("No songs left. Save to empty the playlist, or Undo."))
        Box(Modifier.fillMaxSize().clip(androidx.compose.ui.graphics.RectangleShape)
                .onSizeChanged { listHeight = it.height }
                .pointerInput(Unit) {
                    awaitEachGesture {
                        // Looked at before the list sees it: a touch on a handle (the right-hand end of a row) is a
                        // drag and never a scroll; any other touch is left alone.
                        val down = awaitFirstDown(requireUnconsumed = false, pass = PointerEventPass.Initial)
                        // the handles are at the end of the row: the right, or the left on a right-to-left phone
                        val onHandle = if (rtl) down.position.x <= handlePx else down.position.x >= size.width - handlePx
                        if (!onHandle || heldAt >= 0) return@awaitEachGesture
                        val row = listState.layoutInfo.visibleItemsInfo
                            .firstOrNull { down.position.y >= it.offset && down.position.y < it.offset + it.size } ?: return@awaitEachGesture
                        if (row.index !in edit.items.indices) return@awaitEachGesture
                        down.consume()
                        grabY = down.position.y - row.offset
                        fingerY = down.position.y
                        armed = false
                        heldAt = row.index
                        var landed = row.index
                        try {
                            var dropped = false
                            while (true) {
                                val event = awaitPointerEvent(PointerEventPass.Initial)
                                val change = event.changes.firstOrNull { it.id == down.id } ?: break
                                if (!change.pressed) {
                                    // Lifted = dropped here. Taken away by the system (a home or back swipe, the
                                    // screen going off: it arrives already consumed) = put back where it was.
                                    dropped = !change.isConsumed
                                    change.consume()
                                    break
                                }
                                change.consume()
                                fingerY = change.position.y.coerceIn(0f, size.height.toFloat())
                                if (kotlin.math.abs(change.position.y - down.position.y) > slop) armed = true
                            }
                            if (dropped && armed) {
                                val at = listState.firstVisibleItemIndex * rowPx + listState.firstVisibleItemScrollOffset
                                landed = (((fingerY - grabY + at) / rowPx) + 0.5f).toInt().coerceIn(0, (edit.items.size - 1).coerceAtLeast(0))
                            }
                        } finally {
                            val from = heldAt
                            heldAt = -1
                            if (from in edit.items.indices && landed != from) { stay(); edit.move(from, landed); drawn++ }
                        }
                    }
                }) {
            LazyColumn(state = listState, modifier = Modifier.fillMaxSize()) {
                items(items.size, key = { items[it] }) { n ->
                    // While a row is held: it leaves a gap, and the rows between its place and where it would land
                    // slide one place over to show where that is.
                    val shift = when {
                        heldAt < 0 || n == heldAt -> 0f
                        heldAt < n && n <= target -> -rowPx
                        target <= n && n < heldAt -> rowPx
                        else -> 0f
                    }
                    Box(Modifier.graphicsLayer { translationY = shift; alpha = if (n == heldAt) 0f else 1f }) {
                        EditRow(base[items[n]], rowDp, held = false,
                                onRemove = { if (heldAt < 0) { val at = edit.items.indexOf(items[n]); if (at >= 0) { edit.remove(at); drawn++ } } })
                    }
                }
            }
            if (heldAt in items.indices) {
                Box(Modifier.offset { IntOffset(0, heldTop.coerceIn(-rowPx / 2, listHeight - rowPx / 2).toInt()) }) {
                    EditRow(base[items[heldAt]], rowDp, held = true, onRemove = {})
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

/** One song in Edit playlist: the take-out circle, cover, name and artist, and the handle to drag it by. */
@Composable
private fun EditRow(t: Track, height: androidx.compose.ui.unit.Dp, held: Boolean, onRemove: () -> Unit) {
    Row(Modifier.fillMaxWidth().height(height).background(if (held) C.Highlight else C.Bg).padding(start = 4.dp),
        verticalAlignment = Alignment.CenterVertically) {
        IconButton(onClick = onRemove) { Icon(Icons.Outlined.RemoveCircleOutline, "Remove ${t.title}", tint = C.Sub) }
        Cover(t.art, 44.dp)
        Spacer(Modifier.width(12.dp))
        Column(Modifier.weight(1f)) {
            Text(t.title, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodyLarge)
            Text(t.artist, maxLines = 1, overflow = TextOverflow.Ellipsis, style = MaterialTheme.typography.bodySmall)
        }
        Box(Modifier.size(56.dp).semantics { contentDescription = "Move ${t.title}" }, contentAlignment = Alignment.Center) {
            Icon(Icons.Filled.DragHandle, null, tint = if (held) C.Text else C.Sub)
        }
    }
}
