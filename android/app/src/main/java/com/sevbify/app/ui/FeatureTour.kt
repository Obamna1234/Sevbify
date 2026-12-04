package com.sevbify.app.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.animateColorAsState
import androidx.compose.animation.core.animateDpAsState
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.aspectRatio
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.systemBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.automirrored.filled.VolumeOff
import androidx.compose.material.icons.automirrored.filled.VolumeUp
import androidx.compose.material.icons.filled.AddCircleOutline
import androidx.compose.material.icons.filled.Close
import androidx.compose.material.icons.filled.Download
import androidx.compose.material.icons.filled.Equalizer
import androidx.compose.material.icons.filled.Headphones
import androidx.compose.material.icons.filled.Lock
import androidx.compose.material.icons.filled.Mic
import androidx.compose.material.icons.filled.MusicVideo
import androidx.compose.material.icons.filled.People
import androidx.compose.material.icons.filled.PlaylistAdd
import androidx.compose.material.icons.filled.Search
import androidx.compose.material.icons.filled.Computer
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.sevbify.app.Library
import com.sevbify.app.tr
import kotlinx.coroutines.launch

/** "How to use Sevbify". On the first start only a small card above the player offers it (Watch the video / Quick tour /
 *  Maybe later); answering it in any way means it never comes back by itself. Settings → About → How to use Sevbify
 *  opens it any time. The guide has two parts: the how-to video (it pauses when you leave the app or close this) and
 *  the Quick tour: swipe or tap Next; each page is one thing most people use, with where to find it. Pictures are drawn
 *  icons, so they look the same on every phone and never show anyone else's music. */
object Tour {
    var open by mutableStateOf(false)
    var fromSettings by mutableStateOf(false)
    var welcome by mutableStateOf(false)        // the small card on the first start
    var startWithVideo by mutableStateOf(true)

    data class Page(val icon: ImageVector, val colour: Color, val title: String, val text: String)

    val pages = listOf(
        Page(Icons.Filled.Headphones, Color(0xFF1ED760), "Welcome to Sevbify",
            "Free music with no account, no ads and no tracking. Your library, playlists and downloads stay on your phone."),
        Page(Icons.Filled.Search, Color(0xFF4F8BFF), "Search and play",
            "Search finds songs, artists, albums, podcasts and audiobooks. Tap any song to play it in full."),
        Page(Icons.Filled.AddCircleOutline, Color(0xFFE91E63), "Save what you like",
            "Tap ⊕ (in the player or next to a song) to add it to Liked Songs or a playlist. ⋮ has more: add to queue, song radio, hide."),
        Page(Icons.Filled.PlaylistAdd, Color(0xFFFF9800), "Playlists and folders",
            "Create (+) makes a playlist or a folder. Import a playlist brings in a Spotify, Apple Music or Deezer playlist from its link."),
        Page(Icons.Filled.Download, Color(0xFF00BFA5), "Download for offline",
            "Tap ↓ on a song or playlist to keep it on your phone. Smart downloads (Settings) can do it for songs you play a lot."),
        Page(Icons.Filled.Mic, Color(0xFF9C27B0), "Podcasts and audiobooks",
            "Follow podcasts and play free audiobooks. Sevbify remembers where you stopped. ⊕ saves an episode to Your Episodes."),
        Page(Icons.Filled.MusicVideo, Color(0xFF3F51B5), "Now Playing",
            "Tap the mini player: lyrics, Canvas loops, the queue, sleep timer and more. Swipe the cover to skip."),
        Page(Icons.Filled.People, Color(0xFFFF5252), "Share and Blend",
            "Share a playlist as a link a friend can add or merge into theirs. Blend mixes your taste with a friend's. No server: the link is the playlist."),
        Page(Icons.Filled.Computer, Color(0xFF607D8B), "Your computer",
            "Settings → Your computer → Pair. Send songs across, see what the computer plays and control it, on your own Wi-Fi."),
        Page(Icons.Filled.Equalizer, Color(0xFF8BC34A), "Your sound",
            "Settings → Playback: equaliser, volume levelling, mono audio and fades between songs."),
        Page(Icons.Filled.Lock, Color(0xFF1ED760), "Private by design",
            "Private session hides what you play. Nothing is sent to anyone. You can open this guide again from Settings → About."),
    )

    /** First start: only a small card above the player ("Watch the video" / "Quick tour" / "Maybe later"). */
    fun showOnFirstStart() { if (!Library.settings.tourSeen) welcome = true }
    fun answerWelcome(choice: String) {
        welcome = false
        Library.settings.tourSeen = true; Library.changed()
        if (choice != "later") { startWithVideo = choice == "video"; fromSettings = false; open = true }
    }
    fun showAgain() { fromSettings = true; startWithVideo = true; open = true }
}

