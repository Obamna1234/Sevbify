import PhotosUI
import SwiftUI
import UniformTypeIdentifiers

struct LibraryView: View {
    @EnvironmentObject var lib: Library
    @EnvironmentObject var nav: Nav
    @EnvironmentObject var downloads: Downloads
    @EnvironmentObject var player: Player          // redraws the green name when the music changes
    @State private var creating = false
    @State private var newName = ""
    @State private var pickingFolder = false
    @State private var filter = ""
    @State private var downloadedOnly = false

    var body: some View {
        List {
            Section {
                HStack(spacing: 8) {
                    Button { downloadedOnly.toggle() } label: {
                        Text("Downloaded").font(.subheadline)
                            .padding(.horizontal, 14).padding(.vertical, 6)
                            .background(Capsule().fill(downloadedOnly ? C.green : C.card))
                            .foregroundColor(downloadedOnly ? .black : .white)
                    }.buttonStyle(.plain)
                    Spacer()
                }
                row(icon: AnyView(LinearGradient(colors: [Color(red: 0.27, green: 0.04, blue: 0.96), Color(red: 0.77, green: 0.94, blue: 0.85)], startPoint: .topLeading, endPoint: .bottomTrailing).overlay(Image(systemName: "heart.fill").foregroundColor(.white))),
                    title: "Your Songs", subtitle: "\(lib.localSongs.count) songs on this iPhone") { nav.go(.yourSongs) }
                row(icon: AnyView(LinearGradient(colors: [Color(red: 0.0, green: 0.39, blue: 0.31), C.green], startPoint: .topLeading, endPoint: .bottomTrailing).overlay(Image(systemName: "mic.fill").foregroundColor(.white))),
                    title: "Podcasts", subtitle: Shows.shared.followed.isEmpty ? "Browse and search podcasts" : "\(Shows.shared.followed.count) followed") { nav.go(.podcasts) }
                if downloads.active > 0 || !downloads.jobs.isEmpty {
                    row(icon: AnyView(C.card.overlay(Image(systemName: "arrow.down.circle").foregroundColor(C.green))),
                        title: "Downloads", subtitle: downloads.active > 0 ? "\(downloads.active) waiting or downloading" : "Finished") { nav.go(.downloads) }
                }
                let shown = lib.playlists.filter { (filter.isEmpty || $0.name.lowercased().contains(filter.lowercased()))
                        && (!downloadedOnly || (!$0.tracks.isEmpty && $0.tracks.allSatisfy({ lib.isDownloaded($0) }))) }
                        .sorted { $0.pinned && !$1.pinned }
                // Playlist folders, like Spotify's (and the PC's and Android's): tap a folder to open or close it.
                let folders = Array(Set(shown.map(\.folder).filter { !$0.isEmpty })).sorted { $0.lowercased() < $1.lowercased() }
                ForEach(folders, id: \.self) { f in
                    DisclosureGroup {
                        ForEach(shown.filter { $0.folder == f }) { pl in playlistRow(pl) }
                    } label: {
                        HStack(spacing: 12) {
                            C.card.frame(width: 64, height: 64).cornerRadius(4)
                                .overlay(Image(systemName: "folder.fill").font(.title2).foregroundColor(C.dim))
                            VStack(alignment: .leading, spacing: 3) {
                                Text(f).lineLimit(1)
                                Text("Folder • \(shown.filter { $0.folder == f }.count) playlists").font(.caption).foregroundColor(C.dim)
                            }
                        }
                    }.tint(C.dim)
                }
                ForEach(shown.filter { $0.folder.isEmpty }) { pl in playlistRow(pl) }
            }
            .listRowBackground(C.bg)
            .listRowSeparator(.hidden)

            Section("Folders you added") {
                ForEach(lib.folders) { f in
                    Label(f.name, systemImage: "folder").swipeActions {
                        Button(role: .destructive) { lib.removeFolder(f) } label: { Label("Remove", systemImage: "minus.circle") }
                    }
                }
                Button { pickingFolder = true } label: { Label("Add a folder from Files", systemImage: "folder.badge.plus") }
                Text("Sevbify only reads folders you add. You can also put songs in Files ▸ On My iPhone ▸ Sevbify.")
                    .font(.caption).foregroundColor(C.dim)
            }
            .listRowBackground(C.bg)
        }
        .listStyle(.plain)
        .scrollContentBackground(.hidden)
        .background(C.bg.ignoresSafeArea())
        .navigationTitle("Your Library")
        .searchable(text: $filter, prompt: "Find in playlists")
        .refreshable { await lib.scan() }
        .toolbar {
            ToolbarItem(placement: .navigationBarTrailing) {
                Menu {
                    Button { newName = ""; creating = true } label: { Label("Playlist", systemImage: "music.note.list") }
                    Button { nav.go(.importLink) } label: { Label("Import a playlist", systemImage: "link") }
                    Button { Sharing.shared.shareTaste() } label: { Label("Blend with a friend", systemImage: "person.2") }
                } label: { Image(systemName: "plus").font(.title3) }.accessibilityLabel("Create")
            }
            ToolbarItem(placement: .navigationBarLeading) { ProfileLogo() }
            ToolbarItem(placement: .navigationBarTrailing) {
                Button { nav.go(.settings) } label: { Image(systemName: "gearshape") }.accessibilityLabel("Settings")
            }
        }
        .alert("Name your playlist", isPresented: $creating) {
            TextField("My Playlist", text: $newName)
            Button("Create") { let pl = lib.newPlaylist(newName); nav.go(.playlist(pl.id)) }
            Button("Cancel", role: .cancel) {}
        }
        .fileImporter(isPresented: $pickingFolder, allowedContentTypes: [.folder]) { result in
            if case .success(let url) = result { lib.addFolder(url) }
        }
    }

