package com.sevbify.app

import android.content.ComponentName
import android.content.Context
import android.net.Uri
import android.os.Bundle
import androidx.compose.runtime.getValue
import coil.imageLoader
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.media3.common.MediaItem
import androidx.media3.common.MediaMetadata
import androidx.media3.common.Player as MediaPlayer
import androidx.media3.session.MediaController
import androidx.media3.session.SessionToken
import com.google.common.util.concurrent.MoreExecutors
import kotlinx.coroutines.Deferred
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.delay
import kotlinx.coroutines.isActive
import kotlinx.coroutines.launch
import kotlinx.coroutines.withTimeoutOrNull
import java.io.File

/**
 * Sevbify's queue and playback, like the Windows app's: a context (playlist, album, radio, search...),
 * "Add to queue" songs that play next, shuffle and repeat, songs you don't have streaming in full (found by
 * the shared core) and podcasts / audiobooks continuing where you stopped.
 */
object Player {
    var current by mutableStateOf<Track?>(null)
    var isPlaying by mutableStateOf(false)
    /** A song is being found / buffered after you picked it: shown as playing (like Spotify), not as paused.
     *  Meanwhile the player service stays in the foreground (PlaybackService.onUpdateNotification): skipping with a
     *  steering wheel or headphones while another app is in front (Maps) must not lose the right to play again. */
    private var loadingState by mutableStateOf(false)
    var loading: Boolean
        get() = loadingState
        set(v) {
            if (loadingState == v) return
            loadingState = v
            if (!v) PlaybackService.refreshForeground()      // nothing more coming: the service may leave the foreground
        }
    val showPlaying: Boolean get() = isPlaying || loading
    var position by mutableLongStateOf(0L)
    var duration by mutableLongStateOf(0L)
    var status by mutableStateOf("")            // "Finding the full song…", "30-second preview", errors
    var diag by mutableStateOf("")              // recent playback events, for Settings ▸ About ▸ Playback status
    var sourceName by mutableStateOf("")

    /** A short rolling log of what the player did (states, errors, why it paused) so a stuck "loads but won't
     *  play" can be read in the app without a computer. Newest at the bottom; last 16 lines kept. */
    fun diagLog(s: String) {
        val stamp = android.text.format.DateFormat.format("HH:mm:ss", System.currentTimeMillis())
        diag = (diag.split("\n").filter { it.isNotBlank() } + "$stamp  $s").takeLast(24).joinToString("\n")
        fileLog("player", s)
    }

    /** A line in the debug log file (Settings → About → Save debug log). Only on this phone. */
    fun fileLog(kind: String, s: String) {
        SevbifyApp.instance.scope.launch { runCatching { Bridge.call("log_private", Library.privateSession); Bridge.call("log_event", kind, s) } }
    }

    private var lastProbe = 0L
    /** What the phone's network is doing towards [host] (at most once every 5 minutes), for the Playback status log. */
    fun probeNetwork(host: String) {
        if (host.isEmpty() || System.currentTimeMillis() - lastProbe < 300_000) return
        lastProbe = System.currentTimeMillis()
        SevbifyApp.instance.scope.launch { diagLog("network to ${host.take(30)}: ${NetProbe.describe(host)}") }
    }

