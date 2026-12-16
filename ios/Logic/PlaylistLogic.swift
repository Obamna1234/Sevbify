import Foundation

/// What the rules need to know about a playlist in Your Library.
protocol LibraryRow {
    var rowId: String { get }
    var rowName: String { get }
    var isAlbum: Bool { get }
    var rowFolder: String { get }
    var canPick: Bool { get }             // Liked Songs can't be ticked
    var allDownloaded: Bool { get }       // has songs, and every one is on the iPhone
}

/// The rules behind importing a link again and choosing several playlists, kept free of the screens (only Foundation)
/// so they can be tested on any computer: `swift test --package-path ios` (ios/Package.swift, ios/LogicTests), run by
/// the iPhone build. This folder (ios/Logic) is part of the app too: project.yml lists it next to Sevbify/. The screens call these; they don't keep their own copy. Android has the same rules with the same
/// tests (PlaylistLogic.kt).
enum PlaylistLogic {
    /// Your Library's filter chips, in the order they are shown.
    static let libraryChips = ["playlists", "albums", "podcasts", "downloaded"]

    /// Does Your Library list this playlist? `query` is what was typed in the search, trimmed, in lower case.
    static func matches(_ row: LibraryRow, chip: String, query: String) -> Bool {
        if !query.isEmpty && !row.rowName.lowercased().contains(query) { return false }
        switch chip {
        case "": return true
        case "playlists": return !row.isAlbum
        case "albums": return row.isAlbum
        case "downloaded": return row.allDownloaded
        default: return false             // podcasts: no playlists there
        }
    }

    /// The playlists that are on screen and can be ticked: what "Select all" takes, and the only ones that may stay
    /// ticked. With folders drawn, a playlist inside a closed folder is not on screen.
    static func selectable(_ rows: [LibraryRow], chip: String, query: String, foldersDrawn: Bool,
                           folderOpen: (String) -> Bool) -> Set<String> {
        Set(rows.filter { $0.canPick && matches($0, chip: chip, query: query)
                          && (!foldersDrawn || $0.rowFolder.isEmpty || folderOpen($0.rowFolder)) }.map { $0.rowId })
    }

    /// Ticks the list no longer shows are dropped, so nothing hidden can be acted on.
    static func keepOnly(_ ticked: Set<String>, shown: Set<String>) -> Set<String> { ticked.intersection(shown) }

    /// Each song once, in order (the first of every key stays).
    static func onceEach<T>(_ items: [T], key: (T) -> String) -> [T] {
        var seen = Set<String>()
        return items.filter { seen.insert(key($0)).inserted }
    }

    /// How many entries are repeats of an earlier one.
    static func repeats<T>(_ items: [T], key: (T) -> String) -> Int { items.count - onceEach(items, key: key).count }

    /// A playlist read from its link again. The result is the link's songs in the link's order, then everything else
    /// you had. Rules, each of which was a bug once:
    ///  - an entry you already have is kept as it is (it may be your downloaded file), not replaced by the link's;
    ///  - entries are handed out one for one: two songs that count as the same (a song listed twice, or "Song" and
    ///    "Song - Remastered") stay two rows and never become one row shown twice;
    ///  - nothing you had is ever dropped: songs the link no longer has, and extra copies, follow at the end.
    static func mergeImported<T>(existing: [T], incoming: [T], key: (T) -> String) -> [T] {
        var waiting: [String: [Int]] = [:]                    // for each key, the places of your entries, in order
        for (i, t) in existing.enumerated() { waiting[key(t), default: []].append(i) }
        var taken = [Bool](repeating: false, count: existing.count)
        var out: [T] = []
        out.reserveCapacity(incoming.count + existing.count)
        for t in incoming {
            let k = key(t)
            if var places = waiting[k], !places.isEmpty {
                let i = places.removeFirst()
                waiting[k] = places
                taken[i] = true
                out.append(existing[i])
            } else {
                out.append(t)
            }
        }
        for (i, t) in existing.enumerated() where !taken[i] { out.append(t) }
        return out
    }

    /// "“A”, “B”, “C” and 2 more": the first three names, for a question that must say what it acts on.
    static func names(_ names: [String]) -> String {
        names.prefix(3).map { "“\($0)”" }.joined(separator: ", ") + (names.count > 3 ? " and \(names.count - 3) more" : "")
    }

    /// The name offered for a merged playlist: "A + B", or "A + 3 more"; never longer than 80 characters.
    static func mergedName(_ names: [String]) -> String {
        let full: String
        if names.count < 2 { full = names.first ?? "" }
        else if names.count == 2 { full = "\(names[0]) + \(names[1])" }
        else { full = "\(names[0]) + \(names.count - 1) more" }
        return String(full.prefix(80))
    }

    /// "1 playlist", "2 playlists", "1 song", "0 songs".
    /// Canvas: a clip is a still picture, not a video, when what changes between its whole pictures is next to
    /// nothing: under 15 KB a second (120 kbit/s). A real music video has many times that, even a calm one at low
    /// quality; a still (the cover standing on screen) has a few KB a second at most. Too short to tell: still.
    static func stillPicture(movingBytes: Int, seconds: Double) -> Bool {
        seconds < 1.0 || Double(movingBytes) / seconds < 15_000.0
    }

    static func count(_ n: Int, _ one: String) -> String { "\(n) \(one)\(n == 1 ? "" : "s")" }
}
