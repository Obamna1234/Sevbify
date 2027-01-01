package com.sevbify.app

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class DownloadLogicTest {
    private val saved = setOf("/files/Music/incoming/Artist/Artist - Song.m4a")

    @Test fun a_saved_song_is_never_cleaned_up_however_old_it_is() {
        assertFalse(DownloadLogic.isLeftover(saved.first(), changed = 0L, olderThan = 1000L, saved = saved))
    }

    @Test fun only_old_half_finished_files_are_cleaned_up() {
        assertTrue(DownloadLogic.isLeftover("/files/Music/incoming/Artist/x.m4a.part", 0L, 1000L, saved))
        assertFalse(DownloadLogic.isLeftover("/files/Music/incoming/Artist/y.m4a.part", 2000L, 1000L, saved))
    }
}
