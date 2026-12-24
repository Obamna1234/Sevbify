package com.sevbify.app

import android.content.Context
import kotlinx.coroutines.launch
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import org.json.JSONArray
import org.json.JSONObject
import java.io.File

/** Settings, like the Windows app's (only the ones that make sense on a phone). */
data class Settings(
    var online: Boolean = true,
    var streamFull: Boolean = true,
    var source: String = "Bandcamp + YouTube",
    var autoplay: Boolean = true,
    var explicitOk: Boolean = true,
    var downloadOnWifiOnly: Boolean = false,
    var musicFolders: MutableList<String> = mutableListOf("Music"),
    var cloudFolders: MutableList<String> = mutableListOf(),   // folders picked in Android's file picker (SD card, cloud apps)
    var onlineNoticeAccepted: Boolean = true,       // no more first-play prompt: full songs from the start
    var shuffle: Boolean = false,
    var repeat: String = "off",
    var lastfmKey: String = "",
    var jamendoId: String = "",                // free Jamendo client ID, only for importing Jamendo playlists
    var libraryView: String = "list",
    var librarySort: String = "recents",
    var songQuality: String = "best",          // core/quality.py: "best" (original) | "small" (data saver)
    var bookQuality: String = "standard",      // audiobooks: "standard" (64 kbps) | "high" (128 kbps)
    var videoQuality: String = "auto",         // video podcasts: "auto" | "360" | "480" | "720" | "1080"
    var autoUpdateYtdlp: Boolean = true,       // keep yt-dlp up to date (official release, checksum-checked)
    var lastYtdlpCheck: Long = 0,
    var lastAppCheck: Long = 0,
    var carTipShown: Boolean = false,          // the Android Auto "Unknown sources" tip was shown once
    var carTipAt: Long = 0,                    // last time it was shown because the phone was in a car                // last daily check for a new Sevbify
    var updateAsked: String = "",              // newest version already offered (asked once per version)
    var lyrics: Boolean = true,                // lyrics under Now playing (from your .lrc files or LRCLIB)
    var showPlaylistOrigin: Boolean = false,
    var skipSponsors: Boolean = true,
    var videoCaptions: Boolean = false,        // show captions in videos that have them (remembered, like YouTube)
    var adFreePodcasts: Boolean = true,        // play a podcast episode's YouTube version (no built-in ads) when there is one
    var gapless: Boolean = false,              // experimental: hand the next song to the player early (no gap between songs)
    var audioCache: Boolean = false,           // experimental: keep up to 256 MB of streamed audio in a private cache
    var profileBackup: Boolean = false,        // keep "Sevbify profile.sevbify" in Download/Sevbify (survives uninstalling)
    var profileBackupUri: String = "",          // SponsorBlock for YouTube episodes (only a hash prefix is sent)   // coloured border: made in Sevbify / imported from a link / from a file
    var tourSeen: Boolean = false,
    var spotifyFull: Boolean = false,
    var hideNoteSeen: Boolean = false,
    var fadeSeconds: Int = 0,                  // fade out / in between songs (0 = off)
    var canvasOn: Boolean = true,              // Canvas loops from official music videos (CanvasLoop.kt)
    var canvasCacheMb: Int = 200,
    var canvasKeepDownloads: Boolean = true,         // the "undo in Settings" note after the first Hide song
    var eqOn: Boolean = false,                 // equaliser (Eq.kt)
    var eqPreset: String = "",                 // one of the phone's presets, or "" = Custom (eqBands)
    var eqBands: MutableList<Int> = mutableListOf(),   // millibels per band, Custom
    var levelOn: Boolean = false,              // Volume levelling (Eq.kt)
    var monoOn: Boolean = false,               // Mono audio (MonoAudio in Eq.kt)
    var smartDownloads: Boolean = false,       // SmartDownloads.kt
    var smartDay: String = "",                 // "yyyyMMdd:n" smart downloads today
    var betaUpdates: Boolean = true,           // offer pre-release (beta) updates too; off = only official releases
) {
    fun toJson(): JSONObject = JSONObject().apply {
        put("online", online); put("stream_full", streamFull); put("source", source); put("autoplay", autoplay)
        put("explicit_ok", explicitOk); put("wifi_only", downloadOnWifiOnly)
        put("music_folders", JSONArray(musicFolders)); put("notice", onlineNoticeAccepted)
        put("cloud_folders", JSONArray(cloudFolders))
        put("shuffle", shuffle); put("repeat", repeat); put("lastfm", lastfmKey); put("jamendo_id", jamendoId)
        put("library_view", libraryView); put("library_sort", librarySort)
        put("song_quality", songQuality); put("book_quality", bookQuality); put("video_quality", videoQuality)
        put("auto_update_ytdlp", autoUpdateYtdlp); put("last_ytdlp_check", lastYtdlpCheck); put("lyrics", lyrics)
        put("show_playlist_origin", showPlaylistOrigin); put("skip_sponsors", skipSponsors); put("ad_free_podcasts", adFreePodcasts); put("video_captions", videoCaptions)
        put("gapless", gapless); put("audio_cache", audioCache)
        put("profile_backup", profileBackup); put("profile_backup_uri", profileBackupUri)
        put("last_app_check", lastAppCheck); put("update_asked", updateAsked); put("beta_updates", betaUpdates)
        put("car_tip_shown", carTipShown); put("car_tip_at", carTipAt); put("tour_seen", tourSeen); put("spotify_full", spotifyFull)
        put("hide_note_seen", hideNoteSeen); put("canvas_on", canvasOn); put("fade_seconds", fadeSeconds); put("canvas_cache_mb", canvasCacheMb)
        put("canvas_keep_downloads", canvasKeepDownloads); put("eq_on", eqOn); put("eq_preset", eqPreset); put("eq_bands", JSONArray(eqBands))
        put("level_on", levelOn); put("mono_on", monoOn)
        put("smart_downloads", smartDownloads); put("smart_day", smartDay)
    }

    companion object {
        fun fromJson(o: JSONObject?): Settings {
            val s = Settings()
            if (o == null) return s
            s.online = o.optBoolean("online", true); s.streamFull = true   // always full songs; a song's menu has Preview (30 s)
            s.source = o.optString("source", s.source); s.autoplay = o.optBoolean("autoplay", true)
            s.explicitOk = o.optBoolean("explicit_ok", true); s.downloadOnWifiOnly = o.optBoolean("wifi_only")
            o.optJSONArray("music_folders")?.let { a ->
                s.musicFolders = (0 until a.length()).map { a.getString(it) }.toMutableList()
            }
            o.optJSONArray("cloud_folders")?.let { a ->
                s.cloudFolders = (0 until a.length()).map { a.getString(it) }
                    .filter { it.startsWith("content://") }.toMutableList()
            }
            s.onlineNoticeAccepted = true; s.shuffle = o.optBoolean("shuffle")
            s.repeat = o.optString("repeat", "off"); s.lastfmKey = o.optString("lastfm"); s.jamendoId = o.optString("jamendo_id")
            s.libraryView = o.optString("library_view", "list"); s.librarySort = o.optString("library_sort", "recents")
            s.songQuality = o.optString("song_quality", "best").takeIf { it in listOf("best", "small") } ?: "best"
            s.bookQuality = o.optString("book_quality", "standard").takeIf { it in listOf("standard", "high") } ?: "standard"
            s.videoQuality = o.optString("video_quality", "auto").takeIf { it in listOf("auto", "360", "480", "720", "1080") } ?: "auto"
            s.autoUpdateYtdlp = o.optBoolean("auto_update_ytdlp", true); s.lastYtdlpCheck = o.optLong("last_ytdlp_check")
            s.lyrics = o.optBoolean("lyrics", true)
            s.showPlaylistOrigin = o.optBoolean("show_playlist_origin", false)
            s.skipSponsors = o.optBoolean("skip_sponsors", true)
            s.adFreePodcasts = o.optBoolean("ad_free_podcasts", true)
            s.videoCaptions = o.optBoolean("video_captions", false)
            s.gapless = o.optBoolean("gapless", false)
            s.audioCache = o.optBoolean("audio_cache", false)
            s.profileBackup = o.optBoolean("profile_backup", false); s.profileBackupUri = o.optString("profile_backup_uri")
            s.lastAppCheck = o.optLong("last_app_check"); s.updateAsked = o.optString("update_asked")
            s.betaUpdates = o.optBoolean("beta_updates", true)
            s.carTipShown = o.optBoolean("car_tip_shown"); s.carTipAt = o.optLong("car_tip_at")
            s.tourSeen = o.optBoolean("tour_seen"); s.spotifyFull = o.optBoolean("spotify_full")
            s.hideNoteSeen = o.optBoolean("hide_note_seen"); s.canvasOn = o.optBoolean("canvas_on", true)
            s.fadeSeconds = o.optInt("fade_seconds", 0).coerceIn(0, 12)
            s.canvasCacheMb = o.optInt("canvas_cache_mb", 200).coerceIn(0, 5000)
            s.canvasKeepDownloads = o.optBoolean("canvas_keep_downloads", true); s.eqOn = o.optBoolean("eq_on"); s.eqPreset = o.optString("eq_preset").take(40)
            s.levelOn = o.optBoolean("level_on"); s.monoOn = o.optBoolean("mono_on")
            s.smartDownloads = o.optBoolean("smart_downloads"); s.smartDay = o.optString("smart_day").take(20)
            o.optJSONArray("eq_bands")?.let { a -> s.eqBands = (0 until minOf(a.length(), 32)).map { a.optInt(it).coerceIn(-3000, 3000) }.toMutableList() }
            return s
        }
    }
}

