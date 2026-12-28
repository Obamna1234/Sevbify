package com.sevbify.app

/**
 * Pictures (covers from podcast feeds, imported playlists and profiles) come from links anyone can write. Such a
 * link must never make the phone contact a device on your own network (a router, a printer, a camera): not by
 * naming one, not by a name that stands for one, and not by a redirect. So the address the phone really CONNECTS to
 * is looked at, on every request and every redirect, before anything is asked of it.
 *
 * Allowed home addresses: only the music servers you added yourself in Settings (their covers live at home).
 * [isPublic] is a pure rule, tested without a phone.
 */
object NetGuard {
    /** An address on the open internet. [a] is the 4 or 16 bytes of an IP address. */
    fun isPublic(a: ByteArray): Boolean {
        if (a.size == 16) {
            val v4 = embeddedV4(a)
            if (v4 != null) return isPublic(v4)
            val b0 = a[0].toInt() and 0xff
            val b1 = a[1].toInt() and 0xff
            if (a.all { it.toInt() == 0 }) return false                                 // ::
            if (a.take(15).all { it.toInt() == 0 }) return false                        // ::1 (and ::/127)
            if (a.take(12).all { it.toInt() == 0 }) return false                        // ::a.b.c.d (old form)
            if (b0 and 0xfe == 0xfc) return false                                       // fc00::/7 (home networks)
            if (b0 == 0xfe && b1 and 0xc0 == 0x80) return false                         // fe80::/10 (this link only)
            if (b0 == 0xfe && b1 and 0xc0 == 0xc0) return false                         // fec0::/10 (old site-local)
            if (b0 == 0xff) return false                                                // multicast
            if (b0 == 0x20 && b1 == 0x01 && (a[2].toInt() and 0xff) == 0x0d && (a[3].toInt() and 0xff) == 0xb8) return false   // documentation
            return b0 and 0xe0 == 0x20                                                  // 2000::/3: the internet's addresses
        }
        if (a.size != 4) return false
        val p = a.map { it.toInt() and 0xff }
        return when {
            p[0] == 0 || p[0] == 10 || p[0] == 127 -> false                             // "this", home, this phone
            p[0] == 100 && p[1] in 64..127 -> false                                     // carrier / VPN shared range
            p[0] == 169 && p[1] == 254 -> false                                         // this link only
            p[0] == 172 && p[1] in 16..31 -> false                                      // home
            p[0] == 192 && p[1] == 168 -> false                                         // home
            p[0] == 192 && p[1] == 0 && p[2] == 0 -> false                              // special use
            p[0] == 192 && p[1] == 0 && p[2] == 2 -> false                              // documentation
            p[0] == 198 && p[1] in 18..19 -> false                                      // test networks
            p[0] == 198 && p[1] == 51 && p[2] == 100 -> false
            p[0] == 203 && p[1] == 0 && p[2] == 113 -> false
            p[0] >= 224 -> false                                                        // multicast, reserved, broadcast
            else -> true
        }
    }

    /** The IPv4 address carried inside an IPv6 one (::ffff:a.b.c.d, ::ffff:0:a.b.c.d, 64:ff9b::a.b.c.d, 2002:AABB:CCDD::), or null. */
    private fun embeddedV4(a: ByteArray): ByteArray? {
        fun zero(from: Int, to: Int) = (from until to).all { a[it].toInt() == 0 }
        fun at(i: Int) = a[i].toInt() and 0xff
        if (zero(0, 10) && at(10) == 0xff && at(11) == 0xff) return a.copyOfRange(12, 16)                      // ::ffff:a.b.c.d
        if (zero(0, 8) && at(8) == 0xff && at(9) == 0xff && zero(10, 12)) return a.copyOfRange(12, 16)          // ::ffff:0:a.b.c.d
        if (at(0) == 0 && at(1) == 0x64 && at(2) == 0xff && at(3) == 0x9b && zero(4, 12)) return a.copyOfRange(12, 16)   // 64:ff9b::/96
        if (at(0) == 0x20 && at(1) == 0x02) return a.copyOfRange(2, 6)                                          // 2002::/16 (6to4)
        return null
    }

