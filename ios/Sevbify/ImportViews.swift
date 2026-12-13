import SwiftUI
import UIKit

/// One import choice in Create: what it is called, what it does in one line, and which services it takes.
struct ImportChoice: Identifiable {
    let kind: String, icon: String, title: String, line: String, takes: String
    var id: String { kind }
    static let all = [
        ImportChoice(kind: "profile", icon: "person.crop.circle", title: "Profile",
                     line: "Every public playlist on someone's profile. No sign-in.",
                     takes: "Spotify · Deezer · SoundCloud · Apple Music curators"),
        ImportChoice(kind: "playlist", icon: "music.note.list", title: "Playlist", line: "One playlist from its link.",
                     takes: "Spotify · Apple Music · Deezer · SoundCloud · Jamendo · YouTube"),
        ImportChoice(kind: "album", icon: "square.stack", title: "Album", line: "One album from its link, saved as an album.",
                     takes: "Spotify · Apple Music · Deezer · SoundCloud · Jamendo · Bandcamp"),
        ImportChoice(kind: "song", icon: "link", title: "Song link", line: "A single song from its link.",
                     takes: "Spotify · Apple Music · Deezer · SoundCloud · YouTube · Bandcamp"),
        ImportChoice(kind: "files", icon: "folder", title: "Files", line: "A playlist file on this iPhone.", takes: ".csv · .txt · .m3u"),
    ]
}

/// A profile import: many playlists, read one at a time so there is real progress ("12 of 43"), it can be cancelled
/// between two, and every playlist that couldn't be read keeps its reason. It belongs to the app, not to a screen:
/// leave the import screen and it carries on. iOS lets an app keep working for a short while after you switch
/// away; after that the import waits and picks up where it was when you come back.
@MainActor
final class ImportJob: ObservableObject {
    static let shared = ImportJob()
    @Published var watching = false          // the progress / summary page is on screen (the bar hides)

    /// state: "waiting" / "reading" / "done" / "skipped" / "cancelled"
    struct Row: Identifiable, Hashable {
        let id = UUID()
        var link: String
        var name: String
        var songs: Int
        var kind = "playlist"
        var state = "waiting"
        var note = ""
        var got = 0
        var playlistId = ""
        var cover = ""
    }

    @Published var rows: [Row] = []
    @Published var title = ""
    @Published var running = false
    @Published var waitingFor = ""
    private var cancelled = false
    private var background = UIBackgroundTaskIdentifier.invalid

    private func endBackground() {
        if background != .invalid { UIApplication.shared.endBackgroundTask(background); background = .invalid }
    }

    var total: Int { rows.count }
    var finished: Int { rows.filter { $0.state == "done" || $0.state == "skipped" }.count }
    var imported: Int { rows.filter { $0.state == "done" }.count }
    var left: [Row] { rows.filter { $0.state == "skipped" || $0.state == "cancelled" } }
    var reading: Row? { rows.first { $0.state == "reading" } }

    func start(_ whose: String, _ items: [Row]) {
        guard !running, !items.isEmpty else { return }
        title = whose
        rows = items.map { Row(link: $0.link, name: $0.name, songs: $0.songs, kind: $0.kind) }
        run()
    }

    /// "Try the 3 again": only the ones that were skipped (or not reached before Cancel).
    func retry() {
        guard !running else { return }
        for i in rows.indices where rows[i].state == "skipped" || rows[i].state == "cancelled" {
            rows[i].state = "waiting"; rows[i].note = ""
        }
        if rows.contains(where: { $0.state == "waiting" }) { run() }
    }

    /// Stop after the playlist that is being read. What was imported stays.
    func cancel() {
        guard running else { return }
        cancelled = true
        Task { _ = try? await Bridge.call("import_stop", [true]) }
    }

    /// The summary was read: forget it (never while an import is running).
    func clear() { if !running { rows = []; title = "" } }

    /// "playlist", or "album" when it is an artist's albums that are being imported.
    var what: String { !rows.isEmpty && rows.allSatisfy { $0.kind == "album" } ? "album" : "playlist" }
    /// "1 playlist", "6 playlists", "3 albums".
    func things(_ n: Int) -> String { "\(n) \(what)\(n == 1 ? "" : "s")" }

