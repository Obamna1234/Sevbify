package com.sevbify.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SessionLogicTest {
    private val min = 60_000L

    @Test fun a_song_still_being_found_carries_on_when_you_are_back_soon() {
        assertEquals("continue", SessionLogic.onOpen("finding", 1000, 1000 + 2 * min, 5))
        assertEquals("continue", SessionLogic.onOpen("finding", 1000, 1000 + 15 * min, 5))
        assertEquals("paused", SessionLogic.onOpen("finding", 1000, 1000 + 16 * min, 5))       // long ago: no surprise music
        assertEquals("paused", SessionLogic.onOpen("finding", 5000, 1000, 5))                  // the clock went back
    }

    @Test fun what_was_playing_or_paused_comes_back_paused_and_nothing_saved_is_nothing() {
        assertEquals("paused", SessionLogic.onOpen("playing", 0, 10, 3))
        assertEquals("paused", SessionLogic.onOpen("paused", 0, 400L * 24 * 60 * min, 3))
        assertEquals("none", SessionLogic.onOpen("playing", 0, 10, 0))
        assertEquals("none", SessionLogic.onOpen("", 0, 10, 3))
        assertEquals("none", SessionLogic.onOpen("something else", 0, 10, 3))
    }

    @Test fun a_long_queue_keeps_the_songs_around_the_one_playing() {
        assertEquals(-1 to -1, SessionLogic.window(0, 0))
        assertEquals(0 to 9, SessionLogic.window(10, 4))
        assertEquals(0 to 299, SessionLogic.window(300, 299))
        assertEquals(0 to 299, SessionLogic.window(1000, 0))
        assertEquals(450 to 749, SessionLogic.window(1000, 500))
        assertEquals(700 to 999, SessionLogic.window(1000, 999))
        assertEquals(700 to 999, SessionLogic.window(1000, 5000))                              // a wrong index can't break it
        val (a, b) = SessionLogic.window(2000, 1234)
        assertTrue(1234 in a..b && b - a + 1 == 300)
    }

    @Test fun back_in_the_app_the_chosen_song_is_found_again_only_when_it_is_still_wanted() {
        assertTrue(SessionLogic.retryOnReturn("k", "k", looking = false, playing = false))
        assertFalse(SessionLogic.retryOnReturn("", "k", looking = false, playing = false))     // it started, or you stopped it
        assertFalse(SessionLogic.retryOnReturn("k", "other", looking = false, playing = false))
        assertFalse(SessionLogic.retryOnReturn("k", "k", looking = true, playing = false))
        assertFalse(SessionLogic.retryOnReturn("k", "k", looking = false, playing = true))
    }

    @Test fun a_restored_song_starts_where_it_was_unless_that_is_the_start_or_the_end() {
        assertEquals(60_000L, SessionLogic.startAt(60_000, 200_000))
        assertEquals(0L, SessionLogic.startAt(3_000, 200_000))
        assertEquals(0L, SessionLogic.startAt(190_000, 200_000))
        assertEquals(60_000L, SessionLogic.startAt(60_000, 0))
    }
}
