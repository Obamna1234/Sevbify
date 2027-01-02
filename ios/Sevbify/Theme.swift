import SwiftUI
import UIKit

/// Spotify-like dark look, same colours as the other Sevbify apps.
enum C {
    static let bg = Color(red: 0.07, green: 0.07, blue: 0.07)
    static let card = Color(red: 0.16, green: 0.16, blue: 0.16)
    static let elevated = Color(red: 0.11, green: 0.11, blue: 0.11)
    static let green = Color(red: 0.12, green: 0.84, blue: 0.38)
    static let text = Color.white
    static let dim = Color(white: 0.70)
}

/// Is this row the song that is playing? (See TrackRow.)
func isPlayingRow(_ current: Track?, _ context: [Track], _ row: Track) -> Bool {
    guard let cur = current, !context.isEmpty, cur.matchKey == row.matchKey else { return false }
    return cur.uid == row.uid || !context.contains(where: { $0.uid == row.uid })
}

/// Where a list or page goes when tapped.
enum Route: Hashable {
    case playlist(String)
    case yourSongs
    case artist(String)
    case album(AlbumRef)
    case genre(Int, String)
    case songs(String, [Track])
    case radio(String, [Track])
    case settings
    case importLink
    case importKind(String)        // profile / playlist / album / song / files
    case importProgress            // a profile import: progress, then the summary
    case downloads
    case podcasts
    case show(ShowRef)
}

struct AlbumRef: Hashable {
    var id: String
    var title: String
    var artist: String
    var cover: String
    init(_ d: [String: Any]) {
        id = "\(d["id"] ?? "")"; title = d["title"] as? String ?? ""
        artist = (d["artist"] as? [String: Any])?["name"] as? String ?? ""
        cover = d["cover_xl"] as? String ?? d["cover_big"] as? String ?? d["cover_medium"] as? String ?? ""
    }
    var dict: [String: Any] {
        ["id": Int(id) ?? id, "title": title, "artist": ["name": artist], "cover_xl": cover]
    }
}

/// A picture's address, made safe: https (an http link is asked for over https), or a file on this phone.
/// Anything else (other kinds of links) shows the placeholder.
func safeImageURL(_ s: String) -> URL? {
    if s.hasPrefix("https://") { return URL(string: s) }
    if s.hasPrefix("http://") { return URL(string: "https://" + s.dropFirst(7)) }
    if s.hasPrefix("file://") { return URL(string: s) }
    if s.hasPrefix("/") { return URL(fileURLWithPath: s) }
    return nil
}

/// Pictures from the web, fetched so that a link (from a podcast feed, an imported file) can only lead to the open
/// internet: the link itself is checked, and so is every address it is passed on to (PictureLogic). A link to a device
/// at home (a router, a printer) is not asked for, not at first and not after a redirect.
final class GuardedPictures: NSObject, URLSessionTaskDelegate {
    static let shared = GuardedPictures()
    private static let memory: NSCache<NSURL, UIImage> = {
        let c = NSCache<NSURL, UIImage>()
        c.totalCostLimit = 64 * 1024 * 1024
        return c
    }()
    /// The session every web picture goes through (with the system's own on-disk cache, as before).
    lazy var session: URLSession = {
        let config = URLSessionConfiguration.default
        config.requestCachePolicy = .useProtocolCachePolicy
        config.timeoutIntervalForRequest = 30
        return URLSession(configuration: config, delegate: self, delegateQueue: nil)
    }()

    func urlSession(_ session: URLSession, task: URLSessionTask, willPerformHTTPRedirection response: HTTPURLResponse,
                    newRequest request: URLRequest, completionHandler: @escaping (URLRequest?) -> Void) {
        if let next = request.url, PictureLogic.isOutsideLink(next) { completionHandler(request) }
        else { completionHandler(nil) }                       // passed on to somewhere it may not go: stop here
    }

    static func cached(_ url: URL) -> UIImage? { memory.object(forKey: url as NSURL) }

