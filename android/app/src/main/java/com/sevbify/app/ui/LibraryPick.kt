package com.sevbify.app.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.CallMerge
import androidx.compose.material.icons.automirrored.filled.QueueMusic
import androidx.compose.material.icons.filled.ArrowCircleDown
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.CreateNewFolder
import androidx.compose.material.icons.filled.Delete
import androidx.compose.material.icons.filled.Folder
import androidx.compose.material.icons.filled.FolderOff
import androidx.compose.material.icons.filled.MoreHoriz
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.PushPin
import androidx.compose.material.icons.filled.Refresh
import androidx.compose.material.icons.filled.Share
import androidx.compose.material.icons.filled.Shuffle
import androidx.compose.material.icons.filled.CleaningServices
import androidx.compose.material.icons.automirrored.filled.PlaylistAdd
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.rememberModalBottomSheetState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.unit.dp
import com.sevbify.app.Downloads
import com.sevbify.app.Library
import com.sevbify.app.Player
import com.sevbify.app.Playlist
import com.sevbify.app.PlaylistLogic
import com.sevbify.app.Track
import com.sevbify.app.tr
import kotlinx.coroutines.launch

/**
 * Choosing several playlists in Your Library (the pencil next to search): tick playlists, then act on all of them
 * from the bar at the bottom: Download, Add to folder, Merge, Delete, and More. Your Songs can't be chosen.
 * Every action works from the playlists that are still in the library when it runs, so a playlist deleted or
 * changed meanwhile can't be acted on by mistake.
 */
object LibraryPick {
    var ids by mutableStateOf<Set<String>?>(null)          // null: not choosing
    val on get() = ids != null

    fun start() { ids = emptySet() }
    fun stop() { ids = null }
    fun canPick(pl: Playlist) = pl.origin != "liked"
    fun toggle(pl: Playlist) {
        val now = ids ?: return
        if (canPick(pl)) ids = if (pl.id in now) now - pl.id else now + pl.id
    }
    fun chosen(): List<Playlist> { val now = ids ?: return emptyList(); return Library.playlists.filter { it.id in now } }

    /** Every song of the chosen playlists, in order, each song once. */
    fun songs(of: List<Playlist> = chosen()): List<Track> = PlaylistLogic.onceEach(of.flatMap { it.tracks }) { it.matchKey }

    fun names(of: List<Playlist>): String = PlaylistLogic.names(of.map { it.name })

    fun download() {
        val pending = songs().filter { !it.isLocal && Library.localFor(it) == null }
        if (pending.isEmpty()) Nav.say("Those are already downloaded") else { Downloads.request(pending); stop() }
    }

    fun moveTo(folder: String) {
        val of = chosen()
        of.forEach { it.folder = folder }
        Library.changed()
        Nav.say(if (folder.isEmpty()) "${plural(of.size)} taken out of their folders" else "${plural(of.size)} moved to “$folder”")
        stop()
    }

    fun merge() {
        val of = chosen()
        if (of.size < 2) { Nav.say("Tick two or more playlists to merge"); return }
        val start = PlaylistLogic.mergedName(of.map { it.name })
        askName(start, "Name the merged playlist", "Merge") { name ->
            val still = chosen()                         // as they are now, not as they were when the box opened
            if (still.size < 2) return@askName
            val made = Library.newPlaylist(name.trim().ifEmpty { start }, songs(still))
            Nav.say("Made “${made.name}” with ${made.tracks.size} songs. The ${still.size} playlists are still there.")
            stop()
        }
    }

    fun delete() {
        val of = chosen()
        if (of.isEmpty()) return
        Nav.confirm = Triple(if (of.size == 1) "Delete this playlist?" else "Delete ${of.size} playlists?",
            "${names(of)} will leave Your Library. Your music files stay where they are, and the songs stay in your other playlists.") {
            val gone = chosen()
            gone.forEach { Library.delete(it) }
            Nav.say("${plural(gone.size)} deleted")
            stop()
        }
    }