    /// Spotify's green name: the playlist (or Your Songs / To download) the music is playing from.
    private func playingFrom(_ name: String) -> Bool {
        player.current != nil && !name.isEmpty && player.sourceName == name
    }

    @ViewBuilder
    private func playlistRow(_ pl: Playlist) -> some View {
        Button { nav.go(.playlist(pl.id)) } label: {
            HStack(spacing: 12) {
                PlaylistCover(playlist: pl, size: 64)
                VStack(alignment: .leading, spacing: 3) {
                    Text(pl.name).lineLimit(1).foregroundColor(playingFrom(pl.name) ? C.green : .white)
                    HStack(spacing: 4) {
                        if pl.pinned { Image(systemName: "pin.fill").font(.caption2).foregroundColor(C.green) }
                        if !pl.tracks.isEmpty && pl.tracks.allSatisfy({ lib.isDownloaded($0) }) {
                            Image(systemName: "arrow.down.circle.fill").font(.caption2).foregroundColor(C.green)
                        }
                        // With "Show where playlists came from" on: "From a Spotify link • 8 songs" in the border's colour
                        let showOrigin = lib.settings.showPlaylistOrigin && pl.origin != "liked"
                        Text("\(showOrigin ? originLabel(pl.origin) : "Playlist") • " + songCount(pl.tracks.count)).font(.caption)
                            .foregroundColor(showOrigin && !pl.origin.isEmpty ? originColour(pl.origin) : C.dim).lineLimit(1)
                    }
                }
            }
        }.buttonStyle(.plain)
        .swipeActions {
            Button(role: .destructive) { lib.delete(pl.id) } label: { Label("Delete", systemImage: "trash") }
        }
    }

    private func row(icon: AnyView, title: String, subtitle: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 12) {
                icon.frame(width: 64, height: 64).cornerRadius(4)
                VStack(alignment: .leading, spacing: 3) {
                    Text(title).foregroundColor(playingFrom(title) ? C.green : .white)
                    Text(subtitle).font(.caption).foregroundColor(C.dim)
                }
            }
        }.buttonStyle(.plain)
    }
}

/// The page shared by playlists, albums, Your Songs...: Spotify's phone layout.
struct SongsPage: View {
    let title: String
    var subtitle = ""
    let cover: String
    let tracks: [Track]
    let source: String
    var kind = "Playlist"
    var playlist: Playlist? = nil
    @EnvironmentObject var player: Player
    @EnvironmentObject var lib: Library
    @EnvironmentObject var downloads: Downloads
    @State private var askDownload = false
    @State private var recs: [Track] = []
    @State private var recsFor = -1
    @State private var findOpen = false
    @State private var findQuery = ""
    @State private var found: [Track] = []
    @State private var findTask: Task<Void, Never>?

