package com.sevbify.app

/** Playlist order rules that need no screen: when each song was added, the "Sort by" orders, and the Edit playlist
 *  list with Undo and Redo. The same rules as ios/Logic/OrderLogic.swift and core/playlist_order.py (same tests). */
object OrderLogic {
    val SORTS = listOf("custom", "added", "title", "artist", "album")
    val SORT_NAMES = mapOf("custom" to "Custom order", "added" to "Recently added", "title" to "Title",
                           "artist" to "Artist", "album" to "Album")

    fun sortOrCustom(by: String): String = if (by in SORTS) by else "custom"

    /** When each of these songs was added: the times already known are kept, songs that have left are dropped, and a
     *  song with no time gets [now] ([tracked]: times were already being kept for this library) or 0 (the songs that
     *  were there before times were kept: they count as added in the order they stand in). */
    fun stamp(keys: List<String>, added: Map<String, Long>, now: Long, tracked: Boolean): Map<String, Long> {
        val out = LinkedHashMap<String, Long>()
        for (k in keys) if (k !in out) out[k] = added[k]?.coerceAtLeast(0) ?: if (tracked) now else 0L
        return out
    }

    /** The places of the songs in the order to show them. [titles], [artists], [albums] and [keys] run alongside the
     *  list. "added": newest first; songs added at the same moment (or with no time) keep the later one first.
     *  The others: A to Z ignoring capitals, songs that tie stay in their own order. */
    fun order(by: String, keys: List<String>, titles: List<String>, artists: List<String>, albums: List<String>,
              added: Map<String, Long>): List<Int> {
        val all = keys.indices.toList()
        fun text(s: String) = s.trim().lowercase()
        return when (sortOrCustom(by)) {
            "added" -> all.sortedWith(compareByDescending<Int> { added[keys[it]] ?: 0L }.thenByDescending { it })
            "title" -> all.sortedWith(compareBy<Int> { text(titles.getOrElse(it) { "" }) }.thenBy { it })
            "artist" -> all.sortedWith(compareBy<Int> { text(artists.getOrElse(it) { "" }) }.thenBy { text(albums.getOrElse(it) { "" }) }.thenBy { it })
            "album" -> all.sortedWith(compareBy<Int> { text(albums.getOrElse(it) { "" }) }.thenBy { it })
            else -> all
        }
    }

    /** The list on the Edit playlist screen: every change can be undone and redone; nothing touches the real playlist
     *  until Save. Items are the songs' places in the playlist as it was when editing began. */
    class EditList(count: Int) {
        var items: List<Int> = (0 until count.coerceAtLeast(0)).toList()
            private set
        private val start = items
        private val undone = ArrayList<List<Int>>()
        private val history = ArrayList<List<Int>>()

        val changed: Boolean get() = items != start
        val canUndo: Boolean get() = history.isNotEmpty()
        val canRedo: Boolean get() = undone.isNotEmpty()

        private fun set(next: List<Int>) {
            if (next == items) return
            history.add(items); if (history.size > 200) history.removeAt(0)
            undone.clear()
            items = next
        }

        /** Drag the row at [from] to stand at [to]. */
        fun move(from: Int, to: Int) {
            if (from !in items.indices) return
            val list = items.toMutableList()
            val it = list.removeAt(from)
            list.add(to.coerceIn(0, list.size), it)
            set(list)
        }

        fun remove(at: Int) { if (at in items.indices) set(items.filterIndexed { i, _ -> i != at }) }

        /** Remove the ticked rows. */
        fun removeMany(rows: Set<Int>) { set(items.filterIndexed { i, _ -> i !in rows }) }

        /** Move the ticked rows together, in the order they stand in, so the first of them lands at row [to] of the
         *  list as it is now ([to] = the row they are dropped on; past the end = to the bottom). */
        fun moveMany(rows: Set<Int>, to: Int) {
            val picked = items.filterIndexed { i, _ -> i in rows }
            if (picked.isEmpty()) return
            val before = items.filterIndexed { i, _ -> i !in rows && i < to }
            val after = items.filterIndexed { i, _ -> i !in rows && i >= to }
            set(before + picked + after)
        }

        fun undo() { if (canUndo) { undone.add(items); items = history.removeAt(history.size - 1) } }
        fun redo() { if (canRedo) { history.add(items); items = undone.removeAt(undone.size - 1) } }
    }
}
