package com.sevbify.app

import android.content.Context
import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import android.media.MediaMuxer
import android.util.Log
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.media3.common.MediaItem
import androidx.media3.common.Player as MediaPlayer
import androidx.media3.exoplayer.ExoPlayer
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext
import java.io.File
import java.nio.ByteBuffer
import java.security.MessageDigest

/** Canvas on Android, like the PC (core/canvas_loops.py): a silent 8-second loop from the song's official music
 *  video. The shared core finds the video and where the loop starts; the clip itself is cut here with Android's
 *  own video tools (no re-encoding, no ffmpeg), so only those seconds are fetched.
 *  - Clips for streamed songs live in a cache with a size limit (oldest played go first).
 *  - A downloaded song keeps its clip (in the app's files), so it loops offline too.
 *  - Off in Settings → Playback → Canvas: nothing is looked up. */
object CanvasLoop {
    var current by mutableStateOf<File?>(null)          // the clip for the song playing now (null: show the cover)
    var showCover by mutableStateOf(false)               // you chose "Cover" in Now Playing (until you choose Canvas again)
    private var player: ExoPlayer? = null
    private val busy = mutableSetOf<String>()
    private var swept = false
    private const val CLIP_US = 8_000_000L

    private fun norm(s: String) = Regex("[\\p{L}\\p{N}_]+").findAll(s.lowercase()).joinToString(" ") { it.value }
    fun key(artist: String, title: String): String =
        MessageDigest.getInstance("SHA-1").digest("${norm(artist)}|${norm(title)}".toByteArray())
            .joinToString("") { "%02x".format(it) }.take(24)

    private fun cacheDir(c: Context) = File(c.cacheDir, "canvas").apply { mkdirs() }
    private fun keptDir(c: Context) = File(c.filesDir, "canvas-kept").apply { mkdirs() }

    fun clipFile(c: Context, t: Track): File? {
        val k = key(t.artist, t.title)
        return listOf(File(keptDir(c), "$k.mp4"), File(cacheDir(c), "$k.mp4")).firstOrNull { it.isFile && it.length() > 10_000 }
            ?.also { it.setLastModified(System.currentTimeMillis()) }
    }

    /** Now Playing (where the loop shows) is on screen. On mobile data / a hotspot a new clip is only fetched while
     *  it is: in a pocket or a car nobody sees the loop, so it costs data for nothing. On Wi-Fi it's fetched ahead,
     *  as before, so it's ready when you open Now Playing. */
    var watching = false
        set(v) {
            if (field == v) return
            field = v
            if (v && current == null) songChanged(Player.current)     // nothing showing yet: look now
        }

    private fun metered(c: Context): Boolean =
        runCatching { c.getSystemService(android.net.ConnectivityManager::class.java)?.isActiveNetworkMetered ?: true }
            .getOrDefault(true)

    /** The song changed: show its clip, or look one up in the background. */
    fun songChanged(t: Track?) {
        val c = SevbifyApp.instance
        current = null
        val s = Library.settings
        if (!swept) { swept = true; sweepStills(c) }
        if (t == null || t.isItem || !s.canvasOn) { stop(); return }
        clipFile(c, t)?.let { show(it); return }
        stop()
        if (!s.online || t.artist.isBlank() || t.artist == "Unknown Artist") return
        // Phone almost full: no new loops (the ones already kept still play). Under 500 MB free.
        if (runCatching { c.cacheDir.usableSpace }.getOrDefault(0L) < 500L * 1024 * 1024) return
        val k = key(t.artist, t.title)
        if (k in noLoop) return                           // looked already: no music video, or only a still picture
        if (!watching && metered(c)) return               // on mobile data: fetched when Now Playing is opened
        if (!busy.add(k)) return
        SevbifyApp.instance.scope.launch {
            try {
                val src = Bridge.call("canvas_source", t.artist, t.title, t.durationMs) as? org.json.JSONObject ?: return@launch
                val out = File(cacheDir(c), "$k.mp4")
                val ok = withContext(Dispatchers.IO) { cut(src, out) }
                if (!ok) noLoop.add(k)
                if (ok) {
                    trim(c, s.canvasCacheMb)
                    if (Library.offline.containsKey(t.matchKey)) keep(c, t)
                    if (Player.current?.let { key(it.artist, it.title) } == k) show(out)
                }
            } catch (e: Exception) {
                Log.w("Sevbify", "canvas: ${e.message}")
            } finally { busy.remove(k) }
        }
    }