    /// "Find more": your own songs first, then the web (the same search as the Search tab).
    private func runFind() {
        findTask?.cancel()
        let q = findQuery.trimmingCharacters(in: .whitespaces)
        guard q.count >= 2 else { found = []; return }
        findTask = Task {
            try? await Task.sleep(nanoseconds: 400_000_000)
            if Task.isCancelled { return }
            let opts: String.CompareOptions = [.caseInsensitive, .diacriticInsensitive, .widthInsensitive]
            let mine = Array(lib.localSongs.filter { t in [t.title, t.artist, t.album].contains { $0.range(of: q, options: opts) != nil } }.prefix(5))
            found = mine
            guard lib.settings.online else { return }
            let web = (try? await Bridge.tracks("search", [q, 20])) ?? []
            if Task.isCancelled { return }
            let known = Set(mine.map(\.matchKey))
            found = mine + Array(web.filter { (lib.settings.explicitOk || !$0.explicit) && !known.contains($0.matchKey) }.prefix(15))
        }
    }

    var body: some View {
        ScrollViewReader { proxy in
        ScrollView {
            LazyVStack(alignment: .leading, spacing: 0) {
                HStack {
                    Spacer()
                    if let pl = playlist { PlaylistCover(playlist: pl, size: 230) }
                    else if kind == "Radio" { RadioCover(title: title, cover: cover, size: 230) }
                    else { Cover(url: cover, size: 230) }
                    Spacer()
                }.padding(.top, 8)
                Text(title).font(.title.bold()).padding(.horizontal, 16).padding(.top, 16)
                if !subtitle.isEmpty { Text(subtitle).font(.subheadline.bold()).padding(.horizontal, 16).padding(.top, 2) }
                Text([kind, songCount(tracks.count), formatTotal(tracks.reduce(0) { $0 + ($1.durationMs > 0 ? $1.durationMs : (lib.localFor($1)?.durationMs ?? 0)) })].joined(separator: " • "))
                    .font(.caption).foregroundColor(C.dim).padding(.horizontal, 16).padding(.top, 4)
                HStack(spacing: 20) {
                    let pending = tracks.filter { !lib.isDownloaded($0) && !$0.isItem }
                    Button { if !pending.isEmpty { askDownload = true } } label: {
                        Image(systemName: pending.isEmpty && !tracks.isEmpty ? "arrow.down.circle.fill" : "arrow.down.circle")
                            .font(.title2).foregroundColor(pending.isEmpty && !tracks.isEmpty ? C.green : C.dim)
                    }.accessibilityLabel("Download")
                    Spacer()
                    Button { player.playAll(tracks, source: source, shuffled: true) } label: {
                        Image(systemName: "shuffle").font(.title2).foregroundColor(player.shuffle ? C.green : C.dim)
                    }.accessibilityLabel("Shuffle")
                    Button { player.playAll(tracks, source: source, shuffled: false) } label: {
                        Image(systemName: "play.fill").font(.title2).foregroundColor(.black).frame(width: 56, height: 56)
                            .background(Circle().fill(C.green))
                    }.accessibilityLabel("Play")
                }.padding(16)
                ForEach(tracks) { t in TrackRow(track: t, playlistId: playlist?.id) { player.play(t, in: tracks, source: source) } }
                if tracks.isEmpty {
                    Text(playlist != nil ? "Let's find something for your playlist: search for songs and use ••• ▸ Add to playlist."
                         : "Nothing here yet.").foregroundColor(C.dim).padding(16)
                }
                if let pl = playlist {
                    // "Find more" (like Spotify's): a search under the songs, each result with an Add button.
                    if !findOpen {
                        HStack { Spacer(); Button("Find more") { findOpen = true }.foregroundColor(C.dim).font(.subheadline.bold()) }
                            .padding(.horizontal, 16).padding(.top, 8)
                    } else {
                        VStack(alignment: .leading, spacing: 8) {
                            HStack {
                                Text("Let's find something for your playlist").font(.title3.bold())
                                Spacer()
                                Button { findOpen = false; findQuery = ""; found = [] } label: { Image(systemName: "xmark") }
                                    .foregroundColor(C.dim).accessibilityLabel("Close")
                            }
                            TextField("Search for songs", text: $findQuery)
                                .textFieldStyle(.roundedBorder).autocorrectionDisabled()
                                .onChange(of: findQuery) { _ in runFind() }
                        }.padding(16).id("find-more")
                        ForEach(found) { t in
                            let inIt = pl.tracks.contains { $0.matchKey == t.matchKey }
                            HStack(spacing: 0) {
                                TrackRow(track: t) { player.play(t, in: [t], source: "Search: \(findQuery)") }
                                Button(inIt ? "Added" : "Add") { lib.add([t], to: pl.id) }
                                    .disabled(inIt).font(.subheadline.bold()).foregroundColor(inIt ? C.dim : C.text)
                                    .padding(.horizontal, 14).padding(.vertical, 6)
                                    .overlay(Capsule().stroke(inIt ? C.dim.opacity(0.4) : C.dim, lineWidth: 1))
                                    .padding(.trailing, 12)
                            }
                        }
                    }
                }
                if let pl = playlist, !recs.isEmpty {
                    // Recommended songs, like Spotify's: song radio from a few of this playlist's songs.
                    Text("Recommended songs").font(.title3.bold()).padding(.horizontal, 16).padding(.top, 24)
                    Text("Based on what's in this playlist").font(.caption).foregroundColor(C.dim).padding(.horizontal, 16).padding(.bottom, 8)
                    ForEach(recs) { t in
                        HStack(spacing: 0) {
                            TrackRow(track: t) { player.play(t, in: recs, source: "Recommended") }
                            Button { lib.add([t], to: pl.id); recs.removeAll { $0.uid == t.uid } } label: {
                                Image(systemName: "plus.circle").font(.title3).frame(width: 44, height: 44)
                            }.buttonStyle(.plain).accessibilityLabel("Add to this playlist")
                        }
                    }
                    Button("Refresh") { recsFor = -1; recs = []; Task { await loadRecs() } }
                        .foregroundColor(.white).padding(16)
                }
                Spacer(minLength: 24)
            }
        }
        // Find more opens under the songs: bring it to the top, so its results are in view.
        .onChange(of: findOpen) { open in
            if open {
                DispatchQueue.main.asyncAfter(deadline: .now() + 0.15) {
                    withAnimation { proxy.scrollTo("find-more", anchor: .top) }
                }
            }
        }
        }
        .background(C.bg.ignoresSafeArea())
        .navigationBarTitleDisplayMode(.inline)
        .task(id: tracks.count) { player.warmUp(tracks); await loadRecs() }
        .confirmationDialog("Download", isPresented: $askDownload) {
            let pending = tracks.filter { !lib.isDownloaded($0) && !$0.isItem }
            Button("Download all \(pending.count) songs") { downloads.download(pending) }
            Button("Cancel", role: .cancel) {}
        }
    }
}

