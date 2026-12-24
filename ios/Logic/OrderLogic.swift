import Foundation

/// Playlist order rules that need no screen: when each song was added, the "Sort by" orders, and the Edit playlist
/// list with Undo and Redo. (The same rules as OrderLogic.kt and core/playlist_order.py, with the same tests.)
enum OrderLogic {
    static let sorts = ["custom", "added", "title", "artist", "album"]
    static let sortNames = ["custom": "Custom order", "added": "Recently added", "title": "Title", "artist": "Artist", "album": "Album"]

    static func sortOrCustom(_ by: String) -> String { sorts.contains(by) ? by : "custom" }

    /// When each of these songs was added: known times are kept, songs that have left are dropped, and a song with no
    /// time gets `now` (tracked: times were already being kept) or 0 (it was there before times were kept).
    static func stamp(keys: [String], added: [String: Double], now: Double, tracked: Bool) -> [String: Double] {
        var out: [String: Double] = [:]
        for k in keys where out[k] == nil {
            if let v = added[k], v.isFinite { out[k] = max(0, v) } else { out[k] = tracked ? now : 0 }
        }
        return out
    }

    /// The places of the songs in the order to show them. "added": newest first, the later one first on a tie; the
    /// others: A to Z ignoring capitals, songs that tie stay in their own order.
    static func order(by: String, keys: [String], titles: [String], artists: [String], albums: [String],
                      added: [String: Double]) -> [Int] {
        let places = Array(keys.indices)
        func text(_ seq: [String], _ i: Int) -> String {
            (i < seq.count ? seq[i] : "").trimmingCharacters(in: .whitespaces).lowercased()
        }
        switch sortOrCustom(by) {
        case "added":
            return places.sorted { a, b in
                let ta = added[keys[a]] ?? 0, tb = added[keys[b]] ?? 0
                return ta != tb ? ta > tb : a > b
            }
        case "title":
            return places.sorted { a, b in
                let x = text(titles, a), y = text(titles, b)
                return x != y ? x < y : a < b
            }
        case "artist":
            return places.sorted { a, b in
                let x = text(artists, a), y = text(artists, b)
                if x != y { return x < y }
                let p = text(albums, a), q = text(albums, b)
                return p != q ? p < q : a < b
            }
        case "album":
            return places.sorted { a, b in
                let x = text(albums, a), y = text(albums, b)
                return x != y ? x < y : a < b
            }
        default:
            return places
        }
    }

    /// The list on the Edit playlist screen: every change can be undone and redone; nothing touches the real playlist
    /// until Save. Items are the songs' places in the playlist as it was when editing began.
    struct EditList: Equatable {
        private(set) var items: [Int]
        private let start: [Int]
        private var history: [[Int]] = []
        private var undone: [[Int]] = []

        init(count: Int) { items = Array(0..<max(0, count)); start = items }

        var changed: Bool { items != start }
        var canUndo: Bool { !history.isEmpty }
        var canRedo: Bool { !undone.isEmpty }

        private mutating func set(_ next: [Int]) {
            if next == items { return }
            history.append(items)
            if history.count > 200 { history.removeFirst() }
            undone.removeAll()
            items = next
        }

        /// Drag the row at `from` to stand at `to`.
        mutating func move(from: Int, to: Int) {
            guard items.indices.contains(from) else { return }
            var list = items
            let it = list.remove(at: from)
            list.insert(it, at: min(max(to, 0), list.count))
            set(list)
        }

        mutating func remove(at: Int) {
            guard items.indices.contains(at) else { return }
            var list = items
            list.remove(at: at)
            set(list)
        }

        mutating func removeMany(_ rows: Set<Int>) {
            set(items.enumerated().filter { !rows.contains($0.offset) }.map(\.element))
        }

        /// Move the ticked rows together, in the order they stand in, so the first of them lands at row `to`.
        mutating func moveMany(_ rows: Set<Int>, to: Int) {
            let picked = items.enumerated().filter { rows.contains($0.offset) }.map(\.element)
            if picked.isEmpty { return }
            let before = items.enumerated().filter { !rows.contains($0.offset) && $0.offset < to }.map(\.element)
            let after = items.enumerated().filter { !rows.contains($0.offset) && $0.offset >= to }.map(\.element)
            set(before + picked + after)
        }

        mutating func undo() { if let last = history.popLast() { undone.append(items); items = last } }
        mutating func redo() { if let next = undone.popLast() { history.append(items); items = next } }
    }
}