    /// The picture's bytes, or nil (not an outside link, passed on somewhere it may not go, no answer, too big).
    static func data(_ url: URL, limit: Int = 8_000_000) async -> Data? {
        guard PictureLogic.isOutsideLink(url) else { return nil }
        guard let (data, response) = await fetch(URLRequest(url: url), limit: limit) else { return nil }
        guard let http = response as? HTTPURLResponse, (200..<300).contains(http.statusCode) else { return nil }
        return data
    }

    /// A request through the guarded session that stops as soon as the answer is bigger than `limit`.
    static func fetch(_ request: URLRequest, limit: Int) async -> (Data, URLResponse)? {
        guard let (stream, response) = try? await shared.session.bytes(for: request) else { return nil }
        let expected = response.expectedContentLength
        if expected > Int64(limit) { stream.task.cancel(); return nil }
        var data = Data()
        data.reserveCapacity(Int(max(0, expected)))
        do {
            for try await byte in stream {
                data.append(byte)
                if data.count > limit { stream.task.cancel(); return nil }
            }
        } catch { return nil }
        return (data, response)
    }

    static func image(_ url: URL) async -> UIImage? {
        if let hit = cached(url) { return hit }
        guard let data = await data(url), let img = UIImage(data: data) else { return nil }
        memory.setObject(img, forKey: url as NSURL, cost: Int(img.size.width * img.size.height * img.scale * img.scale * 4))
        return img
    }
}

/// A cover from the web (through GuardedPictures), with the placeholder until it is there.
struct RemoteCover<Placeholder: View>: View {
    let url: URL
    @ViewBuilder var placeholder: () -> Placeholder
    @State private var image: UIImage?

    var body: some View {
        Group {
            if let img = image ?? GuardedPictures.cached(url) { Image(uiImage: img).resizable().scaledToFill() }
            else { placeholder() }
        }
        .task(id: url) {
            if let hit = GuardedPictures.cached(url) { image = hit; return }
            if let img = await GuardedPictures.image(url), !Task.isCancelled {
                withAnimation(.easeIn(duration: 0.15)) { image = img }
            }
        }
    }
}

/// Only Sevbify's own release pages are opened from an update message.
func isSevbifyPage(_ s: String) -> Bool { s.hasPrefix("https://github.com/Obamna1234/Sevbify/") }

struct Cover: View {
    let url: String
    var size: CGFloat
    var corner: CGFloat = 4
    var body: some View {
        Group {
            if let u = safeImageURL(url), !url.isEmpty, u.isFileURL {
                // A cover on this iPhone (your song's own picture): read straight away. AsyncImage could give up on
                // these on Home's sliding rows and leave a grey note.
                if let img = LocalCovers.image(u) { Image(uiImage: img).resizable().scaledToFill() } else { placeholder }
            } else if let u = safeImageURL(url), !url.isEmpty {
                // (Not AsyncImage: it follows wherever a link passes it on, unchecked. See GuardedPictures.)
                RemoteCover(url: u) { placeholder }
                    .id(url)
            } else { placeholder }
        }
        .frame(width: size, height: size)
        .clipShape(RoundedRectangle(cornerRadius: corner))
    }
    private var placeholder: some View {
        ZStack { C.card; Image(systemName: "music.note").font(.system(size: size * 0.35)).foregroundColor(C.dim) }
    }
}

/// Colours for Settings ▸ "Show where playlists came from" (same as Windows and Android).
func originColour(_ origin: String) -> Color {
    switch origin {
    case "file": return Color(red: 0.31, green: 0.61, blue: 0.96)          // imported from a file: blue
    case "spotify", "link": return C.green                                 // Spotify link: green
    case "apple": return .white                                            // Apple Music link: white
    case "deezer": return Color(red: 0.64, green: 0.22, blue: 1.0)         // Deezer link: purple
    case "soundcloud": return Color(red: 1.0, green: 0.333, blue: 0.0)    // SoundCloud link: orange
    case "jamendo": return Color(red: 1.0, green: 0.31, blue: 0.64)        // Jamendo link: pink
    default: return Color(white: 0.54)                                     // made in Sevbify: grey
    }
}

