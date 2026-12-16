package com.sevbify.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertSame
import org.junit.Assert.assertTrue
import org.junit.Test

/**
 * Importing a link again and choosing several playlists. Each test names the bug it guards against; the iPhone has
 * the same cases in ios/LogicTests/PlaylistLogicTests.swift, so the two phones can't drift apart.
 */
class PlaylistLogicTest {
    private class Song(val key: String, val note: String = "")
    private data class Pl(override val rowId: String, override val rowName: String, override val isAlbum: Boolean = false,
                          override val rowFolder: String = "", override val canPick: Boolean = true,
                          override val allDownloaded: Boolean = false) : PlaylistLogic.Row

    private fun merge(existing: List<Song>, incoming: List<Song>) = PlaylistLogic.mergeImported(existing, incoming) { it.key }

    // --- importing a link again -----------------------------------------------------------------------------

    @Test fun reimport_keeps_the_entries_you_have_in_the_links_order() {
        val a = Song("a", "mine"); val b = Song("b", "mine")
        val got = merge(listOf(a, b), listOf(Song("b"), Song("c"), Song("a")))
        assertEquals(listOf("b", "c", "a"), got.map { it.key })
        assertSame(b, got[0]); assertSame(a, got[2])                 // your entries (your files), not the link's copies
        assertEquals("", got[1].note)                                // the new song is the link's
    }

    @Test fun reimport_keeps_same_named_songs_as_separate_rows() {
        // Found before beta.54: "Song" and "Song - Remastered" share a key, and both became the one entry you had.
        val mine = Song("song", "mine")
        val first = Song("song", "link 1"); val second = Song("song", "link 2"); val third = Song("song", "link 3")
        val got = merge(listOf(mine, Song("other", "mine")), listOf(first, second, Song("other"), third))
        assertEquals(4, got.size)
        assertSame(mine, got[0]); assertSame(second, got[1]); assertSame(third, got[3])
        assertEquals(4, got.toSet().size)                            // four rows, four different entries
    }

    @Test fun reimport_never_drops_what_you_had() {
        val own = Song("my own song", "mine"); val gone = Song("left the link", "mine"); val extra = Song("a", "second copy")
        val a = Song("a", "mine")
        val got = merge(listOf(own, a, gone, extra), listOf(Song("a"), Song("new")))
        assertEquals(listOf("a", "new", "my own song", "left the link", "a"), got.map { it.key })
        assertSame(a, got[0]); assertSame(extra, got[4])
        assertEquals(listOf("x"), merge(listOf(Song("x")), emptyList()).map { it.key })     // an empty answer loses nothing
        assertEquals(listOf("x"), merge(emptyList(), listOf(Song("x"))).map { it.key })
    }

    @Test fun reimport_of_the_same_list_changes_nothing() {
        val have = listOf(Song("a"), Song("b"), Song("a"))
        val got = merge(have, listOf(Song("a"), Song("b"), Song("a")))
        assertEquals(3, got.size)
        for (i in have.indices) assertSame(have[i], got[i])
    }

    // --- choosing several playlists -------------------------------------------------------------------------

    @Test fun every_chip_has_a_page() {
        // Found before beta.54: the Albums chip had no page, so it showed everything while looking chosen.
        assertEquals("", PlaylistLogic.LIBRARY_PAGES.first())
        for (chip in PlaylistLogic.LIBRARY_CHIPS) assertTrue(chip, chip in PlaylistLogic.LIBRARY_PAGES)
        assertTrue("albums" in PlaylistLogic.LIBRARY_CHIPS)
        assertEquals(PlaylistLogic.LIBRARY_PAGES.size, PlaylistLogic.LIBRARY_PAGES.toSet().size)
    }

    private val rows = listOf(
        Pl("liked", "Liked Songs", canPick = false),
        Pl("p1", "Road Trip", allDownloaded = true),
        Pl("p2", "Gym Mix", rowFolder = "Sport"),
        Pl("a1", "Blue Album", isAlbum = true),
        Pl("a2", "Gym Album", isAlbum = true, rowFolder = "Sport", allDownloaded = true))

    private fun pick(chip: String, query: String = "", folders: Boolean = true, open: Set<String> = emptySet()) =
        PlaylistLogic.selectable(rows, chip, query, folders) { it in open }

    @Test fun each_chip_lists_only_its_own() {
        fun ids(chip: String, q: String = "") = rows.filter { PlaylistLogic.matches(it, chip, q) }.map { it.rowId }
        assertEquals(listOf("liked", "p1", "p2", "a1", "a2"), ids(""))
        assertEquals(listOf("liked", "p1", "p2"), ids("playlists"))
        assertEquals(listOf("a1", "a2"), ids("albums"))
        assertEquals(listOf("p1", "a2"), ids("downloaded"))
        assertEquals(emptyList<String>(), ids("podcasts"))
        assertEquals(emptyList<String>(), ids("audiobooks"))
        assertEquals(listOf("p2", "a2"), ids("", "gym"))
        assertEquals(listOf("a2"), ids("albums", "gym"))
    }

