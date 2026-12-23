package com.sevbify.app.ui

import androidx.activity.compose.BackHandler
import androidx.compose.animation.core.Animatable
import androidx.compose.animation.core.FastOutSlowInEasing
import androidx.compose.animation.core.LinearEasing
import androidx.compose.animation.core.RepeatMode
import androidx.compose.animation.core.infiniteRepeatable
import androidx.compose.animation.core.rememberInfiniteTransition
import androidx.compose.animation.core.animateFloat
import androidx.compose.animation.core.tween
import androidx.compose.foundation.Canvas
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.navigationBarsPadding
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Close
import androidx.compose.material3.Icon
import androidx.compose.material3.IconButton
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.drawscope.rotate
import androidx.compose.ui.graphics.graphicsLayer
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.Dp
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.sevbify.app.Bridge
import com.sevbify.app.Library
import com.sevbify.app.StoryLogic
import com.sevbify.app.Track
import com.sevbify.app.tr
import kotlinx.coroutines.delay
import org.json.JSONObject
import kotlin.math.cos
import kotlin.math.sin

/** Your Wrapped as a story, like Spotify's: full-screen cards one after another, each in its own bold colour, with
 *  progress bars along the top. Tap the right side for the next card, the left to go back; each moves on by itself.
 *  The cards come from core/wrapped.py (the same as on the computer), worked out on this phone. */
@Composable
fun WrappedDialog(onClose: () -> Unit) {
    var period by remember { mutableStateOf("This year") }
    var st by remember { mutableStateOf<JSONObject?>(null) }
    var index by remember { mutableIntStateOf(0) }
    val progress = remember { Animatable(0f) }
    var paused by remember { mutableStateOf(false) }
    val clock = remember { StoryLogic.Clock() }
    LaunchedEffect(period) {
        clock.card = -1
        st = try { Bridge.obj("wrapped", Library.listensJson(), period) } catch (e: Exception) {
            if (e is kotlinx.coroutines.CancellationException) throw e
            JSONObject()
        }
        index = 0
    }
    val cards = st?.optJSONArray("story")
    val n = cards?.length() ?: 0
    val card = if (n > 0) cards!!.getJSONObject(index.coerceIn(0, n - 1)) else null
    val last = card?.optString("kind") == "summary"
    // the card's bar fills up, then the next card comes
    LaunchedEffect(index, n, paused, st) {              // st: another time span starts its first card's bar again
        if (n == 0) return@LaunchedEffect
        // A new card starts its bar from nothing (the last card's is full); a press only pauses it. The last card counts
        // as a card too: forgetting that made going back from it jump straight forward again.
        progress.snapTo(clock.show(index, last, progress.value))
        if (paused || last) return@LaunchedEffect
        // Timed by the clock, not by an animation: with the phone's animations switched off (an accessibility setting)
        // an animation ends at once, and every card flew past straight to the last one.
        val from = progress.value
        val t0 = android.os.SystemClock.uptimeMillis()
        while (true) {
            val p = StoryLogic.barAfter(from, android.os.SystemClock.uptimeMillis() - t0)
            progress.snapTo(p)
            if (p >= 1f) break
            delay(33)
        }
        if (index < n - 1) index += 1
    }
    // Drawn in the app's own window (like the feature tour), not a Dialog: a Dialog's window is not told where the status
    // bar and the phone's own buttons are on every phone, so the page sat too low and its button under those buttons.
    BackHandler { onClose() }
    run {
        Box(Modifier.fillMaxSize().background(Color.Black).pointerInput(Unit) { detectTapGestures { } }) {
            if (card == null) {
                Text(tr(if (st == null) "Working it out…" else "Couldn't work it out. Try again later."), color = C.Sub,
                     modifier = Modifier.align(Alignment.Center))
                IconButton(onClick = onClose, modifier = Modifier.align(Alignment.TopEnd).statusBarsPadding().padding(8.dp)) {
                    Icon(Icons.Filled.Close, "Close", tint = Color.White)       // always a way out, even with nothing to show
                }
            } else {
                StoryCard(card, Modifier.fillMaxSize().pointerInput(n) {
                    detectTapGestures(
                        onPress = { paused = true; tryAwaitRelease(); paused = false },
                        onTap = { o -> index = StoryLogic.tapped(index, n, o.x, size.width.toFloat()) })
                }, key = "$period/$index")
                Column(Modifier.fillMaxWidth().statusBarsPadding().padding(horizontal = 10.dp, vertical = 8.dp)) {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.spacedBy(4.dp)) {
                        val fg = hexColour(card.optString("fg"))
                        for (i in 0 until n) {
                            val done = if (i < index) 1f else if (i > index) 0f else progress.value
                            Box(Modifier.weight(1f).height(3.dp).clip(RoundedCornerShape(2.dp)).background(fg.copy(alpha = 0.3f))) {
                                Box(Modifier.fillMaxWidth(done).height(3.dp).background(fg))
                            }
                        }
                    }
                    Row(Modifier.fillMaxWidth().padding(top = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                        Row(Modifier.weight(1f).horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                            listOf("4 weeks", "6 months", "This year", "All time").forEach { p ->
                                val on = p == period
                                Text(tr(p), color = if (on) Color.Black else Color.White, fontSize = 13.sp, fontWeight = FontWeight.Bold,
                                     maxLines = 1, softWrap = false,
                                     modifier = Modifier.clip(RoundedCornerShape(50)).background(if (on) Color.White else Color(0x33000000))
                                         .clickable { period = p }.padding(horizontal = 12.dp, vertical = 6.dp))
                            }
                        }
                        IconButton(onClick = onClose) {
                            Box(Modifier.size(34.dp).clip(CircleShape).background(Color(0x55000000)), contentAlignment = Alignment.Center) {
                                Icon(Icons.Filled.Close, "Close", tint = Color.White)
                            }
                        }
                    }
                }
                if (last) {
                    val top = st?.optJSONArray("top_50")
                    Row(Modifier.align(Alignment.BottomCenter).navigationBarsPadding().padding(bottom = 24.dp)) {
                        if ((top?.length() ?: 0) > 0) {
                            Text(tr("Make a “Your Top Songs” playlist"), color = Color.Black, fontWeight = FontWeight.Bold,
                                 modifier = Modifier.clip(RoundedCornerShape(50)).background(C.Green).clickable {
                                     val tracks = (0 until top!!.length()).map { top.getJSONObject(it) }
                                         .map { Track(title = it.optString("title"), artist = it.optString("artist")) }
                                     Library.newPlaylist("Your Top Songs (${period})", tracks)
                                     onClose()
                                 }.padding(horizontal = 20.dp, vertical = 12.dp))
                        }
                    }
                }
            }
        }
    }
}

