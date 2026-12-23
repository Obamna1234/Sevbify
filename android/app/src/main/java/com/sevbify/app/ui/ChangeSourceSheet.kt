package com.sevbify.app.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import com.sevbify.app.Bridge
import com.sevbify.app.Library
import com.sevbify.app.Playlist
import com.sevbify.app.SourceLogic
import com.sevbify.app.tr
import kotlinx.coroutines.launch
import org.json.JSONObject

/** Playlist ••• → Change source link: paste a link, see what it is, then use it. Everything is read BEFORE anything
 *  changes (a failure leaves the playlist and its old link alone); then the playlist takes the link and is refreshed
 *  from it, which never drops a song. The checking of the pasted text is the shared Python's (import_sources.pick_link). */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun ChangeSourceSheet(pl: Playlist) {
    val close = { Nav.changeSourceFor = null }
    val scope = rememberCoroutineScope()
    val kind = if (pl.kind == "album") "album" else "playlist"
    var text by remember { mutableStateOf("") }
    var busy by remember { mutableStateOf(false) }
    var said by remember { mutableStateOf("") }
    var bad by remember { mutableStateOf(false) }
    var head by remember { mutableStateOf<JSONObject?>(null) }

    fun check() {
        if (busy) return
        busy = true; bad = false; said = "Reading the link…"
        val asked = text                                   // what was in the box when Check link was pressed
        scope.launch {
            try {
                val others = org.json.JSONArray(Library.playlists.filter { it !== pl && it.sourceLink.isNotEmpty() }.map { it.sourceLink })
                val pick = Bridge.obj("source_link_pick", asked.take(4001), kind, pl.sourceLink, others.toString())
                if (text != asked) return@launch            // the box was changed meanwhile: this answer is for another link
                if (!pick.optBoolean("ok")) { said = pick.optString("reason"); bad = true; return@launch }
                val link = pick.optString("link")
                val why = SourceLogic.problem(pl.sourceLink, link, Library.playlists.filter { it !== pl && it.sourceLink.isNotEmpty() }.map { it.sourceLink })
                if (why.isNotEmpty()) { said = why; bad = true; return@launch }
                val r = Bridge.obj("import_one", link, Library.settings.jamendoId)
                if (text != asked) return@launch
                if (!r.optBoolean("ok")) { said = r.optString("reason").ifEmpty { "Couldn't read that link" }; bad = true; return@launch }
                val h = r.getJSONObject("playlist")
                val n = h.optJSONArray("tracks")?.length() ?: 0
                head = h
                said = "${pick.optString("label")}: ${h.optString("name")}\n$n song${if (n == 1) "" else "s"}. Nothing is removed from your playlist."
            } catch (e: Exception) {
                if (e is kotlinx.coroutines.CancellationException) throw e
                if (text == asked) { said = "Couldn't read that link: ${e.message}"; bad = true }
            } finally { busy = false }
        }
    }

    ModalBottomSheet(onDismissRequest = close, containerColor = C.Elevated,
        sheetState = androidx.compose.material3.rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.verticalScroll(rememberScrollState()).navigationBarsPadding().padding(horizontal = 20.dp, vertical = 8.dp),
               verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(tr("Change source link"), style = MaterialTheme.typography.titleMedium)
            Text(tr("Paste a link to a $kind (Spotify, Deezer, Apple Music, SoundCloud, YouTube, Jamendo or Bandcamp)."), color = C.Sub)
            OutlinedTextField(value = text, onValueChange = { text = it.take(4001); head = null; said = ""; bad = false },
                modifier = Modifier.fillMaxWidth(), singleLine = true, placeholder = { Text("https://…") },
                colors = androidx.compose.material3.OutlinedTextFieldDefaults.colors(
                    focusedTextColor = C.Text, unfocusedTextColor = C.Text, cursorColor = C.Green,
                    focusedBorderColor = C.Green, unfocusedBorderColor = C.Highlight))
            if (said.isNotEmpty()) Text(said, color = if (bad) Color(0xFFF15E6C) else C.Text)
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp, Alignment.End)) {
                TextButton(onClick = { close() }) { Text(tr("Cancel"), color = C.Text) }
                androidx.compose.material3.Button(
                    onClick = {
                        val h = head
                        if (h == null) check()
                        else {
                            val c = Library.changeSource(pl, h)
                            close()
                            Nav.say(if (c.problem.isNotEmpty()) "⚠ ${c.problem}"
                                    else "Source link changed. ${c.added} song${if (c.added == 1) "" else "s"} added.")
                        }
                    },
                    enabled = text.isNotBlank() && !busy,
                    colors = androidx.compose.material3.ButtonDefaults.buttonColors(containerColor = C.Green, contentColor = Color.Black)) {
                    Text(tr(if (head == null) "Check link" else "Use this link"))
                }
            }
        }
    }
}