    fun pin(on: Boolean) { val of = chosen(); of.forEach { it.pinned = on }; Library.changed(); stop() }

    /** How many repeated songs the chosen playlists hold (the same artist and title more than once in one playlist). */
    fun repeats(): Int = chosen().sumOf { pl -> PlaylistLogic.repeats(pl.tracks) { it.matchKey } }

    /** Asks first, with the count: taking songs out can't be undone. */
    fun askRemoveDuplicates() {
        val n = repeats()
        val of = chosen()
        if (n == 0) { Nav.say("No repeated songs in those playlists"); stop(); return }
        Nav.confirm = Triple("Remove $n repeated song${if (n == 1) "" else "s"}?",
            "From ${plural(of.size)}: ${names(of)}. A song counts as repeated when the same artist and title is in one playlist more than once; the first one stays.") {
            removeDuplicates()
        }
    }

    /** Ticks that the list no longer shows are dropped, so nothing hidden can be acted on. */
    fun keepOnly(shown: Set<String>) {
        val now = ids ?: return
        if (!shown.containsAll(now)) ids = PlaylistLogic.keepOnly(now, shown)
    }

    fun removeDuplicates() {
        var removed = 0
        for (pl in chosen()) {
            val keep = PlaylistLogic.onceEach(pl.tracks.toList()) { it.matchKey }
            removed += pl.tracks.size - keep.size
            if (keep.size != pl.tracks.size) { pl.tracks.clear(); pl.tracks.addAll(keep) }
        }
        if (removed > 0) Library.changed()
        Nav.say(if (removed == 0) "No repeated songs in those playlists" else "$removed repeated song${if (removed == 1) "" else "s"} removed")
        stop()
    }

    fun addTo(target: Playlist) {
        val have = target.tracks.map { it.matchKey }.toHashSet()
        val add = songs(chosen().filter { it.id != target.id }).filter { it.matchKey !in have }
        if (add.isEmpty()) Nav.say("“${target.name}” already has all of those songs")
        else { Library.add(target, add); Nav.say("${add.size} song${if (add.size == 1) "" else "s"} added to “${target.name}”") }
        stop()
    }

    /** Check each chosen playlist that came from a link for new songs, one after the other. */
    fun checkForNew() {
        val of = chosen().filter { it.sourceLink.isNotEmpty() }
        if (of.isEmpty()) { Nav.say("None of those came from a link, so there is nothing to check"); return }
        stop()
        Nav.say("Checking ${plural(of.size)} for new songs…")
        com.sevbify.app.SevbifyApp.instance.scope.launch {
            var added = 0; var failed = 0
            for (pl in of) {
                if (pl !in Library.playlists) continue
                try {
                    val before = pl.tracks.size
                    val r = com.sevbify.app.Bridge.obj("import_one", pl.sourceLink, Library.settings.jamendoId)
                    if (!r.optBoolean("ok")) { failed++; continue }
                    // nothing is ever dropped by a re-import, so whatever the playlist grew by is what is new
                    added += maxOf(0, Library.addImported(r.getJSONObject("playlist")).tracks.size - before)
                } catch (e: Exception) {
                    if (e is kotlinx.coroutines.CancellationException) throw e
                    failed++
                }
            }
            Nav.say((if (added == 0) "No new songs" else "$added new song${if (added == 1) "" else "s"} added") +
                    if (failed > 0) ". $failed couldn't be checked (see Settings → Help → Activity log)." else "")
        }
    }

    fun share(context: android.content.Context) {
        val of = chosen()
        stop()
        com.sevbify.app.SevbifyApp.instance.scope.launch {
            try {
                val lines = of.map { pl ->
                    val tracks = org.json.JSONArray().also { a -> pl.tracks.forEach { a.put(it.toJson()) } }
                    "“${pl.name}”:\n" + (com.sevbify.app.Bridge.call("share_link", pl.name, tracks.toString()) as? String ?: "")
                }
                shareText(context, "Here are my playlists for Sevbify (paste each link in Import a playlist):\n\n" + lines.joinToString("\n\n"))
            } catch (e: Exception) {
                if (e is kotlinx.coroutines.CancellationException) throw e
                Nav.say("⚠ Couldn't make the links: ${e.message}")
            }
        }
    }