    private func run() {
        running = true; cancelled = false; waitingFor = ""
        endBackground()
        background = UIApplication.shared.beginBackgroundTask(withName: "Sevbify import") { [weak self] in
            Task { @MainActor in self?.endBackground() }
        }
        Task {
            _ = try? await Bridge.call("import_stop", [false])
            let ticker = Task {
                while !Task.isCancelled {
                    try? await Task.sleep(nanoseconds: 700_000_000)
                    let note = (try? await Bridge.call("import_note")) as? String
                    self.waitingFor = note ?? ""
                }
            }
            for i in rows.indices {
                if cancelled { break }
                guard rows[i].state == "waiting" else { continue }
                rows[i].state = "reading"
                var r: [String: Any]
                do { r = try await Bridge.object("import_one", [rows[i].link, Library.shared.settings.jamendoId]) }
                catch { r = ["ok": false, "reason": error.localizedDescription] }
                if r["ok"] as? Bool == true, let p = r["playlist"] as? [String: Any] {
                    let pl = Library.shared.addImported(p)
                    rows[i].state = "done"; rows[i].got = pl.tracks.count; rows[i].playlistId = pl.id; rows[i].name = pl.name
                } else if r["cancelled"] as? Bool == true {
                    rows[i].state = "cancelled"; rows[i].note = "Cancelled"
                } else {
                    let why = r["reason"] as? String ?? ""
                    rows[i].state = "skipped"; rows[i].note = why.isEmpty ? "Couldn't be read" : why
                }
                try? await Task.sleep(nanoseconds: 300_000_000)      // unhurried: a burst of 40 requests gets refused
            }
            ticker.cancel()
            for i in rows.indices where rows[i].state == "waiting" || rows[i].state == "reading" {
                rows[i].state = "cancelled"; rows[i].note = "Cancelled"
            }
            running = false; waitingFor = ""
            let missed = rows.filter { $0.state == "skipped" }.map { ["name": $0.name, "reason": $0.note] }
            _ = try? await Bridge.call("import_summary", [imported, total, Bridge.json(missed)])
            _ = try? await Bridge.call("import_stop", [false])
            let notIn = total - imported
            // On the progress page the reasons are already on screen and the bar is hidden: don't point at it
            Player.shared.status = notIn == 0 ? (total == 1 ? "Imported the \(what)" : "Imported all \(things(total))")
                : (watching ? "Imported \(imported) of \(things(total))"
                   : "Imported \(imported) of \(things(total)). Tap the bar to see why \(notIn) \(notIn == 1 ? "wasn't" : "weren't").")
            endBackground()
        }
    }
}

private func songCountText(_ n: Int) -> String { "\(n) song\(n == 1 ? "" : "s")" }
private func minutesText(_ seconds: Int) -> String {
    if seconds <= 0 { return "" }
    return seconds >= 3600 ? " · \(seconds / 3600) h \(seconds % 3600 / 60) min" : " · \(max(1, seconds / 60)) min"
}

/// The big green button of a page (Spotify's main action).
private struct MainButton: View {
    let title: String
    var enabled = true
    let action: () -> Void
    var body: some View {
        Button(action: action) {
            // Spotify's button text: 16 pt bold (heavy looked clumsy)
            Text(title).font(.system(size: 16, weight: .bold)).foregroundColor(.black).frame(maxWidth: .infinity).padding(.vertical, 14)
                .background(C.green.opacity(enabled ? 1 : 0.35)).clipShape(Capsule())
        }.disabled(!enabled).buttonStyle(.plain)
    }
}

/// Import from a link (or a file), one clear purpose per page: Profile, Playlist, Album, Song link or Files, as chosen
/// in Create. Whatever is pasted is looked at first ("Found: SoundCloud playlist · 15 songs") and nothing is imported
/// until you tap Import. Problems are written under the box. Nobody signs in.
struct ImportView: View {
    var kind = ""
    @EnvironmentObject var lib: Library
    @EnvironmentObject var nav: Nav
    @EnvironmentObject var player: Player
    @ObservedObject private var job = ImportJob.shared
    @ObservedObject private var checker = ImportChecker.shared
    @State private var link = ""
    @State private var busy = false
    @State private var problem = ""
    @State private var found: [String: Any]?
    @State private var items: [ImportJob.Row] = []
    @State private var chosen = Set<UUID>()
    @State private var pickingFile = false
    @State private var askingName = false
    @State private var pendingName = ""
    @State private var pendingTracks: [Track] = []
    @State private var mergeInto: Playlist?
    @State private var mergeAdd: [Track] = []
    @State private var mergeAll: [Track] = []
    @State private var addSong: Track?          // the song read from the link, kept until the link changes
    @State private var addOpen = false

