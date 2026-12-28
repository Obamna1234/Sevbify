package com.sevbify.app

import android.app.PendingIntent
import android.content.Intent
import android.net.Uri
import androidx.media3.common.AudioAttributes
import androidx.media3.common.C
import androidx.media3.common.ForwardingPlayer
import androidx.media3.common.Player as MediaPlayer
import androidx.media3.common.util.UnstableApi
import androidx.media3.datasource.DefaultDataSource
import androidx.media3.datasource.DefaultHttpDataSource
import androidx.media3.datasource.cache.CacheDataSource
import androidx.media3.datasource.cache.LeastRecentlyUsedCacheEvictor
import androidx.media3.datasource.cache.SimpleCache
import androidx.media3.database.StandaloneDatabaseProvider
import androidx.media3.datasource.ResolvingDataSource
import androidx.media3.exoplayer.ExoPlayer
import androidx.media3.exoplayer.source.DefaultMediaSourceFactory
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.session.LibraryResult
import androidx.media3.session.MediaLibraryService
import androidx.media3.session.MediaSession
import com.google.common.collect.ImmutableList
import com.google.common.util.concurrent.Futures
import com.google.common.util.concurrent.ListenableFuture
import java.util.concurrent.ConcurrentHashMap

/**
 * Plays music with the screen off, with Android's notification / lock-screen controls. The queue itself is
 * Sevbify's (see Player): songs you don't have are looked up just before they play, so the session only
 * ever holds the current song; Next / Previous on the lock screen go back to Sevbify's queue.
 */
/** Picks the connection per request: one carrying a sign-in (Authorization) never follows cross-protocol redirects. */
@androidx.annotation.OptIn(markerClass = [UnstableApi::class])
class SignInAwareDataSource(
    private val normal: androidx.media3.datasource.DataSource.Factory,
    private val signedIn: androidx.media3.datasource.DataSource.Factory,
) : androidx.media3.datasource.DataSource {
    private var current: androidx.media3.datasource.DataSource? = null
    private val listeners = ArrayList<androidx.media3.datasource.TransferListener>()
    override fun addTransferListener(transferListener: androidx.media3.datasource.TransferListener) { listeners.add(transferListener) }
    override fun open(dataSpec: androidx.media3.datasource.DataSpec): Long {
        val auth = dataSpec.httpRequestHeaders.keys.any { it.equals("Authorization", ignoreCase = true) }
        val src = (if (auth) signedIn else normal).createDataSource()
        listeners.forEach { src.addTransferListener(it) }
        current = src
        return src.open(dataSpec)
    }
    override fun read(buffer: ByteArray, offset: Int, length: Int): Int = current!!.read(buffer, offset, length)
    override fun getUri(): android.net.Uri? = current?.uri
    override fun getResponseHeaders(): Map<String, List<String>> = current?.responseHeaders ?: emptyMap()
    override fun close() { try { current?.close() } finally { current = null } }
}

@androidx.annotation.OptIn(markerClass = [UnstableApi::class])
class PlaybackService : MediaLibraryService() {
    private var session: MediaLibrarySession? = null
    private val main = android.os.Handler(android.os.Looper.getMainLooper())

