package com.sevbify.app.ui

import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateListOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import com.sevbify.app.Playlist
import com.sevbify.app.Show
import com.sevbify.app.Track
import org.json.JSONObject

/** Every page in the app. Each tab (Home, Search, Your Library) keeps its own back stack, like Spotify. */
sealed class Screen {
    data object Home : Screen()
    data object Search : Screen()
    data object Library : Screen()
    data class PlaylistPage(val id: String) : Screen()
    data class Collection(val kind: String, val title: String, val tracks: List<Track>, val cover: String,
                          val saveable: Boolean = true) : Screen()
    data class Artist(val name: String) : Screen()
    data class Genre(val id: Int, val name: String, val colour: Long) : Screen()
    data object Podcasts : Screen()
    data object Audiobooks : Screen()
    data class ShowPage(val show: Show) : Screen()
    data object Settings : Screen()
    data class SettingsPage(val key: String) : Screen()       // one Settings category (Spotify-style pages)
    data class Import(val text: String = "", val kind: String = "") : Screen()   // kind: profile / playlist / album / song / files
    data object ImportProgress : Screen()                      // a profile import: progress, then the summary
    data object ToDownload : Screen()
    data object YourSongs : Screen()
    data object Downloads : Screen()
}

enum class Tab { HOME, SEARCH, LIBRARY }

data class SongMenu(val track: Track, val playlist: Playlist? = null, val row: Int = -1, val queue: List<Track> = emptyList(),
                    val source: String = "")

object Nav {
    var tab by mutableStateOf(Tab.HOME)
    var drawerOpen by mutableStateOf(false)
    var carTip by mutableStateOf(false)                         // how to get Sevbify onto Android Auto                     // the profile menu (slides in from the left)
    var motion by mutableStateOf("tab")                         // last move: "push" / "pop" / "tab" (page animations)
    private val stacks = mapOf(Tab.HOME to mutableStateListOf<Screen>(Screen.Home),
                               Tab.SEARCH to mutableStateListOf<Screen>(Screen.Search),
                               Tab.LIBRARY to mutableStateListOf<Screen>(Screen.Library))
    val stack get() = stacks.getValue(tab)
    val top: Screen get() = stack.last()
    var nowPlayingOpen by mutableStateOf(false)
    var queueOpen by mutableStateOf(false)
    var songMenu by mutableStateOf<SongMenu?>(null)
    var playlistMenu by mutableStateOf<Playlist?>(null)
    var folderMenu by mutableStateOf<String?>(null)
    var renameTitle by mutableStateOf("Name")
    var renameButton by mutableStateOf("Save")
    var addTo by mutableStateOf<List<Track>?>(null)            // "Add to playlist" picker
    var flowFor by mutableStateOf<com.sevbify.app.Playlist?>(null)   // Flow this playlist… (choose how it flows)
    var savedIn by mutableStateOf<Track?>(null)                // Spotify's "Saved in": tick the playlists a song is in
    var toast by mutableStateOf("")
    var shareFor by mutableStateOf<Track?>(null)               // the share sheet
    var hideNoteOpen by mutableStateOf(false)
    var wrappedOpen by mutableStateOf(false)
    /** The playlist open in "Edit playlist" (drawn over the whole app), or null. */
    var editing by mutableStateOf<com.sevbify.app.Playlist?>(null)
    var sleepOpen by mutableStateOf(false)                      // Sleep timer choices                    // Your Wrapped (listening stats)                   // first Hide song: where to undo it
    var coverFor by mutableStateOf<com.sevbify.app.Playlist?>(null)
    var changeSourceFor by mutableStateOf<com.sevbify.app.Playlist?>(null)  // Change source link…
    var coverSheetFor by mutableStateOf<com.sevbify.app.Playlist?>(null)    // Cover picture… (previous, photos, song covers)
    var creditsFor by mutableStateOf<Track?>(null)                 // View credits    // Choose cover picture: waiting for the photo picker
    var supportShow by mutableStateOf<Show?>(null)              // a podcast's own support links
    var supportFor by mutableStateOf<Track?>(null)             // "Support the artist": where to buy from them
    var chosicFor by mutableStateOf<Pair<String, String>?>(null)   // (playlist id, Spotify link): get past 100 songs
    var previewFor by mutableStateOf<Track?>(null)             // the song menu's 30-second Preview window
    var connectOpen by mutableStateOf(false)                    // Connect (audio output / Bluetooth)
    var lyricsOpen by mutableStateOf(false)                     // full-screen lyrics
    var confirm by mutableStateOf<Triple<String, String, () -> Unit>?>(null)
    var rename by mutableStateOf<Pair<String, (String) -> Unit>?>(null)

    fun go(screen: Screen) { motion = "push"; stack.add(screen) }
    fun switch(t: Tab) {
        motion = if (tab == t) "pop" else "tab"
        if (tab == t && stack.size > 1) { while (stack.size > 1) stack.removeAt(stack.size - 1) }   // tap again: back to the top
        else if (tab == t && t == Tab.SEARCH) { SearchState.active = true; SearchState.wantFocus = true }                          // tap Search again: open search (keyboard)
        tab = t
    }
    fun back(): Boolean {
        if (drawerOpen) { drawerOpen = false; return true }
        if (lyricsOpen) { lyricsOpen = false; return true }
        if (nowPlayingOpen) { nowPlayingOpen = false; return true }
        if (stack.size > 1) { motion = "pop"; stack.removeAt(stack.size - 1); return true }
        if (tab == Tab.SEARCH && SearchState.active) { SearchState.active = false; SearchState.query = ""; return true }
        if (tab != Tab.HOME) { motion = "tab"; tab = Tab.HOME; return true }
        return false
    }
    fun say(text: String) { toast = text }
}


/** Spotify's ⊕ / ✓: the first tap saves the song to Liked Songs; once saved, the tap opens "Saved in", where you
 *  tick or untick Liked Songs and any of your playlists. */
fun saveTap(t: Track) {
    if (t.isItem) {                         // podcast episode / audiobook chapter: Your Episodes
        val on = !com.sevbify.app.Library.isSavedEpisode(t)
        com.sevbify.app.Library.saveEpisode(t, on)
        Nav.say(if (on) "Saved to Your Episodes" else "Removed from Your Episodes"); return
    }
    if (!com.sevbify.app.Library.isLiked(t) && com.sevbify.app.Library.playlists.none { pl -> pl.origin != "liked" && pl.tracks.any { it.matchKey == t.matchKey } }) {
        com.sevbify.app.Library.toggleLike(t); Nav.say("Added to Liked Songs")
    } else Nav.savedIn = t
}

/** Saved anywhere (Liked Songs or a playlist of yours): the button shows a green ✓. */
fun isSaved(t: Track): Boolean = if (t.isItem) com.sevbify.app.Library.isSavedEpisode(t) else com.sevbify.app.Library.playlists.any { pl -> pl.tracks.any { it.matchKey == t.matchKey } }