    private var choice: ImportChoice? { ImportChoice.all.first { $0.kind == kind } }
    private var title: String {
        switch kind {
        case "profile": return "Import a profile"
        case "playlist": return "Import a playlist"
        case "album": return "Import an album"
        case "song": return "Import a song"
        case "files": return "Import a file"
        default: return "Import"
        }
    }
    private var blurb: String {
        switch kind {
        case "profile": return "Paste a profile link to bring in every public playlist on it. You don't sign in, and private playlists are never seen."
        case "playlist": return "Paste a playlist link. The whole playlist comes in, in the same order. You don't sign in."
        case "album": return "Paste an album link. It is saved in Your Library as an album. You don't sign in."
        case "song": return "Paste a song's link, then choose the playlist it goes in. You don't sign in."
        default: return "Paste a profile, playlist, album or song link. Sevbify shows what it is before anything is imported. You don't sign in."
        }
    }
    /// A playlist or a taste a friend shared (sevbify://…), or several Spotify song links pasted together: these are
    /// read the way they always were.
    private var isShared: Bool {
        link.contains("sevbify://") || link.trimmingCharacters(in: .whitespaces).hasPrefix("{")
            || link.components(separatedBy: "/track/").count + link.components(separatedBy: "spotify:track:").count > 3
    }

    var body: some View {
        Group {
            if found?["items"] != nil { choose } else { form }
        }
        .background(C.bg.ignoresSafeArea())
        .navigationTitle(found?["items"] != nil ? "" : title)
        .navigationBarTitleDisplayMode(.inline)
        .fileImporter(isPresented: $pickingFile, allowedContentTypes: [.plainText, .commaSeparatedText, .data, .item]) { result in
            guard case .success(let url) = result else { return }
            importFile(url)
        }
        .alert("Playlist name", isPresented: $askingName) {
            TextField("Playlist name", text: $pendingName)
            Button("Import") { createImported() }
            Button("Cancel", role: .cancel) { pendingTracks = [] }
        } message: { Text("Then every song is checked, so a spelling mistake can be fixed before you stream or download it.") }
        .alert("Add to “\(mergeInto?.name ?? "")”?", isPresented: Binding(get: { mergeInto != nil }, set: { if !$0 { mergeInto = nil } })) {
            Button("Add \(mergeAdd.count) songs") {
                if let same = mergeInto {
                    lib.update(same.id) { $0.tracks.append(contentsOf: mergeAdd) }
                    player.status = "Added \(mergeAdd.count) songs to “\(same.name)”"
                    open(same.id)
                }
                mergeInto = nil
            }
            Button("Keep separate") {
                if let same = mergeInto { open(lib.newPlaylist(same.name, tracks: mergeAll).id) }
                mergeInto = nil
            }
            Button("Cancel", role: .cancel) { mergeInto = nil }
        } message: { Text("This shared playlist has \(mergeAdd.count) songs you don't have in that playlist.") }
        // Every playlist is offered (a dark sheet scrolls; Apple's action list only fitted the first dozen), and the
        // song is kept until the link changes, so closing the sheet and tapping the button again still works.
        .darkSheet(isPresented: $addOpen, title: "Add to a playlist", subtitle: addSong.map { $0.title + " · " + $0.artist } ?? "") {
            var rows = [SheetRow(icon: "plus", title: "New playlist") {
                if let t = addSong { open(lib.newPlaylist(t.title, tracks: [t]).id) }
                addSong = nil
            }]
            for pl in lib.playlists where pl.origin != "liked" && pl.kind != "album" {
                rows.append(SheetRow(icon: "music.note.list", title: pl.name, subtitle: songCountText(pl.tracks.count)) {
                    if let t = addSong { lib.add([t], to: pl.id); player.status = "Added “\(t.title)” to “\(pl.name)”" }
                    addSong = nil; link = ""; found = nil
                })
            }
            return rows
        }
        .onChange(of: link) { _ in addSong = nil }            // another link: the song taken for the old one is let go
        .onAppear {                                       // a shared sevbify:// link opened from another app
            if !Sharing.shared.pending.isEmpty { link = Sharing.shared.pending; Sharing.shared.pending = "" }
        }
    }