struct PlaylistPage: View {
    let id: String
    @EnvironmentObject var lib: Library
    @EnvironmentObject var nav: Nav
    @State private var renaming = false
    @State private var newName = ""
    @State private var describing = false
    @State private var newDescription = ""
    @State private var coverSheet = false
    @State private var foldering = false
    @State private var folderName = ""
    @State private var flowing = false

    var body: some View {
        Group {
            if let pl = lib.playlist(id) {
                SongsPage(title: pl.name, cover: pl.covers.first ?? "", tracks: pl.tracks, source: pl.name,
                          kind: pl.description.isEmpty ? "Playlist" : pl.description, playlist: pl)
                    .toolbar {
                        Menu {
                            Button { flowing = true } label: { Label("Sort by energy…", systemImage: "water.waves") }
                                .disabled(pl.tracks.count < 3)
                            Button { newName = pl.name; renaming = true } label: { Label("Rename", systemImage: "pencil") }
                            Button { newDescription = pl.description; describing = true } label: {
                                Label(pl.description.isEmpty ? "Add description" : "Edit description", systemImage: "text.alignleft")
                            }
                            Button { coverSheet = true } label: { Label("Cover picture…", systemImage: "photo") }
                            Menu {
                                ForEach(Array(Set(lib.playlists.map(\.folder).filter { !$0.isEmpty })).sorted(), id: \.self) { f in
                                    Button(f) { lib.update(id) { $0.folder = f } }.disabled(f == pl.folder)
                                }
                                Button { folderName = ""; foldering = true } label: { Label("New folder…", systemImage: "folder.badge.plus") }
                                if !pl.folder.isEmpty { Button("Remove from folder") { lib.update(id) { $0.folder = "" } } }
                            } label: { Label("Move to folder", systemImage: "folder") }
                            Button { lib.update(id) { $0.pinned.toggle() } } label: {
                                Label(pl.pinned ? "Unpin" : "Pin", systemImage: "pin")
                            }
                            Button { Sharing.shared.sharePlaylist(pl) } label: {
                                Label("Share with a friend", systemImage: "square.and.arrow.up")
                            }
                            Button(role: .destructive) { lib.delete(id); nav.library = NavigationPath() } label: {
                                Label("Delete playlist", systemImage: "trash")
                            }
                        } label: { Image(systemName: "ellipsis") }
                    }
                    .onAppear { lib.update(id) { $0.lastPlayed = Date().timeIntervalSince1970 } }
                    .sheet(isPresented: $flowing) { FlowView(playlist: pl).environmentObject(lib).environmentObject(nav) }
                    .sheet(isPresented: $coverSheet) { CoverSheetView(id: id).environmentObject(lib) }
            } else {
                Text("This playlist was deleted.").foregroundColor(C.dim)
            }
        }
        .alert("Rename playlist", isPresented: $renaming) {
            TextField("Name", text: $newName)
            Button("Save") { if !newName.trimmingCharacters(in: .whitespaces).isEmpty { lib.update(id) { $0.name = newName } } }
            Button("Cancel", role: .cancel) {}
        }
        .alert("New folder", isPresented: $foldering) {
            TextField("Folder name", text: $folderName)
            Button("Move here") {
                let f = String(folderName.trimmingCharacters(in: .whitespaces).prefix(100))
                if !f.isEmpty { lib.update(id) { $0.folder = f } }
            }
            Button("Cancel", role: .cancel) {}
        }
        .alert("Description", isPresented: $describing) {
            TextField("Description", text: $newDescription)
            Button("Save") { let d = String(newDescription.trimmingCharacters(in: .whitespacesAndNewlines).prefix(300)); lib.update(id) { $0.description = d } }
            Button("Cancel", role: .cancel) {}
        }
    }
}