    override fun onCreate() {
        super.onCreate()
        val http = DefaultHttpDataSource.Factory().setAllowCrossProtocolRedirects(true)
            .setUserAgent("Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Mobile Safari/537.36")
        // Streamed audio is also kept in a private cache (256 MB, oldest dropped first, in the app's cache folder:
        // Android can clear it, other apps can't read it), so seeking back, replaying and going back to the
        // previous song don't download it again. Your own files (file:// and content://) never go through it.
        // Off by default (Settings → Playback → Audio cache, experimental); chosen each time a song's data is opened.
        val cachedFactory by lazy {
            CacheDataSource.Factory().setCache(audioCache(this)).setUpstreamDataSourceFactory(http)
                .setCacheKeyFactory { spec -> cacheKeyOf(spec.uri) }
                .setFlags(CacheDataSource.FLAG_IGNORE_CACHE_ON_ERROR)
        }
        val network = androidx.media3.datasource.DataSource.Factory {
            if (Library.settings.audioCache) cachedFactory.createDataSource() else http.createDataSource()
        }
        // Songs from your own music server carry its sign-in. Those use a connection that never follows a redirect
        // to http or another host itself (Android's own redirect handling then drops the sign-in when the host
        // changes), so the sign-in can't leak to another server.
        val signedIn = DefaultHttpDataSource.Factory().setAllowCrossProtocolRedirects(false)
            .setUserAgent("Mozilla/5.0 (Linux; Android 14) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124 Mobile Safari/537.36")
        val chooser = androidx.media3.datasource.DataSource.Factory { SignInAwareDataSource(network, signedIn) }
        val withHeaders = ResolvingDataSource.Factory(DefaultDataSource.Factory(this, chooser)) { spec ->
            val extra = headers[spec.uri.toString()]
            if (extra.isNullOrEmpty()) spec else spec.withAdditionalHeaders(extra)
        }
        // Mono audio (Settings → Playback) runs inside the player's own sound path.
        val renderers = object : androidx.media3.exoplayer.DefaultRenderersFactory(this) {
            override fun buildAudioSink(context: android.content.Context, enableFloatOutput: Boolean,
                                        enableAudioTrackPlaybackParams: Boolean): androidx.media3.exoplayer.audio.AudioSink =
                androidx.media3.exoplayer.audio.DefaultAudioSink.Builder(context)
                    .setAudioProcessors(arrayOf<androidx.media3.common.audio.AudioProcessor>(MonoAudio()))
                    .setEnableFloatOutput(enableFloatOutput)
                    .setEnableAudioTrackPlaybackParams(enableAudioTrackPlaybackParams)
                    .build()
        }
        val exo = ExoPlayer.Builder(this, renderers)
            .setMediaSourceFactory(DefaultMediaSourceFactory(withHeaders))
            .setAudioAttributes(AudioAttributes.Builder().setUsage(C.USAGE_MEDIA)
                                    .setContentType(C.AUDIO_CONTENT_TYPE_MUSIC).build(), true)
            .setHandleAudioBecomingNoisy(true)       // headphones unplugged: pause, like Spotify
            .setWakeMode(C.WAKE_MODE_NETWORK)
            .build()
        Eq.attach(exo.audioSessionId)                // Settings → Playback → Equaliser
        val player = object : ForwardingPlayer(exo) {
            override fun getAvailableCommands(): MediaPlayer.Commands = super.getAvailableCommands().buildUpon()
                .add(MediaPlayer.COMMAND_SEEK_TO_NEXT).add(MediaPlayer.COMMAND_SEEK_TO_NEXT_MEDIA_ITEM)
                .add(MediaPlayer.COMMAND_SEEK_TO_PREVIOUS).add(MediaPlayer.COMMAND_SEEK_TO_PREVIOUS_MEDIA_ITEM).build()
            override fun isCommandAvailable(command: Int): Boolean =
                command == MediaPlayer.COMMAND_SEEK_TO_NEXT || command == MediaPlayer.COMMAND_SEEK_TO_PREVIOUS ||
                    command == MediaPlayer.COMMAND_SEEK_TO_NEXT_MEDIA_ITEM ||
                    command == MediaPlayer.COMMAND_SEEK_TO_PREVIOUS_MEDIA_ITEM || super.isCommandAvailable(command)
            override fun seekToNext() { Player.next() }
            override fun seekToNextMediaItem() { Player.next() }
            override fun seekToPrevious() { Player.previous() }
            override fun seekToPreviousMediaItem() { Player.previous() }
            override fun hasNextMediaItem() = true
            override fun hasPreviousMediaItem() = true
        }
        val open = PendingIntent.getActivity(this, 0, Intent(this, MainActivity::class.java)
                                                 .addFlags(Intent.FLAG_ACTIVITY_SINGLE_TOP),
                                             PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT)
        session = MediaLibrarySession.Builder(this, player, CarLibrary()).setSessionActivity(open)
            .setBitmapLoader(GuardedBitmaps(this))        // notification / lock screen / car pictures: checked like the rest
            .build()
        running = java.lang.ref.WeakReference(this)
    }

    override fun onGetSession(controllerInfo: MediaSession.ControllerInfo): MediaLibrarySession? {
        if (controllerInfo.packageName == ANDROID_AUTO) carConnected = true      // Android Auto found Sevbify
        return session
    }