/// What the colour means, written under the playlist's name (the same words as the Settings key).
func originLabel(_ origin: String) -> String {
    switch origin {
    case "file": return "Imported from a file"
    case "spotify": return "From a Spotify link"
    case "link": return "From Spotify song links"
    case "apple": return "From an Apple Music link"
    case "deezer": return "From a Deezer link"
    case "soundcloud": return "From a SoundCloud link"
    case "jamendo": return "From a Jamendo link"
    case "youtube": return "From a YouTube link"
    case "bandcamp": return "From a Bandcamp link"
    default: return "Made in Sevbify"
    }
}

struct PlaylistCover: View {
    let playlist: Playlist
    var size: CGFloat
    @EnvironmentObject var lib: Library
    var body: some View {
        let _ = lib.localSongs.count                 // drawn again when the song scan finds your copies' covers
        let covers = playlist.covers
        ZStack {
            if covers.count == 4 {
                VStack(spacing: 0) {
                    HStack(spacing: 0) { Cover(url: covers[0], size: size / 2, corner: 0); Cover(url: covers[1], size: size / 2, corner: 0) }
                    HStack(spacing: 0) { Cover(url: covers[2], size: size / 2, corner: 0); Cover(url: covers[3], size: size / 2, corner: 0) }
                }
            } else {
                Cover(url: covers.first ?? "", size: size, corner: 0)
            }
        }
        .frame(width: size, height: size)
        .clipShape(RoundedRectangle(cornerRadius: 4))
        .overlay {
            if lib.settings.showPlaylistOrigin {
                RoundedRectangle(cornerRadius: 4).strokeBorder(originColour(playlist.origin), lineWidth: size >= 100 ? 5 : 3)
            }
        }
    }
}

struct SectionTitle: View {
    let text: String
    init(_ t: String) { text = t }
    var body: some View {
        Text(text).font(.title2.bold()).foregroundColor(C.text).frame(maxWidth: .infinity, alignment: .leading)
            .padding(.horizontal, 16).padding(.top, 20).padding(.bottom, 8)
    }
}

/// One song in a list: cover, title, artist, a green ⬇ when it's on this iPhone, and the ••• menu.
struct TrackRow: View {
    let track: Track
    var showCover = true
    var playlistId: String? = nil
    var onTap: () -> Void
    @EnvironmentObject var player: Player
    @EnvironmentObject var lib: Library
    @EnvironmentObject var downloads: Downloads
    @State private var menu = false

    var body: some View {
        // The row that is playing: this very entry. A second copy of the song in the same list (the same title from
        // another album, or the song added twice) is not lit; a copy in another list is, like Spotify.
        let playing = isPlayingRow(player.current, player.context, track)
        HStack(spacing: 12) {
            if showCover { Cover(url: track.art, size: 48) }
            VStack(alignment: .leading, spacing: 3) {
                Text(track.title).lineLimit(1).foregroundColor(playing ? C.green : C.text)
                HStack(spacing: 4) {
                    if lib.isDownloaded(track) {
                        Image(systemName: "arrow.down.circle.fill").font(.caption2).foregroundColor(C.green)
                    } else if let st = downloads.state(of: track), st == "Downloading" || st == "Waiting" {
                        ProgressView().scaleEffect(0.5).frame(width: 12, height: 12)
                    }
                    if track.explicit {
                        Text("E").font(.system(size: 9, weight: .bold)).foregroundColor(.black)
                            .padding(.horizontal, 3).background(C.dim).cornerRadius(2)
                    }
                    Text(track.artist).font(.subheadline).foregroundColor(C.dim).lineLimit(1)
                }
            }
            Spacer(minLength: 0)
            Button { menu = true } label: {
                Image(systemName: "ellipsis").foregroundColor(C.dim).frame(width: 36, height: 36)
            }.buttonStyle(.plain).accessibilityLabel("More")
        }
        .padding(.horizontal, 16).padding(.vertical, 6)
        .contentShape(Rectangle())
        .onTapGesture(perform: onTap)
        .sheet(isPresented: $menu) { TrackMenu(track: track, playlistId: playlistId).presentationDetents([.medium, .large]) }
    }
}