/**
 * Everything Sevbify remembers on the phone: playlists, folders, followed shows, saved books, downloads,
 * where you stopped in episodes, recently played, settings. One JSON file in the app's private folder;
 * nothing leaves the phone.
 */
object Library {
    var coreVersion = ""
    var settings = Settings()
    val playlists = mutableStateListOf<Playlist>()
    val folders = mutableStateListOf<String>()
    val shows = mutableStateListOf<Show>()              // followed podcasts / YouTube channels / saved books
    val recent = mutableStateListOf<Track>()            // recently played (not in a private session)
    val searches = mutableStateListOf<String>()         // Search ▸ Recent searches (newest first)
    val offline = mutableMapOf<String, String>()        // song / episode key -> downloaded file
    /** Podcast episode key -> the YouTube page its audio came from (played or downloaded ad-free). */
    val adFree = mutableMapOf<String, String>()
    /** Episode key -> its sponsor segments as JSON [[start,end],...] (so a downloaded episode skips them offline). */
    val sponsorCache = mutableMapOf<String, String>()
    /** Show -> how many of its episodes in a row had no YouTube version (3 = stop looking for that show). */
    val adFreeMiss = mutableMapOf<String, Int>()
    /** Show -> "<channel link>\n<channel name>": the show's own YouTube channel, learned from an episode's matched video
     *  (so the show page's Watch video button doesn't have to search for it). */
    val showChannels = mutableMapOf<String, String>()
    /** Podcast hosts whose episodes only play over plain http:// (https failed and http then worked): not retried with https. */
    val plainHttpHosts = mutableSetOf<String>()
    val resume = mutableMapOf<String, Long>()           // episode / chapter key -> where you stopped (ms)
    val finished = mutableSetOf<String>()
    /** Your Episodes: episodes saved for later, newest first (like Spotify's). */
    val savedEpisodes = mutableStateListOf<Track>()
    fun isSavedEpisode(t: Track) = t.isItem && savedEpisodes.any { it.itemKey == t.itemKey }
    fun saveEpisode(t: Track, on: Boolean = true) {
        if (!t.isItem) return
        savedEpisodes.removeAll { it.itemKey == t.itemKey }
        if (on) savedEpisodes.add(0, t)
        while (savedEpisodes.size > 500) savedEpisodes.removeAt(savedEpisodes.size - 1)
        changed()
    }
    fun markPlayed(t: Track, played: Boolean) {
        if (!t.isItem) return
        if (played) { finished.add(t.itemKey); resume.remove(t.itemKey) } else finished.remove(t.itemKey)
        changed()
    }
    var localSongs by mutableStateOf<List<Track>>(emptyList())
    /** Covers of your songs by matching key, made once per list (a song from a link shows your copy's cover). */
    private var artIndex: Pair<List<Track>, Map<String, String>> = emptyList<Track>() to emptyMap()
    fun localArtFor(key: String): String {
        val songs = localSongs
        if (artIndex.first !== songs) artIndex = songs to songs.filter { it.localArt.isNotEmpty() }.associate { it.matchKey to it.localArt }
        return artIndex.second[key].orEmpty()
    }
    var privateSession by mutableStateOf(false)
    /** Bumped on every change, so screens that read it redraw. */
    var changes by mutableIntStateOf(0)
        private set

