package com.sevbify.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

/** The offline Search page's rule. The iPhone has the same cases in ios/LogicTests/OfflineLogicTests.swift and the PC in
 *  tests/test_offline_logic.py, so the three apps can't drift apart. */
class OfflineLogicTest {
    @Test fun the_web_parts_need_both_the_setting_and_a_real_connection() {
        assertTrue(OfflineLogic.webOn(settingOnline = true, connected = true))
        assertFalse(OfflineLogic.webOn(settingOnline = true, connected = false))     // Wi-Fi dropped with the app open
        assertFalse(OfflineLogic.webOn(settingOnline = false, connected = true))
        assertFalse(OfflineLogic.webOn(settingOnline = false, connected = false))
    }

    @Test fun the_page_says_why_the_web_parts_are_off() {
        assertEquals("", OfflineLogic.reason(true, true))
        assertEquals("You're offline: showing your own music only.", OfflineLogic.reason(true, false))
        assertEquals("Online features are off: showing your own music only.", OfflineLogic.reason(false, true))
        assertEquals("Online features are off: showing your own music only.", OfflineLogic.reason(false, false))
    }

    @Test fun try_again_is_only_for_a_missing_connection_not_for_the_setting() {
        assertTrue(OfflineLogic.canTryAgain(true, false))
        assertFalse(OfflineLogic.canTryAgain(true, true))
        assertFalse(OfflineLogic.canTryAgain(false, false))
    }

    @Test fun the_search_box_says_what_it_searches() {
        assertEquals("What do you want to listen to?", OfflineLogic.searchHint(true))
        assertEquals("Search your own music", OfflineLogic.searchHint(false))
    }
}
