import SwiftUI

@main
struct SevbifyApp: App {
    @StateObject private var lib = Library.shared
    @StateObject private var player = Player.shared
    @StateObject private var downloads = Downloads.shared
    @StateObject private var nav = Nav()

    init() {
        // Python starts in the background (it takes a moment the first time).
        Task { @MainActor in
            let s = Library.shared.settings
            let version = Bundle.main.object(forInfoDictionaryKey: "SevbifyVersion") as? String ?? ""
            let data = Library.support.path, cache = Library.support.appendingPathComponent("cache").path
            let ok = await Task.detached(priority: .userInitiated) { () -> Bool in
                guard Bridge.start() else { return false }
                return (try? Bridge.callSync("setup", [data, cache, s.online, s.lastfmKey, version])) != nil
            }.value
            Bridge.markReady()
            if ok {
                _ = try? await Bridge.call("set_source", [s.source])
                await Library.shared.scan()
            }
            PairLink.shared.start()          // a paired computer: stay connected while Sevbify runs (same Wi-Fi only)
            Smoke.runIfAsked()
            if ok && !Smoke.args.contains("-SEVSmoke") { await AppUpdates.shared.check() }
        }
        let tab = UITabBarAppearance()
        tab.configureWithOpaqueBackground()
        tab.backgroundColor = UIColor(white: 0.04, alpha: 0.97)
        UITabBar.appearance().standardAppearance = tab
        UITabBar.appearance().scrollEdgeAppearance = tab
    }

    var body: some Scene {
        WindowGroup {
            RootView()
                .environmentObject(lib).environmentObject(player).environmentObject(downloads).environmentObject(nav)
                .preferredColorScheme(.dark)
                .tint(C.green)
                .modifier(UpdateAlert())
                .modifier(ImportReviewSheet())
                .modifier(CarPlayAlert())
                .modifier(PairDialogs())
        }
    }
}

/// Which tab is open and the pages opened in each (like Spotify: Home, Search, Your Library).
@MainActor
final class Nav: ObservableObject {
    enum Tab: Hashable { case home, search, library }
    @Published var tab: Tab = .home
    @Published var home = NavigationPath()
    @Published var search = NavigationPath()
    @Published var library = NavigationPath()
    @Published var nowPlaying = false
    @Published var drawer = false                     // Spotify's profile menu, sliding in from the left
    static weak var current: Nav?
    init() { Nav.current = self }

    func go(_ r: Route) {
        nowPlaying = false
        switch tab {
        case .home: home.append(r)
        case .search: search.append(r)
        case .library: library.append(r)
        }
    }
}

struct RootView: View {
    @EnvironmentObject var nav: Nav
    @EnvironmentObject var player: Player
    @EnvironmentObject var lib: Library
    @ObservedObject private var tour = Tour.shared
    @ObservedObject private var engineFix = EngineFix.shared

    @GestureState private var drag: CGFloat = 0

    var body: some View {
        GeometryReader { geo in
            let w = geo.size.width * 0.82
            let shift = min(w, max(0, (nav.drawer ? w : 0) + drag))
            ZStack(alignment: .leading) {
                if shift > 0 { ProfileMenu().frame(width: w).offset(x: -(w - shift) * 0.35) }
                tabs
                    .offset(x: shift)
                    .overlay {
                        if shift > 0 {
                            Color.black.opacity(0.45 * shift / w).offset(x: shift)
                                .onTapGesture { withAnimation(.easeOut(duration: 0.25)) { nav.drawer = false } }
                        }
                    }
                    .gesture(DragGesture(minimumDistance: 15)
                        .updating($drag) { v, s, _ in
                            // Open: a swipe from the left edge; close: a swipe left anywhere while it's open.
                            if nav.drawer { s = min(0, v.translation.width) }
                            else if v.startLocation.x < 24 && atRoot { s = max(0, v.translation.width) }
                        }
                        .onEnded { v in
                            withAnimation(.easeOut(duration: 0.25)) {
                                if nav.drawer { if v.translation.width < -w * 0.3 { nav.drawer = false } }
                                else if v.startLocation.x < 24 && atRoot && v.translation.width > w * 0.3 { nav.drawer = true }
                            }
                        })
            }
            .animation(.easeOut(duration: 0.25), value: nav.drawer)
        }
    }