struct YourSongsPage: View {
    @EnvironmentObject var lib: Library
    var body: some View {
        SongsPage(title: "Your Songs", cover: "", tracks: lib.localSongs, source: "Your Songs", kind: "On this iPhone")
            .overlay { if lib.scanning && lib.localSongs.isEmpty { ProgressView() } }
    }
}

struct DownloadsPage: View {
    @EnvironmentObject var downloads: Downloads
    var body: some View {
        List {
            ForEach(downloads.jobs.reversed()) { j in
                HStack {
                    Cover(url: j.track.art, size: 44)
                    VStack(alignment: .leading) {
                        Text(j.track.title).lineLimit(1)
                        Text(j.state).font(.caption).foregroundColor(j.state.hasPrefix("Failed") ? .red : C.dim).lineLimit(2)
                    }
                    Spacer()
                    if j.state == "Downloading" { ProgressView() }
                }.listRowBackground(C.bg)
            }
        }
        .listStyle(.plain).scrollContentBackground(.hidden).background(C.bg.ignoresSafeArea())
        .navigationTitle("Downloads")
        .toolbar { Button("Clear finished") { downloads.clearFinished() } }
    }
}

/// Import a playlist from a Spotify, Apple Music, Deezer, SoundCloud or Jamendo link (no sign-in anywhere).
struct ImportView: View {
    @EnvironmentObject var lib: Library
    @EnvironmentObject var nav: Nav
    @EnvironmentObject var player: Player
    @State private var link = ""
    @State private var songs = ""
    @State private var busy = false
    @State private var pickingFile = false
    @State private var askingName = false
    @State private var pendingName = ""
    @State private var pendingTracks: [Track] = []
    @State private var mergeInto: Playlist?
    @State private var mergeAdd: [Track] = []
    @State private var mergeAll: [Track] = []
    @State private var profileFound: [(id: String, name: String, songs: Int)] = []
    @ObservedObject private var checker = ImportChecker.shared

