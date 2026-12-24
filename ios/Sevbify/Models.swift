import Foundation

/// A song (or podcast episode / audiobook chapter). Either a file on this iPhone (localPath set) or one you don't
/// have yet, which streams in full while online and can be downloaded - the same idea as the other apps.
struct Track: Codable, Hashable, Identifiable {
    var uid = UUID()
    var title: String
    var artist: String
    var album = ""
    var durationMs = 0
    var coverUrl = ""
    var previewUrl = ""
    var streamUrl = ""
    var downloadUrl = ""
    var source = ""
    var sourceId = ""
    var pageUrl = ""
    var genre = ""
    var explicit = false
    var key = ""
    /// "docs:Music/Artist/Song.m4a" (inside Sevbify's own folder) or "link:<folder id>/<path>" (a folder you added).
    var localPath = ""
    var localArt = ""

    var id: UUID { uid }
    var isLocal: Bool { !localPath.isEmpty }
    /// Podcast episodes, audiobook chapters and YouTube episodes (they remember where you stopped).
    var isItem: Bool { ["podcast", "audiobook", "youtube"].contains(source) }
    var itemKey: String { isItem ? "\(source):\(sourceId)" : "" }
    var matchKey: String { key.isEmpty ? Track.matchKey(artist, title) : key }
    /// The cover to show: this song's own, else (a song from a link or a Blend with no cover of its own) the cover
    /// of your copy of it on the iPhone, like Spotify showing the album art everywhere.
    var art: String {
        if !localArt.isEmpty { return localArt }
        if !coverUrl.isEmpty { return coverUrl }
        return LocalArt.byKey[matchKey] ?? ""          // also a song of yours remembered without its cover (Recently played)
    }

    init(title: String, artist: String) { self.title = title; self.artist = artist }

    init(dict d: [String: Any]) {
        func s(_ k: String) -> String { (d[k] as? String) ?? (d[k].map { "\($0)" } ?? "") }
        title = s("title"); artist = s("artist"); album = s("album")
        durationMs = (d["duration_ms"] as? NSNumber)?.intValue ?? 0
        coverUrl = s("cover_url"); previewUrl = s("preview_url"); streamUrl = s("stream_url")
        downloadUrl = s("download_url"); source = s("source"); sourceId = s("source_id"); pageUrl = s("page_url")
        genre = s("genre"); explicit = (d["explicit"] as? Bool) ?? false; key = s("key")
        localPath = s("local_path"); localArt = s("local_art")
    }

    /// The form the shared Python code understands (OnlineTrack.to_dict).
    var dict: [String: Any] {
        var d: [String: Any] = ["title": title, "artist": artist]
        if !album.isEmpty { d["album"] = album }
        if durationMs > 0 { d["duration_ms"] = durationMs }
        for (k, v) in [("cover_url", coverUrl), ("preview_url", previewUrl), ("stream_url", streamUrl),
                       ("download_url", downloadUrl), ("source", source), ("source_id", sourceId),
                       ("page_url", pageUrl), ("genre", genre), ("key", key)] where !v.isEmpty { d[k] = v }
        if explicit { d["explicit"] = true }
        return d
    }