    /** The music servers you added yourself ("host:port"): the only home addresses pictures may come from. */
    private fun ownServers(): Set<String> = try {
        MusicServers.list.toList().mapNotNull {
            try {
                val u = android.net.Uri.parse(it.optString("url"))
                val host = u.host?.lowercase() ?: return@mapNotNull null
                serverKey(host, if (u.port > 0) u.port else if (u.scheme.equals("http", ignoreCase = true)) 80 else 443)
            } catch (e: Exception) { null }
        }.toSet()
    } catch (e: Exception) { emptySet() }

    fun serverKey(host: String, port: Int) = "${host.lowercase()}:$port"

    /** Looked at for every request and every redirect, once the phone is connected and before anything is sent. */
    val checkConnection = okhttp3.Interceptor { chain ->
        val connection = chain.connection()
        val direct = connection?.route()?.proxy?.type() == java.net.Proxy.Type.DIRECT
        val address = connection?.socket()?.inetAddress
        if (direct && address != null && !isPublic(address.address) && serverKey(chain.request().url.host, chain.request().url.port) !in ownServers())
            throw java.io.IOException("Not opened: that link leads to a device on your own network.")
        chain.proceed(chain.request())
    }

    fun client(): okhttp3.OkHttpClient = okhttp3.OkHttpClient.Builder().addNetworkInterceptor(checkConnection).build()
}

/** The picture in the notification, on the lock screen and in the car comes through the same guarded loader as every
 *  other picture (the player's own loader would fetch a feed's link by itself, unchecked). */
@androidx.annotation.OptIn(markerClass = [androidx.media3.common.util.UnstableApi::class])
class GuardedBitmaps(private val context: android.content.Context) : androidx.media3.common.util.BitmapLoader {
    override fun supportsMimeType(mimeType: String) = true

    override fun decodeBitmap(data: ByteArray): com.google.common.util.concurrent.ListenableFuture<android.graphics.Bitmap> {
        val out = com.google.common.util.concurrent.SettableFuture.create<android.graphics.Bitmap>()
        Thread({                                   // off the main thread, and no bigger than a notification needs
            val bitmap = try {
                val bounds = android.graphics.BitmapFactory.Options().apply { inJustDecodeBounds = true }
                android.graphics.BitmapFactory.decodeByteArray(data, 0, data.size, bounds)
                var sample = 1
                while (maxOf(bounds.outWidth, bounds.outHeight) / (sample * 2) >= 640) sample *= 2
                android.graphics.BitmapFactory.decodeByteArray(data, 0, data.size,
                    android.graphics.BitmapFactory.Options().apply { inSampleSize = sample })
            } catch (e: Throwable) { null }
            if (bitmap != null) out.set(bitmap) else out.setException(java.io.IOException("not a picture"))
        }, "sevbify-cover").start()
        return out
    }

    override fun loadBitmap(uri: android.net.Uri): com.google.common.util.concurrent.ListenableFuture<android.graphics.Bitmap> {
        val out = com.google.common.util.concurrent.SettableFuture.create<android.graphics.Bitmap>()
        try {
            val request = coil.request.ImageRequest.Builder(context).data(uri).allowHardware(false).size(640)
                .target(onSuccess = { drawable ->
                            val bitmap = (drawable as? android.graphics.drawable.BitmapDrawable)?.bitmap
                            if (bitmap != null) out.set(bitmap) else out.setException(java.io.IOException("no picture"))
                        },
                        onError = { out.setException(java.io.IOException("no picture")) })
                .build()
            coil.Coil.imageLoader(context).enqueue(request)
        } catch (e: Throwable) {
            out.setException(e)
        }
        return out
    }
}
