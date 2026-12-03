package com.sevbify.app.ui

import androidx.compose.animation.AnimatedVisibility
import androidx.compose.animation.fadeIn
import androidx.compose.animation.fadeOut
import androidx.compose.foundation.background
import androidx.compose.foundation.gestures.detectVerticalDragGestures
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxScope
import androidx.compose.foundation.layout.fillMaxHeight
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.offset
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.onSizeChanged
import androidx.compose.ui.platform.LocalDensity
import androidx.compose.ui.unit.IntOffset
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** A list with Spotify's quick-scroll handle: on long lists a handle appears at the right edge while you scroll;
 *  hold it and drag to jump through the list. It fades away a moment after you stop. */
@Composable
fun FastScrollBox(state: LazyListState, content: @Composable BoxScope.() -> Unit) {
    Box(Modifier.fillMaxSize()) {
        content()
        FastScroller(state, Modifier.align(Alignment.CenterEnd))
    }
}

@Composable
private fun FastScroller(state: LazyListState, modifier: Modifier) {
    val total = state.layoutInfo.totalItemsCount
    val visible = state.layoutInfo.visibleItemsInfo.size
    if (total < 40 || visible == 0 || total <= visible * 2) return       // short lists scroll fine by hand
    var dragging by remember { mutableStateOf(false) }
    var shown by remember { mutableStateOf(false) }
    var trackPx by remember { mutableStateOf(1) }
    val scope = rememberCoroutineScope()
    val scrolling = state.isScrollInProgress
    LaunchedEffect(scrolling, dragging) {
        if (scrolling || dragging) shown = true else { delay(1500); shown = false }
    }
    val handle = 56.dp
    val handlePx = with(LocalDensity.current) { handle.toPx() }
    val range = (total - visible).coerceAtLeast(1)
    val fraction = (state.firstVisibleItemIndex.toFloat() / range).coerceIn(0f, 1f)

    fun jump(y: Float) {
        val f = ((y - handlePx / 2) / (trackPx - handlePx).coerceAtLeast(1f)).coerceIn(0f, 1f)
        scope.launch { state.scrollToItem((f * range).toInt()) }
    }

    AnimatedVisibility(shown, modifier = modifier.fillMaxHeight().padding(vertical = 96.dp), enter = fadeIn(), exit = fadeOut()) {
        Box(Modifier.fillMaxHeight().width(36.dp).onSizeChanged { trackPx = it.height }
                .pointerInput(total) {
                    detectVerticalDragGestures(
                        onDragStart = { dragging = true; jump(it.y) },
                        onDragEnd = { dragging = false }, onDragCancel = { dragging = false },
                    ) { change, _ -> change.consume(); jump(change.position.y) }
                }) {
            Box(Modifier.align(Alignment.TopEnd)
                    .offset { IntOffset(0, (fraction * (trackPx - handlePx)).toInt()) }
                    .padding(end = 4.dp).size(width = if (dragging) 8.dp else 6.dp, height = handle)
                    .clip(RoundedCornerShape(4.dp)).background(if (dragging) C.Green else Color(0xFFB3B3B3)))
        }
    }
}
