import SwiftUI

/// Choosing several playlists in Your Library (the pencil): tick playlists, then act on all of them from the bar
/// above the mini player: Download, Add to folder, Merge, Delete, and More. Liked Songs can't be chosen. Every
/// action works from the playlists that are still in the library when it runs.
@MainActor
final class LibraryPick: ObservableObject {
    static let shared = LibraryPick()
    @Published var ids: Set<String>? = nil          // nil: not choosing

    var on: Bool { ids != nil }
    func start() { ids = [] }
    func stop() { ids = nil }
    func canPick(_ pl: Playlist) -> Bool { PlaylistRow.canPick(pl) }
    func toggle(_ pl: Playlist) {
        guard var now = ids, canPick(pl) else { return }
        if now.contains(pl.id) { now.remove(pl.id) } else { now.insert(pl.id) }
        ids = now
    }
    var chosen: [Playlist] { guard let now = ids else { return [] }; return Library.shared.playlists.filter { now.contains($0.id) } }

    /// Every song of those playlists, in order, each song once.
    func songs(_ of: [Playlist]) -> [Track] { PlaylistLogic.onceEach(of.flatMap(\.tracks)) { $0.matchKey } }
    func names(_ of: [Playlist]) -> String { PlaylistLogic.names(of.map(\.name)) }
    private func plural(_ n: Int) -> String { PlaylistLogic.count(n, "playlist") }
    private func say(_ s: String) { Player.shared.status = s }

    func download() {
        let lib = Library.shared
        let pending = songs(chosen).filter { !lib.isDownloaded($0) }
        if pending.isEmpty { say("Those are already downloaded") } else { Downloads.shared.download(pending); stop() }
    }

    func move(to folder: String) {
        let of = chosen
        for pl in of { Library.shared.update(pl.id) { $0.folder = folder } }
        say(folder.isEmpty ? "\(plural(of.count)) taken out of their folders" : "\(plural(of.count)) moved to “\(folder)”")
        stop()
    }

    var mergeName: String {
        let of = chosen
        guard of.count >= 2 else { return "" }
        return PlaylistLogic.mergedName(of.map(\.name))
    }
    func merge(named name: String) {
        let of = chosen
        guard of.count >= 2 else { return }
        let wanted = name.trimmingCharacters(in: .whitespaces)
        let made = Library.shared.newPlaylist(wanted.isEmpty ? mergeName : wanted, tracks: songs(of))
        say("Made “\(made.name)” with \(made.tracks.count) songs. The \(of.count) playlists are still there.")
        stop()
    }

    func delete() {
        let gone = chosen
        for pl in gone { Library.shared.delete(pl.id) }
        Library.shared.changed()
        say("\(plural(gone.count)) deleted")
        stop()
    }

    func pin(_ on: Bool) { for pl in chosen { Library.shared.update(pl.id) { $0.pinned = on } }; stop() }

    /// How many repeated songs the chosen playlists hold (the same artist and title more than once in one playlist).
    var repeats: Int { chosen.reduce(0) { sum, pl in sum + PlaylistLogic.repeats(pl.tracks) { $0.matchKey } } }

    /// Ticks that the list no longer shows are dropped, so nothing hidden can be acted on.
    func keepOnly(_ shown: Set<String>) {
        guard let now = ids, !now.isSubset(of: shown) else { return }
        ids = PlaylistLogic.keepOnly(now, shown: shown)
    }

    func removeDuplicates() {
        var removed = 0
        for pl in chosen {
            let keep = PlaylistLogic.onceEach(pl.tracks) { $0.matchKey }
            if keep.count != pl.tracks.count {
                removed += pl.tracks.count - keep.count
                Library.shared.update(pl.id) { $0.tracks = keep }
            }
        }
        say(removed == 0 ? "No repeated songs in those playlists" : "\(removed) repeated song\(removed == 1 ? "" : "s") removed")
        stop()
    }

    func add(to target: Playlist) {
        let have = Set(target.tracks.map(\.matchKey))
        let add = songs(chosen.filter { $0.id != target.id }).filter { !have.contains($0.matchKey) }
        if add.isEmpty { say("“\(target.name)” already has all of those songs") }
        else { Library.shared.add(add, to: target.id); say("\(add.count) song\(add.count == 1 ? "" : "s") added to “\(target.name)”") }
        stop()
    }

