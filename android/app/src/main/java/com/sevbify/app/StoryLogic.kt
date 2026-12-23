package com.sevbify.app

/** The rules of the Your Wrapped story that need no screen: where a tap goes, and when a card's bar starts again. */
object StoryLogic {
    /** The card after a tap at x on a page this wide: the left third goes back (never before the first card), the rest
     *  goes on (never past the last). Back works from every card, the last one too. */
    fun tapped(index: Int, n: Int, x: Float, width: Float): Int {
        if (n <= 0) return 0
        val i = index.coerceIn(0, n - 1)
        return if (x < width / 3f) (i - 1).coerceAtLeast(0) else (i + 1).coerceAtMost(n - 1)
    }

    /** Milliseconds a card stays before the next one comes by itself. */
    const val CARD_MS = 6500L

    /** The bar's place [ms] after it stood at [from]: it fills in CARD_MS at an even pace, by the clock. */
    fun barAfter(from: Float, ms: Long): Float = (from + ms.coerceAtLeast(0) / CARD_MS.toFloat()).coerceIn(0f, 1f)

    /** Remembers which card the bar is running for, so a press (pause) does not start it again but a new card does. */
    class Clock {
        var card = -1
        /** Where the bar stands when card [index] is on screen and the bar says [bar]: a card that has just come starts
         *  from 0 (the last card, which never moves on, shows a full bar); the same card as before keeps its place. */
        fun show(index: Int, last: Boolean, bar: Float): Float {
            if (card == index) return if (last) 1f else bar
            card = index
            return if (last) 1f else 0f
        }
    }
}