/// Spotify's song menu (bottom sheet).
struct TrackMenu: View {
    let track: Track
    var playlistId: String? = nil
    @EnvironmentObject var player: Player
    @EnvironmentObject var lib: Library
    @EnvironmentObject var nav: Nav
    @Environment(\.dismiss) var dismiss
    @State private var choosing = false
    @State private var previewing = false
    @State private var supporting = false
    @State private var hideNote = false
    @State private var sleeping = false
    @State private var credits: [[String: Any]]? = nil
    @State private var showCredits = false

    /** Hide, then (the first time) say where to undo it. */
    private func hide(_ action: () -> Void) {
        action()
        if Hidden.shared.noteSeen { player.status = "Hidden · undo in Settings → Hidden songs and artists"; dismiss() }
        else { hideNote = true }
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            HStack(spacing: 12) {
                Cover(url: track.art, size: 56)
                VStack(alignment: .leading) {
                    Text(track.title).font(.headline).lineLimit(1)
                    Text(track.artist).font(.subheadline).foregroundColor(C.dim).lineLimit(1)
                }
            }.padding(16)
            Divider().background(C.card)
            ScrollView {
                VStack(alignment: .leading, spacing: 0) {
                    item("plus.circle", "Add to playlist") { choosing = true }
                    if !track.isItem && !track.artist.isEmpty && track.artist != "Unknown Artist" {
                        item("person.2", "View credits") {
                            showCredits = true
                            Task { credits = (try? await Bridge.list("credits", [track.artist, track.title])) ?? [] }
                        }
                    }
                    if !track.isItem {
                        let liked = lib.isLiked(track)
                        item(liked ? "checkmark.circle.fill" : "heart", liked ? "Remove from Liked Songs" : "Add to Liked Songs") {
                            lib.toggleLike(track); dismiss()
                        }
                    }
                    item("text.line.first.and.arrowtriangle.forward", "Play next") { player.playNext(track); dismiss() }
                    item("text.append", "Add to queue") { player.addToQueue(track); dismiss() }
                    if !lib.isDownloaded(track) && !track.isItem {
                        item("arrow.down.circle", "Download") { Downloads.shared.download([track]); dismiss() }
                    }
                    if let pid = playlistId {
                        item("minus.circle", "Remove from this playlist") {
                            lib.update(pid) { $0.tracks.removeAll { $0.uid == track.uid } }; dismiss()
                        }
                    }
                    if !track.isItem {
                        item("dot.radiowaves.left.and.right", "Go to song radio") { player.startRadio(track); dismiss() }
                        item("play.circle", "Preview (30 s)") { previewing = true }
                        item("person", "Go to artist") { dismiss(); nav.go(.artist(track.artist)) }
                        item("square.and.arrow.up", "Share") {
                            // this menu has to be gone first: a sheet opened on top of one that is closing
                            // closes with it, and nothing was shown
                            let song = track
                            dismiss()
                            DispatchQueue.main.asyncAfter(deadline: .now() + 0.45) { Share.song(song) }
                        }
                        if player.current?.matchKey == track.matchKey {
                            item("moon.zzz", player.sleepAt != nil || player.sleepAtEnd ? "Sleep timer (on)" : "Sleep timer") { sleeping = true }
                            if track.isItem {
                                item("gauge.with.dots.needle.33percent", "Speed: \(String(format: "%g", player.speed))×") {
                                    let steps: [Float] = [0.8, 1, 1.2, 1.5, 1.75, 2]
                                    player.setSpeed(steps[((steps.firstIndex(of: player.speed) ?? 0) + 1) % steps.count])
                                }
                            }
                        }
                        if !track.isItem && !track.artist.isEmpty && track.artist != "Unknown Artist" {
                            item("heart", "Support the artist") { supporting = true }
                        }
                        if PairLink.shared.connected && !track.isItem {
                            item("text.badge.plus", "Add to \(PairLink.shared.computer?.name ?? "computer")'s queue") {
                                PairLink.shared.addToComputerQueue(track); dismiss()
                            }
                        }
                        if PairLink.shared.connected && track.isLocal {
                            item("desktopcomputer", "Send to \(PairLink.shared.computer?.name ?? "computer")") {
                                PairLink.shared.send([track]); dismiss()
                            }
                        }
                        let h = Hidden.shared
                        if h.songHidden(track) {
                            item("eye", "Show this song again") { h.set("song", artist: track.artist, title: track.title, on: false); dismiss() }
                        } else {
                            item("eye.slash", "Hide song") { hide { h.set("song", artist: track.artist, title: track.title, on: true) } }
                        }
                        if !track.artist.isEmpty && track.artist != "Unknown Artist" {
                            if h.artistHidden(track.artist) {
                                item("person.crop.circle.badge.checkmark", "Play \(track.artist) again") {
                                    h.set("artist", artist: track.artist, on: false); dismiss()
                                }
                            } else {
                                item("person.crop.circle.badge.xmark", "Don't play this artist") {
                                    hide { h.set("artist", artist: track.artist, on: true) }
                                }
                            }
                        }
                    }
                }
            }
        }
        .background(C.elevated.ignoresSafeArea())
        .foregroundColor(C.text)
        .sheet(isPresented: $choosing) { AddToPlaylistSheet(tracks: [track]) { dismiss() } }
        .sheet(isPresented: $supporting) { SupportSheet(track: track).presentationDetents([.medium, .large]) }
        .sheet(isPresented: $showCredits) {
            NavigationStack {
                List {
                    Text("\(track.title) · \(track.artist)").font(.caption).foregroundColor(C.dim)
                    if let c = credits {
                        if c.isEmpty { Text("No credits found for this song.") }
                        ForEach(Array(c.prefix(30).enumerated()), id: \.offset) { _, r in
                            VStack(alignment: .leading) {
                                Text(r["name"] as? String ?? "")
                                Text((r["roles"] as? [String] ?? []).joined(separator: ", ")).font(.caption).foregroundColor(C.dim)
                            }
                        }
                    } else { ProgressView() }
                    Text("From MusicBrainz, the open music encyclopedia.").font(.caption2).foregroundColor(C.dim)
                }
                .navigationTitle("Credits").navigationBarTitleDisplayMode(.inline)
                .toolbar { Button("Close") { showCredits = false } }
            }
            .presentationDetents([.medium, .large])
        }
        .confirmationDialog("Sleep timer", isPresented: $sleeping) {
            ForEach([5, 15, 30, 45, 60], id: \.self) { m in Button("\(m) minutes") { player.setSleep(minutes: m); dismiss() } }
            Button("End of this song") { player.setSleep(minutes: -1); dismiss() }
            if player.sleepAt != nil || player.sleepAtEnd { Button("Turn off timer", role: .destructive) { player.setSleep(minutes: nil); dismiss() } }
        }
        .alert("Hidden", isPresented: $hideNote) {
            Button("OK") { dismiss() }
            Button("Don't show this again") { Hidden.shared.noteSeen = true; dismiss() }
        } message: {
            Text("It won't play by itself any more: playlists, albums, radio and mixes skip it. You can still play it by picking it yourself. Changed your mind? Settings → Hidden songs and artists lists everything you've hidden, with a switch to bring each one back.")
        }
        .sheet(isPresented: $previewing) { PreviewView(track: track, onFull: { dismiss() }).environmentObject(lib) }
    }

    private func item(_ icon: String, _ label: String, _ action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 16) {
                Image(systemName: icon).frame(width: 24).foregroundColor(C.dim)
                Text(label)
                Spacer()
            }.padding(.horizontal, 20).padding(.vertical, 14).contentShape(Rectangle())
        }.buttonStyle(.plain)
    }

}

