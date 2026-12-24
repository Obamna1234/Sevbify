package com.sevbify.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class OrderLogicTest {
    @Test fun songs_get_the_time_they_were_added_and_old_ones_count_in_their_order() {
        assertEquals(mapOf("a" to 0L, "b" to 0L), OrderLogic.stamp(listOf("a", "b"), emptyMap(), 500, tracked = false))
        assertEquals(mapOf("a" to 0L, "b" to 0L, "c" to 900L),
                     OrderLogic.stamp(listOf("a", "b", "c"), mapOf("a" to 0L, "b" to 0L), 900, tracked = true))
        assertEquals(mapOf("c" to 900L), OrderLogic.stamp(listOf("c", "c"), mapOf("a" to 5L, "c" to 900L), 1000, tracked = true))
        assertEquals(mapOf("a" to 0L), OrderLogic.stamp(listOf("a"), mapOf("a" to -7L), 1000, tracked = true))
        assertEquals(emptyMap<String, Long>(), OrderLogic.stamp(emptyList(), mapOf("a" to 5L), 1, tracked = true))
    }

    private val keys = listOf("k0", "k1", "k2", "k3")
    private val titles = listOf("banana", "Apple", "cherry", "apple")
    private val artists = listOf("Zed", "amy", "Amy", "Bob")
    private val albums = listOf("B side", "a side", "C side", "")

    private fun order(by: String, added: Map<String, Long> = emptyMap()) = OrderLogic.order(by, keys, titles, artists, albums, added)

    @Test fun sort_by_orders() {
        assertEquals(listOf(0, 1, 2, 3), order("custom"))
        assertEquals(listOf(0, 1, 2, 3), order("something else"))
        assertEquals(listOf(1, 3, 0, 2), order("title"))                    // Apple, apple (their own order), banana, cherry
        assertEquals(listOf(1, 2, 3, 0), order("artist"))                   // amy (a side), Amy (C side), Bob, Zed
        assertEquals(listOf(3, 1, 0, 2), order("album"))                    // no album first, then A to Z
        assertEquals(listOf(3, 2, 1, 0), order("added"))                    // no times: the later one counts as newer
        assertEquals(listOf(1, 3, 2, 0), order("added", mapOf("k1" to 900L, "k3" to 500L)))
        assertEquals(listOf(2, 1, 3, 0), order("added", mapOf("k1" to 900L, "k2" to 900L)))
        assertEquals(emptyList<Int>(), OrderLogic.order("title", emptyList(), emptyList(), emptyList(), emptyList(), emptyMap()))
        assertEquals("custom", OrderLogic.sortOrCustom("drop table"))
        assertEquals(OrderLogic.SORTS.toSet(), OrderLogic.SORT_NAMES.keys)
    }

    @Test fun editing_moves_removes_and_can_be_undone_and_redone() {
        val e = OrderLogic.EditList(5)
        assertFalse(e.changed || e.canUndo || e.canRedo)
        e.move(0, 2);                 assertEquals(listOf(1, 2, 0, 3, 4), e.items)
        e.remove(1);                  assertEquals(listOf(1, 0, 3, 4), e.items)
        e.move(3, 0);                 assertEquals(listOf(4, 1, 0, 3), e.items)
        assertTrue(e.changed && e.canUndo && !e.canRedo)
        e.undo();                     assertEquals(listOf(1, 0, 3, 4), e.items)
        e.undo();                     assertEquals(listOf(1, 2, 0, 3, 4), e.items)
        assertTrue(e.canRedo)
        e.redo();                     assertEquals(listOf(1, 0, 3, 4), e.items)
        e.remove(0);                  assertEquals(listOf(0, 3, 4), e.items)      // a new change: nothing left to redo
        assertFalse(e.canRedo)
        e.undo(); e.undo(); e.undo(); assertEquals(listOf(0, 1, 2, 3, 4), e.items)
        assertFalse(e.changed || e.canUndo)
        e.undo();                     assertEquals(listOf(0, 1, 2, 3, 4), e.items)   // nothing to undo: nothing happens
        e.move(9, 0); e.remove(9); e.move(2, 2)
        assertFalse(e.changed || e.canUndo)                                       // a change that changes nothing isn't one
        e.move(0, 99);                assertEquals(listOf(1, 2, 3, 4, 0), e.items)
    }

    @Test fun ticked_songs_move_and_go_together() {
        val e = OrderLogic.EditList(6)
        e.moveMany(setOf(1, 4), 0);   assertEquals(listOf(1, 4, 0, 2, 3, 5), e.items)
        e.moveMany(setOf(0, 1), 99);  assertEquals(listOf(0, 2, 3, 5, 1, 4), e.items)
        e.moveMany(setOf(4, 5), 2);   assertEquals(listOf(0, 2, 1, 4, 3, 5), e.items)
        e.removeMany(setOf(0, 5));    assertEquals(listOf(2, 1, 4, 3), e.items)
        e.moveMany(emptySet(), 0);    assertEquals(listOf(2, 1, 4, 3), e.items)
        e.undo();                     assertEquals(listOf(0, 2, 1, 4, 3, 5), e.items)
        assertEquals(0, OrderLogic.EditList(-3).items.size)
    }
}
