package com.sevbify.app.ui

import androidx.compose.foundation.background
import androidx.compose.ui.unit.sp
import androidx.compose.material3.Icon
import androidx.compose.material.icons.filled.Check
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.Icons
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.ModalBottomSheet
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.sevbify.app.Bridge
import com.sevbify.app.Library
import com.sevbify.app.Playlist
import com.sevbify.app.PreviewSample
import com.sevbify.app.SevbifyApp
import com.sevbify.app.tr
import kotlinx.coroutines.launch
import org.json.JSONArray

/** Sort by energy's three choices (the same as the computer's and iPhone's; the ordering is core/flow_order.py). */
private val ENERGY_CARDS = listOf(
    Triple("wind_down", "Energetic → Easing down → Calm", "The most energetic songs first, settling down to the calmest."),
    Triple("build", "Calm → Ramping up → Energetic", "Starts with the calmest songs and builds up to the most energetic."),
    Triple("mix", "Mixed energies throughout", "Calm, in-between and energetic songs spread all the way through."),
)
private val SHORT = mapOf("wind_down" to "Energetic to calm", "build" to "Calm to energetic", "mix" to "Mixed energies")

/** The line on each card: how the energy moves from the first song (left) to the last (right); y 0 = energetic. */
private val SHAPES = mapOf(
    "wind_down" to listOf(0f to .12f, .25f to .16f, .45f to .38f, .7f to .62f, 1f to .8f),
    "build" to listOf(0f to .8f, .25f to .76f, .45f to .55f, .7f to .3f, 1f to .12f),
    "mix" to listOf(0f to .5f, .09f to .2f, .18f to .7f, .27f to .3f, .36f to .82f, .45f to .15f, .55f to .6f,
                    .64f to .25f, .73f to .78f, .82f to .2f, .91f to .66f, 1f to .4f),
)

@Composable
private fun EnergyLine(mode: String, on: Boolean) {
    val colour = if (on) C.Green else Color.White
    androidx.compose.foundation.Canvas(Modifier.fillMaxWidth().height(56.dp)) {
        val pts = SHAPES.getValue(mode).map { (x, y) -> androidx.compose.ui.geometry.Offset(6f + x * (size.width - 12f), 6f + y * (size.height - 12f)) }
        val path = androidx.compose.ui.graphics.Path().apply {
            moveTo(pts[0].x, pts[0].y)
            if (mode == "mix") pts.drop(1).forEach { lineTo(it.x, it.y) }
            else pts.zipWithNext { a, b -> val m = (a.x + b.x) / 2; cubicTo(m, a.y, m, b.y, b.x, b.y) }
        }
        drawPath(path, colour, style = androidx.compose.ui.graphics.drawscope.Stroke(width = 4.dp.toPx(),
            cap = androidx.compose.ui.graphics.StrokeCap.Round, join = androidx.compose.ui.graphics.StrokeJoin.Round))
    }
}

/** A thin progress line without Material's end dot (Material 3 draws a "stop" dot at the right, which looked like a
 *  stray green dot). Used for Sort by energy and the app update. */
@Composable
fun ProgressLine(progress: Float, modifier: Modifier = Modifier) {
    Box(modifier.fillMaxWidth().height(4.dp).clip(RoundedCornerShape(2.dp)).background(Color(0xFF3E3E3E))) {
        Box(Modifier.fillMaxWidth(progress.coerceIn(0f, 1f)).height(4.dp).clip(RoundedCornerShape(2.dp)).background(C.Green))
    }
}

/** The sort itself, outside the sheet: it carries on when the sheet is closed (shown above the mini player, with ✕
 *  to stop it), and the new playlist is only made once every song is placed, so a half-sorted playlist never
 *  exists to be played or shuffled. One at a time, like the computer. */
object EnergySort {
    var running by mutableStateOf(false); private set
    var name by mutableStateOf(""); private set          // the playlist being sorted
    var done by mutableStateOf(0); private set
    var total by mutableStateOf(0); private set
    var phase by mutableStateOf("Sorting"); private set       // "Sorting" → "Measuring" (listening to the songs)
    /** Asking whether to measure: (songs, MB). Answered with answer(). */
    var question by mutableStateOf<Pair<Int, Int>?>(null); private set
    private var reply: kotlinx.coroutines.CompletableDeferred<Boolean>? = null
    private var job: kotlinx.coroutines.Job? = null

    fun answer(measure: Boolean) { question = null; reply?.complete(measure) }

