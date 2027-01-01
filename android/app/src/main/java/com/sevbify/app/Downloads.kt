package com.sevbify.app

import android.content.ContentValues
import android.content.Context
import android.content.Intent
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateMapOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.core.content.ContextCompat
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.io.File

/**
 * Downloads, one at a time in the background (with a notification), like the Windows app: songs are found
 * by the shared core (Bandcamp first, then YouTube) and saved in your Music folder under Sevbify/<Artist>,
 * where other apps and your PC can see them. Podcast episodes and audiobook chapters stay inside Sevbify.
 * Pause / Resume, Stop all (stopped songs can be resumed), Cancel or Try again for one song.
 */
object Downloads {
    enum class State { QUEUED, DOWNLOADING, FAILED, STOPPED }

    val states = mutableStateMapOf<String, State>()
    val notes = mutableStateMapOf<String, String>()
    var paused by mutableStateOf(false)
    var doneCount by mutableStateOf(0)
    private val jobs = LinkedHashMap<String, Track>()
    private var worker: Job? = null

    fun stateOf(t: Track): State? = states[if (t.isItem) t.itemKey else t.matchKey]

    /** The song/episode queued or downloading for this key, for the Downloads screen (title, artist, cover). */
    fun trackFor(key: String): Track? = jobs[key]

    fun request(tracks: List<Track>): Int {
        if (waiting() == 0) batchSize = 0            // a new round of downloads: the notification's bar starts again
        var added = 0
        for (t in tracks) {
            if (!t.isItem && (t.isLocal || Library.localFor(t) != null)) continue
            val key = if (t.isItem) t.itemKey else t.matchKey
            if (states[key] == State.QUEUED || states[key] == State.DOWNLOADING) continue
            jobs[key] = t
            states[key] = State.QUEUED
            notes.remove(key)
            added++
        }
        batchSize += added
        if (added > 0) { kick(); DownloadService.update(SevbifyApp.instance) }
        return added
    }

    fun pause() { paused = true }
    fun resume() {
        paused = false
        states.filterValues { it == State.STOPPED }.keys.toList().forEach { states[it] = State.QUEUED }
        kick()
    }

    fun stopAll() {
        states.filterValues { it == State.QUEUED || it == State.DOWNLOADING }.keys.toList().forEach { states[it] = State.STOPPED }
        worker?.cancel()
        worker = null
        stopService()
    }

    fun cancel(key: String) {
        val wasActive = states[key] == State.DOWNLOADING
        val counted = states[key] == State.QUEUED || wasActive
        states.remove(key); notes.remove(key); jobs.remove(key); lookups.remove(key)
        if (counted && batchSize > 0) batchSize--
        if (wasActive) { worker?.cancel(); worker = null; kick() }
    }

    fun retry(key: String) { if (jobs.containsKey(key)) { states[key] = State.QUEUED; notes.remove(key); kick() } }

    fun waiting() = states.count { it.value == State.QUEUED || it.value == State.DOWNLOADING }

    // For the notification: how many songs this round of downloads started with, what's downloading, what's next.
    private var batchSize = 0
    fun batchTotal() = maxOf(batchSize, waiting())
    fun currentTrack(): Track? = states.entries.firstOrNull { it.value == State.DOWNLOADING }?.key?.let { jobs[it] }
    fun upcoming(n: Int): List<Track> =
        states.entries.filter { it.value == State.QUEUED }.take(n).mapNotNull { jobs[it.key] }

    private val lookups = HashMap<String, Int>()     // failed address look-ups per queued episode

