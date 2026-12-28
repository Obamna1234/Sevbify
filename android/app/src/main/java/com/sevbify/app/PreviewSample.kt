package com.sevbify.app

import android.media.MediaCodec
import android.media.MediaExtractor
import android.media.MediaFormat
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.nio.ByteOrder

/** Sort by energy: the start of a song's 30-second preview, decoded by Android's own decoder to what the shared
 *  measurement reads (core/audio_energy.py): 16-bit mono samples at 22050 Hz, at most 15 seconds. */
object PreviewSample {
    private const val RATE = 22050
    private const val SECONDS = 15
    private const val BYTES = 250_000

    private val client by lazy {
        NetGuard.client().newBuilder().connectTimeout(10, java.util.concurrent.TimeUnit.SECONDS)
            .readTimeout(15, java.util.concurrent.TimeUnit.SECONDS).build()
    }

    /** A sample file in the app's cache (named energy-….pcm; the measurement deletes it), or null. */
    fun fetch(url: String): File? {
        if (!url.startsWith("https://")) return null
        val dir = File(SevbifyApp.instance.cacheDir, "energy").apply { mkdirs() }
        val mp3 = File.createTempFile("preview-", ".mp3", dir)
        val out = File.createTempFile("energy-", ".pcm", dir)
        try {
            // Through the guarded client: the address really connected to (and every redirect) must be on the open internet.
            val request = okhttp3.Request.Builder().url(url).header("Range", "bytes=0-$BYTES").build()
            client.newCall(request).execute().use { answer ->
                if (!answer.isSuccessful) { out.delete(); return null }
                val input = answer.body?.byteStream() ?: run { out.delete(); return null }
                mp3.outputStream().use { o ->
                    val buf = ByteArray(16 * 1024); var total = 0
                    while (total <= BYTES) { val n = input.read(buf); if (n < 0) break; o.write(buf, 0, n); total += n }
                }
            }
            return if (decode(mp3, out)) out else { out.delete(); null }
        } catch (e: Exception) {
            out.delete(); return null
        } finally {
            mp3.delete()
        }
    }

    private fun decode(src: File, dst: File): Boolean {
        val ex = MediaExtractor()
        var codec: MediaCodec? = null
        try {
            ex.setDataSource(src.absolutePath)
            val track = (0 until ex.trackCount).firstOrNull {
                ex.getTrackFormat(it).getString(MediaFormat.KEY_MIME)?.startsWith("audio/") == true } ?: return false
            ex.selectTrack(track)
            val fmt = ex.getTrackFormat(track)
            var rate = fmt.getInteger(MediaFormat.KEY_SAMPLE_RATE)
            var channels = fmt.getInteger(MediaFormat.KEY_CHANNEL_COUNT)
            codec = MediaCodec.createDecoderByType(fmt.getString(MediaFormat.KEY_MIME)!!)
            codec.configure(fmt, null, null, 0)
            codec.start()
            val info = MediaCodec.BufferInfo()
            val mono = java.io.ByteArrayOutputStream()
            val want = RATE * SECONDS
            var written = 0
            var pos = 0.0                                   // where the next 22050 Hz sample falls in the source
            var srcIndex = 0L
            var inputDone = false
            var outputDone = false
            val deadline = System.currentTimeMillis() + 20_000          // a decoder that never finishes can't hold us
            while (!outputDone && written < want && System.currentTimeMillis() < deadline) {
                if (!inputDone) {
                    val i = codec.dequeueInputBuffer(10_000)
                    if (i >= 0) {
                        val b = codec.getInputBuffer(i)!!
                        val n = ex.readSampleData(b, 0)
                        if (n < 0) { codec.queueInputBuffer(i, 0, 0, 0, MediaCodec.BUFFER_FLAG_END_OF_STREAM); inputDone = true }
                        else { codec.queueInputBuffer(i, 0, n, ex.sampleTime, 0); ex.advance() }
                    }
                }
                val o = codec.dequeueOutputBuffer(info, 10_000)
                if (o == MediaCodec.INFO_OUTPUT_FORMAT_CHANGED) {
                    rate = codec.outputFormat.getInteger(MediaFormat.KEY_SAMPLE_RATE)
                    channels = codec.outputFormat.getInteger(MediaFormat.KEY_CHANNEL_COUNT)
                } else if (o >= 0) {
                    val b = codec.getOutputBuffer(o)!!.order(ByteOrder.LITTLE_ENDIAN)
                    b.position(info.offset); b.limit(info.offset + info.size)
                    val s = b.asShortBuffer()
                    val step = rate.toDouble() / RATE
                    while (s.remaining() >= channels && written < want) {
                        var sum = 0
                        for (ch in 0 until channels) sum += s.get().toInt()
                        if (srcIndex >= pos.toLong()) {            // keep every step-th sample (22050 Hz)
                            val v = (sum / channels).coerceIn(-32768, 32767)
                            mono.write(v and 0xFF); mono.write((v shr 8) and 0xFF)
                            written++; pos += step
                        }
                        srcIndex++
                    }
                    codec.releaseOutputBuffer(o, false)
                    if (info.flags and MediaCodec.BUFFER_FLAG_END_OF_STREAM != 0) outputDone = true
                }
            }
            if (written < RATE * 2) return false
            dst.writeBytes(mono.toByteArray())
            return true
        } catch (e: Exception) {
            return false
        } finally {
            runCatching { codec?.stop() }; runCatching { codec?.release() }; ex.release()
        }
    }
}