    fun start(pl: Playlist, mode: String) {
        if (running) return
        val songs = pl.tracks.toList()
        running = true; name = pl.name; done = 0; total = songs.size; phase = "Sorting"
        job = SevbifyApp.instance.scope.launch {
            try {
                val feats = JSONArray()
                for (chunk in songs.chunked(20)) {
                    val part = Bridge.arr("flow_features", JSONArray().also { a -> chunk.forEach { a.put(it.toJson()) } }.toString())
                    for (i in 0 until part.length()) feats.put(part.get(i))
                    done = minOf(done + chunk.size, total)
                }
                // For an accurate order: listen to a 15-second piece of each song not measured yet (asked each time;
                // what's measured is remembered, so the same songs are never fetched twice).
                val todo = (0 until feats.length()).filter { i ->
                    val f = feats.optJSONObject(i); f != null && f.optString("deezer_id").isNotEmpty() && !f.optBoolean("measured") }
                if (todo.isNotEmpty() && Library.settings.online) {
                    val d = kotlinx.coroutines.CompletableDeferred<Boolean>()
                    reply = d
                    question = todo.size to maxOf(1, todo.size * 250_000 / 1_000_000)
                    if (d.await()) {
                        phase = "Measuring"; done = 0; total = todo.size
                        val sem = kotlinx.coroutines.sync.Semaphore(4)
                        kotlinx.coroutines.coroutineScope {
                            todo.map { i -> launch(kotlinx.coroutines.Dispatchers.IO) {
                                sem.acquire()
                                try {
                                    val url = runCatching { Bridge.call("flow_preview", feats.getJSONObject(i).optString("deezer_id")) as? String }.getOrNull().orEmpty()
                                    val pcm = if (url.isNotEmpty()) PreviewSample.fetch(url) else null
                                    val m = runCatching { Bridge.obj("flow_measure", songs[i].toJson().toString(),
                                                                     feats.getJSONObject(i).toString(), pcm?.absolutePath ?: "") }.getOrNull()
                                    pcm?.delete()
                                    if (m != null) synchronized(feats) { feats.put(i, m) }
                                } finally { sem.release(); synchronized(this@EnergySort) { done += 1 } }
                            } }.forEach { it.join() }
                        }
                    }
                }
                phase = "Sorting"
                val all = JSONArray().also { a -> songs.forEach { a.put(it.toJson()) } }
                val res = Bridge.obj("flow_order", all.toString(), feats.toString(), mode, true, "calm")
                val order = res.getJSONArray("order")
                if (order.length() != songs.size) throw IllegalStateException("not every song was placed")
                val ordered = (0 until order.length()).map { songs[order.getInt(it)] }
                val newPl = Library.newPlaylist("${pl.name} · ${SHORT[mode] ?: "Sorted"}", ordered)
                newPl.description = "“${pl.name}” sorted by energy: ${res.optString("mode_name")}. Drag songs to change it."
                Library.changed()
                Nav.say("Made “${newPl.name}” (in Your Library). Your original playlist wasn't changed.")
            } catch (e: Exception) {
                if (e is kotlinx.coroutines.CancellationException) { Nav.say("Stopped sorting “$name” by energy"); throw e }
                Nav.say("⚠ Sorting by energy didn't work: ${e.message}")
            } finally {
                running = false; question = null; reply = null
            }
        }
    }

    fun cancel() { reply?.complete(false); job?.cancel() }
}

/** Above the mini player while a sort runs: "Sorting “Road trip” by energy · 120 of 1999", a progress line and ✕.
 *  It also asks, each time, whether to measure the songs' sound (the data it uses is said up front). */
@Composable
fun EnergySortBar() {
    EnergySort.question?.let { (n, mb) ->
        androidx.compose.material3.AlertDialog(onDismissRequest = { EnergySort.answer(false) },
            title = { Text(tr("Measure how the songs sound?")) },
            text = { Text("For an accurate order, Sevbify can listen to a 15-second piece of the $n song" +
                          (if (n != 1) "s" else "") + " it hasn't measured yet (about $mb MB, once; remembered after that). " +
                          "Otherwise it uses a quicker estimate from genre and tempo.") },
            confirmButton = { androidx.compose.material3.TextButton(onClick = { EnergySort.answer(true) }) {
                Text(tr("Measure now"), color = C.Green) } },
            dismissButton = { androidx.compose.material3.TextButton(onClick = { EnergySort.answer(false) }) {
                Text(tr("Quick estimate"), color = C.Text) } })
    }
    if (!EnergySort.running) return
    Column(Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 4.dp).clip(RoundedCornerShape(8.dp))
               .background(Color(0xFF2A2A2A)).padding(start = 12.dp, end = 4.dp, top = 6.dp, bottom = 8.dp)) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            Text(if (EnergySort.phase == "Measuring") "Listening to “${EnergySort.name}” · ${EnergySort.done} of ${EnergySort.total} songs"
                 else "Sorting “${EnergySort.name}” by energy · ${EnergySort.done} of ${EnergySort.total}",
                 style = MaterialTheme.typography.bodySmall, color = C.Text, maxLines = 1,
                 overflow = androidx.compose.ui.text.style.TextOverflow.Ellipsis, modifier = Modifier.weight(1f))
            androidx.compose.material3.IconButton(onClick = { EnergySort.cancel() }, modifier = Modifier.size(32.dp)) {
                Icon(Icons.Filled.Close, tr("Stop sorting"), tint = C.Sub, modifier = Modifier.size(18.dp))
            }
        }
        ProgressLine(if (EnergySort.total > 0) EnergySort.done.toFloat() / EnergySort.total else 0f)
    }
}

