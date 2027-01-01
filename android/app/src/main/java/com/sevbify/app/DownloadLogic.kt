package com.sevbify.app

/** Rules for downloads with no Android in them, so they can be unit-tested. */
object DownloadLogic {
    private val HALF_FINISHED = Regex("""\.(part(-Frag\d+(\.part)?)?|ytdl|temp|jpg|jpeg|webp|png)$|\.tagging\.\w+$""",
                                      RegexOption.IGNORE_CASE)

    /** May the clean-up delete this file from the "incoming" folder? Only an old half-finished one. Finished songs
     *  can live there (Android 8 and 9, or a phone whose media index refused the file), so a whole sound file is
     *  never deleted, whatever the library says about it. */
    fun isLeftover(name: String, changed: Long, olderThan: Long): Boolean =
        changed < olderThan && HALF_FINISHED.containsMatchIn(name)
}