    private func open(_ id: String) {
        nav.library = NavigationPath(); nav.tab = .library; nav.library.append(Route.playlist(id))
    }

    private var form: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                if kind != "files" {
                    Text(blurb).font(.subheadline).foregroundColor(C.dim)
                    if let c = choice, !c.takes.isEmpty { Text(c.takes).font(.footnote.weight(.semibold)) }
                    HStack {
                        TextField("Paste the link here", text: $link).textInputAutocapitalization(.never).autocorrectionDisabled()
                            .onChange(of: link) { _ in problem = ""; found = nil }
                        Button("Paste") { link = UIPasteboard.general.string ?? link }.font(.footnote.weight(.bold)).foregroundColor(C.green)
                    }
                    .padding(12)
                    .overlay(RoundedRectangle(cornerRadius: 8).stroke(problem.isEmpty ? C.green : Color.red, lineWidth: 1.5))
                    if !problem.isEmpty {
                        Label(problem, systemImage: "exclamationmark.circle").font(.footnote).foregroundColor(.red)
                    }
                    if link.lowercased().contains("jamendo.com") {
                        TextField("Jamendo client ID (free, from devportal.jamendo.com)", text: $lib.settings.jamendoId)
                            .textInputAutocapitalization(.never).padding(12)
                            .overlay(RoundedRectangle(cornerRadius: 8).stroke(C.card, lineWidth: 1.5))
                    }
                    if let f = found {
                        Text("Found").font(.footnote.weight(.bold)).foregroundColor(C.dim)
                        HStack(spacing: 12) {
                            Cover(url: f["cover_url"] as? String ?? "", size: 56)
                            VStack(alignment: .leading, spacing: 3) {
                                Text(f["name"] as? String ?? "").font(.body.weight(.bold)).lineLimit(2)
                                Text(foundLine(f)).font(.footnote).foregroundColor(C.dim)
                            }
                            Spacer()
                        }
                        .padding(12).background(C.elevated).clipShape(RoundedRectangle(cornerRadius: 10))
                        MainButton(title: takeTitle(f), enabled: !busy) { take(f) }
                        Text("You see what the link is before anything is imported.").font(.footnote).foregroundColor(C.dim)
                            .frame(maxWidth: .infinity, alignment: .center)
                    } else {
                        MainButton(title: findTitle, enabled: canLook) { look() }
                    }
                    if !kind.isEmpty {
                        Text("Looking for something else?").font(.footnote.weight(.bold)).foregroundColor(C.dim).padding(.top, 18)
                        ForEach(ImportChoice.all.filter { $0.kind != kind }) { c in
                            Button {
                                if !nav.library.isEmpty { nav.library.removeLast() }
                                nav.library.append(Route.importKind(c.kind))
                            } label: {
                                HStack { Text(otherLabel(c.kind)); Spacer(); Image(systemName: "chevron.right").foregroundColor(C.dim) }
                                    .padding(.vertical, 8)
                            }.buttonStyle(.plain)
                        }
                    }
                }
                if kind == "files" || kind.isEmpty {
                    if kind.isEmpty { Text("Or import a file").font(.headline).padding(.top, 12) }
                    Text("A .csv spreadsheet from a playlist export site (this is how your Liked Songs come across: a profile link can't see them), a .txt with one \"Artist - Title\" per line, or an .m3u / .m3u8 playlist.")
                        .font(.subheadline).foregroundColor(C.dim)
                    MainButton(title: "Choose a file", enabled: !busy) { pickingFile = true }
                    if kind == "files", !problem.isEmpty {
                        Label(problem, systemImage: "exclamationmark.circle").font(.footnote).foregroundColor(.red)
                    }
                }
            }
            .padding(16)
        }
    }

    private var canLook: Bool { !busy && !link.trimmingCharacters(in: .whitespaces).isEmpty }
    private var findTitle: String {
        if busy { return "Looking…" }
        if isShared { return "Import" }
        return kind == "profile" ? "Find playlists" : "Find"
    }
    private func takeTitle(_ f: [String: Any]) -> String {
        if busy { return "Importing…" }
        return (f["kind"] as? String) == "song" ? "Add to a playlist" : "Import"
    }

    private func otherLabel(_ k: String) -> String {
        switch k {
        case "profile": return "Import a whole profile"
        case "playlist": return "Import one playlist"
        case "album": return "Import an album"
        case "song": return "Import one song"
        default: return "Import a file"
        }
    }

    private func foundLine(_ f: [String: Any]) -> String {
        let song = f["kind"] as? String == "song"
        var line = (f["label"] as? String ?? "") + " · " + (song ? (f["artist"] as? String ?? "") : songCountText(f["songs"] as? Int ?? 0))
        line += minutesText(f["seconds"] as? Int ?? 0)
        if f["truncated"] as? Bool == true { line += " · the site didn't share every song" }
        return line
    }

    /// A profile's public playlists (or an artist's albums): all ticked to start, like Spotify's "Add to playlist".
    private var choose: some View {
        let albums = found?["kind"] as? String == "artist"
        let what = albums ? "album" : "playlist"
        let name = found?["name"] as? String ?? ""
        let plural = items.count == 1 ? "" : "s"
        let countLine = items.isEmpty ? "No public \(what)s" : "\(items.count) " + (albums ? "" : "public ") + what + plural
        let heading = name.isEmpty ? (found?["label"] as? String ?? "") : name
        let initial = name.isEmpty ? "♪" : String(name.prefix(1)).uppercased()
        let allChosen = chosen.count == items.count
        let chosenLine = "\(chosen.count) of \(items.count) chosen"
        let goTitle = job.running ? "Another import is running" : "Import \(chosen.count) " + what + (chosen.count == 1 ? "" : "s")
        // The Import button sits under the heading, not pinned to the bottom: there the mini player covered it.
        return ScrollView {
                VStack(spacing: 0) {
                    ZStack {
                        Circle().fill(C.card).frame(width: 96, height: 96)
                        Text(initial).font(.system(size: 40, weight: .bold))
                        // The profile's own picture when the service gives one (round, like Spotify's profiles)
                        if let pic = found?["picture"] as? String, pic.hasPrefix("https://") { Cover(url: pic, size: 96, corner: 48) }
                    }.padding(.top, 8)
                    Text(heading).font(.title2.weight(.bold)).lineLimit(1).padding(.top, 12)
                    Text(countLine)
                        .font(.footnote).foregroundColor(C.dim).padding(.top, 4).padding(.bottom, 12)
                    if !items.isEmpty {
                        MainButton(title: goTitle, enabled: !chosen.isEmpty && !job.running) {
                            job.start(name, items.filter { chosen.contains($0.id) })
                            found = nil; items = []
                            if !nav.library.isEmpty { nav.library.removeLast() }
                            nav.library.append(Route.importProgress)
                        }
                        .padding(.horizontal, 48).padding(.bottom, 12)
                    }
                    if !items.isEmpty {
                        tickRow("Select all", chosenLine, allChosen, bold: true) {
                            chosen = allChosen ? [] : Set(items.map(\.id))
                        }
                        Divider().background(C.card)
                    }
                    ForEach(items) { r in
                        tickRow(r.name, r.songs > 0 ? songCountText(r.songs) : what.capitalized, chosen.contains(r.id), cover: r.cover) {
                            if chosen.contains(r.id) { chosen.remove(r.id) } else { chosen.insert(r.id) }
                        }
                    }
                    Color.clear.frame(height: 24)
                }
        }
        .toolbar { ToolbarItem(placement: .navigationBarTrailing) { Button("Back to the link") { found = nil; items = [] } } }
    }

    private func tickRow(_ title: String, _ line: String, _ on: Bool, bold: Bool = false, cover: String? = nil,
                         _ tap: @escaping () -> Void) -> some View {
        Button(action: tap) {
            HStack(spacing: 12) {
                if let cover { Cover(url: cover, size: 48) }
                VStack(alignment: .leading, spacing: 2) {
                    Text(title).font(bold ? .body.weight(.bold) : .body).lineLimit(1)
                    Text(line).font(.footnote).foregroundColor(C.dim)
                }
                Spacer()
                Image(systemName: on ? "checkmark.circle.fill" : "circle").font(.title3).foregroundColor(on ? C.green : C.dim)
            }
            .padding(.horizontal, 16).padding(.vertical, 9).contentShape(Rectangle())
        }.buttonStyle(.plain)
    }

    private func look() {
        guard !busy, !link.trimmingCharacters(in: .whitespaces).isEmpty else { return }
        if isShared { importShared(); return }
        busy = true; problem = ""; found = nil
        UIApplication.shared.sendAction(#selector(UIResponder.resignFirstResponder), to: nil, from: nil, for: nil)
        Task {
            do {
                let f = try await Bridge.object("import_look", [link.trimmingCharacters(in: .whitespacesAndNewlines), lib.settings.jamendoId])
                if let list = f["items"] as? [[String: Any]] {
                    items = list.map { ImportJob.Row(link: $0["link"] as? String ?? "", name: $0["name"] as? String ?? "",
                                                     songs: $0["songs"] as? Int ?? 0, kind: $0["kind"] as? String ?? "playlist",
                                                     cover: ($0["cover_url"] as? String ?? "").hasPrefix("https://") ? ($0["cover_url"] as? String ?? "") : "") }
                    chosen = Set(items.map(\.id))
                }
                found = f
            } catch { problem = error.localizedDescription }
            busy = false
        }
    }

    private func take(_ f: [String: Any]) {
        if addSong != nil { addOpen = true; return }          // already read: just show the playlists again
        busy = true
        Task {
            do {
                let got = try await Bridge.object("import_take", [f["token"] as? String ?? ""])
                if let song = got["song"] as? [String: Any] {
                    addSong = Track(dict: song)
                    addOpen = true
                } else if let p = got["playlist"] as? [String: Any] {
                    let pl = lib.addImported(p)
                    player.status = "Imported “\(pl.name)”: \(songCountText(pl.tracks.count))"
                        + (p["truncated"] as? Bool == true ? ". It came in short: the site didn't share every song." : "")
                    open(pl.id)
                }
            } catch { problem = error.localizedDescription; found = nil }
            busy = false
        }
    }

    private func importShared() {
        busy = true; problem = ""
        Task {
            do {
                let many = link.components(separatedBy: "/track/").count + link.components(separatedBy: "spotify:track:").count > 3
                let o = try await Bridge.object("import_link", [many ? "" : link, many ? link : "", lib.settings.jamendoId, true, Listens.json()])
                let tracks = (o["tracks"] as? [[String: Any]] ?? []).map(Track.init(dict:))
                // A shared playlist with the name of one you have: add the songs you don't have yet. (Never into
                // Liked Songs; and you're asked first, so a link opened from a website can't add songs by itself.)
                if o["shared"] as? String == "playlist",
                   let same = lib.playlists.first(where: { $0.name == o["name"] as? String && $0.origin != "liked" }) {
                    let have = Set(same.tracks.map(\.matchKey))
                    let add = tracks.filter { !have.contains($0.matchKey) }
                    busy = false
                    if add.isEmpty { problem = "You already have every song in “\(same.name)”."; return }
                    mergeAdd = add; mergeAll = tracks; mergeInto = same
                    return
                }
                let pl = lib.newPlaylist(o["name"] as? String ?? "Imported playlist", tracks: tracks, origin: o["origin"] as? String ?? "spotify")
                let cover = o["cover_url"] as? String ?? ""
                lib.update(pl.id) { $0.coverUrl = cover.hasPrefix("https://") ? cover : "" }
                player.status = "Imported “\(pl.name)”: \(songCountText(tracks.count))"
                open(pl.id)
            } catch { problem = error.localizedDescription }
            busy = false
        }
    }

    private func createImported() {
        let tracks = pendingTracks
        guard !tracks.isEmpty else { return }
        let name = pendingName.trimmingCharacters(in: .whitespaces)
        let pl = lib.newPlaylist(name.isEmpty ? "Imported playlist" : name, tracks: tracks, origin: "file")
        pendingTracks = []
        player.status = "Imported “\(pl.name)”: \(songCountText(tracks.count)). Checking them…"
        open(pl.id)
        checker.start(pl)
    }

    /// Copies the picked file under its own name (it becomes the playlist's name), reads it with the shared core.
    private func importFile(_ url: URL) {
        busy = true; problem = ""
        Task {
            let scoped = url.startAccessingSecurityScopedResource()
            defer { if scoped { url.stopAccessingSecurityScopedResource() } }
            let ext = url.pathExtension.lowercased()
            guard ["txt", "csv", "tsv", "m3u", "m3u8"].contains(ext) else {
                problem = "Choose a .txt, .csv or .m3u file."; player.status = problem; busy = false; return
            }
            let size = (try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0
            guard size < 10 * 1024 * 1024 else { problem = "That file is too big for a playlist."; player.status = problem; busy = false; return }
            let dir = FileManager.default.temporaryDirectory.appendingPathComponent("import", isDirectory: true)
            try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
            let copy = dir.appendingPathComponent(url.lastPathComponent)
            try? FileManager.default.removeItem(at: copy)
            do {
                try FileManager.default.copyItem(at: url, to: copy)
                defer { try? FileManager.default.removeItem(at: copy) }
                let o = try await Bridge.object("import_file", [copy.path])
                let tracks = (o["items"] as? [[String: Any]] ?? []).compactMap { ($0["track"] as? [String: Any]).map(Track.init(dict:)) }
                guard !tracks.isEmpty else { problem = "No songs found in that file."; player.status = problem; busy = false; return }
                let name = (o["name"] as? String).flatMap { $0.isEmpty ? nil : $0 } ?? url.deletingPathExtension().lastPathComponent
                // Name it first (the file's name is filled in), then the songs are checked.
                pendingTracks = tracks; pendingName = name; askingName = true
            } catch {
                problem = error.localizedDescription; player.status = "Couldn't import: \(problem)"
            }
            busy = false
        }
    }
}

/// A profile import while it runs ("Importing 12 of 43 playlists"), and its summary when it is done.
struct ImportProgressView: View {
    @EnvironmentObject var lib: Library
    @EnvironmentObject var nav: Nav
    @ObservedObject private var job = ImportJob.shared
    @State private var askCancel = false

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 0) {
                if job.rows.isEmpty {
                    Text("No import is running.").foregroundColor(C.dim).padding(16)
                } else if job.running {
                    VStack(alignment: .leading, spacing: 8) {
                        Text(runningTitle).font(.headline)
                        ProgressView(value: Double(job.finished), total: Double(max(1, job.total))).tint(C.green)
                            .animation(.easeInOut(duration: 0.4), value: job.finished)
                        Text(nowLine)
                            .font(.footnote).foregroundColor(C.dim)
                    }.padding(16)
                    ForEach(job.rows) { r in progressRow(r) }
                    Text("You can leave this screen. The import carries on and tells you when it is done. If you switch to another app for long, it waits and picks up when you come back.")
                        .font(.footnote).foregroundColor(C.dim).padding(16)
                    Button { askCancel = true } label: {
                        Text("Cancel import").font(.body.weight(.bold)).padding(.horizontal, 22).padding(.vertical, 10)
                            .overlay(Capsule().stroke(C.dim, lineWidth: 1.5))
                    }.buttonStyle(.plain).padding(.horizontal, 16)
                } else {
                    VStack(alignment: .leading, spacing: 4) {
                        Text("Imported \(job.imported) of \(job.total)").font(.title2.weight(.bold))
                        Text(leftLine)
                            .font(.footnote).foregroundColor(C.dim)
                    }.padding(16)
                    ForEach(job.left) { r in
                        HStack(spacing: 12) {
                            Image(systemName: "exclamationmark.circle").font(.title3).foregroundColor(.orange)
                            VStack(alignment: .leading, spacing: 2) {
                                Text(r.name).lineLimit(1)
                                Text(r.note.isEmpty ? "Couldn't be read" : r.note).font(.footnote).foregroundColor(.orange)
                            }
                            Spacer()
                        }.padding(.horizontal, 16).padding(.vertical, 8)
                    }
                    VStack(spacing: 10) {
                        if !job.left.isEmpty { MainButton(title: "Try the \(job.left.count) again") { job.retry() } }
                        Button { job.clear(); if !nav.library.isEmpty { nav.library.removeLast() } } label: {
                            Text("Done").font(.body.weight(.bold)).padding(.horizontal, 26).padding(.vertical, 10)
                                .overlay(Capsule().stroke(C.dim, lineWidth: 1.5))
                        }.buttonStyle(.plain)
                    }.frame(maxWidth: .infinity).padding(16)
                    if job.imported > 0 { Text("Imported").font(.footnote.weight(.bold)).foregroundColor(C.dim).padding(.horizontal, 16) }
                    ForEach(job.rows.filter { $0.state == "done" }) { r in
                        Button { nav.library.append(Route.playlist(r.playlistId)) } label: {
                            HStack(spacing: 12) {
                                if let pl = lib.playlists.first(where: { $0.id == r.playlistId }) { PlaylistCover(playlist: pl, size: 48) }
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(r.name).lineLimit(1)
                                    Text(songCountText(r.got)).font(.footnote).foregroundColor(C.dim)
                                }
                                Spacer()
                                Image(systemName: "checkmark").foregroundColor(C.green)
                            }.padding(.horizontal, 16).padding(.vertical, 8).contentShape(Rectangle())
                        }.buttonStyle(.plain)
                    }
                }
            }
        }
        .background(C.bg.ignoresSafeArea())
        .navigationTitle(job.running ? "Importing" : "Import finished")
        .onAppear { job.watching = true }
        .onDisappear { job.watching = false }
        .navigationBarTitleDisplayMode(.inline)
        .confirmationDialog("Cancel import?", isPresented: $askCancel, titleVisibility: .visible) {
            Button("Cancel import", role: .destructive) { job.cancel() }
            Button("Keep importing", role: .cancel) {}
        } message: { Text("The \(job.imported) already imported stay. The rest are left out; you can try them again from the summary.") }
    }

    private var runningTitle: String { "Importing \(min(job.finished + 1, job.total)) of \(job.things(job.total))" }
    private var nowLine: String {
        let name = job.reading?.name ?? "…"
        return job.waitingFor.isEmpty ? "Now: " + name : "Now: " + name + " · " + job.waitingFor
    }
    private var leftLine: String {
        let n = job.left.count
        if n == 0 { return "Every playlist came in." }
        return "\(n) " + (n == 1 ? "was" : "were") + " left out. Here is why for each one."
    }

    private func progressRow(_ r: ImportJob.Row) -> some View {
        HStack(spacing: 10) {
            Group {
                switch r.state {
                case "done": Image(systemName: "checkmark").foregroundColor(C.green)
                case "skipped": Image(systemName: "exclamationmark.circle").foregroundColor(.orange)
                case "reading": ProgressView().tint(C.green)
                default: Text("·").foregroundColor(C.dim)
                }
            }.frame(width: 22)
            Text(r.name).font(.subheadline).lineLimit(1)
            Spacer()
            Text(stateText(r)).font(.footnote).foregroundColor(C.dim).multilineTextAlignment(.trailing).lineLimit(2).frame(maxWidth: 150, alignment: .trailing)
        }.padding(.horizontal, 16).padding(.vertical, 8)
    }

    private func stateText(_ r: ImportJob.Row) -> String {
        switch r.state {
        case "done": return songCountText(r.got)
        case "skipped": return r.note
        case "reading": return job.waitingFor.isEmpty ? "reading…" : job.waitingFor
        case "cancelled": return "cancelled"
        default: return "waiting"
        }
    }
}