    var body: some View {
        importForm
            .alert("Add to “\(mergeInto?.name ?? "")”?", isPresented: Binding(get: { mergeInto != nil }, set: { if !$0 { mergeInto = nil } })) {
                Button("Add \(mergeAdd.count) songs") {
                    if let same = mergeInto {
                        lib.update(same.id) { $0.tracks.append(contentsOf: mergeAdd) }
                        player.status = "Added \(mergeAdd.count) songs to “\(same.name)”"
                        nav.library = NavigationPath(); nav.tab = .library; nav.library.append(Route.playlist(same.id))
                    }
                    mergeInto = nil
                }
                Button("Keep separate") {
                    if let same = mergeInto {
                        let pl = lib.newPlaylist(same.name, tracks: mergeAll)
                        nav.library = NavigationPath(); nav.tab = .library; nav.library.append(Route.playlist(pl.id))
                    }
                    mergeInto = nil
                }
                Button("Cancel", role: .cancel) { mergeInto = nil }
            } message: {
                Text("This shared playlist has \(mergeAdd.count) songs you don't have in that playlist.")
            }
            .alert("Import \(profileFound.count) playlist\(profileFound.count == 1 ? "" : "s")?",
                   isPresented: Binding(get: { !profileFound.isEmpty }, set: { if !$0 { profileFound = [] } })) {
                Button("Import all") { let found = profileFound; profileFound = []; importProfile(found) }
                Button("Cancel", role: .cancel) { profileFound = [] }
            } message: {
                Text("Every public playlist on this profile becomes a playlist here:\n\n"
                     + profileFound.prefix(12).map { "• " + $0.name }.joined(separator: "\n")
                     + (profileFound.count > 12 ? "\n…and \(profileFound.count - 12) more" : "")
                     + profileLongNote)
            }
    }

    private var importForm: some View {
        Form {
            Section {
                TextField("https://open.spotify.com/playlist/…", text: $link).textInputAutocapitalization(.never).autocorrectionDisabled()
                if link.lowercased().contains("jamendo.com") {
                    TextField("Jamendo client ID (free, from devportal.jamendo.com)", text: $lib.settings.jamendoId)
                        .textInputAutocapitalization(.never)
                }
            } header: { Text("Playlist or album link") } footer: {
                Text("A public Spotify, Apple Music, Deezer, SoundCloud or Jamendo link. Same order and cover; songs you have play from your iPhone, the rest stream while online. Your accounts are never signed in to.")
            }
            Section {
                TextEditor(text: $songs).frame(minHeight: 100)
            } header: { Text("More than 100 Spotify songs? (optional)") } footer: {
                Text("Spotify only shares 100 songs per link without signing in. In Spotify on a computer, click a song in the playlist, press Ctrl+A then Ctrl+C, and paste the links here.")
            }
            Button(busy ? "Importing…" : "Import") { run() }.disabled(busy || (link.isEmpty && songs.isEmpty))
            Section {
                Button("Choose a file…") { pickingFile = true }.disabled(busy)
            } header: { Text("Or import a file") } footer: {
                Text("A .csv from Exportify, TuneMyMusic or Soundiiz (any number of songs), a .txt with one \"Artist - Title\" per line, or an .m3u / .m3u8 playlist.")
            }
        }
        .fileImporter(isPresented: $pickingFile, allowedContentTypes: [.plainText, .commaSeparatedText, .data, .item]) { result in
            guard case .success(let url) = result else { return }
            importFile(url)
        }
        .alert("Playlist name", isPresented: $askingName) {
            TextField("Playlist name", text: $pendingName)
            Button("Import") { createImported() }
            Button("Cancel", role: .cancel) { pendingTracks = [] }
        } message: { Text("Then every song is checked, so a spelling mistake can be fixed before you stream or download it.") }
        .scrollContentBackground(.hidden).background(C.bg.ignoresSafeArea())
        .navigationTitle("Import a playlist")
        .onAppear {                                       // a shared sevbify:// link opened from another app
            if !Sharing.shared.pending.isEmpty { link = Sharing.shared.pending; Sharing.shared.pending = "" }
        }
    }