    // Old saves stay readable when fields are added: everything except title/artist is optional.
    enum CodingKeys: String, CodingKey {
        case title, artist, album, durationMs, coverUrl, previewUrl, streamUrl, downloadUrl, source, sourceId,
             pageUrl, genre, explicit, key, localPath, localArt
    }

    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        func s(_ k: CodingKeys) -> String { (try? c.decodeIfPresent(String.self, forKey: k)) ?? "" }
        title = s(.title); artist = s(.artist); album = s(.album)
        durationMs = (try? c.decodeIfPresent(Int.self, forKey: .durationMs)) ?? 0
        coverUrl = s(.coverUrl); previewUrl = s(.previewUrl); streamUrl = s(.streamUrl); downloadUrl = s(.downloadUrl)
        source = s(.source); sourceId = s(.sourceId); pageUrl = s(.pageUrl); genre = s(.genre)
        explicit = (try? c.decodeIfPresent(Bool.self, forKey: .explicit)) ?? false
        key = s(.key); localPath = s(.localPath); localArt = s(.localArt)
    }

    static func == (a: Track, b: Track) -> Bool { a.uid == b.uid }
    func hash(into h: inout Hasher) { h.combine(uid) }

    /// A copy with its own identity (the same song can be in a list twice).
    func fresh() -> Track { var t = self; t.uid = UUID(); return t }

    /// Same idea as core/online/models.match_key: first artist + title, lower-case, without versions.
    /// core/online/models.normalise_text, line for line (the core's own key is used whenever it's available).
    static func normalise(_ text: String) -> String {
        var s = text.precomposedStringWithCompatibilityMapping.lowercased()
        let rx: [String] = [#"\s*[(\[](feat\.?|ft\.?|featuring|with)\b[^)\]]*[)\]]"#,
                            #"\s+-\s+(\d{4}\s+)?(remaster(ed)?|single version|radio edit|original mix|mono|stereo)\b.*$"#,
                            #"\s*[(\[][^)\]]*(remaster(ed)?|version|edit|mix)\b[^)\]]*[)\]]"#]
        for r in rx { s = s.replacingOccurrences(of: r, with: "", options: [.regularExpression, .caseInsensitive]) }
        s = s.decomposedStringWithCompatibilityMapping.unicodeScalars
            .filter { !CharacterSet.nonBaseCharacters.contains($0) }.map(String.init).joined()
        s = s.replacingOccurrences(of: "&", with: " and ")
        s = s.replacingOccurrences(of: #"[^\p{L}\p{N}_\s]"#, with: " ", options: .regularExpression)
        s = s.trimmingCharacters(in: .whitespaces)
        s = s.replacingOccurrences(of: #"^the\s+"#, with: "", options: .regularExpression)
        s = s.replacingOccurrences(of: #"\s+"#, with: " ", options: .regularExpression)
        return s.trimmingCharacters(in: .whitespaces)
    }

    /// Same as core/online/models.match_key: first artist + title, without featuring and version notes.
    static func matchKey(_ artist: String, _ title: String) -> String {
        // Cut very long tags first (as the core does): the rules slow down a lot on thousands of characters.
        let artist = String(artist.prefix(300)), title = String(title.prefix(400))
        let first = artist.replacingOccurrences(of: #"\s*(,|;| x | feat\.? | ft\.? |&)\s*.*$"#, with: "",
                                                options: [.regularExpression, .caseInsensitive])
        return "\(normalise(first))|\(normalise(title))"
    }

}

struct Playlist: Codable, Identifiable, Hashable {
    var id = UUID().uuidString
    var name: String
    var tracks: [Track] = []
    var coverUrl = ""
    var created = Date().timeIntervalSince1970
    var lastPlayed: Double = 0
    var pinned = false
    /// "" made in Sevbify, or imported: "spotify" | "apple" | "deezer" | "jamendo" | "soundcloud" | "file"
    var origin = ""
    var folder = ""                 // kept from a profile made on another device (Your Library folders)
    var description = ""            // Edit description (shown under the name)
    var coverHistory: [String] = [] // the last 3 covers before this one ("" = automatic), to go back to
    var kind = ""                   // "" a playlist, or "album" (an album saved from its link, like Spotify's Albums)
    var sourceLink = ""             // the link it was imported from (for "Check for new songs"); "" otherwise
    var sort = ""                   // how its songs are shown: "" (your own order), "added", "title", "artist", "album"
    var added: [String: Double] = [:]   // when each song was added (matchKey → seconds; 0 = before times were kept)
    var addedKnown = true           // false for a save made before times were kept: songs count as added in their order

    init(name: String, tracks: [Track] = []) { self.name = name; self.tracks = tracks }

    /// Bring `added` up to date with the songs: new ones get the time now, ones that left are dropped.
    mutating func stampAdded(now: Double = Date().timeIntervalSince1970) {
        let next = OrderLogic.stamp(keys: tracks.map(\.matchKey), added: added, now: now, tracked: addedKnown)
        if next != added { added = next }
        if !addedKnown { addedKnown = true }
    }

    /// The songs in the order to show (and play) them, following `sort`.
    var shown: [Track] {
        let by = OrderLogic.sortOrCustom(sort)
        if by == "custom" { return tracks }
        let times = OrderLogic.stamp(keys: tracks.map(\.matchKey), added: added, now: Date().timeIntervalSince1970, tracked: addedKnown)
        return OrderLogic.order(by: by, keys: tracks.map(\.matchKey), titles: tracks.map(\.title), artists: tracks.map(\.artist),
                                albums: tracks.map(\.album), added: times).map { tracks[$0] }
    }

    enum CodingKeys: String, CodingKey { case id, name, tracks, coverUrl, created, lastPlayed, pinned, origin, folder, description, coverHistory, kind, sourceLink, sort, added }
    init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        id = (try? c.decode(String.self, forKey: .id)) ?? UUID().uuidString
        name = (try? c.decode(String.self, forKey: .name)) ?? "Playlist"
        tracks = (try? c.decode([Track].self, forKey: .tracks)) ?? []
        coverUrl = (try? c.decode(String.self, forKey: .coverUrl)) ?? ""
        created = (try? c.decode(Double.self, forKey: .created)) ?? 0
        lastPlayed = (try? c.decode(Double.self, forKey: .lastPlayed)) ?? 0
        pinned = (try? c.decode(Bool.self, forKey: .pinned)) ?? false
        origin = (try? c.decode(String.self, forKey: .origin)) ?? ""
        folder = (try? c.decode(String.self, forKey: .folder)) ?? ""
        description = String(((try? c.decode(String.self, forKey: .description)) ?? "").prefix(300))
        kind = ((try? c.decode(String.self, forKey: .kind)) ?? "") == "album" ? "album" : ""
        let from = (try? c.decode(String.self, forKey: .sourceLink)) ?? ""
        sourceLink = from.hasPrefix("https://") && from.count <= 500 ? from : ""
        let by = OrderLogic.sortOrCustom((try? c.decode(String.self, forKey: .sort)) ?? "")
        sort = by == "custom" ? "" : by
        if let times = try? c.decode([String: Double].self, forKey: .added) {
            let keys = Set(tracks.map(\.matchKey))
            added = times.filter { keys.contains($0.key) && $0.value.isFinite }.mapValues { max(0, $0) }
        } else {
            addedKnown = false
        }
        coverHistory = Array(((try? c.decode([String].self, forKey: .coverHistory)) ?? [])
            .filter { $0.isEmpty || $0.hasPrefix("https://") || $0.hasPrefix("cover:") || $0.hasPrefix("file:") }.prefix(3))
    }

    /// Change the cover, remembering the one it had (up to 3 back, no time limit). Returns a picture you chose that
    /// is no longer needed (dropped off the last 3), so its file can be deleted.
    mutating func setCover(_ url: String) -> String? {
        guard url != coverUrl else { return nil }
        coverHistory.removeAll { $0 == coverUrl || $0 == url }
        coverHistory.insert(coverUrl, at: 0)
        var dropped: String?
        while coverHistory.count > 3 {
            let d = coverHistory.removeLast()
            if d.hasPrefix("cover:") { dropped = d }
        }
        coverUrl = url
        return dropped
    }

    static func == (a: Playlist, b: Playlist) -> Bool { a.id == b.id }
    func hash(into h: inout Hasher) { h.combine(id) }

    /// Spotify's picture for a playlist without one (same rule as core/playlist_cover.py): the covers of the
    /// first 4 different albums as a 2x2 grid; fewer than 4 → the first song's cover alone.
    var covers: [String] {
        if coverUrl.hasPrefix("cover:") {          // a picture you chose, kept in the app's own folder
            let name = String(coverUrl.dropFirst(6)).replacingOccurrences(of: "/", with: "")
            return [Library.support.appendingPathComponent("covers").appendingPathComponent(name).absoluteString]
        }
        if !coverUrl.isEmpty { return [coverUrl] }
        var seen = Set<String>(), picks: [String] = [], first = ""
        for t in tracks {
            let art = t.art
            if art.isEmpty { continue }
            if first.isEmpty { first = art }
            let album = t.album.trimmingCharacters(in: .whitespaces).lowercased()
            let key = (!album.isEmpty && album != "unknown album") ? "a|\(album)|\(t.artist.lowercased())" : "c|\(art)"
            if seen.insert(key).inserted { picks.append(art) }
            if picks.count == 4 { return picks }
        }
        return first.isEmpty ? [] : [first]
    }

    var totalMs: Int { tracks.reduce(0) { $0 + $1.durationMs } }
}

func formatTime(_ ms: Int) -> String {
    let s = max(0, ms / 1000)
    return String(format: "%d:%02d", s / 60, s % 60)
}

/// Spotify's phone app: "2h 48min", or "23min 5s" under an hour.
func formatTotal(_ ms: Int) -> String {
    let s = max(0, ms / 1000), h = s / 3600, m = (s % 3600) / 60
    return h > 0 ? "\(h)h \(m)min" : "\(m)min \(s % 60)s"
}

/// The covers of the songs on this iPhone by their matching key (filled in by Library's scan), so a song from a link
/// can show your copy's cover. Not tied to the main thread: a cover is only read, from anywhere.
enum LocalArt {
    static var byKey: [String: String] = [:]
}