    /// Check each chosen playlist that came from a link for new songs, one after the other.
    func checkForNew() {
        let of = chosen.filter { !$0.sourceLink.isEmpty }
        guard !of.isEmpty else { say("None of those came from a link, so there is nothing to check"); return }
        stop()
        say("Checking \(plural(of.count)) for new songs…")
        Task {
            var added = 0, failed = 0
            for pl in of {
                guard let live = Library.shared.playlist(pl.id) else { continue }
                let before = live.tracks.count
                guard let r = try? await Bridge.object("import_one", [live.sourceLink, Library.shared.settings.jamendoId]),
                      r["ok"] as? Bool == true, let p = r["playlist"] as? [String: Any] else { failed += 1; continue }
                // nothing is ever dropped by a re-import, so whatever the playlist grew by is what is new
                added += max(0, Library.shared.addImported(p).tracks.count - before)
            }
            say((added == 0 ? "No new songs" : "\(added) new song\(added == 1 ? "" : "s") added") +
                (failed > 0 ? ". \(failed) couldn't be checked (see Settings → Help → Activity log)." : ""))
        }
    }

    func share() {
        let of = chosen
        stop()
        Task {
            var lines: [String] = []
            for pl in of {
                guard let data = try? JSONSerialization.data(withJSONObject: pl.tracks.map(\.dict)),
                      let link = try? await Bridge.call("share_link", [pl.name, String(decoding: data, as: UTF8.self)]) as? String
                else { say("Couldn't make the links"); return }
                lines.append("“\(pl.name)”:\n\(link)")
            }
            Share.present(["Here are my playlists for Sevbify (paste each link in Import a playlist):\n\n" + lines.joined(separator: "\n\n")])
        }
    }
}

/// A playlist as the Your Library rules (PlaylistLogic) see it.
struct PlaylistRow: LibraryRow {
    let pl: Playlist
    let isDownloaded: (Track) -> Bool
    static func canPick(_ pl: Playlist) -> Bool { pl.origin != "liked" }
    var rowId: String { pl.id }
    var rowName: String { pl.name }
    var isAlbum: Bool { pl.kind == "album" }
    var rowFolder: String { pl.folder }
    var canPick: Bool { PlaylistRow.canPick(pl) }
    var allDownloaded: Bool { !pl.tracks.isEmpty && pl.tracks.allSatisfy(isDownloaded) }
}

/// The tick at the end of a playlist row while choosing.
struct PickTick: View {
    let on: Bool
    var body: some View {
        Image(systemName: on ? "checkmark.circle.fill" : "circle").font(.title3).foregroundColor(on ? C.green : C.dim)
    }
}

/// The bar above the mini player while choosing: what can be done with the ticked playlists.
struct LibraryPickBar: View {
    @ObservedObject var pick = LibraryPick.shared
    @EnvironmentObject var lib: Library
    @EnvironmentObject var nav: Nav
    @EnvironmentObject var player: Player
    @State private var folders = false
    @State private var more = false
    @State private var addTo = false
    @State private var askDelete = false
    @State private var askRepeats = false
    @State private var merging = false
    @State private var mergeName = ""
    @State private var newFolder = false
    @State private var folderName = ""