/** The first start's small card, just above the mini player: nothing is covered and it can be ignored. */
@Composable
fun WelcomeCard(modifier: Modifier = Modifier) {
    if (!Tour.welcome) return
    androidx.compose.animation.AnimatedVisibility(visible = Tour.welcome, modifier = modifier,
        enter = androidx.compose.animation.fadeIn() + androidx.compose.animation.slideInVertically { it / 2 }) {
        Column(Modifier.fillMaxWidth().padding(horizontal = 8.dp, vertical = 6.dp).clip(RoundedCornerShape(12.dp))
                .background(Color(0xFF2A2A2A)).padding(start = 16.dp, end = 8.dp, top = 12.dp, bottom = 12.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                androidx.compose.foundation.Image(androidx.compose.ui.res.painterResource(com.sevbify.app.R.drawable.sevbify_logo),
                    null, Modifier.size(28.dp).clip(CircleShape))
                Spacer(Modifier.width(10.dp))
                Text(tr("Welcome to Sevbify"), fontWeight = FontWeight.Bold, style = MaterialTheme.typography.titleMedium,
                     modifier = Modifier.weight(1f))
                IconButton(onClick = { Tour.answerWelcome("later") }, modifier = Modifier.size(32.dp)) {
                    Icon(Icons.Filled.Close, tr("Maybe later"), tint = C.Sub, modifier = Modifier.size(18.dp))
                }
            }
            Text(tr("New here? See how it all works in about a minute."), color = C.Sub,
                 style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(top = 2.dp, bottom = 10.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                Text("▶  " + tr("Watch the video"), color = Color.Black, fontWeight = FontWeight.Bold, maxLines = 1, softWrap = false,
                     modifier = Modifier.clip(RoundedCornerShape(50)).background(C.Green)
                         .clickable { Tour.answerWelcome("video") }.padding(horizontal = 16.dp, vertical = 9.dp))
                Text(tr("Quick tour"), color = C.Text, fontWeight = FontWeight.Bold, maxLines = 1, softWrap = false,
                     modifier = Modifier.clip(RoundedCornerShape(50)).border(1.dp, Color(0xFF727272), RoundedCornerShape(50))
                         .clickable { Tour.answerWelcome("tour") }.padding(horizontal = 16.dp, vertical = 8.dp))
                Spacer(Modifier.weight(1f))
                Text(tr("Maybe later"), color = C.Sub, fontWeight = FontWeight.Bold, maxLines = 1, softWrap = false,
                     modifier = Modifier.clip(RoundedCornerShape(50)).clickable { Tour.answerWelcome("later") }
                         .padding(horizontal = 8.dp, vertical = 8.dp))
            }
        }
    }
}

/** How to use Sevbify, full screen over the app: the video, or the Quick tour's pages. ✕ closes it any time. */
@Composable
fun FeatureTourDialog() {
    if (!Tour.open) return
    val pages = Tour.pages
    val pager = rememberPagerState { pages.size }
    val scope = rememberCoroutineScope()
    fun close() { Tour.open = false }
    var video by remember { mutableStateOf(Tour.startWithVideo) }
    BackHandler { if (!video && pager.currentPage > 0) scope.launch { pager.animateScrollToPage(pager.currentPage - 1) } else close() }
    Box(Modifier.fillMaxSize().background(C.Bg)
        .clickable(interactionSource = remember { MutableInteractionSource() }, indication = null) {}   // nothing behind is tapped
        .systemBarsPadding()) {
        Column(Modifier.fillMaxSize().padding(horizontal = 16.dp, vertical = 8.dp)) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(tr("How to use Sevbify"), style = MaterialTheme.typography.titleLarge, fontWeight = FontWeight.Bold,
                     modifier = Modifier.weight(1f))
                IconButton(onClick = { close() }) { Icon(Icons.Filled.Close, tr("Close"), tint = C.Text) }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(bottom = 12.dp)) {
                listOf(true to "Video", false to "Quick tour").forEach { (v, label) ->
                    val on = video == v
                    Text(tr(label), color = if (on) Color.Black else C.Text, fontWeight = FontWeight.SemiBold,
                         modifier = Modifier.clip(RoundedCornerShape(50)).background(if (on) Color.White else Color(0x22FFFFFF))
                             .clickable { video = v }.padding(horizontal = 16.dp, vertical = 7.dp))
                }
            }
            if (video) {
                HowToVideo(Modifier.weight(1f).fillMaxWidth())
                return@Column
            }
            HorizontalPager(pager, modifier = Modifier.weight(1f).fillMaxWidth()) { i ->
                val p = pages[i]
                Column(Modifier.fillMaxSize(), verticalArrangement = Arrangement.Center) {
                    Box(Modifier.fillMaxWidth().widthIn(max = 420.dp).aspectRatio(1.3f).clip(RoundedCornerShape(24.dp))
                        .background(Brush.linearGradient(listOf(p.colour, p.colour.copy(alpha = 0.35f), Color(0xFF181818)))),
                        contentAlignment = Alignment.Center) {
                        Icon(p.icon, null, tint = Color.White, modifier = Modifier.size(110.dp))
                    }
                    Spacer(Modifier.height(28.dp))
                    Text(p.title, style = MaterialTheme.typography.headlineMedium, fontWeight = FontWeight.Bold)
                    Spacer(Modifier.height(10.dp))
                    Text(p.text, style = MaterialTheme.typography.bodyLarge, color = C.Sub)
                }
            }
            // Page dots: the current one stretches, like Spotify's.
            Row(Modifier.align(Alignment.CenterHorizontally).padding(vertical = 14.dp), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                pages.indices.forEach { i ->
                    val on = i == pager.currentPage
                    val w by animateDpAsState(if (on) 22.dp else 8.dp, label = "dot")
                    val c by animateColorAsState(if (on) C.Green else C.Sub.copy(alpha = 0.5f), label = "dotc")
                    Box(Modifier.height(8.dp).width(w).clip(CircleShape).background(c))
                }
            }
            Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                val last = pager.currentPage == pages.size - 1
                Spacer(Modifier.weight(1f))
                if (pager.currentPage > 0) TextButton(onClick = { scope.launch { pager.animateScrollToPage(pager.currentPage - 1) } }) {
                    Text("Back", color = C.Text)
                }
                Button(onClick = { if (last) close() else scope.launch { pager.animateScrollToPage(pager.currentPage + 1) } },
                       colors = ButtonDefaults.buttonColors(containerColor = C.Green, contentColor = Color.Black)) {
                    Text(if (last) "Start listening" else "Next")
                }
            }
        }
    }
}