    private fun plural(n: Int) = PlaylistLogic.count(n, "playlist")
}

/** A playlist as the Your Library rules (PlaylistLogic) see it. Not called PlaylistRow: that is the row drawn in
 *  Your Library, and with the same name here `PlaylistRow(pl)` in the list made one of these and drew nothing
 *  (every playlist outside a folder vanished from Your Library; caught by the pictures before beta.54). */
class PlaylistFacts(val pl: Playlist) : PlaylistLogic.Row {
    override val rowId get() = pl.id
    override val rowName get() = pl.name
    override val isAlbum get() = pl.kind == "album"
    override val rowFolder get() = pl.folder
    override val canPick get() = LibraryPick.canPick(pl)
    override val allDownloaded get() = pl.tracks.isNotEmpty() && pl.tracks.all { Library.localFor(it) != null }
}

/** The tick at the end of a playlist row while choosing. */
@Composable
fun PickTick(on: Boolean, modifier: Modifier = Modifier) {
    Box(modifier.size(24.dp).clip(CircleShape).background(if (on) C.Green else C.Dim), contentAlignment = Alignment.Center) {
        if (on) Icon(Icons.Filled.Check, "Chosen", tint = C.Black, modifier = Modifier.size(16.dp))
        else Box(Modifier.size(20.dp).clip(CircleShape).background(C.Bg))
    }
}

/** The bar above the mini player while choosing: what can be done with the ticked playlists. */
@Composable
fun LibraryPickBar() {
    if (!LibraryPick.on || Nav.tab != Tab.LIBRARY || Nav.top != Screen.Library) return
    val n = LibraryPick.ids?.size ?: 0
    var more by remember { mutableStateOf(false) }
    var folders by remember { mutableStateOf(false) }
    Row(Modifier.fillMaxWidth().clip(RoundedCornerShape(topStart = 16.dp, topEnd = 16.dp)).background(C.Elevated).padding(vertical = 8.dp)) {
        PickAction(Icons.Filled.ArrowCircleDown, tr("Download"), n > 0) { LibraryPick.download() }
        PickAction(Icons.Filled.Folder, tr("Add to folder"), n > 0) { folders = true }
        PickAction(Icons.AutoMirrored.Filled.CallMerge, tr("Merge"), n > 1) { LibraryPick.merge() }
        PickAction(Icons.Filled.Delete, tr("Delete"), n > 0, Color(0xFFFF6B6B)) { LibraryPick.delete() }
        PickAction(Icons.Filled.MoreHoriz, tr("More"), n > 0) { more = true }
    }
    if (folders) PickFolderSheet { folders = false }
    if (more) PickMoreSheet({ more = false }) { folders = true }
}