/// While a profile import runs (or its summary hasn't been read) and you are elsewhere in the app: a small bar above
/// the player. Tap it to come back.
struct ImportBar: View {
    @EnvironmentObject var nav: Nav
    @ObservedObject private var job = ImportJob.shared
    private var line: String {
        job.running ? "Importing \(min(job.finished + 1, job.total)) of \(job.things(job.total))"
                    : "Imported \(job.imported) of \(job.things(job.total))"
    }
    var body: some View {
        if !job.rows.isEmpty && !job.watching {          // not on the page it leads to
            HStack(spacing: 0) {
                Button {
                    nav.nowPlaying = false
                    nav.tab = .library
                    nav.library = NavigationPath()             // one progress page, however often the bar is tapped
                    nav.library.append(Route.importProgress)
                } label: {
                    VStack(alignment: .leading, spacing: 6) {
                        (Text(line).font(.footnote.weight(.bold)) + Text(" · tap to see").font(.footnote).foregroundColor(C.dim))
                        if job.running { ProgressView(value: Double(job.finished), total: Double(max(1, job.total))).tint(C.green) }
                    }
                    .padding(.horizontal, 12).padding(.vertical, 9).frame(maxWidth: .infinity, alignment: .leading)
                    .contentShape(Rectangle())
                }.buttonStyle(.plain)
                // A finished import's bar can be put away here (it used to stay until "Done" on the summary was tapped)
                if !job.running {
                    Button { job.clear() } label: {
                        Image(systemName: "xmark").font(.footnote.weight(.bold)).foregroundColor(C.dim).frame(width: 40, height: 36)
                    }.buttonStyle(.plain).accessibilityLabel("Hide")
                }
            }
            .background(C.card).clipShape(RoundedRectangle(cornerRadius: 8)).padding(.horizontal, 8).padding(.vertical, 4)
        }
    }
}