    /// Only on a tab's first page: on other pages the left edge is iOS's swipe back.
    private var atRoot: Bool {
        switch nav.tab {
        case .home: return nav.home.isEmpty
        case .search: return nav.search.isEmpty
        case .library: return nav.library.isEmpty
        }
    }

    private var tabs: some View {
        TabView(selection: $nav.tab) {
            NavigationStack(path: $nav.home) { HomeView().destinations() }
                .withMiniPlayer().tint(C.green).solidTabBar()
                .tabItem { Label("Home", systemImage: "house.fill") }.tag(Nav.Tab.home)
            NavigationStack(path: $nav.search) { SearchView().destinations() }
                .withMiniPlayer().tint(C.green).solidTabBar()
                .tabItem { Label("Search", systemImage: "magnifyingglass") }.tag(Nav.Tab.search)
            NavigationStack(path: $nav.library) { LibraryView().destinations() }
                .withMiniPlayer().tint(C.green).solidTabBar()
                .tabItem { Label("Your Library", systemImage: "books.vertical.fill") }.tag(Nav.Tab.library)
        }
        .tint(.white)          // the chosen tab is white like Spotify's; the pages inside keep the green tint
        .fullScreenCover(isPresented: $nav.nowPlaying) { NowPlayingView() }
        // Messages sit just above the mini player, like Spotify's (they used to drop in from the top)
        .overlay(alignment: .bottom) { Toast().padding(.bottom, 126).allowsHitTesting(false) }
        .sheet(isPresented: Binding(get: { !lib.settings.noticeAccepted }, set: { _ in })) { FirstRunNotice() }
        // YouTube / SoundCloud stopped working: what Sevbify found when it checked for a fix.
        .alert(engineFix.result?["title"] as? String ?? "", isPresented: $engineFix.showing) {
            if engineFix.result?["offer"] as? Bool == true {
                Button("Download fix") { engineFix.download() }
                Button("Not now", role: .cancel) { engineFix.result = nil }
            } else {
                Button("OK", role: .cancel) { engineFix.result = nil }
            }
        } message: {
            Text(((engineFix.result?["text"] as? String) ?? "")
                 .replacingOccurrences(of: "Restart Sevbify to use it.",
                                       with: "Close Sevbify (swipe it away) and open it again to use it."))
        }
        .fullScreenCover(isPresented: Binding(get: { tour.open && lib.settings.noticeAccepted && !nav.nowPlaying },
                                              set: { if !$0 { tour.open = false } })) { FeatureTourView() }
        .onChange(of: lib.settings.noticeAccepted) { ok in
            if ok { DispatchQueue.main.asyncAfter(deadline: .now() + 0.8) { Task { @MainActor in Tour.shared.showOnFirstStart() } } }
        }
        .onAppear {
            if lib.settings.noticeAccepted { DispatchQueue.main.asyncAfter(deadline: .now() + 1.2) { Task { @MainActor in Tour.shared.showOnFirstStart() } } }
        }
    }
}

