package com.sevbify.app

import org.junit.Assert.assertEquals
import org.junit.Test

class StoryLogicTest {
    @Test fun a_tap_on_the_left_goes_back_from_every_card_and_the_right_goes_on() {
        val n = 8
        for (i in 1 until n) assertEquals(i - 1, StoryLogic.tapped(i, n, 10f, 900f))      // the last card too
        assertEquals(0, StoryLogic.tapped(0, n, 10f, 900f))
        for (i in 0 until n - 1) assertEquals(i + 1, StoryLogic.tapped(i, n, 600f, 900f))
        assertEquals(n - 1, StoryLogic.tapped(n - 1, n, 600f, 900f))
        assertEquals(0, StoryLogic.tapped(3, 0, 600f, 900f))
        assertEquals(0, StoryLogic.tapped(0, 1, 10f, 900f))
    }

    @Test fun going_back_from_the_last_card_starts_that_cards_bar_again() {
        val c = StoryLogic.Clock()
        assertEquals(0f, c.show(6, false, 0f))
        assertEquals(1f, c.show(7, true, 1f))          // the last card: bar full, stays
        assertEquals(0f, c.show(6, false, 1f))         // back: the bar starts again (it used to stay full and jump on)
        assertEquals(0.4f, c.show(6, false, 0.4f))     // a press on the same card only pauses
        assertEquals(1f, c.show(7, true, 0.9f))
        c.card = -1                                    // another time span
        assertEquals(0f, c.show(0, false, 0.7f))
    }

    @Test fun a_card_takes_its_full_time_by_the_clock() {
        assertEquals(0f, StoryLogic.barAfter(0f, 0), 0.0001f)
        assertEquals(0.5f, StoryLogic.barAfter(0f, 3250), 0.0001f)
        assertEquals(1f, StoryLogic.barAfter(0f, 6500), 0.0001f)
        assertEquals(1f, StoryLogic.barAfter(0.9f, 60000), 0.0001f)
        assertEquals(0.7f, StoryLogic.barAfter(0.4f, 1950), 0.0001f)       // after a pause it goes on from where it was
        assertEquals(0.4f, StoryLogic.barAfter(0.4f, -5), 0.0001f)
    }
}