    /** What Android Auto shows on the car's screen: Recently played, Your Songs, your playlists. Picking a song
     *  plays it through Sevbify's own queue (full songs looked up as usual). */
    private inner class CarLibrary : MediaLibrarySession.Callback {
        private fun folder(id: String, title: String) = MediaItem.Builder().setMediaId(id).setMediaMetadata(
            MediaMetadata.Builder().setTitle(title).setIsBrowsable(true).setIsPlayable(false)
                .setMediaType(MediaMetadata.MEDIA_TYPE_FOLDER_MIXED).build()).build()

        private fun song(id: String, t: Track) = MediaItem.Builder().setMediaId(id).setMediaMetadata(
            MediaMetadata.Builder().setTitle(t.title).setArtist(t.artist).setAlbumTitle(t.album)
                .setArtworkUri(t.art.takeIf { it.startsWith("content:") || it.startsWith("https:") }?.let { Uri.parse(it) })
                .setIsBrowsable(false).setIsPlayable(true).setMediaType(MediaMetadata.MEDIA_TYPE_MUSIC).build()).build()

        /** (songs, source name) for a folder id. */
        private fun list(id: String): Pair<List<Track>, String> = when {
            id == "recent" -> Library.recent.toList() to "Recently played"
            id == "songs" -> Library.localSongs to "Your Songs"
            id.startsWith("pl:") -> Library.playlists.firstOrNull { it.id == id.removePrefix("pl:") }
                ?.let { it.shown().toList() to it.name } ?: (emptyList<Track>() to "")
            else -> emptyList<Track>() to ""
        }

        /** Only Sevbify itself, the phone's own media controls (lock screen, Bluetooth, notification) and Android
         *  Auto may connect: other apps can't read your playlists or what you listened to. */
        override fun onConnect(session: MediaSession, controller: MediaSession.ControllerInfo): MediaSession.ConnectionResult {
            val ok = controller.packageName == packageName || controller.isTrusted ||
                ((controller.packageName == ANDROID_AUTO || controller.packageName == "com.google.android.carassistant")
                    && isRealGoogleApp(this@PlaybackService, controller.packageName))
            return if (ok) super.onConnect(session, controller) else MediaSession.ConnectionResult.reject()
        }

        override fun onGetLibraryRoot(session: MediaLibrarySession, browser: MediaSession.ControllerInfo,
                                      params: LibraryParams?): ListenableFuture<LibraryResult<MediaItem>> =
            Futures.immediateFuture(LibraryResult.ofItem(folder("root", "Sevbify"), params))

        override fun onGetChildren(session: MediaLibrarySession, browser: MediaSession.ControllerInfo, parentId: String,
                                   page: Int, pageSize: Int, params: LibraryParams?):
            ListenableFuture<LibraryResult<ImmutableList<MediaItem>>> {
            val items: List<MediaItem> = when (parentId) {
                "root" -> listOf(folder("recent", "Recently played"), folder("songs", "Your Songs"),
                                 folder("playlists", "Your playlists"))
                "playlists" -> Library.playlists.map { folder("pl:" + it.id, it.name) }
                else -> list(parentId).first.mapIndexed { i, t -> song("$parentId#$i", t) }
            }
            val from = (page * pageSize).coerceAtMost(items.size)
            val to = (from + pageSize.coerceAtLeast(1)).coerceAtMost(items.size)
            return Futures.immediateFuture(LibraryResult.ofItemList(ImmutableList.copyOf(items.subList(from, to)), params))
        }

        override fun onAddMediaItems(mediaSession: MediaSession, controller: MediaSession.ControllerInfo,
                                     mediaItems: MutableList<MediaItem>): ListenableFuture<MutableList<MediaItem>> {
            val id = mediaItems.firstOrNull()?.mediaId.orEmpty()
            val folderId = id.substringBeforeLast('#', "")
            val index = id.substringAfterLast('#', "").toIntOrNull()
            val (tracks, source) = list(folderId)
            if (index != null && index in tracks.indices) {
                // A song picked on the car's screen: play it through Sevbify's own queue.
                main.post { Player.play(tracks[index], tracks, source) }   // after the session has applied this answer
                return Futures.immediateFuture(mutableListOf())
            }
            // Everything else is Sevbify's own player loading a song (its link is already in the item): pass it
            // through. (Answering with an empty list here left the player with nothing to play: it "ended" at once.)
            return Futures.immediateFuture(mediaItems)
        }
    }