    private lateinit var file: File
    /** Where photos picked as playlist covers are copied: the only folder a dropped cover may be deleted from. */
    var coversDir: File? = null
        private set

    fun load(context: Context) {
        file = File(context.filesDir, "library.json")
        coversDir = File(context.filesDir, "covers")
        val o = try {
            JSONObject(file.readText())
        } catch (e: java.io.FileNotFoundException) {
            JSONObject()                                       // first start
        } catch (e: Exception) {
            if (e is kotlinx.coroutines.CancellationException) throw e   // replaced by a newer request: not an error
            keepDamagedCopy(); JSONObject()
        }
        try {
            read(o)
        } catch (e: Exception) {
            if (e is kotlinx.coroutines.CancellationException) throw e   // replaced by a newer request: not an error
            // Something in the file isn't what this version expects: keep a copy instead of crashing or
            // overwriting it, and start with what could be read.
            keepDamagedCopy()
        }
        changed(save = false)
    }

    private fun keepDamagedCopy() {
        try { file.copyTo(File(file.parentFile, "library.damaged-${System.currentTimeMillis()}.json"), overwrite = false) }
        catch (e: Exception) {}
    }

    private fun read(o: JSONObject) {
        settings = Settings.fromJson(o.optJSONObject("settings"))
        playlists.clear()
        o.optJSONArray("playlists")?.let { a -> for (i in 0 until a.length()) playlists.add(Playlist.fromJson(a.getJSONObject(i))) }
        folders.clear()
        o.optJSONArray("folders")?.let { a -> for (i in 0 until a.length()) folders.add(a.getString(i)) }
        shows.clear()
        o.optJSONArray("shows")?.let { a -> for (i in 0 until a.length()) shows.add(Show(a.getJSONObject(i))) }
        recent.clear()
        o.optJSONArray("recent")?.let { recent.addAll(it.tracks()) }
        searches.clear()
        o.optJSONArray("searches")?.let { a -> for (i in 0 until a.length()) searches.add(a.getString(i)) }
        offline.clear()
        o.optJSONObject("offline")?.let { m -> m.keys().forEach { k -> offline[k] = m.getString(k) } }
        adFree.clear()
        o.optJSONObject("ad_free")?.let { m -> m.keys().forEach { k -> adFree[k] = m.getString(k) } }
        plainHttpHosts.clear()
        o.optJSONArray("plain_http_hosts")?.let { a -> for (i in 0 until a.length()) plainHttpHosts.add(a.getString(i)) }
        showChannels.clear()
        o.optJSONObject("show_channels")?.let { m -> m.keys().forEach { k -> showChannels[k] = m.getString(k) } }
        adFreeMiss.clear()
        o.optJSONObject("ad_free_miss")?.let { m -> m.keys().forEach { k -> adFreeMiss[k] = m.getInt(k) } }
        sponsorCache.clear()
        o.optJSONObject("sponsor_cache")?.let { m -> m.keys().forEach { k -> sponsorCache[k] = m.getString(k) } }
        resume.clear()
        o.optJSONObject("resume")?.let { m -> m.keys().forEach { k -> resume[k] = m.getLong(k) } }
        finished.clear()
        o.optJSONArray("finished")?.let { a -> for (i in 0 until a.length()) finished.add(a.getString(i)) }
        savedEpisodes.clear()
        o.optJSONArray("saved_episodes")?.let { a ->
            for (i in 0 until minOf(a.length(), 500)) a.optJSONObject(i)?.let { runCatching { Track.fromJson(it) }.getOrNull() }
                ?.takeIf { it.isItem }?.let { savedEpisodes.add(it) }
        }
        Hidden.load(o.optJSONObject("hidden"))
        listens.clear()
        o.optJSONArray("listens")?.let { a ->
            for (i in maxOf(0, a.length() - 5000) until a.length()) {
                val r = a.optJSONArray(i) ?: continue
                if (r.length() >= 3) listens.add(Triple(r.optString(0).take(200), r.optString(1).take(300), r.optLong(2)))
            }
        }
    }

