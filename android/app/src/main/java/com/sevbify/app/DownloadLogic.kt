package com.sevbify.app

/** Rules for downloads with no Android in them, so they can be unit-tested. */
object DownloadLogic {
    /** May the clean-up delete this file from the "incoming" folder? Only an old one that isn't a saved song:
     *  Android 8 and 9 (and a phone whose media index refused the file) keep finished songs there. */
    fun isLeftover(path: String, changed: Long, olderThan: Long, saved: Set<String>): Boolean =
        changed < olderThan && path !in saved
}
