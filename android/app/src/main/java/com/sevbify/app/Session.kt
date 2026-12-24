package com.sevbify.app

import android.content.Context
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/** What you were listening to (or had just chosen), kept in a small file of its own on this phone so Sevbify can carry
 *  on after it was closed or stopped by the phone. Nothing here leaves the phone, and it is not part of the profile
 *  backup. Written off the main thread; the newest request wins. */
object Session {
    class Saved(val state: String, val savedAt: Long, val source: String, val index: Int, val positionMs: Long,
                val tracks: List<Track>)

    private var file: File? = null
    private val lock = Any()
    private var pending: String? = null
    private var writing = false

    fun start(context: Context) { file = File(context.filesDir, "session.json") }

    fun save(state: String, source: String, queue: List<Track>, index: Int, positionMs: Long) {
        val f = file ?: return
        val (a, b) = SessionLogic.window(queue.size, index)
        if (a < 0) return
        val text = try {
            JSONObject().apply {
                put("v", 1); put("state", state); put("saved_at", System.currentTimeMillis()); put("source", source)
                put("index", index.coerceIn(a, b) - a); put("position_ms", positionMs.coerceAtLeast(0))
                put("tracks", JSONArray().also { arr -> for (i in a..b) arr.put(queue[i].toJson()) })
            }.toString()
        } catch (e: Exception) { return }
        synchronized(lock) {
            pending = text
            if (writing) return
            writing = true
        }
        Thread {
            while (true) {
                val next = synchronized(lock) { val t = pending; pending = null; if (t == null) writing = false; t } ?: break
                try {
                    val tmp = File(f.path + ".tmp")
                    tmp.writeText(next)
                    if (!tmp.renameTo(f)) { f.writeText(next); tmp.delete() }
                } catch (_: Exception) { /* a full disk must never stop the music */ }
            }
        }.start()
    }

    fun load(): Saved? {
        val f = file ?: return null
        return try {
            if (!f.exists() || f.length() > 4_000_000) return null
            val o = JSONObject(f.readText())
            val arr = o.optJSONArray("tracks") ?: return null
            val tracks = (0 until minOf(arr.length(), SessionLogic.KEEP)).mapNotNull { i ->
                arr.optJSONObject(i)?.let { Track.fromJson(it) }?.takeIf { it.title.isNotEmpty() }
            }
            if (tracks.isEmpty()) return null
            Saved(o.optString("state"), o.optLong("saved_at"), o.optString("source").take(200),
                  o.optInt("index").coerceIn(0, tracks.size - 1), o.optLong("position_ms").coerceAtLeast(0), tracks)
        } catch (e: Exception) { null }                 // a damaged file is simply no session
    }

    fun clear() { try { file?.delete() } catch (_: Exception) {} }
}
