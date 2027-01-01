package com.sevbify.app

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class DownloadLogicTest {
    @Test fun a_finished_song_is_never_cleaned_up_however_old_it_is() {
        for (name in listOf("Artist - Song.m4a", "Artist - Song.mp3", "Artist - Song.opus", "Artist - Song.webm",
                            "Part Two.flac"))
            assertFalse(name, DownloadLogic.isLeftover(name, changed = 0L, olderThan = 1000L))
    }

    @Test fun only_old_half_finished_files_are_cleaned_up() {
        for (name in listOf("x.m4a.part", "x.m4a.part-Frag3", "x.m4a.ytdl", "x.temp", "x.jpg", ".x.m4a.tagging.m4a"))
            assertTrue(name, DownloadLogic.isLeftover(name, 0L, 1000L))
        assertFalse(DownloadLogic.isLeftover("y.m4a.part", 2000L, 1000L))
    }
}
