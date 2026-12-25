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
    /// Spotify's filter chips: "" everything, or playlists / albums / podcasts / downloaded.
    @State private var chip = ""
    @AppStorage("sevbify.librarySort") private var sort = "recents"          // recents / added / alpha
    @AppStorage("sevbify.libraryGrid") private var grid = false
    @State private var createOpen = false
    @State private var deleteAsk: Playlist?
    @State private var openFolders: Set<String> = []          // the folders opened in the list

    /// What can be ticked right now: the playlists on screen. One inside a closed folder isn't (the grid has no folders).
    private var selectable: Set<String> {
        // the same rule the list is drawn with (PlaylistLogic, tested): never a second copy of it here
        PlaylistLogic.selectable(lib.playlists.map { asRow($0) }, chip: chip, query: query,
                                 foldersDrawn: !grid && query.isEmpty) { openFolders.contains($0) }
    }
    /// What was typed in the search, trimmed, in lower case.
    private var query: String { filter.trimmingCharacters(in: .whitespaces).lowercased() }
    private func asRow(_ pl: Playlist) -> PlaylistRow { PlaylistRow(pl: pl, isDownloaded: { lib.isDownloaded($0) }) }
    @State private var sortOpen = false
    @ObservedObject private var pick = LibraryPick.shared          // choosing several playlists (the pencil)
    @ObservedObject private var shows = Shows.shared

    private var downloadedOnly: Bool { chip == "downloaded" }

    /// The playlists the list is showing now, in the chosen order: "Select all" means these.
    private var shownPlaylists: [Playlist] {
        guard chip != "podcasts" else { return [] }
        let some = lib.playlists.filter { PlaylistLogic.matches(asRow($0), chip: chip, query: query) }
        func before(_ a: Playlist, _ b: Playlist) -> Bool {
            if a.pinned != b.pinned { return a.pinned }
            switch sort {
            case "alpha": return a.name.lowercased() < b.name.lowercased()
            case "added": return a.created > b.created
            default: return max(a.lastPlayed, a.created) > max(b.lastPlayed, b.created)
            }
        }
        return some.sorted(by: before)
    }

    private func playlistCount(_ n: Int) -> String { PlaylistLogic.count(n, "playlist") }

    private var sortName: String { sort == "alpha" ? "Alphabetical" : (sort == "added" ? "Recently added" : "Recents") }

    private func chipButton(_ key: String, _ label: String) -> some View {
        Button { chip = chip == key ? "" : key } label: {
            Text(label).font(.subheadline)
                .padding(.horizontal, 14).padding(.vertical, 7)
                .background(Capsule().fill(chip == key ? C.green : C.card))
                .foregroundColor(chip == key ? .black : .white)
        }.buttonStyle(.plain)
    }

    /// A playlist as a tile in the grid view: cover, name, one grey line. In choosing mode a tap ticks it.
    private func tile(_ pl: Playlist, _ side: CGFloat) -> some View {
        Button { if pick.on { pick.toggle(pl) } else { nav.go(.playlist(pl.id)) } } label: {
            VStack(alignment: .leading, spacing: 4) {
                PlaylistCover(playlist: pl, size: side)
                    .overlay(alignment: .topTrailing) {
                        if let picked = pick.ids, pick.canPick(pl) {
                            PickTick(on: picked.contains(pl.id)).padding(5).background(Circle().fill(Color.black.opacity(0.45)).padding(2))
                        }
                    }
                Text(pl.name).font(.footnote).lineLimit(2).multilineTextAlignment(.leading)
                    .foregroundColor(playingFrom(pl.name) ? C.green : .white)
                Text(rowLine(pl, false)).font(.caption2).foregroundColor(C.dim).lineLimit(1)
            }.frame(width: side, alignment: .leading)
        }.buttonStyle(.plain)
    }

    var body: some View {
        List {
            Section {
                // Spotify's chips; with one chosen, only it and an X to go back are shown
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 8) {
                        if !chip.isEmpty {
                            Button { chip = "" } label: {
                                Image(systemName: "xmark").font(.footnote.weight(.bold)).frame(width: 32, height: 32)
                                    .background(Circle().fill(C.card)).foregroundColor(.white)
                            }.buttonStyle(.plain).accessibilityLabel("Show everything")
                        }
                        ForEach(PlaylistLogic.libraryChips.filter { chip.isEmpty || chip == $0 }, id: \.self) { key in
                            chipButton(key, PlaylistLogic.chipLabel(key))
                        }
                    }
                }
                // Sort on the left, list / grid on the right, like Spotify
                HStack {
                    Button { sortOpen = true } label: {
                        HStack(spacing: 6) {
                            Image(systemName: "arrow.up.arrow.down").font(.caption.weight(.bold))
                            Text(sortName).font(.footnote.weight(.semibold))
                        }.foregroundColor(.white)
                    }.buttonStyle(.plain).accessibilityLabel("Sort: \(sortName)")
                    Spacer()
                    Button { grid.toggle() } label: {
                        Image(systemName: grid ? "list.bullet" : "square.grid.2x2").foregroundColor(.white)
                    }.buttonStyle(.plain).accessibilityLabel(grid ? "Show as list" : "Show as grid")
                }
                // while you search, these two rows only stay if their name matches (as on Android)
                if (chip.isEmpty || chip == "playlists" || chip == "downloaded") && (query.isEmpty || "your songs".contains(query)) {
                    row(icon: AnyView(LinearGradient(colors: [Color(red: 0.27, green: 0.04, blue: 0.96), Color(red: 0.77, green: 0.94, blue: 0.85)], startPoint: .topLeading, endPoint: .bottomTrailing).overlay(Image(systemName: "heart.fill").foregroundColor(.white))),
                        title: "Your Songs", subtitle: "\(lib.localSongs.count) songs on this iPhone") { nav.go(.yourSongs) }
                }
                if (chip.isEmpty || chip == "podcasts") && (query.isEmpty || "podcasts".contains(query)) {
                    row(icon: AnyView(LinearGradient(colors: [Color(red: 0.0, green: 0.39, blue: 0.31), C.green], startPoint: .topLeading, endPoint: .bottomTrailing).overlay(Image(systemName: "mic.fill").foregroundColor(.white))),
                        title: "Podcasts", subtitle: shows.followed.isEmpty ? "Browse and search podcasts" : "\(shows.followed.count) followed") { nav.go(.podcasts) }
                }
                if chip == "podcasts" || (chip.isEmpty && !query.isEmpty) {
                    // the shows you follow, like Spotify's Podcasts filter; a search finds them from "everything" too
                    ForEach(shows.followed.filter { query.isEmpty || $0.title.lowercased().contains(query) }, id: \.self) { show in
                        Button { nav.go(.show(show)) } label: {
                            HStack(spacing: 12) {
                                Cover(url: show.image, size: 64)
                                VStack(alignment: .leading, spacing: 3) {
                                    Text(show.title).lineLimit(1)
                                    Text("Podcast • " + show.author).font(.caption).foregroundColor(C.dim).lineLimit(1)
                                }
                            }
                        }.buttonStyle(.plain)
                    }
                }
                if chip.isEmpty && (downloads.active > 0 || !downloads.jobs.isEmpty) {
                    row(icon: AnyView(C.card.overlay(Image(systemName: "arrow.down.circle").foregroundColor(C.green))),
                        title: "Downloads", subtitle: downloads.active > 0 ? "\(downloads.active) waiting or downloading" : "Finished") { nav.go(.downloads) }
                }
                let shown = shownPlaylists
                if grid {
                    // Spotify's grid view: covers three across (more on an iPad); folders are shown opened out
                    let across = max(3, Int(UIScreen.main.bounds.width / 130))
                    let side = (UIScreen.main.bounds.width - 40 - CGFloat(across - 1) * 12) / CGFloat(across)
                    LazyVGrid(columns: Array(repeating: GridItem(.fixed(side), spacing: 12, alignment: .top), count: across),
                              alignment: .leading, spacing: 16) {
                        ForEach(shown) { pl in tile(pl, side) }
                    }.padding(.top, 4)
                } else {
                // Playlist folders, like Spotify's (and the PC's and Android's): tap a folder to open or close it.
                // While searching there are no folders: a match inside a closed folder must show (as on Android).
                let folders = !query.isEmpty ? [] : Array(Set(shown.map(\.folder).filter { !$0.isEmpty })).sorted { $0.lowercased() < $1.lowercased() }
                ForEach(folders, id: \.self) { f in
                    DisclosureGroup(isExpanded: Binding(get: { openFolders.contains(f) },
                                                        set: { if $0 { openFolders.insert(f) } else { openFolders.remove(f) } })) {
                        ForEach(shown.filter { $0.folder == f }) { pl in playlistRow(pl) }
                    } label: {
                        HStack(spacing: 12) {
                            C.card.frame(width: 64, height: 64).cornerRadius(4)
                                .overlay(Image(systemName: "folder.fill").font(.title2).foregroundColor(C.dim))
                            VStack(alignment: .leading, spacing: 3) {
                                Text(f).lineLimit(1)
                                Text("Folder • " + playlistCount(shown.filter { $0.folder == f }.count)).font(.caption).foregroundColor(C.dim)
                            }
                        }
                    }.tint(C.dim)
                }
                ForEach(shown.filter { $0.folder.isEmpty || !query.isEmpty }) { pl in playlistRow(pl) }
                }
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
        .navigationTitle(pick.on ? ((pick.ids?.isEmpty ?? true) ? "Choose playlists" : "\(pick.ids?.count ?? 0) selected") : "Your Library")
        .searchable(text: $filter, prompt: "Find in playlists")
        .refreshable { await lib.scan() }
        .onDisappear { pick.stop() }
        .toolbar {
            ToolbarItem(placement: .navigationBarTrailing) {
                if let picked = pick.ids {
                    let every = selectable
                    let all = !every.isEmpty && every.isSubset(of: picked)
                    Button(all ? "Select none" : "Select all") { pick.ids = all ? [] : every }
                } else {
                Button { createOpen = true } label: { Image(systemName: "plus").font(.title3) }.accessibilityLabel("Create")
                    .tint(.white)          // menu icons white like Spotify's, not the app's green
                }
            }
            ToolbarItem(placement: .navigationBarLeading) {
                if pick.on { Button { pick.stop() } label: { Image(systemName: "xmark") }.accessibilityLabel("Stop choosing").tint(.white) }
                else { ProfileLogo() }
            }
            ToolbarItem(placement: .navigationBarTrailing) {
                if !pick.on {
                    Button { pick.start() } label: { Image(systemName: "pencil") }.accessibilityLabel("Choose playlists").tint(.white)
                }
            }
            ToolbarItem(placement: .navigationBarTrailing) {
                if !pick.on {
                    Button { nav.go(.settings) } label: { Image(systemName: "gearshape") }.accessibilityLabel("Settings").tint(.white)
                }
            }
        }
        // Create and Sort are dark sheets from the bottom, like Spotify's (they were Apple's grey pop-up menus)
        .darkSheet(isPresented: $createOpen) {
            var rows = [SheetRow(icon: "music.note.list", title: "Playlist", subtitle: "Build a playlist with songs or episodes.",
                                 label: "New playlist") { newName = ""; creating = true }]
            for (i, c) in ImportChoice.all.enumerated() {
                rows.append(SheetRow(section: i == 0 ? "Import" : "", icon: c.icon, title: c.title, subtitle: c.takes,
                                     label: "Import " + c.title) { nav.go(.importKind(c.kind)) })
            }
            rows.append(SheetRow(section: "With friends", icon: "person.2", title: "Blend with a friend",
                                 subtitle: "A playlist from what you both like.") { Sharing.shared.shareTaste() })
            return rows
        }
        .darkSheet(isPresented: $sortOpen, title: "Sort by") {
            [("recents", "Recents"), ("added", "Recently added"), ("alpha", "Alphabetical")].map { key, name in
                SheetRow(icon: key == "alpha" ? "textformat" : (key == "added" ? "plus.square.on.square" : "clock"),
                         title: name, ticked: sort == key) { sort = key }
            }
        }
        .alert("Delete this playlist?", isPresented: Binding(get: { deleteAsk != nil }, set: { if !$0 { deleteAsk = nil } })) {
            Button("Delete", role: .destructive) { if let pl = deleteAsk { lib.delete(pl.id) }; deleteAsk = nil }
            Button("Cancel", role: .cancel) { deleteAsk = nil }
        } message: { Text("“\(deleteAsk?.name ?? "")” will leave Your Library. Your music files stay where they are.") }
        // while choosing, a tick the list stopped showing (another filter or a search) is dropped
        .onChange(of: chip) { _ in pick.keepOnly(selectable) }
        .onChange(of: filter) { _ in pick.keepOnly(selectable) }
        .onChange(of: openFolders) { _ in pick.keepOnly(selectable) }
        .onChange(of: grid) { _ in pick.keepOnly(selectable) }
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
        Button { if pick.on { pick.toggle(pl) } else { nav.go(.playlist(pl.id)) } } label: {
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
                        Text(rowLine(pl, showOrigin)).font(.caption)
                            .foregroundColor(showOrigin && !pl.origin.isEmpty ? originColour(pl.origin) : C.dim).lineLimit(1)
                    }
                }
                if let picked = pick.ids, pick.canPick(pl) { Spacer(); PickTick(on: picked.contains(pl.id)) }
            }
            .contentShape(Rectangle())
        }.buttonStyle(.plain)
        .swipeActions {
            // asks first, like every other way of deleting a playlist
            if !pick.on { Button(role: .destructive) { deleteAsk = pl } label: { Label("Delete", systemImage: "trash") } }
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
    /// A playlist's row of buttons (Add, Edit, …), given what "Add" does here (open Find more).
    var chips: ((_ add: @escaping () -> Void) -> AnyView)? = nil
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
    @State private var inList = ""              // "Find in playlist", like Spotify's
    @ObservedObject private var tint = CoverTint.shared

    /// The songs listed: all of them, or the ones "Find in playlist" matches (title, artist or album).
    private var shownTracks: [Track] {
        let q = inList.trimmingCharacters(in: .whitespaces)
        if q.isEmpty { return tracks }
        let opts: String.CompareOptions = [.caseInsensitive, .diacriticInsensitive, .widthInsensitive]
        return tracks.filter { t in [t.title, t.artist, t.album].contains { $0.range(of: q, options: opts) != nil } }
    }

    /// Spotify's fade: the cover's colour at the top of the page, running out into black behind the header. Kept out
    /// of `body` (already a lot for the compiler) and behind the list, so it adds nothing to the list itself.
    private var backdrop: some View {
        let top: Color = tint.colour(for: cover) ?? C.bg
        return ZStack(alignment: .top) {
            C.bg
            LinearGradient(colors: [top, C.bg], startPoint: .top, endPoint: .bottom).frame(height: 440)
        }.ignoresSafeArea()
    }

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
                if let chips { chips { findOpen = true } }
                if playlist != nil, tracks.count > 5 || !inList.isEmpty {       // never hide the box while it is filtering
                    HStack(spacing: 8) {
                        Image(systemName: "magnifyingglass").foregroundColor(C.text)
                        TextField("Find in playlist", text: $inList).autocorrectionDisabled()
                        if !inList.isEmpty {
                            Button { inList = "" } label: { Image(systemName: "xmark.circle.fill").foregroundColor(C.dim) }
                                .accessibilityLabel("Clear")
                        }
                    }
                    .padding(.horizontal, 12).padding(.vertical, 9).background(C.card).clipShape(RoundedRectangle(cornerRadius: 6))
                    .padding(.horizontal, 16).padding(.bottom, 6)
                }
                ForEach(shownTracks) { t in TrackRow(track: t, playlistId: playlist?.id) { player.play(t, in: tracks, source: source) } }
                if !inList.isEmpty && shownTracks.isEmpty {
                    Text("No songs in this playlist match “\(inList)”.").foregroundColor(C.dim).padding(16)
                }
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
                    // Refresh asks again and keeps the songs on screen until new ones arrive (it used to empty the list first:
                    // the whole section, button included, disappeared, and stayed gone if nothing came back).
                    Button("Refresh") { Task { await loadRecs(force: true) } }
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
            // Spotify's fade: the cover's colour behind the header, running out into the page. It scrolls away with it.
        }
        }
        .background(backdrop)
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
    @State private var changingSource = false
    @State private var foldering = false
    @State private var folderName = ""
    @State private var flowing = false
    @State private var menuOpen = false
    @State private var folderOpen = false
    @State private var askDelete = false
    @State private var sortOpen = false
    @State private var editing = false
    @State private var selecting = false

    var body: some View {
        Group {
            if let pl = lib.playlist(id) {
                // The songs in the order the playlist is set to show them ("Sort by").
                SongsPage(title: pl.name, cover: pl.covers.first ?? "", tracks: pl.shown, source: pl.name,
                          kind: pl.description.isEmpty ? "Playlist" : pl.description, playlist: pl,
                          chips: { add in AnyView(PlaylistChips(
                              sorted: OrderLogic.sortOrCustom(pl.sort) != "custom", onAdd: add,
                              onEdit: { if pl.tracks.isEmpty { Player.shared.status = "No songs to edit yet" } else { editing = true } },
                              onDetails: { newName = pl.name; renaming = true },
                              onSort: { sortOpen = true },
                              onSelect: { if pl.tracks.isEmpty { Player.shared.status = "No songs to select yet" } else { selecting = true } })) })
                    .darkSheet(isPresented: $sortOpen, title: "Sort by") {
                        let now = OrderLogic.sortOrCustom(pl.sort)
                        return OrderLogic.sorts.map { by in
                            SheetRow(icon: by == now ? "checkmark" : "circle", title: OrderLogic.sortNames[by] ?? by) {
                                lib.update(id) { $0.sort = by == "custom" ? "" : by }
                            }
                        }
                    }
                    .fullScreenCover(isPresented: $editing) { EditPlaylistView(id: id).environmentObject(lib) }
                    .fullScreenCover(isPresented: $selecting) { EditPlaylistView(id: id, selecting: true).environmentObject(lib) }
                    .toolbar {
                        Button { menuOpen = true } label: { Image(systemName: "ellipsis") }.accessibilityLabel("Playlist menu").tint(.white)
                    }
                    // The playlist's menu is a dark sheet from the bottom, like Spotify's (it was Apple's grey pop-up menu)
                    .darkSheet(isPresented: $menuOpen, title: pl.name, subtitle: rowLine(pl, false)) {
                        var rows: [SheetRow] = []
                        if !pl.sourceLink.isEmpty {
                            rows.append(SheetRow(icon: "arrow.clockwise", title: "Check for new songs") { checkForNewSongs(pl) })
                            rows.append(SheetRow(icon: "link", title: "Change source link") { changingSource = true })
                            if lib.sourceUndo?.id == id {
                                rows.append(SheetRow(icon: "arrow.uturn.backward", title: "Undo source link change") {
                                    let said = lib.undoSource()
                                    Player.shared.status = said.isEmpty ? "The old source link is back. The songs that came in stay." : said
                                })
                            }
                        }
                        rows.append(SheetRow(icon: "water.waves", title: "Sort by energy…", enabled: pl.tracks.count >= 3) { flowing = true })
                        rows.append(SheetRow(icon: "pencil", title: "Rename") { newName = pl.name; renaming = true })
                        rows.append(SheetRow(icon: "text.alignleft", title: pl.description.isEmpty ? "Add description" : "Edit description") {
                            newDescription = pl.description; describing = true })
                        rows.append(SheetRow(icon: "photo", title: "Cover picture…") { coverSheet = true })
                        rows.append(SheetRow(icon: "folder", title: "Move to folder") { folderOpen = true })
                        rows.append(SheetRow(icon: "pin", title: pl.pinned ? "Unpin" : "Pin") { lib.update(id) { $0.pinned.toggle() } })
                        rows.append(SheetRow(icon: "square.and.arrow.up", title: "Share with a friend") { Sharing.shared.sharePlaylist(pl) })
                        rows.append(SheetRow(icon: "trash", title: "Delete playlist", red: true) { askDelete = true })
                        return rows
                    }
                    .darkSheet(isPresented: $folderOpen, title: "Move to folder", subtitle: pl.name) {
                        var rows = [SheetRow(icon: "folder.badge.plus", title: "New folder…") { folderName = ""; foldering = true }]
                        for f in Array(Set(lib.playlists.map(\.folder).filter { !$0.isEmpty })).sorted() {
                            rows.append(SheetRow(icon: "folder", title: f, enabled: f != pl.folder, ticked: f == pl.folder) {
                                lib.update(id) { $0.folder = f } })
                        }
                        if !pl.folder.isEmpty {
                            rows.append(SheetRow(icon: "folder.badge.minus", title: "Remove from folder") { lib.update(id) { $0.folder = "" } })
                        }
                        return rows
                    }
                    .alert("Delete this playlist?", isPresented: $askDelete) {
                        Button("Delete", role: .destructive) { lib.delete(id); nav.library = NavigationPath() }
                        Button("Cancel", role: .cancel) {}
                    } message: { Text("“\(pl.name)” will leave Your Library. Your music files stay where they are.") }
                    .onAppear { lib.update(id) { $0.lastPlayed = Date().timeIntervalSince1970 } }
                    .sheet(isPresented: $flowing) { FlowView(playlist: pl).environmentObject(lib).environmentObject(nav) }
                    .sheet(isPresented: $coverSheet) { CoverSheetView(id: id).environmentObject(lib) }
                    .sheet(isPresented: $changingSource) { ChangeSourceView(id: id).environmentObject(lib) }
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

/// Under a playlist's name in Your Library: "Album • artist" for an album saved from a link, else what it is.
func rowLine(_ pl: Playlist, _ showOrigin: Bool) -> String {
    if pl.kind == "album" { return "Album" + (pl.tracks.first.map { " • " + $0.artist } ?? "") }
    return (showOrigin ? originLabel(pl.origin) : "Playlist") + " • " + songCount(pl.tracks.count)
}

/// Playlist ••• → Check for new songs: read the link it was imported from again and add what is new.
@MainActor func checkForNewSongs(_ pl: Playlist) {
    Player.shared.status = "Checking “\(pl.name)” for new songs…"
    Task {
        let before = pl.tracks.count
        guard let r = try? await Bridge.object("import_one", [pl.sourceLink, Library.shared.settings.jamendoId]) else {
            Player.shared.status = "Couldn't check “\(pl.name)”"; return
        }
        guard r["ok"] as? Bool == true, let p = r["playlist"] as? [String: Any] else {
            Player.shared.status = "Couldn't check “\(pl.name)”: " + (r["reason"] as? String ?? ""); return
        }
        let now = Library.shared.addImported(p)
        // nothing is ever dropped by a re-import, so what the playlist grew by is what is new
        // (counting by name missed a second copy of a song you already had)
        let added = max(0, now.tracks.count - before)
        Player.shared.status = added == 0 ? "“\(pl.name)” is up to date" : "“\(pl.name)”: \(added) new song\(added == 1 ? "" : "s") added"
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
    func loadRecs(force: Bool = false) async {
        guard playlist != nil, lib.settings.online, !tracks.isEmpty, force || recsFor != tracks.count else { return }
        recsFor = tracks.count
        let got = (try? await Bridge.tracks("recommend", [Bridge.json(tracks.prefix(500).map(\.dict)), 10])) ?? []
        let shown = lib.settings.explicitOk ? got : got.filter { !$0.explicit }
        // nothing new (offline, nothing left to suggest): keep what is shown so the Refresh button stays
        if !shown.isEmpty || !force { recs = shown }
    }
}