    private var saveJob: kotlinx.coroutines.Job? = null

    /** Coalesce rapid saves into one. Serialising the whole library isn't free, and callers like played()
     *  can fire many times a second (e.g. while songs change quickly), so we re-serialise at most once per
     *  short burst instead of on every call — which keeps the UI thread free to draw. */
    fun save() {
        if (!::file.isInitialized) return
        saveJob?.cancel()
        saveJob = SevbifyApp.instance.scope.launch {
            kotlinx.coroutines.delay(350)
            saveNow()
        }
    }

    /** Write immediately (e.g. when the app goes to the background), skipping the debounce. */
    fun flush() { saveJob?.cancel(); saveNow() }

    private fun saveNow() {
        if (!::file.isInitialized) return
        val now = System.currentTimeMillis()
        try { playlists.toList().forEach { it.stampAdded(now) } } catch (_: Exception) { /* a list changing right now: next save */ }
        val o = JSONObject().apply {
            put("version", 1)
            put("settings", settings.toJson())
            put("playlists", JSONArray().also { a -> playlists.forEach { a.put(it.toJson()) } })
            put("folders", JSONArray(folders.toList()))
            put("shows", JSONArray().also { a -> shows.forEach { a.put(it.json) } })
            put("recent", recent.take(50).toJsonArray())
            put("searches", JSONArray(searches.take(30)))
            put("offline", JSONObject(offline as Map<*, *>))
            put("resume", JSONObject(resume as Map<*, *>))
            put("ad_free", JSONObject(adFree as Map<*, *>))
            put("ad_free_miss", JSONObject(adFreeMiss as Map<*, *>))
            put("show_channels", JSONObject(showChannels.entries.toList().takeLast(200).associate { it.key to it.value }))
            put("plain_http_hosts", JSONArray(plainHttpHosts.toList().takeLast(200)))
            put("sponsor_cache", JSONObject(sponsorCache.entries.toList().takeLast(300).associate { it.key to it.value }))
            put("finished", JSONArray(finished.toList().takeLast(2000)))
            put("saved_episodes", JSONArray(savedEpisodes.take(500).map { it.toJson() }))
            put("hidden", Hidden.toJson())
            put("listens", JSONArray(listensJson()))
        }
        val text = o.toString()
        // Written on a background thread (one at a time, in order) so the screen never waits for the disk.
        writer.execute {
            try {
                val tmp = File(file.parentFile, "library.json.tmp")
                tmp.writeText(text)
                if (!tmp.renameTo(file)) { file.writeText(text); tmp.delete() }
            } catch (e: Exception) { /* disk full: the next save tries again */ }
        }
    }

