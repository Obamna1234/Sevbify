package com.sevbify.app

/** Playlist ••• → Change source link: when a playlist may take a new link. The same rule as the PC
 *  (core/import_sources.source_change_problem) and the iPhone (ios/Logic/SourceLogic.swift), with the same tests.
 *  Which pasted text is a good link is checked by the shared Python (import_sources.pick_link) on all three. */
object SourceLogic {
    /** "" when a playlist can take [new] as its source, else why not: it is already that link, or another playlist
     *  already comes from it (a check for new songs would then refresh the wrong one). */
    fun problem(current: String, new: String, others: Collection<String>): String = when {
        new == current -> "That is already this playlist's link"
        new in others -> "Another playlist already comes from that link"
        else -> ""
    }

    /** Only a plain https link of a sensible length is ever kept (the same limit the saved library enforces). */
    fun keepable(link: String): Boolean = link.startsWith("https://") && link.length <= 500
}