/** The how-to video for phones (res/raw/howto.mp4): play/pause and seek on the video, its own volume below.
 *  Your music pauses while it plays; leaving the app or closing the guide pauses / ends it. */
@androidx.annotation.OptIn(markerClass = [androidx.media3.common.util.UnstableApi::class])
@Composable
private fun HowToVideo(modifier: Modifier) {
    val context = androidx.compose.ui.platform.LocalContext.current
    val exo = remember {
        androidx.media3.exoplayer.ExoPlayer.Builder(context).build().apply {
            setMediaItem(androidx.media3.common.MediaItem.fromUri(
                android.net.Uri.parse("android.resource://${context.packageName}/${com.sevbify.app.R.raw.howto}")))
            prepare()
            volume = 0.7f
        }
    }
    var volume by remember { mutableStateOf(0.7f) }
    val owner = @Suppress("DEPRECATION") androidx.compose.ui.platform.LocalLifecycleOwner.current
    androidx.compose.runtime.DisposableEffect(owner) {
        com.sevbify.app.Player.pause()                     // your music doesn't play over the video
        exo.play()
        val watch = androidx.lifecycle.LifecycleEventObserver { _, e ->
            if (e == androidx.lifecycle.Lifecycle.Event.ON_PAUSE || e == androidx.lifecycle.Lifecycle.Event.ON_STOP) exo.pause()
        }
        owner.lifecycle.addObserver(watch)
        onDispose { owner.lifecycle.removeObserver(watch); exo.release() }
    }
    Column(modifier, verticalArrangement = Arrangement.Center) {
        // Android's own video controls, kept simple: play/pause and the timeline only, and they fade away while it
        // plays (tap the video to bring them back). Volume: the phone's buttons, or mute below.
        androidx.compose.ui.viewinterop.AndroidView(
            factory = { androidx.media3.ui.PlayerView(it).apply {
                player = exo; useController = true; keepScreenOn = true
                controllerShowTimeoutMs = 2500; controllerHideOnTouch = true; controllerAutoShow = true
                setShowNextButton(false); setShowPreviousButton(false)
                setShowRewindButton(false); setShowFastForwardButton(false)
                setShowSubtitleButton(false); setShowShuffleButton(false)
                setBackgroundColor(android.graphics.Color.BLACK)
            } },
            modifier = Modifier.fillMaxWidth().aspectRatio(16f / 9f).clip(RoundedCornerShape(12.dp)))
        Row(Modifier.fillMaxWidth().padding(top = 10.dp), verticalAlignment = Alignment.CenterVertically) {
            Text(tr("Tap the video for play, pause and the timeline."), color = C.Sub,
                 style = MaterialTheme.typography.bodySmall, modifier = Modifier.weight(1f))
            IconButton(onClick = { val m = volume > 0f; volume = if (m) 0f else 0.7f; exo.volume = volume }) {
                Icon(if (volume > 0f) Icons.AutoMirrored.Filled.VolumeUp
                     else Icons.AutoMirrored.Filled.VolumeOff,
                     tr(if (volume > 0f) "Mute" else "Unmute"), tint = C.Text)
            }
        }
    }
}