    @Test fun select_all_takes_only_what_is_on_screen() {
        assertEquals(setOf("p1", "a1"), pick(""))                                   // Liked Songs never; closed folder: no
        assertEquals(setOf("p1", "p2", "a1", "a2"), pick("", open = setOf("Sport")))
        assertEquals(setOf("a1"), pick("albums"))
        assertEquals(setOf("a1", "a2"), pick("albums", open = setOf("Sport")))
        assertEquals(setOf("p2", "a2"), pick("", query = "gym", folders = false))   // searching: no folders are drawn
        assertEquals(setOf("p1", "a2"), pick("downloaded", folders = false))
        assertEquals(emptySet<String>(), pick("podcasts"))
        assertFalse("liked" in pick("playlists", open = setOf("Sport")))
    }

    @Test fun a_tick_the_list_stopped_showing_is_dropped() {
        val ticked = linkedSetOf("p1", "p2", "a2")
        assertEquals(setOf("p1"), PlaylistLogic.keepOnly(ticked, pick("")))                 // the folder was closed
        assertEquals(setOf("a2"), PlaylistLogic.keepOnly(ticked, pick("albums", open = setOf("Sport"))))
        assertEquals(ticked, PlaylistLogic.keepOnly(ticked, pick("", open = setOf("Sport"))))
        assertEquals(emptySet<String>(), PlaylistLogic.keepOnly(ticked, emptySet()))
    }

    @Test fun merged_songs_come_once_each_in_order() {
        val songs = listOf(Song("a", "1"), Song("b"), Song("a", "2"), Song("c"), Song("b"))
        val once = PlaylistLogic.onceEach(songs) { it.key }
        assertEquals(listOf("a", "b", "c"), once.map { it.key })
        assertEquals("1", once[0].note)                                             // the first of each stays
        assertEquals(2, PlaylistLogic.repeats(songs) { it.key })
        assertEquals(0, PlaylistLogic.repeats(once) { it.key })
        assertEquals(0, PlaylistLogic.repeats(emptyList<Song>()) { it.key })
    }

    @Test fun questions_say_what_they_act_on() {
        assertEquals("“A”", PlaylistLogic.names(listOf("A")))
        assertEquals("“A”, “B”, “C”", PlaylistLogic.names(listOf("A", "B", "C")))
        assertEquals("“A”, “B”, “C” and 2 more", PlaylistLogic.names(listOf("A", "B", "C", "D", "E")))
        assertEquals("A + B", PlaylistLogic.mergedName(listOf("A", "B")))
        assertEquals("A + 3 more", PlaylistLogic.mergedName(listOf("A", "B", "C", "D")))
        assertEquals(80, PlaylistLogic.mergedName(listOf("x".repeat(70), "y".repeat(70))).length)
        assertEquals("", PlaylistLogic.mergedName(emptyList()))
    }

    @Test fun one_is_never_plural() {
        // Found before beta.54: "1 playlists", "1 songs added to the queue".
        assertEquals("1 playlist", PlaylistLogic.count(1, "playlist"))
        assertEquals("2 playlists", PlaylistLogic.count(2, "playlist"))
        assertEquals("0 songs", PlaylistLogic.count(0, "song"))
        assertEquals("1 album", PlaylistLogic.count(1, "album"))
    }

    @Test fun a_still_picture_is_not_a_canvas() {
        // beta.53 showed a cover standing still as the Canvas of "The Turk" by Quakers.
        assertTrue(PlaylistLogic.stillPicture(0, 8.0))
        assertTrue(PlaylistLogic.stillPicture(40_000, 8.0))            // a still: a few KB a second between pictures
        assertTrue(PlaylistLogic.stillPicture(119_000, 8.0))
        assertFalse(PlaylistLogic.stillPicture(121_000, 8.0))
        assertFalse(PlaylistLogic.stillPicture(400_000, 8.0))          // a calm video at low quality
        assertFalse(PlaylistLogic.stillPicture(1_500_000, 8.0))        // an ordinary music video
        assertTrue(PlaylistLogic.stillPicture(1_500_000, 0.5))         // too short to be a loop
    }

    @Test fun frames_that_look_the_same_are_one_picture() {
        fun grey(v: Int) = (255 shl 24) or (v shl 16) or (v shl 8) or v
        val cover = IntArray(32 * 18) { grey(it % 200) }
        val again = IntArray(32 * 18) { grey(it % 200 + 1) }           // the same picture after compression
        val other = IntArray(32 * 18) { grey((it * 7) % 255) }
        assertEquals(0.0, PlaylistLogic.pictureDifference(cover, cover), 0.0001)
        assertEquals(1.0, PlaylistLogic.pictureDifference(cover, again), 0.0001)
        assertTrue(PlaylistLogic.samePictures(listOf(cover, again, cover)))
        assertFalse(PlaylistLogic.samePictures(listOf(cover, again, other)))   // one frame differs: it moves
        assertFalse(PlaylistLogic.samePictures(listOf(cover)))                 // one frame says nothing
        assertFalse(PlaylistLogic.samePictures(listOf(cover, IntArray(10))))   // not the same size
    }
}
