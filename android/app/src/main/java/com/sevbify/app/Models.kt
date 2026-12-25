package com.sevbify.app

import org.json.JSONArray
import org.json.JSONObject
import java.util.UUID

/**
 * A song. Either a file on the phone (localUri set) or a song you don't have yet (an online track that streams
 * in full while online and can be downloaded) - the same idea as the Windows app's "⬇" songs.
 */
data class Track(
    val title: String,
    val artist: String,
    val album: String = "",
    val durationMs: Long = 0,
    val coverUrl: String = "",
    val previewUrl: String = "",
    val streamUrl: String = "",
    val downloadUrl: String = "",
    val source: String = "",
    val sourceId: String = "",
    val pageUrl: String = "",
    val genre: String = "",
    val explicit: Boolean = false,
    val key: String = "",
    val localUri: String = "",
    val localArt: String = "",
) {
    val isLocal get() = localUri.isNotEmpty()
    /** Podcast episodes, audiobook chapters and YouTube episodes (they remember where you stopped). */
    val isItem get() = source == "podcast" || source == "audiobook" || source == "youtube"
    val itemKey get() = if (isItem) "$source:$sourceId" else ""
    val matchKey get() = key.ifEmpty { matchKeyOf(artist, title) }
    /** The cover to show: this song's own, else (a song from a link or a Blend with no cover of its own) the cover of
     *  your copy of it on the phone, like Spotify showing the album art everywhere. */
    val art get() = localArt.ifEmpty { coverUrl }.ifEmpty { Library.localArtFor(matchKey) }

    fun toJson(): JSONObject = JSONObject().apply {
        put("title", title); put("artist", artist); put("album", album); put("duration_ms", durationMs)
        put("cover_url", coverUrl); put("preview_url", previewUrl); put("stream_url", streamUrl)
        put("download_url", downloadUrl); put("source", source); put("source_id", sourceId)
        put("page_url", pageUrl); put("genre", genre); put("explicit", explicit); put("key", key)
        if (localUri.isNotEmpty()) put("local_uri", localUri)
        if (localArt.isNotEmpty()) put("local_art", localArt)
    }

    companion object {
        fun fromJson(o: JSONObject) = Track(
            title = o.optString("title"), artist = o.optString("artist"), album = o.optString("album"),
            durationMs = o.optLong("duration_ms"), coverUrl = o.optString("cover_url"),
            previewUrl = o.optString("preview_url"), streamUrl = o.optString("stream_url"),
            downloadUrl = o.optString("download_url"), source = o.optString("source"),
            sourceId = o.optString("source_id"), pageUrl = o.optString("page_url"), genre = o.optString("genre"),
            explicit = o.optBoolean("explicit"), key = o.optString("key"),
            localUri = o.optString("local_uri"), localArt = o.optString("local_art"),
        )

        private val FEAT = Regex("""\s*[(\[](feat\.?|ft\.?|featuring|with)\b[^)\]]*[)\]]""", RegexOption.IGNORE_CASE)
        private val SUFFIX = Regex("""\s+-\s+(\d{4}\s+)?(remaster(ed)?|single version|radio edit|original mix|mono|stereo)\b.*$""",
                                   RegexOption.IGNORE_CASE)
        private val BRACKETED = Regex("""\s*[(\[][^)\]]*(remaster(ed)?|version|edit|mix)\b[^)\]]*[)\]]""", RegexOption.IGNORE_CASE)
        private val SPLIT = Regex("""\s*(,|;| x | feat\.? | ft\.? |&)\s*""", RegexOption.IGNORE_CASE)

        /** core/online/models.normalise_text, line for line (the core's own key is used whenever it's available). */
        fun normalise(text: String): String {
            var t = java.text.Normalizer.normalize(text, java.text.Normalizer.Form.NFKC).lowercase()
            t = FEAT.replace(t, ""); t = SUFFIX.replace(t, ""); t = BRACKETED.replace(t, "")
            t = java.text.Normalizer.normalize(t, java.text.Normalizer.Form.NFKD).replace(Regex("""\p{M}+"""), "")
            t = t.replace("&", " and ").replace(Regex("""[^\p{L}\p{N}_\s]"""), " ")
            t = t.trim().replace(Regex("""^the\s+"""), "")
            return t.replace(Regex("""\s+"""), " ").trim()
        }

        /** Same as core/online/models.match_key: first artist + title, without featuring and version notes. */
        fun matchKeyOf(artist: String, title: String): String {
            // Cut very long tags first (as the core does): the rules slow down a lot on thousands of characters.
            val first = artist.take(300).split(SPLIT, 2).first()
            return "${normalise(first)}|${normalise(title.take(400))}"
        }
    }
}

fun JSONArray.tracks(): List<Track> = (0 until length()).map { Track.fromJson(getJSONObject(it)) }
fun List<Track>.toJsonArray(): JSONArray = JSONArray().also { a -> forEach { a.put(it.toJson()) } }

