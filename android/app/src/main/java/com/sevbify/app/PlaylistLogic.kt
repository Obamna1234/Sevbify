package com.sevbify.app

/**
 * The rules behind importing a link again and choosing several playlists, kept free of Android and of the screen
 * code so they can be tested on any computer (android/app/src/test, run by every build). The screens call these;
 * they don't keep their own copy. The iPhone has the same rules with the same tests (ios/Logic/PlaylistLogic.swift).
 */
object PlaylistLogic {
    /** Your Library's filter chips, in the order they are shown. */
    val LIBRARY_CHIPS = listOf("playlists", "albums", "podcasts", "audiobooks", "downloaded")

    /** The swipeable pages of Your Library: everything (""), then one page for every chip. */
    val LIBRARY_PAGES = listOf("") + LIBRARY_CHIPS

    /** The words on a chip. "downloaded" says "On this phone": it lists the playlists whose every song is on the phone,
     *  whether Sevbify saved it or the phone already had the file. */
    fun chipLabel(key: String): String = if (key == "downloaded") "On this phone" else key.replaceFirstChar { it.uppercase() }

    /** What the rules need to know about a playlist in Your Library. */
    interface Row {
        val rowId: String
        val rowName: String
        val isAlbum: Boolean
        val rowFolder: String
        val canPick: Boolean              // Liked Songs / Your Songs can't be ticked
        val allDownloaded: Boolean        // has songs, and every one is on the phone
    }

    /** Does a Your Library page list this playlist? `query` is what was typed in the search, trimmed, in lower case. */
    fun matches(row: Row, chip: String, query: String): Boolean {
        if (query.isNotEmpty() && query !in row.rowName.lowercase()) return false
        return when (chip) {
            "" -> true
            "playlists" -> !row.isAlbum
            "albums" -> row.isAlbum
            "downloaded" -> row.allDownloaded
            else -> false                 // podcasts, audiobooks: no playlists on those pages
        }
    }

    /**
     * The playlists that are on screen and can be ticked: what "Select all" takes, and the only ones that may stay
     * ticked. With folders drawn, a playlist inside a closed folder is not on screen.
     */
    fun selectable(rows: List<Row>, chip: String, query: String, foldersDrawn: Boolean, folderOpen: (String) -> Boolean): Set<String> =
        rows.filter { it.canPick && matches(it, chip, query) && (!foldersDrawn || it.rowFolder.isEmpty() || folderOpen(it.rowFolder)) }
            .map { it.rowId }.toCollection(LinkedHashSet())

    /** Ticks the list no longer shows are dropped, so nothing hidden can be acted on. */
    fun keepOnly(ticked: Set<String>, shown: Set<String>): Set<String> = ticked.filterTo(LinkedHashSet()) { it in shown }

    /** Each song once, in order (the first of every key stays). */
    fun <T> onceEach(items: List<T>, key: (T) -> String): List<T> {
        val seen = HashSet<String>()
        return items.filter { seen.add(key(it)) }
    }

    /** How many entries are repeats of an earlier one. */
    fun <T> repeats(items: List<T>, key: (T) -> String): Int = items.size - onceEach(items, key).size

    /**
     * A playlist read from its link again. The result is the link's songs in the link's order, then everything else
     * you had. Rules, each of which was a bug once:
     *  - an entry you already have is kept as it is (it may be your downloaded file), not replaced by the link's;
     *  - entries are handed out one for one: two songs that count as the same (a song listed twice, or "Song" and
     *    "Song - Remastered") stay two rows and never become one row shown twice;
     *  - nothing you had is ever dropped: songs the link no longer has, and extra copies, follow at the end.
     */
    fun <T> mergeImported(existing: List<T>, incoming: List<T>, key: (T) -> String): List<T> {
        val waiting = HashMap<String, ArrayDeque<Int>>()
        existing.forEachIndexed { i, t -> waiting.getOrPut(key(t)) { ArrayDeque() }.addLast(i) }
        val taken = BooleanArray(existing.size)
        val out = ArrayList<T>(incoming.size + existing.size)
        for (t in incoming) {
            val i = waiting[key(t)]?.removeFirstOrNull()
            if (i != null) { taken[i] = true; out.add(existing[i]) } else out.add(t)
        }
        existing.forEachIndexed { i, t -> if (!taken[i]) out.add(t) }
        return out
    }

    /** "“A”, “B”, “C” and 2 more": the first three names, for a question that must say what it acts on. */
    fun names(names: List<String>): String =
        names.take(3).joinToString(", ") { "“$it”" } + if (names.size > 3) " and ${names.size - 3} more" else ""

    /** The name offered for a merged playlist: "A + B", or "A + 3 more"; never longer than 80 characters. */
    fun mergedName(names: List<String>): String = when {
        names.size < 2 -> names.firstOrNull() ?: ""
        names.size == 2 -> "${names[0]} + ${names[1]}"
        else -> "${names[0]} + ${names.size - 1} more"
    }.take(80)

    /** "1 playlist", "2 playlists", "1 song", "0 songs". */
    /** Canvas: a clip is a still picture, not a video, when what changes between its whole pictures is next to
     *  nothing: under 15 KB a second (120 kbit/s). A real music video has many times that, even a calm one at low
     *  quality; a still (the cover standing on screen) has a few KB a second at most. Too short to tell: still. */
    fun stillPicture(movingBytes: Long, seconds: Double): Boolean =
        seconds < 1.0 || movingBytes / seconds < 15_000.0

    /** How different two small pictures are: the average difference of their red, green and blue (0..255).
     *  Pixels are ARGB numbers, as Android gives them. Different sizes: as different as can be. */
    fun pictureDifference(a: IntArray, b: IntArray): Double {
        if (a.isEmpty() || a.size != b.size) return 255.0
        var sum = 0L
        for (i in a.indices) {
            val x = a[i]
            val y = b[i]
            sum += kotlin.math.abs(((x shr 16) and 255) - ((y shr 16) and 255)) +
                kotlin.math.abs(((x shr 8) and 255) - ((y shr 8) and 255)) + kotlin.math.abs((x and 255) - (y and 255))
        }
        return sum / (a.size * 3.0)
    }

    /** Frames taken across a clip all show the same picture (within what video compression changes: 3 of 255).
     *  Fewer than two frames: can't say they are the same. */
    fun samePictures(shots: List<IntArray>): Boolean {
        if (shots.size < 2) return false
        for (i in shots.indices) for (j in i + 1 until shots.size) if (pictureDifference(shots[i], shots[j]) >= 3.0) return false
        return true
    }

    fun count(n: Int, one: String): String = "$n $one${if (n == 1) "" else "s"}"
}