/// The profile menu (Sevbify has no account): your profile file, recently played, downloads, settings.
struct ProfileMenu: View {
    @EnvironmentObject var nav: Nav
    @EnvironmentObject var lib: Library
    @State private var wrapped = false

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 12) {
                Image("Logo").resizable().frame(width: 44, height: 44).clipShape(Circle())
                VStack(alignment: .leading) {
                    Text("Sevbify").font(.title3.bold())
                    Text("Your Sevbify profile").font(.caption).foregroundColor(C.dim)
                }
            }.padding(16).contentShape(Rectangle()).onTapGesture { open(.settings) }
            Divider().background(C.card)
            item("bell", "New for you") {
                Task {
                    let items = (try? await Bridge.call("whats_new", ["[]", Listens.json()])) as? [[String: Any]] ?? []
                    let tracks = items.compactMap { ($0["track"] as? [String: Any]).map(Track.init(dict:)) }
                    if tracks.isEmpty { Player.shared.status = "Nothing new in the last two weeks" }
                    else { open(.songs("New for you", tracks)) }
                }
            }
            item("sparkles", "What's new in Sevbify") {
                nav.drawer = false
                if let u = URL(string: "https://github.com/Obamna1234/Sevbify/releases") { UIApplication.shared.open(u) }
            }
            item("clock.arrow.circlepath", "Recently played") { open(.songs("Recently played", Array(lib.recent))) }
            item("arrow.down.circle", "Downloads") { open(.downloads) }
            item("chart.bar", "Your Wrapped") { wrapped = true }
            item("gearshape", "Settings and privacy") { open(.settings) }
            Spacer()
        }
        .fullScreenCover(isPresented: $wrapped) { WrappedView() }
        .frame(maxHeight: .infinity, alignment: .top)
        .background(C.elevated.ignoresSafeArea())
        .foregroundColor(C.text)
    }

    private func open(_ r: Route) { nav.drawer = false; nav.go(r) }

    private func item(_ icon: String, _ label: LocalizedStringKey, _ action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 16) {
                Image(systemName: icon).frame(width: 24)
                Text(label)
                Spacer()
            }.padding(.horizontal, 16).padding(.vertical, 14).contentShape(Rectangle())
        }.buttonStyle(.plain)
    }
}

extension View {
    /// A solid near-black bottom bar: the page must not show through behind the tab names.
    func solidTabBar() -> some View {
        toolbarBackground(Color(white: 0.04), for: .tabBar).toolbarBackground(.visible, for: .tabBar)
    }

    func withMiniPlayer() -> some View {
        safeAreaInset(edge: .bottom, spacing: 0) { VStack(spacing: 0) { EnergySortBar(); WelcomeCard(); LibraryPickBar(); ImportBar(); MiniPlayer() } }
    }

    func destinations() -> some View {
        navigationDestination(for: Route.self) { r in
            Group {
                switch r {
                case .playlist(let id): PlaylistPage(id: id)
                case .yourSongs: YourSongsPage()
                case .artist(let name): ArtistPage(name: name)
                case .album(let a): AlbumPage(album: a)
                case .genre(let id, let name): GenrePage(id: id, name: name)
                case .songs(let title, let tracks): SongsPage(title: title, subtitle: "", cover: tracks.first?.art ?? "", tracks: tracks, source: title)
                case .radio(let title, let tracks): SongsPage(title: title, subtitle: radioSubtitle(tracks), cover: tracks.first?.art ?? "",
                                                              tracks: tracks, source: title, kind: "Radio")
                case .settings: SettingsView()
                case .importLink: ImportView()
                case .importKind(let kind): ImportView(kind: kind)
                case .importProgress: ImportProgressView()
                case .downloads: DownloadsPage()
                case .podcasts: PodcastsPage()
                case .show(let s): ShowPage(show: s)
                }
            }
            .background(C.bg.ignoresSafeArea())
        }
        .background(C.bg.ignoresSafeArea())
    }
}

