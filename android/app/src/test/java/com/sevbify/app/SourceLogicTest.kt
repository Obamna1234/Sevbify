package com.sevbify.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** The iPhone has the same cases in ios/LogicTests/SourceLogicTests.swift and the PC in tests/test_source_link.py. */
class SourceLogicTest {
    @Test fun a_playlist_can_not_take_its_own_link_or_one_another_playlist_already_uses() {
        assertEquals("That is already this playlist's link", SourceLogic.problem("https://a/1", "https://a/1", emptyList()))
        assertEquals("Another playlist already comes from that link", SourceLogic.problem("https://a/1", "https://a/2", listOf("https://a/2")))
        assertEquals("", SourceLogic.problem("https://a/1", "https://a/2", listOf("https://a/3")))
        assertEquals("", SourceLogic.problem("https://a/1", "https://b/9", emptyList()))
    }

    @Test fun only_a_plain_https_link_of_a_sensible_length_is_kept() {
        assertTrue(SourceLogic.keepable("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"))
        assertFalse(SourceLogic.keepable(""))
        assertFalse(SourceLogic.keepable("http://open.spotify.com/playlist/x"))
        assertFalse(SourceLogic.keepable("javascript:alert(1)"))
        assertFalse(SourceLogic.keepable("file:///etc/passwd"))
        assertFalse(SourceLogic.keepable("https://open.spotify.com/" + "p".repeat(600)))
        assertTrue(SourceLogic.keepable("https://" + "p".repeat(492)))          // exactly 500 characters
        assertFalse(SourceLogic.keepable("https://" + "p".repeat(493)))
    }

    @Test fun the_downloaded_chip_says_what_it_lists() {
        assertEquals("On this phone", PlaylistLogic.chipLabel("downloaded"))
        assertEquals("Playlists", PlaylistLogic.chipLabel("playlists"))
        assertEquals("Audiobooks", PlaylistLogic.chipLabel("audiobooks"))
    }
}
