package com.sevbify.app

/** The rules for carrying on after the app was left or closed, that need no phone: what to do with the saved session
 *  when the app opens, and which part of a long queue is worth keeping. */
object SessionLogic {
    const val FINDING = "finding"       // a song was chosen and Sevbify was still finding it
    const val PLAYING = "playing"
    const val PAUSED = "paused"

    /** A song that was still being found is carried on with (and plays) when you are back within this long. */
    const val CONTINUE_MS = 15 * 60 * 1000L
    /** The most songs of a queue that are kept. */
    const val KEEP = 300

    /** What to do with a saved session when the app opens: "continue" = find and play it (you chose it moments ago and
     *  left before it started); "paused" = show it as the song you were on, not playing (like Spotify); "none". */
    fun onOpen(state: String, savedAt: Long, now: Long, songs: Int): String = when {
        songs <= 0 -> "none"
        state == FINDING && now >= savedAt && now - savedAt <= CONTINUE_MS -> "continue"
        state == FINDING || state == PLAYING || state == PAUSED -> "paused"
        else -> "none"
    }

    /** The part of a queue of [size] songs to keep around the song at [index]: (first, last) inclusive, at most KEEP
     *  songs, a few before it and the rest after. (-1, -1) for an empty queue. */
    fun window(size: Int, index: Int, keep: Int = KEEP): Pair<Int, Int> {
        if (size <= 0 || keep <= 0) return -1 to -1
        val i = index.coerceIn(0, size - 1)
        if (size <= keep) return 0 to size - 1
        val first = (i - keep / 6).coerceAtLeast(0).coerceAtMost(size - keep)
        return first to first + keep - 1
    }

    /** Back in the app: find the chosen song again? Yes when it was still wanted ([asked] is the song on screen),
     *  nothing is looking for it any more and nothing is playing. */
    fun retryOnReturn(asked: String, current: String, looking: Boolean, playing: Boolean): Boolean =
        asked.isNotEmpty() && asked == current && !looking && !playing

    /** Where a restored song starts from: its saved place, unless that is the very start or (nearly) the end. */
    fun startAt(savedMs: Long, lengthMs: Long): Long =
        if (savedMs < 5000 || (lengthMs > 0 && savedMs > lengthMs - 15000)) 0 else savedMs
}