/** Playlist ••• → Sort by energy…: three big cards; a new playlist "<name> · Energetic to calm" (etc.) is made in that
 *  order. The original playlist isn't touched, and songs in the new one can be moved or removed as usual. The sheet
 *  closes as soon as you start; the sort carries on (EnergySort). */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun FlowSheet(pl: Playlist) {
    var mode by remember { mutableStateOf("wind_down") }
    val close = { Nav.flowFor = null }
    val busy = EnergySort.running

    ModalBottomSheet(onDismissRequest = close, containerColor = C.Elevated,
        sheetState = androidx.compose.material3.rememberModalBottomSheetState(skipPartiallyExpanded = true)) {
        Column(Modifier.verticalScroll(rememberScrollState()).navigationBarsPadding().padding(horizontal = 16.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                PlaylistCover(pl, 48.dp)
                Spacer(Modifier.width(12.dp))
                Column {
                    Text(tr("Sort by energy"), style = MaterialTheme.typography.headlineSmall, fontWeight = FontWeight.Bold)
                    Text("${pl.name} · " + songCount(pl.tracks.size), style = MaterialTheme.typography.bodySmall, color = C.Sub)
                }
            }
            Spacer(Modifier.height(10.dp))
            Text(tr("Sorting by energy makes a copy of this playlist, with the songs arranged in the energy flow you " +
                    "choose. Your original playlist stays exactly as it is."),
                 style = MaterialTheme.typography.bodyMedium, color = C.Sub)
            ENERGY_CARDS.forEach { (key, name, text) ->
                val on = mode == key
                Box(Modifier.fillMaxWidth().padding(top = 12.dp).clip(RoundedCornerShape(12.dp))
                        .background(if (on) androidx.compose.ui.graphics.Brush.verticalGradient(listOf(Color(0xFF1F3A29), Color(0xFF232323)))
                                    else androidx.compose.ui.graphics.SolidColor(Color(0xFF2A2A2A)))
                        .border(2.dp, if (on) C.Green else Color.Transparent, RoundedCornerShape(12.dp))
                        .clickable { mode = key }.padding(16.dp)) {
                    Column {
                        EnergyLine(key, on)
                        Row { Text(tr("Start"), fontSize = 10.sp, color = Color(0xFF888888)); Spacer(Modifier.weight(1f))
                              Text(tr("End"), fontSize = 10.sp, color = Color(0xFF888888)) }
                        Text(tr(name), style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.ExtraBold,
                             modifier = Modifier.padding(top = 6.dp))
                        Text(tr(text), style = MaterialTheme.typography.bodySmall, color = C.Sub)
                    }
                    if (on) Box(Modifier.align(Alignment.TopEnd).size(22.dp).clip(CircleShape).background(C.Green),
                                contentAlignment = Alignment.Center) {
                        Icon(Icons.Filled.Check, null, tint = Color.Black, modifier = Modifier.size(16.dp))
                    }
                }
            }
            Text(if (busy) "Already sorting “${EnergySort.name}”. You can start another one when it's done."
                 else tr("You can close this while it sorts; the new playlist appears in Your Library when it's ready."),
                 style = MaterialTheme.typography.bodySmall, color = C.Sub, modifier = Modifier.padding(top = 12.dp))
            Button(onClick = { EnergySort.start(pl, mode); close() }, enabled = !busy,
                   modifier = Modifier.fillMaxWidth().padding(top = 12.dp).height(50.dp),
                   colors = ButtonDefaults.buttonColors(containerColor = C.Green, contentColor = Color.Black)) {
                Text(tr("Create sorted playlist"), fontWeight = FontWeight.ExtraBold)
            }
            TextButton(onClick = close, modifier = Modifier.align(Alignment.CenterHorizontally).padding(bottom = 8.dp)) {
                Text(tr("Cancel"), color = C.Text, fontWeight = FontWeight.Bold)
            }
        }
    }
}