extension Share {
    /// The share sheet for a song, laid out like Spotify's: the song as a card, which link goes out, then Copy link,
    /// Messages, WhatsApp and More (Apple's own share sheet, with everything else on this iPhone).
    static func song(_ t: Track) {
        Task { @MainActor in
            guard let root = UIApplication.shared.connectedScenes.compactMap({ ($0 as? UIWindowScene)?.keyWindow }).first?.rootViewController
            else { return }
            var top = root
            while let p = top.presentedViewController { top = p }
            let host = UIHostingController(rootView: SongShareSheet(track: t))
            host.overrideUserInterfaceStyle = .dark
            if let sheet = host.sheetPresentationController {
                sheet.detents = [.large()]
                sheet.prefersGrabberVisible = true
            }
            top.present(host, animated: true)
        }
    }
}

struct SongShareSheet: View {
    let track: Track
    @Environment(\.dismiss) private var dismiss
    @State private var links: [String: Any]?
    @State private var looked = false
    @State private var kind = "spotify"

    private func link(_ k: String) -> String { (links?[k] as? String) ?? "" }
    private func searchLink(_ k: String) -> String {
        // letters and digits only: "&", "/", "#", "+" or "?" in a name would cut the link short or change it
        let q = "\(track.artist) \(track.title)".addingPercentEncoding(withAllowedCharacters: .alphanumerics) ?? ""
        return k == "spotify" ? "https://open.spotify.com/search/" + q : "https://www.youtube.com/results?search_query=" + q
    }
    private var chosen: String {
        if kind == "songlink" { return link("songlink") }
        let found = link(kind)
        return found.isEmpty ? searchLink(kind) : found
    }
    private var text: String { track.title + (track.artist.isEmpty ? "" : " by " + track.artist) + "\n" + chosen }
    private var note: String {
        if !looked { return "Finding the song's links…" }
        if kind == "songlink" { return "Opens in whichever music app your friend has." }
        return link(kind).isEmpty ? "This song's own page wasn't found; a search link is used." : ""
    }

