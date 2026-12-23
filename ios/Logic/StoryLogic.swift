import Foundation

/// The rules of the Your Wrapped story that need no screen.
enum StoryLogic {
    /// The card a step (-1 back, +1 on) leads to from card `index` of `n`, or nil when there is none that way.
    /// Back works from every card but the first, the last one too.
    static func step(_ index: Int, _ n: Int, _ step: Int) -> Int? {
        let next = index + step
        return (n > 0 && next >= 0 && next < n) ? next : nil
    }

    /// A tap at x on a page this wide: the left third goes back, the rest goes on.
    static func tapStep(x: Double, width: Double) -> Int { x < width / 3 ? -1 : 1 }
}