fun hexColour(s: String, fallback: Color = Color.White): Color =
    try { Color(android.graphics.Color.parseColor(s)) } catch (_: Exception) { fallback }

@Composable
private fun StoryCard(c: JSONObject, modifier: Modifier, key: String) {
    val bg = hexColour(c.optString("bg"), Color.Black)
    val fg = hexColour(c.optString("fg"))
    val accent = hexColour(c.optString("accent"), C.Green)
    val enter = remember(key) { Animatable(0f) }
    LaunchedEffect(key) { enter.animateTo(1f, tween(700, easing = FastOutSlowInEasing)) }
    val drift by rememberInfiniteTransition(label = "drift").animateFloat(0f, 6.283f,
        infiniteRepeatable(tween(24000, easing = LinearEasing), RepeatMode.Restart), label = "t")
    val seed = c.optString("name").sumOf { it.code }
    BoxWithConstraints(modifier.background(bg)) {
        val u: Dp = maxWidth / 100
        // big soft shapes drifting behind the words
        Canvas(Modifier.fillMaxSize()) {
            for (k in 0 until 3) {
                val a = seed * 0.7f + k * 2.1f
                val cx = size.width * (0.5f + 0.42f * sin(a + drift * (k + 1) / 2f))
                val cy = size.height * (0.5f + 0.38f * cos(a * 1.3f + drift * 0.8f * (k + 1) / 2f))
                val r = size.width * (0.55f - 0.13f * k) * (0.8f + 0.2f * enter.value)
                val col = accent.copy(alpha = if (k == 0) 0.18f else 0.12f)
                if ((seed + k) % 2 == 1) drawCircle(col, r, Offset(cx, cy))
                else rotate((seed * 13 + k * 40).toFloat() + drift * 57f / 4f, Offset(cx, cy)) {
                    drawRoundRect(col, Offset(cx - r, cy - r * 0.6f), Size(r * 2, r * 1.2f), CornerRadius(r * 0.2f))
                }
            }
        }
        val e = enter.value
        Column(Modifier.fillMaxSize().statusBarsPadding().navigationBarsPadding().padding(top = 90.dp, start = u * 8, end = u * 8, bottom = 100.dp)
                .graphicsLayer { alpha = e; translationY = (1 - e) * 60f },
               verticalArrangement = if (c.optString("kind") in listOf("intro", "big")) Arrangement.Center else Arrangement.Top) {
            val kind = c.optString("kind")
            val lines = c.optJSONArray("lines")
            val items = c.optJSONArray("items")
            when (kind) {
                "intro", "big" -> {
                    if (c.optString("kicker").isNotEmpty()) Text(tr(c.optString("kicker")), color = fg, fontSize = (5.6f * u.value).sp, fontWeight = FontWeight.Bold)
                    Spacer(Modifier.height(10.dp))
                    val big = c.optString("big")
                    val size = when { big.length > 22 -> 11f; big.length > 12 -> 14f; else -> 18f }
                    Text(big, color = if (kind == "big") accent else fg, fontSize = (size * u.value).sp, fontWeight = FontWeight.Black,
                         lineHeight = (size * 1.02f * u.value).sp, maxLines = 4, overflow = TextOverflow.Ellipsis)
                    if (c.optString("title").isNotEmpty())
                        Text(tr(c.optString("title")), color = fg, fontSize = (7.5f * u.value).sp, fontWeight = FontWeight.Black)
                    Spacer(Modifier.height(14.dp))
                    for (i in 0 until (lines?.length() ?: 0))
                        Text(lines!!.optString(i), color = fg, fontSize = (4.8f * u.value).sp, fontWeight = FontWeight.SemiBold,
                             modifier = Modifier.padding(bottom = 6.dp))
                }
                "list" -> {
                    Text(tr(c.optString("title")), color = fg, fontSize = (8.5f * u.value).sp, fontWeight = FontWeight.Black)
                    Spacer(Modifier.height(18.dp))
                    for (i in 0 until (items?.length() ?: 0)) {
                        val row = items!!.getJSONObject(i)
                        Row(Modifier.padding(vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                            Text("${i + 1}", color = accent, fontSize = (9f * u.value).sp, fontWeight = FontWeight.Black,
                                 modifier = Modifier.width(u * 12))
                            Column {
                                Text(row.optString("title"), color = fg, fontSize = (5.6f * u.value).sp, fontWeight = FontWeight.Bold,
                                     maxLines = 1, overflow = TextOverflow.Ellipsis)
                                if (row.optString("sub").isNotEmpty())
                                    Text(row.optString("sub"), color = fg.copy(alpha = 0.7f), fontSize = (4f * u.value).sp, maxLines = 1,
                                         overflow = TextOverflow.Ellipsis)
                            }
                        }
                    }
                }
                else -> {   // summary
                    Text(c.optString("kicker"), color = accent, fontSize = (5.4f * u.value).sp, fontWeight = FontWeight.Black)
                    Spacer(Modifier.height(18.dp))
                    val nArt = c.optInt("artists")
                    Row(Modifier.fillMaxWidth()) {
                        listOf("Top artists" to (0 until nArt), "Top songs" to (nArt until (items?.length() ?: 0))).forEach { (head, range) ->
                            Column(Modifier.weight(1f).padding(end = 6.dp)) {
                                Text(tr(head), color = fg.copy(alpha = 0.7f), fontSize = (4.2f * u.value).sp, fontWeight = FontWeight.Bold)
                                Spacer(Modifier.height(6.dp))
                                range.forEachIndexed { k, i ->
                                    Text("${k + 1}  ${items!!.getJSONObject(i).optString("title")}", color = fg, fontSize = (4.8f * u.value).sp,
                                         fontWeight = FontWeight.Bold, maxLines = 1, overflow = TextOverflow.Ellipsis,
                                         modifier = Modifier.padding(vertical = 3.dp))
                                }
                            }
                        }
                    }
                    Spacer(Modifier.height(26.dp))
                    Text(tr("Minutes listened"), color = fg.copy(alpha = 0.7f), fontSize = (4.2f * u.value).sp, fontWeight = FontWeight.Bold)
                    Text(c.optString("big"), color = accent, fontSize = (18f * u.value).sp, fontWeight = FontWeight.Black)
                    for (i in 0 until (lines?.length() ?: 0))
                        Text(lines!!.optString(i), color = fg, fontSize = (6f * u.value).sp, fontWeight = FontWeight.Black)
                    Spacer(Modifier.weight(1f))
                    Text("SEVBIFY", color = fg.copy(alpha = 0.7f), fontSize = (3.8f * u.value).sp, fontWeight = FontWeight.Bold)
                }
            }
        }
    }
}