    /** Before a YouTube stream link goes to the player: ask for its first bytes the way the player will. A refused
     *  link (HTTP 4xx) is replaced by a fresh one from the next YouTube client (up to twice) instead of making the
     *  player wait and fail. */
    private suspend fun vetted(t: Track, loc: Triple<String, Map<String, String>?, String>): Triple<String, Map<String, String>?, String>? {
        var cur = loc
        repeat(2) {
            val (uri, headers, _) = cur
            if (!uri.contains("googlevideo.com")) return cur
            val t0 = System.currentTimeMillis()
            val code = NetProbe.check(uri, headers)
            diagLog("link check: ${if (code < 0) "no answer" else "HTTP $code"} (${System.currentTimeMillis() - t0} ms)")
            if (code < 0) probeNetwork(hostOf(uri))
            if (code !in 400..499) return cur
            try { Bridge.call("link_failed", uri) } catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e }
            adStreams.remove(t.itemKey)
            cur = locate(t) ?: return null
        }
        return cur
    }

    private fun stateName(s: Int) = when (s) {
        MediaPlayer.STATE_IDLE -> "IDLE"; MediaPlayer.STATE_BUFFERING -> "BUFFERING"
        MediaPlayer.STATE_READY -> "READY"; MediaPlayer.STATE_ENDED -> "ENDED"; else -> "state$s"
    }

    private fun pwrReason(r: Int) = when (r) {
        MediaPlayer.PLAY_WHEN_READY_CHANGE_REASON_USER_REQUEST -> "user"
        MediaPlayer.PLAY_WHEN_READY_CHANGE_REASON_AUDIO_FOCUS_LOSS -> "AUDIO_FOCUS_LOSS"
        MediaPlayer.PLAY_WHEN_READY_CHANGE_REASON_AUDIO_BECOMING_NOISY -> "becoming_noisy"
        MediaPlayer.PLAY_WHEN_READY_CHANGE_REASON_REMOTE -> "remote"
        MediaPlayer.PLAY_WHEN_READY_CHANGE_REASON_END_OF_MEDIA_ITEM -> "end_of_item"
        else -> "reason$r"
    }

    /** A one-line snapshot of the player right now, shown above the log. */
    fun diagSnapshot(): String {
        val c = controller
        return "connected=${c != null}  playing=${c?.isPlaying}  playWhenReady=${c?.playWhenReady}  " +
               "state=${c?.let { stateName(it.playbackState) }}  out=${com.sevbify.app.ui.AudioOutput.name}"
    }
    var shuffle by mutableStateOf(Library.settings.shuffle)
    var repeat by mutableStateOf(Library.settings.repeat)   // off / all / one
    var noticeFor by mutableStateOf<Track?>(null)           // the one-time streaming notice is waiting
    val context = mutableStateListOf<Track>()               // the songs being played from, in play order
    val userQueue = mutableStateListOf<Track>()             // "Add to queue"
    var index by mutableStateOf(0)

    private var controller: MediaController? = null
    // A play asked for before the player finished connecting (e.g. "Open with Sevbify" cold-starts the app):
    // held here and started as soon as connect() is ready, so the first song is never dropped.
    private var pendingPlay: Triple<Track, List<Track>, String>? = null
    private var original: List<Track> = emptyList()
    private var loadJob: Job? = null
    private var ticker: Job? = null
    private var handledEnd = false
    private var lastResumeSave = 0L
    private var failuresInARow = 0
    private var plainHost = ""                  // host whose https failed, waiting to see if plain http plays
    /** A link that came from outside (an episode from a feed, a chapter, a preview, a link from an imported file) is
     *  never given to the player as it is: the player would follow whatever the site answers, also to a device on
     *  your own network. It is played THROUGH Sevbify's core instead: this returns an address on this phone
     *  (127.0.0.1), and the core fetches the sound with every connection and redirect checked, refusing anything
     *  that is a list of other addresses instead of sound. Throws if the link isn't on the open internet. */
    /** An episode, a chapter or anything else that came through the checked relay is played as ONE plain sound file,
     *  whatever its name ends in: the player picks "a list of other addresses" (HLS, DASH…) by the ending or the
     *  type, and would then fetch the addresses in such a list itself, unchecked. A named type that isn't a list
     *  type switches that off (the sound itself is still recognised from its data). Songs are left as they were. */
    fun plainSound(t: Track, uri: String): String? = PlainSound.typeFor(t.isItem, uri)

    suspend fun checkedStream(link: String): String = Bridge.obj("checked_stream", link).getString("url")

    private fun hostOf(link: String): String = try { Uri.parse(link).host.orEmpty().lowercase() } catch (e: Exception) { "" }
    private var linkRetried = ""                // song/episode whose refused YouTube link was already replaced once
    private var plainHttpFor = ""               // episode whose https:// version failed              // stops skipping when nothing in the queue can play

    fun connect(context: Context) {
        val token = SessionToken(context, ComponentName(context, PlaybackService::class.java))
        val future = MediaController.Builder(context, token).buildAsync()
        future.addListener({
            controller = future.get()
            if (pendingPlay == null && current == null) restoreSession()         // carry on from last time
            pendingPlay?.let { (t, q, s) -> pendingPlay = null; play(t, q, s) }   // a play that was waiting to connect
            controller?.addListener(object : MediaPlayer.Listener {
                override fun onIsPlayingChanged(playing: Boolean) {
                    isPlaying = playing
                    if (playing && ownItemLoaded()) { loading = false; linkRetried = ""; asked = ""; remember(SessionLogic.PLAYING) }
                    else if (!playing && !loading && ownItemLoaded() && current != null) remember(SessionLogic.PAUSED)
                    // The plain-http version of an episode played after its https one failed: remember the host.
                    if (playing && plainHost.isNotEmpty()) {
                        Library.plainHttpHosts.add(plainHost); Library.save(); plainHost = ""
                    }
                    if (playing) { failuresInARow = 0; prefetchNext() }
                    diagLog("isPlaying=$playing")
                }
                override fun onMediaItemTransition(mediaItem: MediaItem?, reason: Int) {
                    if (reason == MediaPlayer.MEDIA_ITEM_TRANSITION_REASON_AUTO && mediaItem != null && mediaItem.mediaId != current?.matchKey)
                        commitAutoAdvance(mediaItem.mediaId)
                }
                override fun onPlayWhenReadyChanged(playWhenReady: Boolean, reason: Int) {
                    diagLog("playWhenReady=$playWhenReady (${pwrReason(reason)})")
                }
                override fun onPlaybackStateChanged(state: Int) {
                    diagLog(stateName(state))
                    if (state == MediaPlayer.STATE_ENDED || (state == MediaPlayer.STATE_READY && ownItemLoaded())) loading = false
                    if (state == MediaPlayer.STATE_READY) {
                        duration = controller?.duration?.takeIf { it > 0 } ?: duration
                        // Once per start: going READY again after a buffering gap must not jump back to the last saved spot.
                        if (!resumeDone) { resumeDone = true; applyResume() }
                    }
                    if (state == MediaPlayer.STATE_ENDED && !handledEnd) {
                        handledEnd = true
                        current?.let { if (it.isItem) { Library.finished.add(it.itemKey); Library.resume.remove(it.itemKey) } }
                        advance(auto = true)
                    }
                }
                override fun onPlayerError(error: androidx.media3.common.PlaybackException) {
                    val http = (error.cause as? androidx.media3.datasource.HttpDataSource.InvalidResponseCodeException)?.responseCode
                    diagLog("ERROR ${error.errorCodeName}${if (http != null) " (HTTP $http)" else ""}: ${error.message?.take(80)}")
                    if (error.errorCode in 2001..2004) hostOf(controller?.currentMediaItem?.localConfiguration?.uri?.toString().orEmpty()).let { probeNetwork(it) }
                    loading = false
                    val t = current
                    // The song waiting behind this one failed to load (the player reports it early): drop it, mark it
                    // so it's loaded the normal way later, and carry on with this song from where it was.
                    val c = controller
                    if (c != null && queuedKey.isNotEmpty() && c.mediaItemCount > 1 && t != null && gaplessRecovered != t.matchKey) {
                        gaplessRecovered = t.matchKey
                        gaplessBad.add(queuedKey)
                        dropQueued()
                        c.prepare(); if (!videoMode) c.play()
                        return
                    }
                    // YouTube refused the link (HTTP 403 and the like): that YouTube client's links don't play. Switch to
                    // the next one and ask for a fresh link, once.
                    val refused = controller?.currentMediaItem?.localConfiguration?.uri?.toString().orEmpty()
                    if (t != null && error.errorCode == androidx.media3.common.PlaybackException.ERROR_CODE_IO_BAD_HTTP_STATUS &&
                        refused.contains("googlevideo.com") && linkRetried != t.matchKey) {
                        linkRetried = t.matchKey
                        diagLog("link refused: asking for a new one")
                        loading = true
                        SevbifyApp.instance.scope.launch {
                            try { Bridge.call("link_failed", refused) } catch (e: Exception) { }
                            adStreams.remove(t.itemKey)
                            if (current === t) start()
                        }
                        return
                    }
                    if (t != null && t.isItem && plainHttpFor != t.itemKey &&
                        t.streamUrl.ifEmpty { t.downloadUrl }.startsWith("http://")) {
                        plainHttpFor = t.itemKey          // the https version didn't work: try the original link
                        plainHost = hostOf(t.streamUrl.ifEmpty { t.downloadUrl })
                        start(); return
                    }
                    status = "Couldn't play this song (${error.errorCodeName}); skipping"
                    advance(auto = false, failed = true)
                }
            })
        }, MoreExecutors.directExecutor())
        ticker?.cancel()
        ticker = SevbifyApp.instance.scope.launch {
            var widgetState = ""
            while (isActive) {
                // The home-screen widget follows the song and play state (only redrawn when they change).
                "${current?.matchKey}|$showPlaying".let { if (it != widgetState) { widgetState = it; PlayerWidget.refresh(SevbifyApp.instance) } }
                if (videoMode) {
                    VideoPlayer.player?.let { v ->
                        position = v.currentPosition.coerceAtLeast(0)
                        if (v.duration > 0) duration = v.duration
                        isPlaying = v.isPlaying
                        if (v.isPlaying && System.currentTimeMillis() - lastResumeSave > 5000) {
                            VideoPlayer.savePosition(); lastResumeSave = System.currentTimeMillis()
                        }
                    }
                    skipSponsor(position)?.let { VideoPlayer.player?.seekTo(it) }
                    delay(500); continue
                }
                controller?.let { c ->
                    val t = current
                    // While the next song is being found, the previous one is still loaded in the player: its
                    // progress must not show under the new title (it looked like the bar jumping), and it must
                    // not carry on playing.
                    val mine = t == null || c.currentMediaItem?.mediaId == t.matchKey
                    if (!mine) {
                        position = restoredAt?.takeIf { it.first == t?.matchKey }?.second ?: 0   // last time's song: where it was
                        if (c.isPlaying && loadJob?.isActive == true) c.pause()
                    } else {
                        val p = c.currentPosition.coerceAtLeast(0)
                        // Just after you moved the bar, keep showing where you moved it to until the player has
                        // caught up (otherwise the bar jumps back for a moment, then forward).
                        position = if (System.currentTimeMillis() - lastSeekAt < 1200 && kotlin.math.abs(p - lastSeekTo) > 2000) lastSeekTo else p
                        if (c.isPlaying) skipSponsor(position)?.let { c.seekTo(it); position = it }
                        if (c.isPlaying && System.currentTimeMillis() - lastRemembered > 10_000) remember(SessionLogic.PLAYING)
                        // The real length, once known (before that the length from the search result is used).
                        if (c.duration > 0 && c.playbackState == MediaPlayer.STATE_READY) duration = c.duration
                        // Sleep timer, and fading between songs (Settings → Playback → Fade between songs).
                        sleepAt?.let { at -> if (System.currentTimeMillis() >= at) { sleepAt = null; c.pause()
                            status = "☾ Sleep timer: music stopped" } }
                        val fade = Library.settings.fadeSeconds * 1000L
                        if (fade > 0 && t != null && !t.isItem && duration > fade * 3) {
                            val left = duration - position
                            c.volume = when {
                                position < fade -> (position.toFloat() / fade).coerceIn(0.05f, 1f)
                                left < fade -> (left.toFloat() / fade).coerceIn(0f, 1f)
                                else -> 1f
                            }
                        } else if (c.volume != 1f) c.volume = 1f
                        if (t != null && t.isItem && c.isPlaying && !Library.privateSession &&
                            System.currentTimeMillis() - lastResumeSave > 5000) {
                            Library.resume[t.itemKey] = position
                            lastResumeSave = System.currentTimeMillis()
                            Library.save()
                        }
                    }
                }
                delay(250)
            }
        }
    }

    // --- carrying on after the app was left or closed ------------------------------------------------------
    /** The song you chose that hasn't started yet (its matchKey); "" once it plays or you stop it. */
    private var asked = ""
    /** Sevbify is on screen (set by the main window). A song that can't be found while it isn't waits for you. */
    var appVisible = true
    private var restoredAt: Pair<String, Long>? = null      // the restored song starts from where it was
    private var lastRemembered = 0L

    private fun remember(state: String) {
        if (context.isEmpty() || current == null) return
        lastRemembered = System.currentTimeMillis()
        Session.save(state, sourceName, context.toList(), index, if (state == SessionLogic.FINDING) 0 else position)
    }

    /** The app opened: a song still being found a moment ago is found and played; otherwise the song you were on is
     *  shown again, paused, with its queue (press play to carry on from where it was). */
    private fun restoreSession() {
        val saved = Session.load() ?: return
        val what = SessionLogic.onOpen(saved.state, saved.savedAt, System.currentTimeMillis(), saved.tracks.size)
        if (what == "none") return
        original = saved.tracks
        sourceName = saved.source
        context.clear(); context.addAll(saved.tracks)
        index = saved.index
        val t = saved.tracks[saved.index]
        diagLog("session: $what '${t.title}' (${saved.state}, ${saved.tracks.size} songs)")
        if (what == "continue") { start(); return }
        current = t
        position = SessionLogic.startAt(saved.positionMs, t.durationMs); duration = t.durationMs
        if (position > 0) restoredAt = t.matchKey to position
    }

    /** Sevbify is on screen again: if the song you chose was never found (the phone stopped the search while Sevbify
     *  was away, or the connection was cut), find it now. */
    fun cameBack() {
        appVisible = true
        if (SessionLogic.retryOnReturn(asked, current?.matchKey.orEmpty(), loadJob?.isActive == true, isPlaying)) {
            diagLog("back in the app: finding '${current?.title}' again")
            start()
        }
    }

    // --- choosing what plays ---------------------------------------------------------------------------------
    fun play(track: Track, queue: List<Track> = listOf(track), source: String = "", keepCurrent: Boolean = false) {
        if (controller == null) { pendingPlay = Triple(track, queue, source); return }  // not connected yet: start on connect
        failuresInARow = 0
        original = queue
        sourceName = source
        // Podcast episodes and audiobook chapters always play in order (like Spotify), even with shuffle on.
        val order = if (shuffle && !queue.all { it.isItem }) listOf(track) + queue.filter { it !== track }.shuffled() else queue
        context.clear(); context.addAll(order)
        index = order.indexOfFirst { it === track }.coerceAtLeast(0)
        // Song radio of the song that's playing right now: carry on from where it is (no restart, no reload),
        // only the queue after it changes.
        val c = controller
        if (keepCurrent && c != null && current?.matchKey == track.matchKey &&
            c.currentMediaItem?.mediaId == track.matchKey && c.playbackState != MediaPlayer.STATE_ENDED) {
            if (!c.isPlaying) c.play()
            return
        }
        start()
    }

    fun playAll(queue: List<Track>, source: String, shuffled: Boolean = false) {
        if (queue.isEmpty()) return
        if (shuffled && !shuffle) toggleShuffle()
        play(if (shuffled) queue.random() else queue.first(), queue, source)
    }

    fun addToQueue(t: Track) { userQueue.add(t); upcomingChanged() }

    /** Preview → Play full song: this song now (in full); the one you were playing stays as the song before it. */
    fun playFullNow(t: Track) {
        if (current == null || controller == null) { play(t); return }
        userQueue.add(0, t); upcomingChanged(); advance(auto = false)
    }

    fun removeFromQueue(i: Int) { if (i in userQueue.indices) { userQueue.removeAt(i); upcomingChanged() } }

    fun playPause() {
        if (videoMode) { VideoPlayer.player?.let { if (it.isPlaying) it.pause() else it.play() }; return }
        val c = controller ?: return
        val cur = current
        if (cur == null && context.isNotEmpty()) { start(); return }
        // Pause pressed while the song is still being found: stop looking (the old song must not start again).
        if (loading) { loadJob?.cancel(); loading = false; status = ""; asked = ""; remember(SessionLogic.PAUSED); return }
        // Its sound isn't loaded (it was stopped while being found): find it again.
        if (cur != null && c.currentMediaItem?.mediaId != cur.matchKey) { start(); return }
        if (c.isPlaying) c.pause() else c.play()
    }

    /** The player holds the song you picked (not the one before it, which stays loaded while the new one is found). */
    private fun ownItemLoaded(): Boolean = controller?.currentMediaItem?.mediaId == current?.matchKey

    // --- SponsorBlock: skip the ad reads in YouTube episodes (Settings; only a 4-character hash is sent) --------
    private var sponsor: Pair<String, List<LongArray>> = "" to emptyList()
    private var skipped = mutableSetOf<Long>()

    /** The YouTube page whose sponsor segments apply: only a YouTube show's own episodes. A podcast's ad-free
     *  YouTube version keeps the hosts' own sponsor reads (only the ads networks stitch into feeds are gone). */
    private fun sponsorPageFor(t: Track): String =
        if (t.source == "youtube") t.pageUrl else ""

    private fun loadSponsor(t: Track) {
        sponsor = t.itemKey to emptyList(); skipped.clear()
        if (!Library.settings.skipSponsors) return
        val page = sponsorPageFor(t)
        if (page.isEmpty()) return
        Library.sponsorCache[t.itemKey]?.let { cached ->
            try {
                val a = org.json.JSONArray(cached)
                sponsor = t.itemKey to (0 until a.length()).map { i -> a.getJSONArray(i).let { s -> longArrayOf(s.getLong(0), s.getLong(1)) } }
                return                                   // known already (also works offline, for downloads)
            } catch (e: Exception) { /* unreadable: fetch again */ }
        }
        if (!Library.settings.online) return
        SevbifyApp.instance.scope.launch {
            try {
                val a = Bridge.arr("sponsor_segments", page)
                val segs = (0 until a.length()).map { i -> a.getJSONArray(i).let { s -> longArrayOf(s.getLong(0), s.getLong(1)) } }
                if (t.source != "youtube") { Library.sponsorCache[t.itemKey] = a.toString(); Library.save() }
                if (current?.itemKey == t.itemKey) sponsor = t.itemKey to segs
            } catch (e: Exception) {
                if (e is kotlinx.coroutines.CancellationException) throw e
            }
        }
    }

    /** Where to jump to when the episode is inside a sponsor segment (each one is skipped once). */
    private fun skipSponsor(at: Long): Long? {
        val t = current ?: return null
        if (sponsor.first != t.itemKey) return null
        val seg = sponsor.second.firstOrNull { at >= it[0] && at < it[1] - 500 && it[0] !in skipped } ?: return null
        skipped.add(seg[0])
        status = "Skipped a sponsor segment"
        return seg[1]
    }

    private var lastSeekAt = 0L
    private var lastSeekTo = 0L

    fun seekTo(ms: Long) {
        lastSeekAt = System.currentTimeMillis(); lastSeekTo = ms
        position = ms                                   // the bar moves at once, not after the next refresh
        if (videoMode) VideoPlayer.player?.seekTo(ms) else controller?.seekTo(ms)
    }

    fun pause() { loadJob?.cancel(); loading = false; asked = ""; controller?.pause(); remember(SessionLogic.PAUSED) }

    // --- video podcasts: the same episode as a video (Now playing's Audio / Video switch) -------------------
    /** The episode playing now is being watched (the video player has it). */
    val videoMode: Boolean get() = current?.let { VideoPlayer.track?.itemKey == it.itemKey } == true && VideoPlayer.player != null

    fun canWatch(t: Track?) = t != null && ((t.source == "youtube" && t.pageUrl.isNotEmpty()) || t.source == "podcast")

    /** Episode → its YouTube video, found once per episode (ordinary podcasts have no video of their own). */
    private val episodeVideo = HashMap<String, String>()
    private val noVideo = HashSet<String>()                       // looked for, none (this session)
    private val lookups = HashMap<String, Deferred<String>>()       // lookups in flight (they carry on if you stop waiting)
    private val adStreams = HashMap<String, org.json.JSONObject>()  // the next episode's audio link, found ahead of time

    private fun lookupPage(t: Track): Deferred<String> = lookups.getOrPut(t.itemKey) {
        SevbifyApp.instance.scope.async {
            try {
                val t0 = System.currentTimeMillis()
                val r = Bridge.obj("youtube_episode_for", t.artist, t.title, t.durationMs, Library.showChannels[t.artist]?.substringBefore('\n').orEmpty())
                diagLog("video lookup (${(System.currentTimeMillis() - t0) / 1000} s): ${r.optString("note")}")
                val url = r.optString("url")
                if (url.isEmpty()) {
                    lastVideoNote = r.optString("note"); noVideo.add(t.itemKey)
                    Library.adFreeMiss[t.artist] = (Library.adFreeMiss[t.artist] ?: 0) + 1; Library.save()
                } else {
                    episodeVideo[t.itemKey] = url
                    val ch = r.optString("channel_url")
                    if (ch.isNotEmpty() && Library.showChannels[t.artist]?.substringBefore('\n') != ch) {
                        Library.showChannels[t.artist] = ch + "\n" + r.optString("channel"); Library.save()
                    }
                    if (Library.adFreeMiss.remove(t.artist) != null) Library.save()
                }
                url
            } catch (e: Exception) {
                if (e is kotlinx.coroutines.CancellationException) throw e
                diagLog("video lookup failed: ${e.message?.take(80)}")
                lastVideoNote = e.message.orEmpty().take(80)
                lookups.remove(t.itemKey)                             // a network problem: allow trying again
                ""
            }
        }
    }

    /** The YouTube video of a podcast episode ("" if there is none, or it took longer than [waitMs]; the search
     *  carries on in the background, so asking again is quick). Found once per episode. */
    suspend fun episodePage(t: Track, waitMs: Long = 12_000): String {
        episodeVideo[t.itemKey]?.let { return it }
        Library.adFree[t.itemKey]?.let { episodeVideo[t.itemKey] = it; return it }
        if (t.itemKey in noVideo) return ""
        return withTimeoutOrNull(waitMs) { lookupPage(t).await() }.orEmpty()
    }

    /** Ad-free podcasts: allowed for this episode? (Not when it was already started from the feed: the two
     *  recordings differ by the ads, so your place would be wrong.) */
    fun adFreeAllowed(t: Track): Boolean {
        val s = Library.settings
        return t.source == "podcast" && s.adFreePodcasts && s.online && s.onlineNoticeAccepted &&
            t.itemKey !in adFreeStalled &&
            !((Library.resume[t.itemKey] ?: 0L) > 30_000 && t.itemKey !in Library.adFree) &&
            (Library.adFreeMiss[t.artist] ?: 0) < 3          // this show has had no YouTube version 3 times: don't keep waiting
    }

    private val adFreeStalled = java.util.Collections.synchronizedSet(mutableSetOf<String>())   // this session only

    /** Watching rather than listening: kept for the next episode (Next, or when one finishes), like YouTube. */
    var preferVideo by mutableStateOf(false)
    var findingVideo by mutableStateOf(false)
    private var lastVideoNote = ""

    /** Switch from listening to watching, at the same point. */
    fun switchToVideo(context: Context, at: Long? = position, auto: Boolean = false) {
        val t = current ?: return
        if (!canWatch(t)) return
        if (!auto) preferVideo = true
        SevbifyApp.instance.scope.launch {
            var watch = t
            if (t.source != "youtube") {
                val page = episodeVideo[t.itemKey] ?: Library.adFree[t.itemKey] ?: run {
                    findingVideo = true
                    status = "Looking for this episode's video…"
                    try { episodePage(t, 30_000) } finally { findingVideo = false }
                }
                if (page.isEmpty()) {
                    status = "Couldn't find a video of this episode on YouTube" +
                        (if (lastVideoNote.isNotEmpty()) " ($lastVideoNote)" else "")
                    if (auto && current?.itemKey == t.itemKey) startAudio(t)        // no video for this one: just listen
                    else if (!auto) preferVideo = false
                    return@launch
                }
                status = ""
                episodeVideo[t.itemKey] = page
                watch = t.copy(pageUrl = page)
            }
            controller?.pause()
            val t0 = System.currentTimeMillis()
            VideoPlayer.load(context, watch, Library.settings.videoQuality, at?.takeIf { it > 0 })
            diagLog("video link (${(System.currentTimeMillis() - t0) / 1000} s)" +
                    (if (VideoPlayer.error.isNotEmpty()) ": ${VideoPlayer.error.take(80)}" else ""))
            if (VideoPlayer.error.isNotEmpty() && auto && current?.itemKey == t.itemKey) startAudio(t)
        }
    }

    /** Switch from watching back to listening, at the same point. */
    fun switchToAudio() {
        preferVideo = false
        val t = current ?: return
        val at = VideoPlayer.position()
        VideoPlayer.stop()
        if (at > 0) Library.resume[t.itemKey] = at
        val c = controller ?: return
        if (c.mediaItemCount > 0 && c.currentMediaItem?.mediaId == t.matchKey) {
            // The listening player was only paused: carry on from where the video got to. (prepare() first: after
            // a long time paused its connection may have been dropped.)
            if (c.playbackState == MediaPlayer.STATE_IDLE) c.prepare()
            c.seekTo(at); c.play()
            // If the old connection is slow or dead (it was paused a while), load the episode afresh from here.
            SevbifyApp.instance.scope.launch {
                delay(5000)
                val c2 = controller
                if (!preferVideo && !videoMode && current?.itemKey == t.itemKey && c2 != null && c2.playWhenReady &&
                    !c2.isPlaying && c2.playbackState != MediaPlayer.STATE_ENDED) {
                    diagLog("audio didn't resume in 5 s: loading it again")
                    Library.resume[t.itemKey] = at
                    start()
                }
            }
        } else start()
    }

    fun next() {
        radioSkipFeedback()
        advance(auto = false)
    }

    /** Skipping a radio song in its first 30 s: less of that artist for the rest of this radio, like Spotify.
     *  Kept in memory only (nothing saved or sent). Same rule as PlayQueue.drop_upcoming_by_artist on Windows. */
    private fun radioSkipFeedback() {
        val t = current ?: return
        if (!sourceName.endsWith(" Radio") || userQueue.isNotEmpty() || t.isItem || index == 0) return
        if (position >= 30_000) return
        val artist = t.artist.trim().lowercase()
        if (artist.isEmpty()) return
        val rest = context.drop(index + 1)
        val kept = rest.filter { it.artist.trim().lowercase() != artist }
        if (kept.size == rest.size || kept.size < 5) return
        val removed = rest.filter { it.artist.trim().lowercase() == artist }.toSet()
        val head = context.take(index + 1)
        context.clear(); context.addAll(head + kept)
        original = original.filterNot { it in removed }
        upcomingChanged()
        status = "Got it: less ${t.artist} on this radio"
    }

    fun previous() {
        val c = controller ?: return
        if (c.currentPosition > 3000 || index == 0) { c.seekTo(0); return }
        index -= 1
        start()
    }

    fun jumpTo(position: Int) {
        if (position in context.indices) { index = position; start() }
    }

    /** Smart Shuffle, like Spotify's: shuffle → smart shuffle → off. Smart adds a recommended song after every few
     *  of yours (song radio from a few of them); turning it off takes them out again. */
    var smartShuffle by mutableStateOf(false)
        private set
    private val smartSongs: MutableSet<Track> = java.util.Collections.newSetFromMap(java.util.IdentityHashMap())

    private fun addSmartSongs() {
        val mine = context.filter { it !in smartSongs && !it.isItem }
        if (mine.isEmpty()) return
        SevbifyApp.instance.scope.launch {
            val json = org.json.JSONArray().also { a -> mine.forEach { a.put(it.toJson()) } }
            val recs = try { Bridge.tracks("recommend", json.toString(), 20).filter { Library.settings.explicitOk || !it.explicit } }
                       catch (e: Exception) { emptyList() }
            if (!smartShuffle || recs.isEmpty()) return@launch
            val head = context.take(index + 1)
            val rest = context.drop(index + 1)
            val out = ArrayList<Track>(rest.size + recs.size)
            var r = 0
            rest.forEachIndexed { i, t ->
                out.add(t)
                if (i % 3 == 2 && r < recs.size) { smartSongs.add(recs[r]); out.add(recs[r++]) }
            }
            while (r < recs.size && out.size < 3) { smartSongs.add(recs[r]); out.add(recs[r++]) }
            context.clear(); context.addAll(head + out)
            upcomingChanged()
        }
    }

    private fun removeSmartSongs() {
        val cur = current
        context.removeAll { it in smartSongs && it !== cur }
        index = context.indexOfFirst { it === cur }.coerceAtLeast(0)
        smartSongs.clear()
    }

    fun toggleShuffle() {
        if (shuffle && !smartShuffle && Library.settings.online && !context.all { it.isItem }) {
            smartShuffle = true
            com.sevbify.app.ui.Nav.say("Smart Shuffle: recommendations mixed in")
            addSmartSongs()
            return
        }
        if (smartShuffle) { smartShuffle = false; removeSmartSongs() }
        shuffle = !shuffle
        val cur = current
        if (shuffle && !context.all { it.isItem }) {
            val rest = context.drop(index + 1).shuffled()
            val head = context.take(index + 1)
            context.clear(); context.addAll(head + rest)
        } else if (original.isNotEmpty()) {
            context.clear(); context.addAll(original)
            index = original.indexOfFirst { it === cur }.coerceAtLeast(0)
        }
        Library.settings.shuffle = shuffle; Library.save()
        upcomingChanged()
    }

    fun cycleRepeat() {
        repeat = when (repeat) { "off" -> "all"; "all" -> "one"; else -> "off" }
        Library.settings.repeat = repeat; Library.save()
        upcomingChanged()
    }

    // --- Sleep timer (Now playing → ⋮ → Sleep timer) and speed for podcasts and audiobooks -------------------
    var sleepAt by androidx.compose.runtime.mutableStateOf<Long?>(null)      // stop at this time
    var sleepAtEnd by androidx.compose.runtime.mutableStateOf(false)         // stop when this song/episode ends
    var speed by androidx.compose.runtime.mutableStateOf(1f)

    fun setSleep(minutes: Int?) {
        sleepAtEnd = minutes == -1
        sleepAt = if (minutes != null && minutes > 0) System.currentTimeMillis() + minutes * 60_000L else null
        status = when {
            minutes == null -> "Sleep timer off"
            minutes == -1 -> "☾ Music stops at the end of this ${if (current?.isItem == true) "episode" else "song"}"
            else -> "☾ Music stops in $minutes minutes"
        }
    }

    /** Podcasts and audiobooks only (songs always play at normal speed, like Spotify). */
    fun changeSpeed(s: Float) {
        speed = s.coerceIn(0.5f, 3f)
        controller?.setPlaybackSpeed(if (current?.isItem == true) speed else 1f)
    }

    private fun advance(auto: Boolean, failed: Boolean = false) {
        if (auto && !failed && sleepAtEnd) {
            sleepAtEnd = false
            controller?.pause(); loading = false
            status = "☾ Sleep timer: music stopped"
            return
        }
        if (failed) {
            failuresInARow++
            // Stop after a few failures in a row instead of racing through the whole queue (which looks like
            // the player "spazzing out"). A short run of failures means a bad connection or the song finder
            // is down, not one unplayable track, so skipping further won't help.
            if (failuresInARow >= maxOf(1, minOf(4, context.size + userQueue.size))) {
                controller?.pause(); loading = false
                status = if (Library.settings.online) "Couldn't play these right now — check your connection, or update yt-dlp in Settings" else
                    "You're offline and none of these songs are downloaded"
                return
            }
        } else failuresInARow = 0
        if (auto && repeat == "one" && !failed) { start(); return }
        if (userQueue.isNotEmpty()) {
            val t = userQueue.removeAt(0)
            context.add(index + 1, t)
            index += 1
            start(); return
        }
        // Hidden songs and artists (Hidden.kt) are skipped when the music moves on by itself or with Next.
        var next = index + 1
        while (next < context.size && Hidden.isHidden(context[next])) next++
        if (next < context.size) { index = next; start(); return }
        if (context.isNotEmpty() && (repeat == "all" || (!auto && !failed))) {
            val first = context.indexOfFirst { !Hidden.isHidden(it) }
            if (first >= 0) { index = first; start(); return }
        }
        val last = current
        if (auto && Library.settings.autoplay && Library.settings.online && last != null && !last.isItem) {
            startRadio(last, autoplay = true)                  // keep playing similar songs, like Spotify
        } else {
            controller?.pause(); loading = false
        }
    }

    fun startRadio(seed: Track, autoplay: Boolean = false) {
        if (autoplay) status = "Starting ${seed.title} Radio…"
        else com.sevbify.app.ui.Nav.say("Opening ${seed.title} Radio…")
        SevbifyApp.instance.scope.launch {
            try {
                val songs = Bridge.tracks("radio", seed.artist, seed.title, if (autoplay) 50 else 100)
                    .filter { (Library.settings.explicitOk || !it.explicit) && !Hidden.isHidden(it) }
                if (songs.isEmpty()) { status = "No radio for this song"; return@launch }
                val list = if (autoplay) songs else listOf(seed) + songs
                if (autoplay) {
                    play(list.first(), list, "${seed.title} Radio")
                    status = ""
                } else {
                    // Like Spotify: just open the radio's page. Nothing starts playing and your queue is left
                    // alone (press Play there to listen).
                    status = ""
                    com.sevbify.app.ui.Nav.nowPlayingOpen = false
                    com.sevbify.app.ui.Nav.go(com.sevbify.app.ui.Screen.Collection("Radio", "${seed.title} Radio", list, seed.art))
                }
            } catch (e: Exception) {
                if (e is kotlinx.coroutines.CancellationException) throw e   // replaced by a newer request: not an error
                status = "Radio needs the internet (${e.message})"
            }
        }
    }

    // --- getting a song to play --------------------------------------------------------------------------------
    private var resumeDone = false
    private var lastStartKey = ""
    private var lastStartAt = 0L

    private fun start() {
        val t = context.getOrNull(index) ?: return
        // The same song asked for twice within a moment (a double tap, or two screens both asking): once is enough.
        val now = System.currentTimeMillis()
        val c0 = controller
        if (t.matchKey == lastStartKey && now - lastStartAt < 1500 && c0 != null &&
            c0.currentMediaItem?.mediaId == t.matchKey && c0.playbackState != MediaPlayer.STATE_ENDED) return
        lastStartKey = t.matchKey; lastStartAt = now
        if (VideoPlayer.track != null && VideoPlayer.track?.itemKey != t.itemKey) VideoPlayer.stop()
        // Like Spotify: the old sound stops the moment you pick something else, not after the new song is found.
        if (c0 != null && c0.currentMediaItem?.mediaId != t.matchKey) c0.pause()
        current = t
        asked = t.matchKey
        if (restoredAt?.first != t.matchKey) restoredAt = null
        fileLog("play", "${t.artist} - ${t.title} (${t.source.ifEmpty { "file" }})")
        SevbifyApp.instance.scope.launch { kotlinx.coroutines.delay(5000); SmartDownloads.check(SevbifyApp.instance) }
        CanvasLoop.songChanged(t)
        controller?.setPlaybackSpeed(if (t.isItem) speed else 1f)
        handledEnd = false
        resumeDone = false
        position = 0; duration = t.durationMs
        loadSponsor(t)
        preloadCovers()
        Library.played(t)
        loadJob?.cancel()
        warmJob?.cancel()                       // you chose something: stop looking up the others
        prefetchJob?.cancel(); queuedKey = ""
        prefetchNext()                          // the songs around it, straight away (so skipping quickly is quick too)
        loading = false
        remember(SessionLogic.FINDING)
        // Watching? Keep watching: the next episode opens as video too (listening if it has no video).
        if (preferVideo && canWatch(t) && Library.settings.online) {
            asked = ""                          // the video player takes it from here
            controller?.pause()
            switchToVideo(SevbifyApp.instance, at = null, auto = true)
            return
        }
        startAudio(t)
    }

    /** Find where to play this song/episode from and start it in the (audio) player. */
    private fun startAudio(t: Track) {
        loadJob?.cancel()
        loading = true
        loadJob = SevbifyApp.instance.scope.launch {
            try {
                val (uri, headers, note) = locate(t)?.let { vetted(t, it) } ?: run { loading = false; return@launch }
                // Once playing, the line under the slider only says something worth knowing (a 30-second clip in
                // preview mode); "Full song · YouTube · not downloaded" was left over from before previews had their own player.
                status = if (note.startsWith("Full song")) "" else note
                PlaybackService.headers.clear()             // only the playing song's link needs them
                headers?.let { PlaybackService.headers[uri] = it }
                val meta = MediaMetadata.Builder().setTitle(t.title).setArtist(t.artist).setAlbumTitle(t.album)
                    .setArtworkUri(t.art.takeIf { it.isNotEmpty() }?.let { Uri.parse(it) }).setExtras(Bundle()).build()
                val item = MediaItem.Builder().setUri(uri).setMimeType(plainSound(t, uri)).setMediaId(t.matchKey).setMediaMetadata(meta).build()
                diagLog("play '${t.title}' via ${uri.substringBefore(':')}://${hostOf(uri)} (controller=${controller != null})")
                controller?.run {
                    setMediaItem(item); prepare()
                    if (!videoMode) { playWhenReady = true; play() }   // being watched: the sound comes with the video
                }
                // Ad-free podcast version: if YouTube's copy doesn't really get going (a slow or refused connection), carry
                // on with the podcast's own recording instead of loading forever. Only for this episode, this time.
                if (note.contains("ad-free")) launch {
                    delay(14_000)
                    val c = controller
                    if (current === t && c != null && c.currentMediaItem?.mediaId == t.matchKey && !videoMode &&
                        c.playWhenReady && c.currentPosition < 3_000) {
                        diagLog("ad-free version stalled (${stateName(c.playbackState)}, at ${c.currentPosition} ms): using the feed")
                        adFreeStalled.add(t.itemKey)
                        Library.adFree.remove(t.itemKey)
                        status = "The ad-free version was slow, so this plays the podcast's own recording"
                        start()
                    }
                }
                // If it still hasn't started a while later, say why in the Playback status log (state, how much is loaded).
                launch {
                    delay(10_000)
                    val c = controller
                    if (current === t && c != null && c.currentMediaItem?.mediaId == t.matchKey && !c.isPlaying && !videoMode)
                        diagLog("not started after 10 s: ${stateName(c.playbackState)}, loaded ${c.bufferedPosition} ms, " +
                                "playWhenReady=${c.playWhenReady}, cache=${if (Library.settings.audioCache) "on" else "off"}")
                }
            } catch (e: Exception) {
                if (e is kotlinx.coroutines.CancellationException) throw e   // replaced by a newer request: not an error
                loading = false
                // Not found while Sevbify was away (phones cut a hidden app's connection): it is found again when
                // you are back. Not found while you were looking at it: it really can't be found, so that's that.
                if (appVisible || asked != t.matchKey) { asked = ""; status = "⚠ ${t.title}: ${e.message}" }
                else { status = "Will carry on when you're back in Sevbify"; diagLog("not found while away: ${e.message?.take(120)}") }
            }
        }
    }

    private var prefetchJob: Job? = null
    private var warmJob: Job? = null

    /** Can this song be looked up online ahead of time (a streamed song, not one you have or your own server's)? */
    private fun streamable(t: Track): Boolean {
        val s = Library.settings
        return !t.isItem && !t.isLocal && Library.localFor(t) == null && t.source != "jellyfin" && t.source != "webdav" &&
            s.online && s.streamFull && s.onlineNoticeAccepted
    }

    private suspend fun resolveQuietly(t: Track): org.json.JSONObject? =
        try { Bridge.obj("resolve", t.artist, t.title, t.durationMs, if (t.source == "soundcloud") t.pageUrl else "") }
        catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e; null }

    // --- gapless: the next song is handed to the player while this one plays, so there's no pause between them ---
    private var queuedKey = ""                  // matchKey of the song waiting behind the current one in the player
    private var gaplessRecovered = ""           // song whose queued neighbour failed to load (retry once, then give up)
    private val gaplessBad = mutableSetOf<String>()

    private fun nextTrack(): Track? = userQueue.firstOrNull() ?: context.getOrNull(index + 1)

    /** Take the waiting song out of the player (the order after this one changed, or it can't be played). */
    private fun dropQueued() {
        val c = controller ?: return
        if (queuedKey.isNotEmpty() && c.mediaItemCount > 1) c.removeMediaItems(1, c.mediaItemCount)
        queuedKey = ""
    }

    /** The songs after this one changed (queue edit, shuffle, repeat): forget the waiting song and look again. */
    fun gaplessChanged() = upcomingChanged()

    private fun upcomingChanged() {
        dropQueued()
        if (isPlaying && ownItemLoaded()) prefetchNext()   // (queueBehind itself checks the setting)
    }

    /** Put [t] behind the current song in the player, if it is still the right next song and the player is still on
     *  this one. Songs only (podcasts keep their own flow), and never with repeat-one. */
    private fun queueBehind(t: Track, uri: String, headers: Map<String, String>?) {
        val c = controller ?: return
        if (!Library.settings.gapless || repeat == "one" || t.isItem || t.matchKey in gaplessBad) return
        if (nextTrack()?.matchKey != t.matchKey || t.matchKey == current?.matchKey) return
        if (!ownItemLoaded() || queuedKey == t.matchKey) return
        if (c.mediaItemCount > 1) dropQueued()                 // a different song was waiting: replace it
        headers?.let { PlaybackService.headers[uri] = it }
        val meta = MediaMetadata.Builder().setTitle(t.title).setArtist(t.artist).setAlbumTitle(t.album)
            .setArtworkUri(t.art.takeIf { it.isNotEmpty() }?.let { Uri.parse(it) }).setExtras(Bundle()).build()
        c.addMediaItem(MediaItem.Builder().setUri(uri).setMimeType(plainSound(t, uri)).setMediaId(t.matchKey).setMediaMetadata(meta).build())
        queuedKey = t.matchKey
        diagLog("next ready: '${t.title}'")
    }

    /** The player moved on to the waiting song by itself: do what [advance] does, without loading anything. */
    private fun commitAutoAdvance(mediaId: String) {
        val expected = nextTrack()
        queuedKey = ""
        if (expected == null || expected.matchKey != mediaId) { advance(auto = true); return }
        failuresInARow = 0
        if (userQueue.isNotEmpty()) { context.add(index + 1, userQueue.removeAt(0)) }
        index += 1
        current = expected
        handledEnd = false; resumeDone = false
        position = 0; duration = expected.durationMs
        status = ""; loading = false
        loadSponsor(expected); preloadCovers(); Library.played(expected)
        diagLog("gapless → '${expected.title}'")
        prefetchNext()
    }

    /** While a streamed song plays, find the next ones' streams in the background (the finder remembers them), so
     *  Next starts at once instead of "Finding the full song…" for several seconds. Three songs ahead for music
     *  (one after the other, so the phone isn't flooded); one episode ahead for podcasts. */
    private fun prefetchNext() {
        prefetchJob?.cancel()
        val ahead = (userQueue.toList() + context.drop(index + 1)).take(3)
        val nxt = ahead.firstOrNull() ?: return
        if (nxt.isItem) {
            // The next podcast episode: find its ad-free version and audio link now, so Next / the end of this one is quick.
            if (!adFreeAllowed(nxt)) return
            prefetchJob = SevbifyApp.instance.scope.launch {
                delay(4000)
                try {
                    val page = episodePage(nxt, 60_000)
                    if (page.isNotEmpty() && nxt.itemKey !in adStreams) adStreams[nxt.itemKey] = Bridge.obj("youtube_stream", page, false)
                } catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e }
            }
            return
        }
        // The three ahead and the one before (for Previous), like the computer and iPhone.
        val todo = (ahead + listOfNotNull(context.getOrNull(index - 1))).filter { streamable(it) }
        val local = Library.localFor(nxt)
        if (todo.isEmpty() && local == null) return
        prefetchJob = SevbifyApp.instance.scope.launch {
            if (local != null) {                                   // your own / downloaded song: nothing to look up
                val uri = if (local.localUri.startsWith("content:")) local.localUri else Uri.fromFile(File(local.localUri)).toString()
                queueBehind(nxt, uri, null)
            }
            delay(300)
            for (t in todo) {
                val r = resolveQuietly(t)
                if (t === nxt && r != null) queueBehind(t, r.getString("url"), headersOf(r))
                delay(150)
            }
        }
    }

    /** A page of songs is open (a genre, a playlist, search results): find the first few songs' streams while you
     *  look, so tapping one starts quickly. Stops as soon as you play something. Only for streamed songs, and only
     *  with the same settings that allow streaming at all. */
    fun warmUp(songs: List<Track>) {
        val todo = songs.filter { streamable(it) }.take(3)
        if (todo.isEmpty()) return
        warmJob?.cancel()
        warmJob = SevbifyApp.instance.scope.launch {
            delay(1200)
            for (t in todo) { resolveQuietly(t); delay(300) }
        }
    }

    /** Fetch the covers of the songs before/after this one now, so Next/Previous show them straight away. */
    private fun preloadCovers() {
        val app = SevbifyApp.instance
        listOf(index - 1, index + 1).mapNotNull { context.getOrNull(it)?.art?.takeIf { a -> a.isNotEmpty() } }.forEach { url ->
            try { app.imageLoader.enqueue(coil.request.ImageRequest.Builder(app).data(url).build()) } catch (_: Exception) {}
        }
    }

    /** (uri, headers, note) for a song: your file first, then the full stream (never the 30-second preview). */
    private suspend fun locate(t: Track): Triple<String, Map<String, String>?, String>? {
        if (t.isItem) {
            Library.offline[t.itemKey]?.let { if (File(it).exists()) return Triple(Uri.fromFile(File(it)).toString(), null, "Downloaded") }
            requireOnline(t) ?: return null
            if (t.source == "youtube") {
                status = "Finding the audio…"
                val s = Bridge.obj("youtube_stream", t.pageUrl, false)
                return Triple(s.getString("url"), headersOf(s), "Video podcast · audio")
            }
            if (adFreeAllowed(t)) {
                status = "Finding the ad-free version…"
                val page = episodePage(t, 8_000)
                if (page.isNotEmpty()) {
                    try {
                        val t0 = System.currentTimeMillis()
                        val s = adStreams.remove(t.itemKey) ?: Bridge.obj("youtube_stream", page, false)
                        diagLog("ad-free audio link (${(System.currentTimeMillis() - t0) / 1000} s)")
                        Library.adFree[t.itemKey] = page; Library.save()
                        loadSponsor(t)
                        return Triple(s.getString("url"), headersOf(s), "Podcast · ad-free (YouTube version)")
                    } catch (e: Exception) {
                        if (e is kotlinx.coroutines.CancellationException) throw e
                        diagLog("ad-free audio failed, using the feed: ${e.message?.take(80)}")
                    }
                }
            }
            val link = t.streamUrl.ifEmpty { t.downloadUrl }
            // Ask for the secure (https) version of old http:// episode links first; plain http only if that fails.
            // (A host that only worked over http before, and that we've already seen fail over https, goes straight to http.)
            val url = if (link.startsWith("http://") && plainHttpFor != t.itemKey && hostOf(link) !in Library.plainHttpHosts)
                "https://" + link.removePrefix("http://") else link
            // (see checkedStream below)
            return Triple(checkedStream(url), null, if (t.source == "audiobook") "Audiobook" else "Podcast")
        }
        Library.localFor(t)?.let { local ->
            val uri = if (local.localUri.startsWith("content:")) local.localUri else Uri.fromFile(File(local.localUri)).toString()
            return Triple(uri, null, "")
        }
        requireOnline(t) ?: return null
        if (t.source == "jellyfin" || t.source == "webdav") {
            status = "Connecting to your server…"
            val (url, headers) = MusicServers.playable(t) ?: throw CoreError("its server was removed in Settings")
            return Triple(url, headers, "From your server")
        }
        // Preview mode (Settings → Playback): play the 30-second preview instead of the full song.
        // Your own and downloaded songs already returned above, so this only affects songs you don't have.
        if (!Library.settings.streamFull) {
            status = "Playing 30-second preview…"
            val pv = t.previewUrl.ifEmpty {
                try { (Bridge.call("preview_url", t.artist, t.title) as? String).orEmpty() }
                catch (e: Exception) { if (e is kotlinx.coroutines.CancellationException) throw e; "" }
            }
            if (pv.isNotEmpty()) return Triple(checkedStream(pv), null, "30-second preview")
            // no preview found → fall through to the full song
        }
        // Full song. (A 30-second clip plays in its place only when preview mode is on, handled just above.)
        if (!Library.settings.onlineNoticeAccepted) { noticeFor = t; return null }
        status = "Finding the full song…"
        try {
            val r = Bridge.obj("resolve", t.artist, t.title, t.durationMs, if (t.source == "soundcloud") t.pageUrl else "")
            diagLog("found '${t.title}': ${r.optJSONObject("timings")?.toString() ?: "?"} (seconds)")
            return Triple(r.getString("url"), headersOf(r), "Full song · ${r.optString("source")} · not downloaded")
        } catch (e: CoreError) {
            // The reason (e.g. the website refused this connection) goes in Settings → Playback's status log.
            diagLog("full song not found: ${e.message?.take(300)}")
            throw CoreError("full song not found")
        }
    }

    private fun requireOnline(t: Track): Unit? {
        if (Library.settings.online) return Unit
        status = "You're offline: “${t.title}” isn't downloaded"
        advance(auto = false, failed = true)
        return null
    }

    fun acceptNotice(accepted: Boolean) {
        val t = noticeFor ?: return
        noticeFor = null
        if (accepted) {
            Library.settings.onlineNoticeAccepted = true; Library.save()
            if (current === t) start()
        } else {
            status = "Full songs need the notice accepted: “${t.title}” skipped"
            if (current === t) advance(auto = false, failed = true)
        }
    }

    private fun headersOf(o: org.json.JSONObject): Map<String, String>? = o.optJSONObject("headers")?.let { h ->
        h.keys().asSequence().associateWith { h.getString(it) }
    }

    private fun applyResume() {
        val t = current ?: return
        restoredAt?.let { (key, ms) ->                  // the song from last time: from where it was
            restoredAt = null
            val len = controller?.duration ?: 0
            if (key == t.matchKey && !t.isItem && SessionLogic.startAt(ms, len) > 0) { controller?.seekTo(ms); return }
        }
        if (!t.isItem) return
        val ms = Library.resume[t.itemKey] ?: return
        val len = controller?.duration ?: 0
        if (ms > 5000 && (len <= 0 || ms < len - 15000)) {
            controller?.seekTo(ms)
            status = "Continuing from ${ms / 60000}:${"%02d".format((ms / 1000) % 60)}"
        }
    }

    fun upNext(): List<Track> = userQueue.toList() + context.drop(index + 1)
}
