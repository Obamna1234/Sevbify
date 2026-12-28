package com.sevbify.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class PlainSoundTest {
    @Test fun aDownloadedEpisodeIsPlayedAsOneFileWhateverItsNameEndsIn() {
        for (u in listOf("/storage/emulated/0/Android/data/com.sevbify.app/files/Podcasts/ep.m3u8", "file:///x/Podcasts/ep.mpd",
                         "content://media/external/audio/media/12", "/x/Audiobooks/ch1.mp3", "FILE:///x/ep.M3U8"))
            assertEquals(u, PlainSound.TYPE, PlainSound.typeFor(true, u))
    }

    @Test fun whatComesThroughTheCheckedRelayIsPlayedAsOneFile() {
        assertEquals(PlainSound.TYPE, PlainSound.typeFor(true, "http://127.0.0.1:40123/secret/id/a.mp3"))
        assertEquals(PlainSound.TYPE, PlainSound.typeFor(false, "http://127.0.0.1:40123/secret/id/a"))
    }

    @Test fun songsAndStreamsFoundByTheAppAreLeftAsTheyWere() {
        assertNull(PlainSound.typeFor(false, "/storage/emulated/0/Music/song.mp3"))
        assertNull(PlainSound.typeFor(false, "https://rr1---sn.googlevideo.com/videoplayback?x=1"))
        assertNull(PlainSound.typeFor(true, "https://manifest.googlevideo.com/api/manifest/hls_playlist/x.m3u8"))
        assertNull(PlainSound.typeFor(false, "content://media/external/audio/media/12"))
    }

    @Test fun theTypeIsNotOneThePlayerTreatsAsAList() {
        for (list in listOf("application/x-mpegurl", "application/vnd.apple.mpegurl", "application/dash+xml",
                            "application/vnd.ms-sstr+xml", "application/x-rtsp"))
            assert(!PlainSound.TYPE.equals(list, ignoreCase = true))
    }
}