data class Playlist(
    val id: String = UUID.randomUUID().toString(),
    var name: String,
    val tracks: MutableList<Track> = mutableListOf(),
    var folder: String = "",
    var coverUrl: String = "",
    var created: Long = System.currentTimeMillis(),
    var lastPlayed: Long = 0,
    var pinned: Boolean = false,
    var origin: String = "",          // "" made in Sevbify, or imported: "spotify" | "apple" | "deezer" | "jamendo" | "soundcloud" | "file"
    var description: String = "",     // Edit details → Description
    val coverHistory: MutableList<String> = mutableListOf(),   // the last 3 covers before this one ("" = automatic)
    var kind: String = "",            // "" a playlist, or "album" (an album saved from its link, like Spotify's Albums)
    var sourceLink: String = "",      // the link it was imported from (for "Check for new songs"); "" otherwise
) {
    /** How its songs are shown: "" / "custom" (your own order), "added", "title", "artist", "album" (OrderLogic). */
    var sort: String = ""
    /** When each song was added (matchKey → time in ms; 0 = it was there before times were kept). */
    var added: Map<String, Long> = emptyMap()
    /** False for a playlist read from a save made before times were kept: its songs count as added in their order. */
    var addedKnown: Boolean = true

    /** Bring [added] up to date with the songs: new ones get the time now, ones that left are dropped. */
    fun stampAdded(now: Long = System.currentTimeMillis()) {
        val next = OrderLogic.stamp(tracks.map { it.matchKey }, added, now, addedKnown)
        if (next != added) added = next
        addedKnown = true
    }

    /** The songs in the order to show (and play) them, following [sort]. */
    fun shown(): List<Track> {
        if (OrderLogic.sortOrCustom(sort) == "custom") return tracks
        val list = tracks.toList()
        return shownPlaces(list).map { list[it] }
    }

    /** For each row shown, the song's place in [tracks] (the same order as [shown]). */
    fun shownPlaces(list: List<Track> = tracks.toList()): List<Int> {
        val by = OrderLogic.sortOrCustom(sort)
        if (by == "custom") return list.indices.toList()
        val times = OrderLogic.stamp(list.map { it.matchKey }, added, System.currentTimeMillis(), addedKnown)
        return OrderLogic.order(by, list.map { it.matchKey }, list.map { it.title }, list.map { it.artist },
                                list.map { it.album }, times)
    }

    /** Change the cover, remembering the one it had (up to 3 back, no time limit) so it can be put back. */
    fun setCover(url: String) {
        if (url == coverUrl) return
        coverHistory.remove(coverUrl); coverHistory.remove(url)
        coverHistory.add(0, coverUrl)
        while (coverHistory.size > 3) {
            val dropped = coverHistory.removeAt(coverHistory.size - 1)
            // a photo you picked that's no longer the cover or one of the last 3: its copy can go
            if (dropped.startsWith("file:")) runCatching { deletePickedCover(dropped) }
        }
        coverUrl = url
    }

    /** Only a copy Sevbify made of a photo you picked (covers/<playlist>-<time>.jpg) is ever deleted: a cover link
     *  from an imported profile or shared playlist can't point this at any other file. */
    private fun deletePickedCover(link: String) {
        val dir = com.sevbify.app.Library.coversDir?.canonicalFile ?: return
        val f = java.io.File(android.net.Uri.parse(link).path ?: return).canonicalFile
        if (f.parentFile == dir && Regex("^[A-Za-z0-9_-]+-\\d+\\.jpg$").matches(f.name)) f.delete()
    }

    fun toJson(): JSONObject = JSONObject().apply {
        put("id", id); put("name", name); put("tracks", tracks.toJsonArray()); put("folder", folder)
        put("cover_url", coverUrl); put("created", created); put("last_played", lastPlayed); put("pinned", pinned)
        put("origin", origin)
        if (description.isNotEmpty()) put("description", description.take(300))
        if (coverHistory.isNotEmpty()) put("cover_history", JSONArray(coverHistory.take(3)))
        if (kind.isNotEmpty()) put("kind", kind)
        if (sourceLink.isNotEmpty()) put("source_link", sourceLink)
        if (OrderLogic.sortOrCustom(sort) != "custom") put("sort", sort)
        put("added", JSONObject().also { o -> added.forEach { (k, v) -> o.put(k, v) } })
    }

    companion object {
        fun fromJson(o: JSONObject) = Playlist(
            id = o.optString("id").ifEmpty { UUID.randomUUID().toString() }, name = o.optString("name"),
            tracks = (o.optJSONArray("tracks") ?: JSONArray()).tracks().toMutableList(),
            folder = o.optString("folder"), coverUrl = o.optString("cover_url"), created = o.optLong("created"),
            lastPlayed = o.optLong("last_played"), pinned = o.optBoolean("pinned"),
            origin = o.optString("origin").takeIf { it in listOf("spotify", "apple", "deezer", "jamendo", "soundcloud", "youtube", "bandcamp", "link", "file", "liked") ||
                                                   Regex("server:[0-9a-f]{12}").matches(it) } ?: "",
            description = o.optString("description").take(300),
            kind = if (o.optString("kind") == "album") "album" else "",
            sourceLink = o.optString("source_link").takeIf { it.startsWith("https://") && it.length <= 500 } ?: "",
            coverHistory = (o.optJSONArray("cover_history") ?: JSONArray()).let { a ->
                (0 until minOf(a.length(), 3)).map { a.optString(it) }
                    .filter { it.isEmpty() || it.startsWith("https://") || it.startsWith("file:") || it.startsWith("content:") }
                    .toMutableList() },
        ).also { pl ->
            pl.sort = OrderLogic.sortOrCustom(o.optString("sort")).let { if (it == "custom") "" else it }
            val times = o.optJSONObject("added")
            pl.addedKnown = times != null
            if (times != null) {
                val keys = pl.tracks.map { it.matchKey }.toSet()
                pl.added = keys.filter { times.has(it) }.associateWith { times.optLong(it).coerceAtLeast(0) }
            }
        }
    }
}

/** A podcast, YouTube channel (video podcast) or audiobook, as the shared core describes it. */
data class Show(val json: JSONObject) {
    val key get() = json.optString("key")
    val title get() = json.optString("title")
    val author get() = json.optString("author")
    val image get() = json.optString("image_url").ifEmpty { json.optString("cover_url") }
    val description get() = json.optString("description")
    val isYoutube get() = json.optString("kind") == "youtube"
    val isBook get() = json.has("identifier")
}

data class Episode(val track: Track, val published: Double, val date: String, val description: String)
