package com.sevbify.app

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class OpenLogicTest {
    private val pkg = "com.sevbify.app"
    private val roots = listOf("/storage/emulated/0", "/storage/", "/sdcard", "/mnt/media_rw/", "/mnt/user/")
    private fun may(scheme: String?, authority: String?, path: String?) = OpenLogic.mayOpen(scheme, authority, path, pkg, roots)

    @Test fun ordinaryFilesFromOtherAppsAreOpened() {
        assertTrue(may("content", "com.android.providers.downloads.documents", ""))
        assertTrue(may("content", "media", ""))
        assertTrue(may("file", null, "/storage/emulated/0/Music/song.mp3"))
        assertTrue(may("file", null, "/storage/1A2B-3C4D/Music/song.mp3"))
        assertTrue(may("file", null, "/mnt/media_rw/1A2B-3C4D/song.mp3"))
        assertTrue(may("content", "10@media", ""))                             // a work profile's or Secure Folder's file
        assertTrue(may("content", "0@com.android.providers.downloads.documents", ""))
    }

    @Test fun sevbifysOwnProvidersAreRefusedHoweverTheyAreWritten() {
        assertFalse(may("content", "com.sevbify.app.updates", ""))
        assertFalse(may("content", "com.sevbify.app", ""))
        assertFalse(may("content", "0@com.sevbify.app.updates", ""))          // Android drops the "0@"
        assertFalse(may("content", "COM.Sevbify.App.updates", ""))
        assertFalse(may("content", "0%40com.sevbify.app.updates", ""))
        assertFalse(may("content", "", "")); assertFalse(may("content", null, ""))
    }

    @Test fun privateFoldersAreRefused() {
        assertFalse(may("file", null, "/data/user/0/com.sevbify.app/files/library.json"))
        assertFalse(may("file", null, "/data/data/com.sevbify.app/files/library.json"))
        assertFalse(may("file", null, "/data/user_de/0/com.sevbify.app/x"))
        assertFalse(may("file", null, "/storage/emulated/0/Android/data/com.sevbify.app/files/x.mp3"))
        assertFalse(may("file", null, "/storage/emulated/0/android/DATA/com.sevbify.app/files/x.mp3"))   // capitals don't matter there
        assertFalse(may("file", null, "/storage/emulated/0/Android/data/another.app/files/x.mp3"))
        assertFalse(may("file", null, "/proc/self/root/data/data/com.sevbify.app/files/x"))
        assertFalse(may("file", null, "/storage/emulated/0/../../../data/data/com.sevbify.app/x"))
        assertFalse(may("file", null, "/storagefake/x.mp3"))
        assertFalse(may("file", null, "/mnt/expand/57f8-aa/user/0/com.sevbify.app/files/library.json"))   // app moved to a card
        assertFalse(may("file", null, "/storage/emulated/0/com.sevbify.app/x.mp3"))
        assertFalse(may("content", "user:pw@com.sevbify.app.updates", "")); assertFalse(may("content", "10@", ""))
        assertFalse(may("file", null, null)); assertFalse(may("file", null, ""))
    }

    @Test fun anythingElseIsRefused() {
        assertFalse(may(null, null, "/data/user/0/com.sevbify.app/files/library.json"))     // a bare path, no scheme
        assertFalse(may("http", "example.com", "")); assertFalse(may("https", "example.com", ""))
        assertFalse(may("android.resource", pkg, "")); assertFalse(may("FILE", null, "/storage/emulated/0/a.mp3"))
    }
}