    /** Songs looked up this session that have no usable Canvas (not asked again until Sevbify restarts). */
    private val noLoop = java.util.Collections.synchronizedSet(HashSet<String>())

    /** Copy the first ~8 s from `start` of the video-only stream into an MP4, without re-encoding. */
    private fun cut(src: org.json.JSONObject, out: File): Boolean {
        val url = src.optString("url")
        if (!url.startsWith("https://")) return false
        val headers = mutableMapOf<String, String>()
        src.optJSONObject("headers")?.let { h -> h.keys().forEach { headers[it] = h.optString(it) } }
        val startUs = (src.optDouble("start", 30.0) * 1_000_000).toLong()
        val ex = MediaExtractor()
        val part = File(out.path + ".part")
        var muxer: MediaMuxer? = null
        try {
            ex.setDataSource(url, headers)
            val track = (0 until ex.trackCount).firstOrNull {
                ex.getTrackFormat(it).getString(MediaFormat.KEY_MIME)?.startsWith("video/") == true } ?: return false
            ex.selectTrack(track)
            val format = ex.getTrackFormat(track)
            muxer = MediaMuxer(part.path, MediaMuxer.OutputFormat.MUXER_OUTPUT_MPEG_4)
            val outTrack = muxer.addTrack(format)
            muxer.start()
            ex.seekTo(startUs, MediaExtractor.SEEK_TO_PREVIOUS_SYNC)
            val buf = ByteBuffer.allocate(4 * 1024 * 1024)
            val info = MediaCodec.BufferInfo()
            var first = -1L
            var written = 0L
            var samples = 0
            while (true) {
                val size = ex.readSampleData(buf, 0)
                if (size < 0) break
                written += size; samples++
                // Never more than 8 MB or 2000 frames, even if the stream's timestamps don't move on.
                if (written > 8_000_000 || samples > 2000) { muxer.stop(); part.delete(); return false }
                val time = ex.sampleTime
                if (first < 0) first = time
                if (time - first > CLIP_US) break
                info.set(0, size, time - first, if ((ex.sampleFlags and MediaExtractor.SAMPLE_FLAG_SYNC) != 0)
                    MediaCodec.BUFFER_FLAG_KEY_FRAME else 0)
                muxer.writeSampleData(outTrack, buf, info)
                ex.advance()
            }
            muxer.stop()
            // A "video" that's really a still picture (a visualiser, the cover art on screen) compresses to almost
            // nothing: under ~200 KB for 8 s. That isn't a Canvas, it's just the artwork again, so the cover stays.
            // A detailed still (a grainy cover) can be bigger than that, so the clip is also looked at: isStill.
            if (part.length() < 200_000 || part.length() > 8_000_000 || isStill(part)) { part.delete(); return false }
            return part.renameTo(out)
        } catch (e: Exception) {
            Log.w("Sevbify", "canvas cut: ${e.message}")
            part.delete()
            return false
        } finally {
            try { muxer?.release() } catch (_: Exception) {}
            ex.release()
        }
    }

    /** True when a clip's picture doesn't move. A video is a few whole pictures (key frames) with the changes
     *  between them; in a video of a still picture the changes are almost empty, however big the pictures are.
     *  (beta.53 showed the cover of "The Turk" by Quakers as its Canvas: its music video is the cover, standing
     *  still, and it was too detailed for the size rule alone.) Can't tell: false, the clip is kept. */
    fun isStill(f: File): Boolean {
        val ex = MediaExtractor()
        try {
            ex.setDataSource(f.path)
            val track = (0 until ex.trackCount).firstOrNull {
                ex.getTrackFormat(it).getString(MediaFormat.KEY_MIME)?.startsWith("video/") == true } ?: return false
            ex.selectTrack(track)
            val buf = ByteBuffer.allocate(4 * 1024 * 1024)
            var moving = 0L
            var between = 0
            var first = -1L
            var last = 0L
            var frames = 0
            while (frames < 4000) {
                val size = ex.readSampleData(buf, 0)
                if (size < 0) break
                val time = ex.sampleTime
                if (first < 0 || time < first) first = time
                if (time > last) last = time
                if ((ex.sampleFlags and MediaExtractor.SAMPLE_FLAG_SYNC) == 0) { moving += size; between++ }
                frames++
                if (!ex.advance()) break
            }
            if (between == 0 || first < 0) return false          // every frame a whole picture: can't tell this way
            if (!PlaylistLogic.stillPicture(moving, (last - first) / 1_000_000.0)) return false
            // Little between the pictures can also be a dark or very calm video. Three frames from across the clip
            // settle it: a still only when they look the same. (Frames can't be read: the rule above decides.)
            return framesSame(f) ?: true
        } catch (e: Exception) {
            return false
        } finally { ex.release() }
    }

