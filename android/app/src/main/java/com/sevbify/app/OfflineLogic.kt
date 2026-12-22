package com.sevbify.app

/** When the web parts of the app (Browse all, web search, Podcasts, Audiobooks) may be used. Shared rule, same on
 *  the iPhone (ios/Logic/OfflineLogic.swift) and the PC (core/offline_logic.py), with the same tests. */
object OfflineLogic {
    /** The web parts work only when the "online features" setting is on AND the phone can really reach the internet. */
    fun webOn(settingOnline: Boolean, connected: Boolean): Boolean = settingOnline && connected

    /** Why the web parts are off, in words for the Search page; empty when they're on. */
    fun reason(settingOnline: Boolean, connected: Boolean): String = when {
        !settingOnline -> "Online features are off: showing your own music only."
        !connected -> "You're offline: showing your own music only."
        else -> ""
    }

    /** "Try again" only makes sense when the connection (not the setting) is what's missing. */
    fun canTryAgain(settingOnline: Boolean, connected: Boolean): Boolean = settingOnline && !connected

    /** The search box's hint: it says what it will search. */
    fun searchHint(web: Boolean): String = if (web) "What do you want to listen to?" else "Search your own music"
}