    /// Copies the picked file under its own name (it becomes the playlist's name), reads it with the shared core.
    private func createImported() {
        let tracks = pendingTracks
        guard !tracks.isEmpty else { return }
        let name = pendingName.trimmingCharacters(in: .whitespaces)
        let pl = lib.newPlaylist(name.isEmpty ? "Imported playlist" : name, tracks: tracks, origin: "file")
        pendingTracks = []
        player.status = "Imported “\(pl.name)”: \(tracks.count) songs. Checking them…"
        nav.library = NavigationPath(); nav.tab = .library; nav.library.append(Route.playlist(pl.id))
        checker.start(pl)
    }

    private func importFile(_ url: URL) {
        busy = true
        Task {
            let scoped = url.startAccessingSecurityScopedResource()
            defer { if scoped { url.stopAccessingSecurityScopedResource() } }
            let ext = url.pathExtension.lowercased()
            guard ["txt", "csv", "tsv", "m3u", "m3u8"].contains(ext) else {
                player.status = "Choose a .txt, .csv or .m3u file"; busy = false; return
            }
            let size = (try? url.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0
            guard size < 10 * 1024 * 1024 else { player.status = "That file is too big for a playlist"; busy = false; return }
            let dir = FileManager.default.temporaryDirectory.appendingPathComponent("import", isDirectory: true)
            try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
            let copy = dir.appendingPathComponent(url.lastPathComponent)
            try? FileManager.default.removeItem(at: copy)
            do {
                try FileManager.default.copyItem(at: url, to: copy)
                defer { try? FileManager.default.removeItem(at: copy) }
                let o = try await Bridge.object("import_file", [copy.path])
                let tracks = (o["items"] as? [[String: Any]] ?? []).compactMap { ($0["track"] as? [String: Any]).map(Track.init(dict:)) }
                guard !tracks.isEmpty else { player.status = "No songs found in that file"; busy = false; return }
                let name = (o["name"] as? String).flatMap { $0.isEmpty ? nil : $0 } ?? url.deletingPathExtension().lastPathComponent
                // Name it first (the file's name is filled in), then the songs are checked.
                pendingTracks = tracks; pendingName = name; askingName = true
            } catch {
                player.status = "Couldn't import: \(error.localizedDescription)"
            }
            busy = false
        }
    }

    /// Said in the question when some playlists are longer than Spotify shares without signing in.
    private var profileLongNote: String {
        let long = profileFound.filter { $0.songs > 100 }.count
        if long == 0 || lib.settings.spotifyFull { return "" }
        return "\n\n\(long) of them \(long == 1 ? "has" : "have") more than 100 songs. Without signing in, Spotify shares only "
            + "the first 100 of each. To get every song, first turn on Settings → Read whole Spotify playlists."
    }

    /// After you agreed: the listed playlists are imported, one after another.
    private func importProfile(_ found: [(id: String, name: String, songs: Int)]) {
        busy = true
        Task {
            do {
                let ids = String(data: try JSONSerialization.data(withJSONObject: found.map { $0.id }), encoding: .utf8) ?? "[]"
                let r = try await Bridge.object("import_profile", [ids, lib.settings.spotifyFull])
                let lists = r["playlists"] as? [[String: Any]] ?? []
                for p in lists {
                    let tracks = (p["tracks"] as? [[String: Any]] ?? []).map(Track.init(dict:))
                    let pl = lib.newPlaylist(p["name"] as? String ?? "Spotify playlist", tracks: tracks, origin: "spotify")
                    let cover = p["cover_url"] as? String ?? ""
                    lib.update(pl.id) { $0.coverUrl = cover.hasPrefix("https://") ? cover : "" }
                }
                let failed = r["failed"] as? Int ?? 0
                let why = lib.settings.spotifyFull ? "" : " (a playlist of its owner's own files needs Settings → Read whole Spotify playlists)"
                player.status = "Imported \(lists.count) playlists from the profile" + (failed > 0 ? "; \(failed) couldn't be read\(why)" : "")
                nav.library = NavigationPath()
                nav.tab = .library
            } catch {
                player.status = "Couldn't import: \(error.localizedDescription)"
            }
            busy = false
        }
    }

    private func run() {
        busy = true
        Task {
            do {
                // A Spotify profile link: its public playlists are listed, and you're asked before any is imported
                // (nobody signs in). An old-style …/user/<name>/playlist/<id> link is one playlist.
                if link.range(of: #"open\.spotify\.com/(intl-[a-z-]+/)?user/"#, options: [.regularExpression, .caseInsensitive]) != nil,
                   link.range(of: "/playlist/", options: .caseInsensitive) == nil,
                   songs.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty {
                    let r = try await Bridge.object("list_profile", [link])
                    let found = (r["playlists"] as? [[String: Any]] ?? []).compactMap { p -> (id: String, name: String, songs: Int)? in
                        guard let id = p["id"] as? String else { return nil }
                        return (id, p["name"] as? String ?? "Spotify playlist", p["songs"] as? Int ?? 0)
                    }
                    busy = false
                    if found.isEmpty { player.status = "That profile has no public playlists to import"; return }
                    profileFound = found
                    return
                }
                let o = try await Bridge.object("import_link", [link, songs, lib.settings.jamendoId, lib.settings.spotifyFull,
                                                                Listens.json()])
                let tracks = (o["tracks"] as? [[String: Any]] ?? []).map(Track.init(dict:))
                // A shared playlist with the name of one you have: add the songs you don't have yet.
                // (Never into Liked Songs; and you're asked first, so a link opened from a website can't add songs by itself.)
                if o["shared"] as? String == "playlist",
                   let same = lib.playlists.first(where: { $0.name == o["name"] as? String && $0.origin != "liked" }) {
                    let have = Set(same.tracks.map(\.matchKey))
                    let add = tracks.filter { !have.contains($0.matchKey) }
                    busy = false
                    if add.isEmpty { player.status = "You already have every song in “\(same.name)”"; return }
                    mergeAdd = add; mergeAll = tracks; mergeInto = same
                    return
                }
                var pl = lib.newPlaylist(o["name"] as? String ?? "Imported playlist", tracks: tracks,
                                         origin: o["origin"] as? String ?? "spotify")
                let cover = o["cover_url"] as? String ?? ""
                pl.coverUrl = cover.hasPrefix("https://") ? cover : ""
                lib.update(pl.id) { $0.coverUrl = pl.coverUrl }
                player.status = "Imported “\(pl.name)”: \(tracks.count) songs" + ((o["truncated"] as? Bool ?? false) ? " (Spotify shares 100 per link)" : "")
                nav.library = NavigationPath()
                nav.tab = .library
                nav.library.append(Route.playlist(pl.id))
                if let c = o["chosic_url"] as? String, !c.isEmpty { ImportChecker.shared.offerChosic(pl.id, link) }
            } catch {
                player.status = "Couldn't import: \(error.localizedDescription)"
            }
            busy = false
        }
    }
}


/// A song radio's picture, like Spotify's: the song's cover darkened, with RADIO and the song's name on it.
struct RadioCover: View {
    let title: String
    let cover: String
    let size: CGFloat
    var body: some View {
        ZStack(alignment: .bottomLeading) {
            Cover(url: cover, size: size, corner: 0)
            LinearGradient(colors: [.black.opacity(0.2), .black.opacity(0.8)], startPoint: .top, endPoint: .bottom)
            VStack(alignment: .leading, spacing: 2) {
                Text("RADIO").font(.caption.weight(.heavy)).tracking(2).foregroundColor(C.green)
                Text(title.replacingOccurrences(of: " Radio", with: "")).font(.title2.weight(.heavy)).lineLimit(2)
            }.padding(14)
        }
        .frame(width: size, height: size)
        .clipShape(RoundedRectangle(cornerRadius: 4))
    }
}

extension SongsPage {
    func loadRecs() async {
        guard playlist != nil, lib.settings.online, !tracks.isEmpty, recsFor != tracks.count else { return }
        recsFor = tracks.count
        let got = (try? await Bridge.tracks("recommend", [Bridge.json(tracks.prefix(500).map(\.dict)), 10])) ?? []
        recs = lib.settings.explicitOk ? got : got.filter { !$0.explicit }
    }
}