    /** Do three frames from across the clip show the same picture? null when they can't be read. */
    private fun framesSame(f: File): Boolean? {
        val r = android.media.MediaMetadataRetriever()
        try {
            r.setDataSource(f.path)
            val ms = r.extractMetadata(android.media.MediaMetadataRetriever.METADATA_KEY_DURATION)?.toLongOrNull() ?: return null
            if (ms < 2000) return null
            val shots = ArrayList<IntArray>()
            for (part in listOf(0.1, 0.5, 0.9)) {
                val frame = r.getFrameAtTime((ms * part * 1000).toLong(), android.media.MediaMetadataRetriever.OPTION_CLOSEST)
                    ?: return null
                val small = android.graphics.Bitmap.createScaledBitmap(frame, 32, 18, true)
                val px = IntArray(32 * 18)
                small.getPixels(px, 0, 32, 0, 0, 32, 18)
                if (small !== frame) small.recycle()
                frame.recycle()
                shots.add(px)
            }
            return PlaylistLogic.samePictures(shots)
        } catch (e: Exception) {
            return null
        } finally {
            try { r.release() } catch (_: Exception) {}
        }
    }

    /** Once after updating: clips kept from before the check above that are really still pictures are removed. */
    private fun sweepStills(c: Context) {
        val done = File(c.filesDir, "canvas-stills-checked-1")
        if (done.exists()) return
        SevbifyApp.instance.scope.launch {
            val gone = withContext(Dispatchers.IO) {
                val files = listOf(cacheDir(c), keptDir(c)).flatMap { it.listFiles()?.toList() ?: emptyList() }
                    .filter { it.name.endsWith(".mp4") }
                val stills = files.filter { isStill(it) }
                stills.forEach { it.delete() }
                runCatching { done.writeText("1") }
                stills.map { it.path }
            }
            val showing = current?.path
            if (showing != null && showing in gone) { current = null; stop() }
        }
    }

    /** A downloaded song keeps its clip (loops offline). */
    fun keep(c: Context, t: Track) {
        if (!Library.settings.canvasKeepDownloads) return
        val k = key(t.artist, t.title)
        val from = File(cacheDir(c), "$k.mp4")
        val to = File(keptDir(c), "$k.mp4")
        if (from.isFile && !to.isFile) try { from.copyTo(to) } catch (_: Exception) {}
    }

    fun forget(c: Context, t: Track) { File(keptDir(c), "${key(t.artist, t.title)}.mp4").delete() }

    fun trim(c: Context, limitMb: Int) {
        val files = cacheDir(c).listFiles { f -> f.name.endsWith(".mp4") }?.sortedBy { it.lastModified() } ?: return
        var total = files.sumOf { it.length() }
        for (f in files) { if (total <= limitMb * 1_048_576L) break; total -= f.length(); f.delete() }
    }

    fun sizeMb(c: Context): Double = (cacheDir(c).listFiles()?.sumOf { it.length() } ?: 0L) / 1_048_576.0
    fun clear(c: Context) { cacheDir(c).listFiles()?.forEach { it.delete() } }

    // --- playback: a second, silent player that only draws the loop ------------------------------------------
    fun player(c: Context): ExoPlayer = player ?: ExoPlayer.Builder(c.applicationContext).build().also {
        it.volume = 0f
        it.repeatMode = MediaPlayer.REPEAT_MODE_ONE
        player = it
    }

    private fun show(f: File) {
        current = f
        val p = player(SevbifyApp.instance)
        p.setMediaItem(MediaItem.fromUri(android.net.Uri.fromFile(f)))
        p.prepare()
        p.playWhenReady = true
    }

    fun stop() { player?.let { it.stop(); it.clearMediaItems() } }
}