@Composable
private fun androidx.compose.foundation.layout.RowScope.PickAction(icon: ImageVector, label: String, enabled: Boolean,
                                                                   colour: Color = C.Text, onClick: () -> Unit) {
    val tint = if (enabled) colour else C.Dim
    Column(Modifier.weight(1f).clickable(enabled = enabled, onClick = onClick).padding(vertical = 6.dp),
           horizontalAlignment = Alignment.CenterHorizontally) {
        Icon(icon, null, tint = tint, modifier = Modifier.size(24.dp))
        Text(label, style = MaterialTheme.typography.labelSmall.copy(color = tint), maxLines = 1, modifier = Modifier.padding(top = 4.dp))
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun PickFolderSheet(close: () -> Unit) {
    val of = LibraryPick.chosen()
    ModalBottomSheet(onDismissRequest = close, containerColor = C.Elevated, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.verticalScroll(rememberScrollState()).navigationBarsPadding()) {
            PickTitle(of.size, tr("Add to folder"))
            SheetItem(Icons.Filled.CreateNewFolder, tr("Create folder")) { close(); askNewFolder { f -> LibraryPick.moveTo(f) } }
            Library.folders.forEach { f -> SheetItem(Icons.Filled.Folder, f) { close(); LibraryPick.moveTo(f) } }
            if (of.any { it.folder.isNotEmpty() }) SheetItem(Icons.Filled.FolderOff, tr("Take out of folders")) { close(); LibraryPick.moveTo("") }
            Spacer(Modifier.size(12.dp))
        }
    }
}

@Composable
private fun PickTitle(n: Int, what: String) {
    Text(what + " • " + (if (n == 1) "1 playlist" else "$n playlists"), style = MaterialTheme.typography.titleMedium,
         modifier = Modifier.padding(horizontal = 20.dp, vertical = 10.dp))
    HorizontalDivider(color = C.Highlight)
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun PickMoreSheet(close: () -> Unit, openFolders: () -> Unit) {
    val of = LibraryPick.chosen()
    val context = androidx.compose.ui.platform.LocalContext.current
    var addTo by remember { mutableStateOf(false) }
    ModalBottomSheet(onDismissRequest = close, containerColor = C.Elevated, sheetState = rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.verticalScroll(rememberScrollState()).navigationBarsPadding()) {
            if (addTo) {
                PickTitle(of.size, tr("Add their songs to"))
                val others = Library.playlists.filter { it.origin != "liked" && it.kind != "album" && of.none { c -> c.id == it.id } }
                if (others.isEmpty()) Text(tr("There is no other playlist to add them to."), modifier = Modifier.padding(20.dp))
                others.forEach { pl ->
                    Row(Modifier.fillMaxWidth().clickable { close(); LibraryPick.addTo(pl) }.padding(horizontal = 20.dp, vertical = 8.dp),
                        verticalAlignment = Alignment.CenterVertically) {
                        PlaylistCover(pl, 40.dp); Spacer(Modifier.width(12.dp)); Text(pl.name, maxLines = 1)
                    }
                }
            } else {
                PickTitle(of.size, tr("More"))
                val all = LibraryPick.songs(of)
                SheetItem(Icons.Filled.PlayArrow, tr("Play together"), all.isNotEmpty()) {
                    close(); Player.playAll(all, if (of.size == 1) of[0].name else "${of.size} playlists"); LibraryPick.stop() }
                SheetItem(Icons.Filled.Shuffle, tr("Shuffle together"), all.isNotEmpty()) {
                    close(); Player.playAll(all, if (of.size == 1) of[0].name else "${of.size} playlists", shuffled = true); LibraryPick.stop() }
                SheetItem(Icons.AutoMirrored.Filled.QueueMusic, tr("Add to queue"), all.isNotEmpty()) {
                    close(); all.forEach { Player.addToQueue(it) }; Nav.say("${all.size} song${if (all.size == 1) "" else "s"} added to the queue"); LibraryPick.stop() }
                SheetItem(Icons.AutoMirrored.Filled.PlaylistAdd, tr("Add to another playlist"), all.isNotEmpty()) { addTo = true }
                SheetItem(Icons.Filled.CleaningServices, tr("Remove repeated songs")) { close(); LibraryPick.askRemoveDuplicates() }
                SheetItem(Icons.Filled.Refresh, tr("Check for new songs"), of.any { it.sourceLink.isNotEmpty() }) { close(); LibraryPick.checkForNew() }
                val allPinned = of.isNotEmpty() && of.all { it.pinned }
                SheetItem(Icons.Filled.PushPin, tr(if (allPinned) "Unpin" else "Pin to the top")) { close(); LibraryPick.pin(!allPinned) }
                if (of.any { it.folder.isNotEmpty() })
                    SheetItem(Icons.Filled.FolderOff, tr("Take out of folders")) { close(); LibraryPick.moveTo("") }
                SheetItem(Icons.Filled.Share, tr("Share with a friend"), all.isNotEmpty()) { close(); LibraryPick.share(context) }
            }
            Spacer(Modifier.size(12.dp))
        }
    }
}