    var body: some View {
        if pick.on && nav.tab == .library && nav.library.isEmpty {
            let of = pick.chosen
            let n = of.count
            HStack(spacing: 0) {
                action("arrow.down.circle", "Download", n > 0) { pick.download() }
                action("folder", "Add to folder", n > 0) { folders = true }
                action("arrow.triangle.merge", "Merge", n > 1) { mergeName = pick.mergeName; merging = true }
                action("trash", "Delete", n > 0, Color(red: 1, green: 0.42, blue: 0.42)) { askDelete = true }
                action("ellipsis", "More", n > 0) { more = true }
            }
            .padding(.vertical, 8)
            .background(C.elevated)
            .darkSheet(isPresented: $folders, title: "Add to folder", subtitle: n == 1 ? "1 playlist" : "\(n) playlists") {
                var rows = [SheetRow(icon: "folder.badge.plus", title: "New folder…") { folderName = ""; newFolder = true }]
                for f in Array(Set(lib.playlists.map(\.folder).filter { !$0.isEmpty })).sorted() {
                    rows.append(SheetRow(icon: "folder", title: f) { pick.move(to: f) })
                }
                if pick.chosen.contains(where: { !$0.folder.isEmpty }) {
                    rows.append(SheetRow(icon: "folder.badge.minus", title: "Take out of folders") { pick.move(to: "") })
                }
                return rows
            }
            .alert("Name your folder", isPresented: $newFolder) {
                TextField("New Folder", text: $folderName)
                Button("Create") {
                    let f = folderName.trimmingCharacters(in: .whitespaces)
                    if !f.isEmpty { pick.move(to: String(f.prefix(60))) }
                }
                Button("Cancel", role: .cancel) {}
            }
            .alert("Name the merged playlist", isPresented: $merging) {
                TextField("Merged playlist", text: $mergeName)
                Button("Merge") { pick.merge(named: mergeName) }
                Button("Cancel", role: .cancel) {}
            } message: { Text("A new playlist with every song once. The \(n) playlists you ticked stay as they are.") }
            .alert(n == 1 ? "Delete this playlist?" : "Delete \(n) playlists?", isPresented: $askDelete) {
                Button("Delete", role: .destructive) { pick.delete() }
                Button("Cancel", role: .cancel) {}
            } message: { Text("\(pick.names(of)) will leave Your Library. Your music files stay where they are, and the songs stay in your other playlists.") }
            .darkSheet(isPresented: $more, title: n == 1 ? "1 playlist" : "\(n) playlists") {
                let now = pick.chosen
                let all = pick.songs(now)
                let source = now.count == 1 ? (now.first?.name ?? "") : "\(now.count) playlists"
                let allPinned = !now.isEmpty && now.allSatisfy(\.pinned)
                var rows = [
                    SheetRow(icon: "play", title: "Play together", enabled: !all.isEmpty) { player.playAll(all, source: source); pick.stop() },
                    SheetRow(icon: "shuffle", title: "Shuffle together", enabled: !all.isEmpty) {
                        player.playAll(all, source: source, shuffled: true); pick.stop() },
                    SheetRow(icon: "text.append", title: "Add to queue", enabled: !all.isEmpty) {
                        all.forEach { player.addToQueue($0) }; player.status = "\(all.count) song\(all.count == 1 ? "" : "s") added to the queue"; pick.stop() },
                    SheetRow(icon: "text.badge.plus", title: "Add to another playlist", enabled: !all.isEmpty) { addTo = true },
                    SheetRow(icon: "sparkles", title: "Remove repeated songs") {
                        if pick.repeats == 0 { pick.removeDuplicates() } else { askRepeats = true } },
                ]
                if now.contains(where: { !$0.sourceLink.isEmpty }) {
                    rows.append(SheetRow(icon: "arrow.clockwise", title: "Check for new songs") { pick.checkForNew() })
                }
                rows.append(SheetRow(icon: "pin", title: allPinned ? "Unpin" : "Pin to the top") { pick.pin(!allPinned) })
                rows.append(SheetRow(icon: "square.and.arrow.up", title: "Share with a friend", enabled: !all.isEmpty) { pick.share() })
                return rows
            }
            .alert("Remove \(pick.repeats) repeated song\(pick.repeats == 1 ? "" : "s")?", isPresented: $askRepeats) {
                Button("Remove", role: .destructive) { pick.removeDuplicates() }
                Button("Cancel", role: .cancel) {}
            } message: { Text("From \(pick.names(of)). A song counts as repeated when the same artist and title is in one playlist more than once; the first one stays. This can't be undone.") }
            .darkSheet(isPresented: $addTo, title: "Add their songs to") {
                let now = pick.chosen
                return lib.playlists.filter { pl in pl.origin != "liked" && pl.kind != "album" && !now.contains(where: { $0.id == pl.id }) }
                    .map { pl in SheetRow(icon: "music.note.list", title: pl.name, subtitle: songCount(pl.tracks.count)) { pick.add(to: pl) } }
            }
        }
    }

    private func action(_ icon: String, _ label: String, _ enabled: Bool, _ colour: Color = .white, _ tap: @escaping () -> Void) -> some View {
        Button(action: tap) {
            VStack(spacing: 4) {
                Image(systemName: icon).font(.title3)
                Text(label).font(.caption2).lineLimit(1)
            }
            .frame(maxWidth: .infinity).padding(.vertical, 6).contentShape(Rectangle())
            .foregroundColor(enabled ? colour : C.dim)
        }.buttonStyle(.plain).disabled(!enabled)
    }
}