    /** Media3 leaves the foreground as soon as the player pauses. Skipping pauses the old song while the next one is
     *  found (seconds, over the network), and on Android 12+ a service that has left the foreground may not come back
     *  to it while another app is in front: a steering-wheel Next then stopped on a paused song. So the service stays
     *  in the foreground while a song is being found, like it does while one plays.
     *  Paused: it also stays for 10 minutes (like Spotify). Otherwise Android stops a paused player in the background
     *  after about a minute, and Play on the steering wheel / headphones after a stop at the lights did nothing. */
    override fun onUpdateNotification(session: MediaSession, startInForegroundRequired: Boolean) {
        val p = session.player
        val now = android.os.SystemClock.elapsedRealtime()
        if (p.playWhenReady || p.mediaItemCount == 0) pausedAt = 0L
        else if (pausedAt == 0L) {
            pausedAt = now
            // when the 10 minutes are up, work out again whether to stay (a paused player then may leave)
            android.os.Handler(android.os.Looper.getMainLooper()).postDelayed({ refreshForeground() }, PAUSED_KEEP_MS + 1000)
        }
        val recentlyPaused = pausedAt > 0L && now - pausedAt < PAUSED_KEEP_MS
        try {
            super.onUpdateNotification(session, startInForegroundRequired || Player.loading || recentlyPaused)
        } catch (e: IllegalStateException) {
            // Android 12+ refuses to bring a service to the foreground while the app is in the background (a song's
            // link was refused and a new one took a while). That closed the app; now the song just carries on and
            // the notification comes back at the next change.
            // Not allowed to *start* the foreground: still show what is playing now. Without the foreground request
            // Media3 only posts the notification again, which Android allows, so the title no longer stays on the
            // previous song (seen on beta.54: the last song in the shade while another one played).
            try {
                super.onUpdateNotification(session, false)
                Player.diagLog("notification updated without the foreground: Android didn't allow it in the background")
            } catch (e2: Exception) {
                Player.diagLog("notification not updated: Android didn't allow it in the background")
            }
        }
    }

    private var pausedAt = 0L

    override fun onTaskRemoved(rootIntent: Intent?) {
        val p = session?.player
        if (p == null || !p.playWhenReady || p.mediaItemCount == 0) stopSelf()
    }

    override fun onDestroy() {
        if (running?.get() === this) running = null
        Eq.release()
        session?.run { player.release(); release() }
        session = null
        try { cache?.release() } catch (e: Exception) { /* already released */ }
        cache = null
        super.onDestroy()
    }

    companion object {
        const val ANDROID_AUTO = "com.google.android.projection.gearhead"
        private const val PAUSED_KEEP_MS = 10 * 60 * 1000L
        private var running: java.lang.ref.WeakReference<PlaybackService>? = null

        /** Finding a song ended (it plays, or it couldn't be found): work out again whether to stay in the foreground. */
        fun refreshForeground() {
            val main = android.os.Handler(android.os.Looper.getMainLooper())
            main.post {
                val svc = running?.get() ?: return@post
                val s = svc.session ?: return@post
                val p = s.player
                svc.onUpdateNotification(s, p.playWhenReady && p.playbackState != MediaPlayer.STATE_IDLE &&
                                            p.playbackState != MediaPlayer.STATE_ENDED)
            }
        }

        /** Android Auto really is Google's app: built into the phone, or installed from the Play Store. An app
         *  sideloaded under the same name (possible only when Android Auto isn't installed) can't see your library. */
        fun isRealGoogleApp(context: android.content.Context, pkg: String): Boolean = try {
            val pm = context.packageManager
            val info = pm.getApplicationInfo(pkg, 0)
            val system = info.flags and (android.content.pm.ApplicationInfo.FLAG_SYSTEM or
                android.content.pm.ApplicationInfo.FLAG_UPDATED_SYSTEM_APP) != 0
            val installer = if (android.os.Build.VERSION.SDK_INT >= 30) pm.getInstallSourceInfo(pkg).installingPackageName
                            else @Suppress("DEPRECATION") pm.getInstallerPackageName(pkg)
            system || installer == "com.android.vending"
        } catch (e: Exception) { false }
        @Volatile var carConnected = false
        @Volatile private var cache: SimpleCache? = null

        @Synchronized
        private fun audioCache(context: android.content.Context): SimpleCache = cache ?: SimpleCache(
            java.io.File(context.cacheDir, "audio-cache"), LeastRecentlyUsedCacheEvictor(256L * 1024 * 1024),
            StandaloneDatabaseProvider(context)).also { cache = it }

        /** YouTube's audio links change every time (they're signed and expire), but the same audio has the same
         *  id / format / size in them: use those as the cache key, so a song found again is still found in the
         *  cache. Any other link is its own key. */
        fun cacheKeyOf(uri: Uri): String {
            val host = uri.host.orEmpty()
            if (host.endsWith("googlevideo.com")) {
                val id = uri.getQueryParameter("id"); val itag = uri.getQueryParameter("itag")
                val len = uri.getQueryParameter("clen")
                if (!id.isNullOrEmpty() && !itag.isNullOrEmpty() && !len.isNullOrEmpty()) return "yt:$id:$itag:$len"
            }
            return uri.toString()
        }
        /** HTTP headers some streams need (yt-dlp gives them with the link). */
        val headers = ConcurrentHashMap<String, Map<String, String>>()
    }
}