    private fun kick() {
        if (worker?.isActive == true) return
        val app = SevbifyApp.instance
        DownloadService.cancelStop()
        try {
            ContextCompat.startForegroundService(app, Intent(app, DownloadService::class.java))
        } catch (e: Exception) { /* Android refused (app in the background): downloads still run while open */ }
        worker = app.scope.launch {
            cleanIncoming(app)
            while (true) {
                if (paused) { delay(500); continue }
                val key = states.entries.firstOrNull { it.value == State.QUEUED }?.key ?: break
                val t = jobs[key] ?: run { states.remove(key); null } ?: continue
                states[key] = State.DOWNLOADING
                DownloadService.update(app)
                if (!Library.settings.online) {
                    // Sevbify was switched offline: keep the rest as Stopped (Resume picks them up), don't
                    // sit in the notifications waiting.
                    states.filterValues { it == State.QUEUED || it == State.DOWNLOADING }.keys.toList()
                        .forEach { states[it] = State.STOPPED; notes[it] = "Sevbify is offline" }
                    break
                }
                try {
                    if (t.isItem) downloadItem(app, t) else downloadSong(app, t)
                    states.remove(key); jobs.remove(key); lookups.remove(key)
                    doneCount++
                    DownloadService.update(app)
                    Library.changed()
                } catch (e: kotlinx.coroutines.CancellationException) {
                    throw e
                } catch (e: Exception) {
                    if (e is kotlinx.coroutines.CancellationException) throw e   // replaced by a newer request: not an error
                    val msg = e.message ?: "couldn't be downloaded"
                    // A podcast or book link can name a site that no longer exists, which looks just like being
                    // offline: after 10 tries it fails, so it can't hold up everything queued behind it.
                    val deadLink = t.isItem && t.source != "youtube" && msg.startsWith("no internet") && lookups.merge(key, 1, Int::plus)!! > 10
                    if (!deadLink && Regex("timed out|unreachable|resolve|connection|offline", RegexOption.IGNORE_CASE).containsMatchIn(msg)) {
                        // Not the song's fault: wait for the internet and try again (like the Windows app).
                        states[key] = State.QUEUED; notes[key] = "waiting for the internet"
                        delay(60_000)
                    } else {
                        states[key] = State.FAILED; notes[key] = msg
                        lookups.remove(key)                   // "Try again" starts counting afresh
                        DownloadService.update(app)
                    }
                }
            }
            stopService()
        }
    }

    private fun stopService() = DownloadService.requestStop()

    /** Half-finished files from downloads that failed or were stopped (they're never visible, but take space). */
    private fun cleanIncoming(context: Context) {
        val work = File(context.getExternalFilesDir(Environment.DIRECTORY_MUSIC), "incoming")
        val old = System.currentTimeMillis() - 60 * 60 * 1000
        work.walkBottomUp().forEach { f ->
            if (f == work) return@forEach
            // Folders only go when they're empty; files only when they're half-finished (never a song).
            if (if (f.isDirectory) f.lastModified() < old else DownloadLogic.isLeftover(f.name, f.lastModified(), old))
                f.delete()
        }
    }

    private suspend fun downloadSong(context: Context, t: Track) {
        val work = File(context.getExternalFilesDir(Environment.DIRECTORY_MUSIC), "incoming").apply { mkdirs() }
        val res = if (t.source == "jellyfin" || t.source == "webdav") {
            val srv = MusicServers.byId(t.pageUrl) ?: throw CoreError("its server was removed in Settings")
            Bridge.obj("server_download", srv.toString(), t.toJson().toString(), work.absolutePath)   // from your server
        } else Bridge.obj("download_song", t.artist, t.title, t.durationMs, work.absolutePath, Library.settings.songQuality,
                           if (t.source == "soundcloud") t.pageUrl else "", t.album, t.coverUrl)   // written into the file
        val file = File(res.getString("path"))
        val saved = publish(context, file, t)
        Library.offline[t.matchKey] = saved
        Library.save()
        CanvasLoop.keep(context, t)                          // its Canvas loop (if one was made) stays for offline
    }