    private val writer = java.util.concurrent.Executors.newSingleThreadExecutor()

    fun changed(save: Boolean = true) {
        changes++
        if (save) save()
    }

    // --- playlists ----------------------------------------------------------------------------------------
    /** Liked Songs, like Spotify's (and the PC's): a playlist kept at the top of Your Library. */
    val liked: Playlist? get() = playlists.firstOrNull { it.origin == "liked" }
    fun isLiked(t: Track): Boolean = liked?.tracks?.any { it.matchKey == t.matchKey } == true
    fun toggleLike(t: Track): Boolean {
        val pl = liked ?: newPlaylist("Liked Songs").also { it.origin = "liked"; it.pinned = true }
        val on = pl.tracks.none { it.matchKey == t.matchKey }
        if (on) pl.tracks.add(0, t) else pl.tracks.removeAll { it.matchKey == t.matchKey }
        changed()
        return on
    }

    fun newPlaylist(name: String? = null, tracks: List<Track> = emptyList()): Playlist {
        var n = playlists.size + 1
        var copy = 1                      // a name you already have: "Sleep (2)", "Sleep (3)" (not the playlist count)
        var base = name?.trim().takeUnless { it.isNullOrEmpty() } ?: "My Playlist #$n"
        while (playlists.any { it.name.equals(base, true) }) {
            n++; copy++
            base = if (name.isNullOrBlank()) "My Playlist #$n" else "${name.trim()} ($copy)"
        }
        val pl = Playlist(name = base, tracks = tracks.toMutableList())
        playlists.add(0, pl)
        changed()
        return pl
    }

