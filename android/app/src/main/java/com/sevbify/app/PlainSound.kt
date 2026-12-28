package com.sevbify.app

/** See Player.plainSound. Kept apart so it can be tested without a phone (PlainSoundTest). */
object PlainSound {
    const val TYPE = "audio/x-sevbify-plain"          // not one of the player's "list" types: played as one file

    fun typeFor(isItem: Boolean, uri: String): String? {
        val u = uri.lowercase()
        val local = u.startsWith("/") || u.startsWith("file:") || u.startsWith("content:")
        val relay = u.startsWith("http://127.0.0.1:") || u.startsWith("http://localhost:")
        return if (relay || (isItem && local)) TYPE else null
    }
}