    private suspend fun downloadItem(context: Context, t: Track) {
        val dir = File(context.getExternalFilesDir(null), if (t.source == "audiobook") "Audiobooks" else "Podcasts").apply { mkdirs() }
        val safe = safeName(t.album.ifEmpty { t.artist } + " - " + t.title, "Episode").take(120)
        val path = if (t.source == "youtube") {
            Bridge.call("download_youtube", t.pageUrl, File(dir, safe).absolutePath, Library.settings.songQuality) as String
        } else if (adFreeDownload(t, dir, safe)) {
            Library.offline[t.itemKey].orEmpty()
        } else {
            // The extension of the file in the link ("…/episode.m4a?x=1" → m4a); mp3 when there isn't a clear one.
            val last = t.downloadUrl.ifEmpty { t.streamUrl }.substringBefore("?").substringBefore("#").substringAfterLast('/')
            // Only a sound file's ending is kept (never a playlist's, like "m3u8": a player goes by the ending).
            val ext = last.substringAfterLast('.', "").lowercase().takeIf { it in SOUND_ENDINGS } ?: "mp3"
            Bridge.call("download_url", t.downloadUrl.ifEmpty { t.streamUrl }, File(dir, "$safe.$ext").absolutePath) as String
        }
        Library.offline[t.itemKey] = path
        Library.save()
    }

    /** A podcast episode saved from its YouTube version (no ads in it; sponsor reads are skipped when played). Falls
     *  back to the feed's file when there is no such version. True when the file was saved. */
    private suspend fun adFreeDownload(t: Track, dir: File, safe: String): Boolean {
        if (!Player.adFreeAllowed(t)) return false
        val page = Player.episodePage(t, 20_000)
        if (page.isEmpty()) return false
        return try {
            val path = Bridge.call("download_youtube", page, File(dir, safe).absolutePath, Library.settings.songQuality) as String
            Library.offline[t.itemKey] = path
            Library.adFree[t.itemKey] = page
            try {                                   // keep the sponsor segments too, so they're skipped offline
                if (Library.settings.skipSponsors) Library.sponsorCache[t.itemKey] = Bridge.arr("sponsor_segments", page).toString()
            } catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e }
            true
        } catch (e: Exception) {
            if (e is kotlinx.coroutines.CancellationException) throw e
            false
        }
    }

    val SOUND_ENDINGS = setOf("mp3", "m4a", "m4b", "aac", "ogg", "oga", "opus", "wav", "flac", "mp4")

    /** A name that is safe as a file or folder name: no path characters, control characters or "..". */
    fun safeName(name: String, fallback: String): String =
        name.replace(Regex("""[\\/:*?"<>|\u0000-\u001f]"""), "_").trim(' ', '.').ifEmpty { fallback }

    /** Move a finished song into Music/Sevbify/<Artist> (visible to other apps). Returns where it is now. */
    private fun publish(context: Context, file: File, t: Track): String {
        if (Build.VERSION.SDK_INT < 29) return file.absolutePath
        val artistFolder = safeName(t.artist.split(Regex("""\s+(feat\.?|ft\.?|featuring|x|vs\.?)\s+""", RegexOption.IGNORE_CASE))
            .first(), "Unknown Artist").take(80).trim(' ', '.').ifEmpty { "Unknown Artist" }
        val values = ContentValues().apply {
            put(MediaStore.Audio.Media.DISPLAY_NAME, file.name)
            put(MediaStore.Audio.Media.RELATIVE_PATH, "${Environment.DIRECTORY_MUSIC}/Sevbify/$artistFolder")
            put(MediaStore.Audio.Media.IS_PENDING, 1)
        }
        val resolver = context.contentResolver
        val uri = resolver.insert(MediaStore.Audio.Media.getContentUri(MediaStore.VOLUME_EXTERNAL_PRIMARY), values)
            ?: return file.absolutePath
        return try {
            resolver.openOutputStream(uri)?.use { out -> file.inputStream().use { it.copyTo(out) } }
            values.clear(); values.put(MediaStore.Audio.Media.IS_PENDING, 0)
            resolver.update(uri, values, null, null)
            file.delete()
            uri.toString()
        } catch (e: Exception) {
            if (e is kotlinx.coroutines.CancellationException) throw e   // replaced by a newer request: not an error
            resolver.delete(uri, null, null)
            file.absolutePath
        }
    }
}
