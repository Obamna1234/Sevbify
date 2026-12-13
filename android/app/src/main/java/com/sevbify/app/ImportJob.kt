package com.sevbify.app

import android.content.Intent
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.content.ContextCompat
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import org.json.JSONArray
import org.json.JSONObject

/**
 * A profile import: many playlists, read one at a time so there is real progress ("12 of 43"), it can be
 * cancelled between two, and every playlist that couldn't be read keeps its reason. It belongs to the app, not
 * to a screen: leave the import screen or switch apps and it carries on (with the same notification as
 * downloads), and the summary is waiting when you come back.
 */
object ImportJob {
    /** state: "waiting" / "reading" / "done" / "skipped" / "cancelled" */
    data class Row(val link: String, val name: String, val songs: Int, val kind: String = "playlist",
                   val state: String = "waiting", val note: String = "", val got: Int = 0, val playlistId: String = "",
                   val cover: String = "")

    val rows = mutableStateListOf<Row>()
    var title by mutableStateOf("")              // whose profile ("" when unknown)
    var running by mutableStateOf(false)
    var waitingFor by mutableStateOf("")         // "The site was too busy · trying again"
    private var cancelled = false
    private var job: Job? = null

    val total get() = rows.size
    val finished get() = rows.count { it.state == "done" || it.state == "skipped" }
    val imported get() = rows.count { it.state == "done" }
    val skipped get() = rows.filter { it.state == "skipped" }
    val reading get() = rows.firstOrNull { it.state == "reading" }

    fun start(whose: String, items: List<Row>) {
        if (running || items.isEmpty()) return
        title = whose
        rows.clear(); rows.addAll(items.map { it.copy(state = "waiting", note = "", got = 0, playlistId = "") })
        run()
    }

    /** "Try the 3 again": only the ones that were skipped (or not reached before Cancel). */
    fun retry() {
        if (running) return
        for (i in rows.indices) if (rows[i].state == "skipped" || rows[i].state == "cancelled") rows[i] = rows[i].copy(state = "waiting", note = "")
        if (rows.any { it.state == "waiting" }) run()
    }

    /** Stop after the playlist that is being read. What was imported stays. */
    fun cancel() {
        if (!running) return
        cancelled = true
        SevbifyApp.instance.scope.launch {
            try { Bridge.call("import_stop", true) } catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e }
        }
    }

    /** The summary was read: forget it (never while an import is running). */
    fun clear() { if (!running) { rows.clear(); title = "" } }

    /** "playlist", or "album" when it is an artist's albums that are being imported. */
    val what: String get() = if (rows.isNotEmpty() && rows.all { it.kind == "album" }) "album" else "playlist"
    /** "1 playlist", "6 playlists", "3 albums". */
    fun things(n: Int) = "$n $what${if (n == 1) "" else "s"}"

    private fun run() {
        val app = SevbifyApp.instance
        running = true; cancelled = false; waitingFor = ""
        DownloadService.cancelStop()
        try {
            ContextCompat.startForegroundService(app, Intent(app, DownloadService::class.java))
        } catch (e: Exception) { /* Android refused (app in the background): the import still runs while open */ }
        job = app.scope.launch {
            val ticker = launch {
                while (true) {
                    delay(700)
                    waitingFor = try { Bridge.call("import_note") as? String ?: "" }
                                 catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e; "" }
                }
            }
            try {
                Bridge.call("import_stop", false)
                for (i in rows.indices) {
                    if (cancelled) break
                    if (rows[i].state != "waiting") continue
                    rows[i] = rows[i].copy(state = "reading")
                    DownloadService.update(app)
                    val r = try { Bridge.obj("import_one", rows[i].link, Library.settings.jamendoId) }
                            catch (e: Exception) {
                                if (e is kotlinx.coroutines.CancellationException) throw e
                                JSONObject().put("ok", false).put("reason", e.message ?: "Something went wrong")
                            }
                    rows[i] = when {
                        r.optBoolean("ok") -> {
                            val pl = Library.addImported(r.getJSONObject("playlist"))
                            rows[i].copy(state = "done", got = pl.tracks.size, playlistId = pl.id, name = pl.name)
                        }
                        r.optBoolean("cancelled") -> rows[i].copy(state = "cancelled", note = "Cancelled")
                        else -> rows[i].copy(state = "skipped", note = r.optString("reason").ifEmpty { "Couldn't be read" })
                    }
                    delay(300)                       // unhurried: asking a site for 40 playlists in a burst gets refused
                }
            } finally {
                ticker.cancel()
                for (i in rows.indices) if (rows[i].state == "waiting" || rows[i].state == "reading")
                    rows[i] = rows[i].copy(state = "cancelled", note = "Cancelled")
                running = false; waitingFor = ""
                val missed = JSONArray()
                rows.filter { it.state == "skipped" }.forEach { missed.put(JSONObject().put("name", it.name).put("reason", it.note)) }
                app.scope.launch {
                    try { Bridge.call("import_summary", imported, total, missed.toString()); Bridge.call("import_stop", false) }
                    catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e }
                }
                if (Downloads.waiting() == 0) DownloadService.requestStop() else DownloadService.update(app)
                val left = total - imported
                // On the progress page the reasons are already on screen and the bar is hidden: don't point at it
                val watching = com.sevbify.app.ui.Nav.top == com.sevbify.app.ui.Screen.ImportProgress
                com.sevbify.app.ui.Nav.say(if (left == 0) (if (total == 1) "Imported the $what" else "Imported all ${things(total)}")
                                            else if (watching) "Imported $imported of ${things(total)}"
                                            else "Imported $imported of ${things(total)}. Tap the bar to see why $left ${if (left == 1) "wasn't" else "weren't"}.")
            }
        }
    }
}
