import Foundation

/// The rules for carrying on after the app was left or closed, that need no phone: what to do with the saved session
/// when the app opens, and which part of a long queue is worth keeping. (The same rules as SessionLogic.kt.)
enum SessionLogic {
    static let finding = "finding"      // a song was chosen and Sevbify was still finding it
    static let playing = "playing"
    static let paused = "paused"

    /// A song that was still being found is carried on with (and plays) when you are back within this long (seconds).
    static let continueWithin: Double = 15 * 60
    /// The most songs of a queue that are kept.
    static let keep = 300

    /// "continue" = find and play it (you chose it moments ago and left before it started); "paused" = show it as the
    /// song you were on, not playing; "none".
    static func onOpen(state: String, savedAt: Double, now: Double, songs: Int) -> String {
        if songs <= 0 { return "none" }
        if state == finding && now >= savedAt && now - savedAt <= continueWithin { return "continue" }
        if state == finding || state == playing || state == paused { return "paused" }
        return "none"
    }

    /// The part of a queue of `size` songs to keep around the song at `index`: first...last, at most `keep` songs.
    static func window(size: Int, index: Int, keep: Int = SessionLogic.keep) -> ClosedRange<Int>? {
        if size <= 0 || keep <= 0 { return nil }
        let i = min(max(index, 0), size - 1)
        if size <= keep { return 0...(size - 1) }
        let first = min(max(i - keep / 6, 0), size - keep)
        return first...(first + keep - 1)
    }

    /// Back in the app: find the chosen song again? Yes when it was still wanted, nothing is looking for it any more
    /// and nothing is playing.
    static func retryOnReturn(asked: String, current: String, looking: Bool, playing: Bool) -> Bool {
        !asked.isEmpty && asked == current && !looking && !playing
    }

    /// Where a restored song starts from (seconds): its saved place, unless that is the very start or nearly the end.
    static func startAt(saved: Double, length: Double) -> Double {
        (saved < 5 || (length > 0 && saved > length - 15)) ? 0 : saved
    }
}