    var body: some View {
        VStack(spacing: 14) {
            Text("Share").font(.headline).padding(.top, 18)
            VStack(alignment: .leading, spacing: 6) {
                HStack { Spacer(); Cover(url: track.art, size: 200, corner: 6); Spacer() }
                Text(track.title).font(.headline).lineLimit(1).padding(.top, 6)
                Text(track.artist).font(.footnote).foregroundColor(Color(white: 0.85)).lineLimit(1)
                HStack { Spacer(); Text("Sevbify").font(.caption2.weight(.bold)) }
            }
            .padding(16)
            .background(LinearGradient(colors: [Color(white: 0.28), Color(white: 0.1)], startPoint: .top, endPoint: .bottom))
            .clipShape(RoundedRectangle(cornerRadius: 14))
            .padding(.horizontal, 40)
            Picker("Which link", selection: $kind) {
                Text("Spotify link").tag("spotify")
                Text("YouTube link").tag("youtube")
                if !link("songlink").isEmpty { Text("Any-app link").tag("songlink") }
            }.pickerStyle(.segmented).padding(.horizontal, 24)
            Text(note).font(.footnote).foregroundColor(C.dim).frame(minHeight: 18)
            Divider().background(C.card)
            HStack(alignment: .top, spacing: 8) {
                target("doc.on.doc", "Copy link") {
                    UIPasteboard.general.string = chosen
                    Player.shared.status = "Link copied"
                    dismiss()
                }
                target("message", "Messages") { open("sms:&body=") }
                target("phone.bubble.left", "WhatsApp") { open("whatsapp://send?text=") }
                target("ellipsis", "More") {
                    let items: [Any] = [text]
                    dismiss()
                    DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { Share.present(items) }
                }
            }.padding(.horizontal, 12)
            Text("“More” opens Apple's own share sheet. Sevbify never sees your contacts or what you send.")
                .font(.caption).foregroundColor(C.dim).multilineTextAlignment(.center).padding(.horizontal, 24)
            Spacer()
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(C.elevated.ignoresSafeArea())
        .foregroundColor(C.text)
        .task {
            links = try? await Bridge.object("share_links", [track.artist, track.title, track.pageUrl, ""])
            looked = true
        }
    }

    private func target(_ icon: String, _ label: String, _ action: @escaping () -> Void) -> some View {
        Button(action: action) {
            VStack(spacing: 6) {
                Image(systemName: icon).font(.title3).frame(width: 54, height: 54).background(Circle().fill(C.card))
                Text(label).font(.caption).multilineTextAlignment(.center)
            }.frame(maxWidth: .infinity)
        }.buttonStyle(.plain)
    }

    /// Another app, with the song's line and link filled in; if this iPhone doesn't have that app, Apple's share
    /// sheet opens instead.
    private func open(_ start: String) {
        let items: [Any] = [text]
        let body = text.addingPercentEncoding(withAllowedCharacters: .alphanumerics) ?? ""
        dismiss()
        guard let url = URL(string: start + body) else { return }
        UIApplication.shared.open(url, options: [:]) { ok in
            if !ok { DispatchQueue.main.asyncAfter(deadline: .now() + 0.4) { Share.present(items) } }
        }
    }
}

enum Share {
    @MainActor static func present(_ items: [Any]) {
        guard let root = UIApplication.shared.connectedScenes.compactMap({ ($0 as? UIWindowScene)?.keyWindow }).first?.rootViewController
        else { return }
        var top = root
        while let p = top.presentedViewController { top = p }
        let vc = UIActivityViewController(activityItems: items, applicationActivities: nil)
        vc.popoverPresentationController?.sourceView = top.view
        top.present(vc, animated: true)
    }
}

struct AddToPlaylistSheet: View {
    let tracks: [Track]
    var done: () -> Void = {}
    @EnvironmentObject var lib: Library
    @EnvironmentObject var player: Player
    @Environment(\.dismiss) var dismiss
    var body: some View {
        NavigationStack {
            List {
                Button {
                    let pl = lib.newPlaylist(tracks: tracks)
                    player.status = "Added to \(pl.name)"; dismiss(); done()
                } label: { Label("New playlist", systemImage: "plus") }
                ForEach(lib.playlists) { pl in
                    Button {
                        lib.add(tracks, to: pl.id); player.status = "Added to \(pl.name)"; dismiss(); done()
                    } label: {
                        HStack { PlaylistCover(playlist: pl, size: 44); Text(pl.name).foregroundColor(C.text) }
                    }
                }
            }
            .scrollContentBackground(.hidden).background(C.elevated)
            .navigationTitle("Add to playlist").navigationBarTitleDisplayMode(.inline)
            .toolbar { ToolbarItem(placement: .cancellationAction) { Button("Cancel") { dismiss() } } }
        }
    }
}

/// "1 song", "8 songs".
func songCount(_ n: Int) -> String { n == 1 ? "1 song" : "\(n) songs" }

/// Covers stored on this iPhone, read once and kept (a few hundred small pictures at most).
enum LocalCovers {
    private static let cache = NSCache<NSURL, UIImage>()
    static func image(_ u: URL) -> UIImage? {
        if let hit = cache.object(forKey: u as NSURL) { return hit }
        guard let img = UIImage(contentsOfFile: u.path) else { return nil }
        cache.setObject(img, forKey: u as NSURL)
        return img
    }
}
