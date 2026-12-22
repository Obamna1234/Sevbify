import Foundation

/// Playlist ••• → Change source link: when a playlist may take a new link. The same rule as the PC
/// (core/import_sources.source_change_problem) and Android (SourceLogic.kt), with the same tests. Which pasted text is
/// a good link is checked by the shared Python (import_sources.pick_link) on all three.
enum SourceLogic {
    /// "" when a playlist can take `new` as its source, else why not: it is already that link, or another playlist
    /// already comes from it (a check for new songs would then refresh the wrong one).
    static func problem(current: String, new: String, others: [String]) -> String {
        if new == current { return "That is already this playlist's link" }
        if others.contains(new) { return "Another playlist already comes from that link" }
        return ""
    }

    /// Only a plain https link of a sensible length is ever kept (the same limit the saved library enforces).
    static func keepable(_ link: String) -> Bool { link.hasPrefix("https://") && link.count <= 500 }
}