    /** A playlist or album read from a link (the bridge's import_take / import_one). Importing the same link again
     *  refreshes the one you have instead of making "Sleep (2)": the link's songs in the link's order, then any
     *  songs you added yourself. Nothing of yours is ever dropped. */
    fun addImported(o: org.json.JSONObject): Playlist {
        val tracks = (o.optJSONArray("tracks") ?: org.json.JSONArray()).tracks()
        val link = o.optString("source_link").takeIf { it.startsWith("https://") && it.length <= 500 } ?: ""
        val origin = o.optString("origin").ifEmpty { "link" }
        val name = o.optString("name").trim().ifEmpty { "Imported playlist" }.take(200)
        // Only the playlist that came from this very link is refreshed. One that merely has the same name is left
        // alone (someone else's "Chill" must never be poured into yours): the new one becomes "Chill (2)".
        val same = playlists.firstOrNull { link.isNotEmpty() && it.sourceLink == link }
        val pl = if (same != null) {
            // The rule (and its tests) live in PlaylistLogic: your entries stay, one for one, and nothing is dropped.
            val merged = PlaylistLogic.mergeImported(same.tracks.toList(), tracks) { it.matchKey }
            same.tracks.clear(); same.tracks.addAll(merged)
            same
        } else newPlaylist(name, tracks)
        o.optString("cover_url").takeIf { it.startsWith("https://") }?.let { if (pl.coverUrl.isEmpty()) pl.coverUrl = it }
        pl.origin = origin
        pl.kind = if (o.optString("kind") == "album") "album" else ""
        pl.sourceLink = link
        changed()
        return pl
    }

    /** The last "Change source link": the playlist and the link it had, so ••• → Undo source link change can put it back
     *  (kept only while the app runs; the songs that came in are never taken out). */
    var sourceUndo by mutableStateOf<Triple<Playlist, String, String>?>(null)   // playlist, old link, old origin

    class SourceChange(val problem: String, val added: Int)

    /** The playlist takes the link of [head] (already read in full: the bridge's import_one) and is refreshed from it
     *  the way "Check for new songs" does, so nothing you had is ever dropped. Anything wrong changes nothing. */
    fun changeSource(pl: Playlist, head: org.json.JSONObject): SourceChange {
        if (playlists.none { it === pl }) return SourceChange("That playlist is gone", 0)
        val link = head.optString("source_link")
        if (!SourceLogic.keepable(link)) return SourceChange("That link can't be kept", 0)
        if ((head.optString("kind") == "album") != (pl.kind == "album")) return SourceChange("That link is a different kind of thing", 0)
        val why = SourceLogic.problem(pl.sourceLink, link, playlists.filter { it !== pl && it.sourceLink.isNotEmpty() }.map { it.sourceLink })
        if (why.isNotEmpty()) return SourceChange(why, 0)
        val old = pl.sourceLink
        val oldOrigin = pl.origin
        val before = pl.tracks.size
        pl.sourceLink = link                                  // addImported now finds this playlist by the new link
        try { addImported(head) } catch (e: Exception) {      // nothing half-done: the old link stays
            pl.sourceLink = old; pl.origin = oldOrigin; changed()
            return SourceChange("Couldn't use that link", 0)
        }
        sourceUndo = Triple(pl, old, oldOrigin)
        return SourceChange("", maxOf(0, pl.tracks.size - before))
    }