/// The bar above the tabs: what's playing, play/pause; tap it for Now Playing.
struct MiniPlayer: View {
    @EnvironmentObject var player: Player
    @EnvironmentObject var nav: Nav
    @EnvironmentObject var lib: Library
    @State private var savedIn: Track?
    var body: some View {
        if let t = player.current {
            VStack(spacing: 0) {
                HStack(spacing: 10) {
                    Cover(url: t.art, size: 40)
                    VStack(alignment: .leading, spacing: 2) {
                        Text(t.title).font(.subheadline.weight(.semibold)).lineLimit(1)
                        Text(player.isPreview ? "Preview • \(t.artist)" : t.artist).font(.caption).foregroundColor(C.dim).lineLimit(1)
                    }
                    Spacer()
                    if !t.isItem {
                        let liked = SaveButton.isSaved(t)
                        Button { if SaveButton.tap(t) { savedIn = t } } label: {
                            Image(systemName: liked ? "checkmark.circle.fill" : "plus.circle").font(.title3)
                                .foregroundColor(liked ? C.green : .white).frame(width: 40, height: 40)
                        }.buttonStyle(.plain).accessibilityLabel(liked ? "Saved in…" : "Add to Liked Songs")
                    }
                    if player.loading { ProgressView().frame(width: 40, height: 40) }
                    else {
                        Button { player.toggle() } label: {
                            Image(systemName: player.isPlaying ? "pause.fill" : "play.fill").font(.title3).frame(width: 40, height: 40)
                        }.buttonStyle(.plain).accessibilityLabel(player.isPlaying ? "Pause" : "Play")
                    }
                }
                .padding(.horizontal, 8).padding(.vertical, 6)
                ProgressView(value: player.duration > 0 ? min(1, player.position / player.duration) : 0)
                    .tint(.white).scaleEffect(x: 1, y: 0.5).padding(.horizontal, 8)
            }
            .background(RoundedRectangle(cornerRadius: 8).fill(Color(red: 0.2, green: 0.17, blue: 0.2)))
            .padding(.horizontal, 8).padding(.bottom, 4)
            .contentShape(Rectangle())
            .onTapGesture { nav.nowPlaying = true }
            .sheet(item: $savedIn) { SavedInView(track: $0).environmentObject(lib) }
        }
    }
}

/// Short messages ("Added to queue", errors) that fade away.
struct Toast: View {
    @EnvironmentObject var player: Player
    @State private var shown = ""
    var body: some View {
        Group {
            if !shown.isEmpty {
                Text(shown).font(.subheadline).padding(.horizontal, 14).padding(.vertical, 10)
                    .background(Capsule().fill(Color.white)).foregroundColor(.black).padding(.horizontal, 16)
                    .multilineTextAlignment(.center)
                    .transition(.move(edge: .bottom).combined(with: .opacity))
            }
        }
        .onChange(of: player.status) { s in
            guard !s.isEmpty else { return }
            withAnimation { shown = s }
            let now = s
            DispatchQueue.main.asyncAfter(deadline: .now() + 3) {
                if shown == now { withAnimation { shown = "" }; if player.status == now { player.status = "" } }
            }
        }
    }
}

/// Shown once: what Sevbify does online, and that nothing about you is collected.
struct FirstRunNotice: View {
    @EnvironmentObject var lib: Library
    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 16) {
                Image("Logo").resizable().scaledToFit().frame(width: 72, height: 72).cornerRadius(16)
                Text("Welcome to Sevbify").font(.largeTitle.bold())
                Text("Your music, Spotify-style. No account, no ads, no tracking, nothing sold.")
                Text("Online, Sevbify only contacts what each feature needs: Deezer (search, radio, genres), Wikipedia (artist info), DuckDuckGo (only a finished search whose results look wrong, for “Did you mean”), Apple (podcast directory), the podcasts' own feeds, the Internet Archive (audiobooks), Bandcamp and YouTube (full songs and downloads), Spotify, Apple Music or Deezer only when you import a link, LRCLIB for lyrics, song.link when you share, and GitHub for updates. You can turn online features off in Settings.")
                    .foregroundColor(C.dim)
                Text("Your own songs: put them in Files ▸ On My iPhone ▸ Sevbify, or add a folder in Your Library. Sevbify only looks in folders you choose.")
                    .foregroundColor(C.dim)
                Text("Only download music you have the right to download.").foregroundColor(C.dim)
                Button { lib.settings.noticeAccepted = true } label: {
                    Text("Got it").bold().frame(maxWidth: .infinity).padding().background(C.green).foregroundColor(.black).cornerRadius(24)
                }.padding(.top, 8)
            }.padding(24)
        }
        .background(C.bg.ignoresSafeArea())
        .interactiveDismissDisabled()
    }
}


/// Like Spotify: "With Turboslash, Isidor, Nightstop and more"
func radioSubtitle(_ tracks: [Track]) -> String {
    let seed = tracks.first?.artist ?? ""
    var seen: [String] = []
    for t in tracks where !t.artist.isEmpty && t.artist != seed && !seen.contains(t.artist) {
        seen.append(t.artist)
        if seen.count == 3 { break }
    }
    return seen.isEmpty ? "" : "With \(seen.joined(separator: ", ")) and more"
}