    /** Puts the old link back; "" when done, else why not. */
    fun undoSource(): String {
        val (pl, old, oldOrigin) = sourceUndo ?: return ""
        sourceUndo = null
        if (playlists.none { it === pl }) return ""
        if (playlists.any { it !== pl && it.sourceLink == old }) return "Another playlist now comes from the old link, so it was not put back"
        pl.sourceLink = old
        pl.origin = oldOrigin                                 // the badge says the old service again
        changed()
        return ""
    }

    /** A search you stayed on for a moment (not in a private session), like Spotify's Recent searches. */
    fun rememberSearch(q: String) {
        val text = q.trim()
        if (text.length < 2 || privateSession) return
        searches.removeAll { it.equals(text, true) }
        searches.add(0, text)
        while (searches.size > 30) searches.removeAt(searches.size - 1)
        changed()
    }

    fun delete(pl: Playlist) { playlists.remove(pl); changed() }
    fun rename(pl: Playlist, name: String) { if (name.isNotBlank()) { pl.name = name.trim(); changed() } }
    fun add(pl: Playlist, tracks: List<Track>) { pl.tracks.addAll(tracks); changed() }
    fun removeAt(pl: Playlist, rows: Collection<Int>) {
        rows.sortedDescending().forEach { if (it in pl.tracks.indices) pl.tracks.removeAt(it) }
        changed()
    }
    fun move(pl: Playlist, from: Int, to: Int) {
        if (from !in pl.tracks.indices || to !in pl.tracks.indices) return
        pl.tracks.add(to, pl.tracks.removeAt(from)); changed()
    }

    fun createFolder(name: String = "New Folder"): String {
        var n = 2
        var f = name
        while (folders.any { it.equals(f, true) }) f = "$name ${n++}"
        folders.add(f); changed(); return f
    }

    fun renameFolder(old: String, new: String) {
        val name = new.trim()
        if (name.isEmpty() || name == old || folders.any { it.equals(name, true) && it != old }) return
        val i = folders.indexOf(old)
        if (i < 0) return
        folders[i] = name
        playlists.forEach { if (it.folder == old) it.folder = name }
        changed()
    }

    fun deleteFolder(name: String) {
        folders.remove(name)
        playlists.forEach { if (it.folder == name) it.folder = "" }
        changed()
    }

    // --- songs you have / don't have yet --------------------------------------------------------------------
    /** Your own file for a song, if you have it (on the phone or downloaded by Sevbify). */
    fun localFor(t: Track): Track? {
        if (t.isLocal) return t
        offline[t.matchKey]?.let { path ->
            if (path.startsWith("content:") || File(path).exists()) return t.copy(localUri = path)
        }
        return localSongs.firstOrNull { it.matchKey == t.matchKey }
    }

    fun isDownloaded(t: Track) = t.isLocal || localFor(t) != null

    /** Songs waiting to be downloaded: every ⬇ song in your playlists, once each. */
    fun toDownload(): List<Track> {
        val seen = HashSet<String>()
        return playlists.flatMap { it.tracks }.filter { !it.isLocal && !it.isItem && localFor(it) == null && seen.add(it.matchKey) }
    }

    /** What you've played ([artist, title, time]), on this phone only: for Blend (and Wrapped). Last 5000. */
    val listens = mutableListOf<Triple<String, String, Long>>()

    fun listensJson(): String = JSONArray().also { a ->
        listens.forEach { (ar, ti, at) -> a.put(JSONArray().put(ar).put(ti).put(at)) } }.toString()

    fun played(t: Track) {
        if (privateSession) return
        if (!t.isItem) {
            listens.add(Triple(t.artist.take(200), t.title.take(300), System.currentTimeMillis() / 1000))
            while (listens.size > 5000) listens.removeAt(0)
        }
        recent.removeAll { it.matchKey == t.matchKey }
        recent.add(0, t)
        while (recent.size > 50) recent.removeAt(recent.size - 1)
        changed()
    }

    fun follows(key: String) = shows.any { it.key == key }
    fun follow(show: Show) { if (!follows(show.key)) { shows.add(0, show); changed() } }
    fun unfollow(key: String) { shows.removeAll { it.key == key }; changed() }
}
