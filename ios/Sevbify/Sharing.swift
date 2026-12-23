import SwiftUI

/// Collaborative playlists and Blend on iPhone, like the PC and Android (core/share_playlist.py): a playlist or your
/// taste goes into a sevbify:// link you send however you like. Nothing is uploaded anywhere. Opening a link fills in
/// Import a playlist, so you see what it is before anything is added.
@MainActor
final class Sharing: ObservableObject {
    static let shared = Sharing()
    @Published var pending = ""                // a link opened from another app, waiting in Import a playlist

    func open(_ url: URL) {
        guard url.scheme == "sevbify", url.host == "playlist" || url.host == "taste" else { return }
        pending = String(url.absoluteString.prefix(400_000))
        Nav.current?.tab = .library
        Nav.current?.library.append(Route.importLink)
    }

    func sharePlaylist(_ pl: Playlist) {
        Task {
            let tracks = pl.tracks.map(\.dict)
            guard let data = try? JSONSerialization.data(withJSONObject: tracks),
                  let link = try? await Bridge.call("share_link", [pl.name, String(decoding: data, as: UTF8.self)]) as? String
            else { Player.shared.status = "Couldn't make the link"; return }
            Share.present(["Here's my playlist “\(pl.name)” for Sevbify (paste it in Import a playlist):\n\(link)"])
        }
    }

    func shareTaste() {
        Task {
            guard let link = try? await Bridge.call("taste_link", [Listens.json()]) as? String else {
                Player.shared.status = "Couldn't make the link"; return
            }
            Share.present(["Let's make a Blend in Sevbify (paste this in Import a playlist, then send me yours):\n\(link)"])
        }
    }
}

/// What you've played on this iPhone ([artist, title, time]), kept here only: for Blend. Last 5000; not while a
/// private session is on.
enum Listens {
    private static let key = "sevbify.listens"
    static func record(_ t: Track) {
        guard !t.isItem else { return }
        var rows = all()
        rows.append([String(t.artist.prefix(200)), String(t.title.prefix(300)), Int(Date().timeIntervalSince1970)])
        if rows.count > 5000 { rows.removeFirst(rows.count - 5000) }
        if let data = try? JSONSerialization.data(withJSONObject: rows) { UserDefaults.standard.set(data, forKey: key) }
    }
    static func all() -> [[Any]] {
        guard let data = UserDefaults.standard.data(forKey: key),
              let rows = try? JSONSerialization.jsonObject(with: data) as? [[Any]] else { return [] }
        return rows
    }
    static func json() -> String {
        (try? JSONSerialization.data(withJSONObject: all())).map { String(decoding: $0, as: UTF8.self) } ?? "[]"
    }
}

/// Your Wrapped as a story, like Spotify's: full-screen cards one after another, each in its own bold colour, with
/// progress bars along the top. Tap the right side for the next card, the left to go back; each moves on by itself.
/// The cards come from core/wrapped.py (the same as on the computer), worked out on this iPhone.
struct WrappedView: View {
    @Environment(\.dismiss) var dismiss
    @State private var period = "This year"
    @State private var st: [String: Any]?
    @State private var index = 0
    @State private var progress: Double = 0
    @State private var paused = false
    @State private var shownAt = Date()
    @State private var loaded = false
    private let seconds = 6.5
    private let tick = Timer.publish(every: 1.0 / 30, on: .main, in: .common).autoconnect()

    private var cards: [[String: Any]] { st?["story"] as? [[String: Any]] ?? [] }
    private var card: [String: Any]? { cards.isEmpty ? nil : cards[min(index, cards.count - 1)] }
    private var isLast: Bool { (card?["kind"] as? String) == "summary" }

    var body: some View {
        ZStack(alignment: .top) {
            Color.black.ignoresSafeArea()
            if let c = card {
                StoryCardView(card: c, appear: shownAt)
                    .id("\(period)/\(index)")
                    .transition(.opacity)
                    .contentShape(Rectangle())
                    .gesture(DragGesture(minimumDistance: 0)
                        .onChanged { _ in paused = true }
                        .onEnded { v in
                            paused = false
                            if abs(v.translation.width) < 12 && abs(v.translation.height) < 12 {
                                go(StoryLogic.tapStep(x: v.location.x, width: UIScreen.main.bounds.width))
                            } else if v.translation.height > 120 { dismiss() }
                        })
                VStack(spacing: 10) {
                    let fg = Color(hexString: c["fg"] as? String ?? "#ffffff")
                    HStack(spacing: 4) {
                        ForEach(0..<cards.count, id: \.self) { i in
                            GeometryReader { g in
                                ZStack(alignment: .leading) {
                                    Capsule().fill(fg.opacity(0.3))
                                    Capsule().fill(fg).frame(width: g.size.width * (i < index ? 1 : i > index ? 0 : (isLast ? 1 : progress)))
                                }
                            }.frame(height: 3)
                        }
                    }
                    HStack {
                        ScrollView(.horizontal, showsIndicators: false) {
                            HStack(spacing: 6) {
                                ForEach(["4 weeks", "6 months", "This year", "All time"], id: \.self) { p in
                                    Button { period = p } label: {
                                        Text(p).font(.system(size: 13, weight: .bold)).lineLimit(1)
                                            .foregroundColor(p == period ? .black : .white)
                                            .padding(.horizontal, 12).padding(.vertical, 6)
                                            .background(Capsule().fill(p == period ? Color.white : Color.black.opacity(0.2)))
                                    }
                                }
                            }
                        }
                        Button { dismiss() } label: {
                            Image(systemName: "xmark").font(.system(size: 15, weight: .bold)).foregroundColor(.white)
                                .frame(width: 34, height: 34).background(Circle().fill(Color.black.opacity(0.35)))
                        }.accessibilityLabel("Close")
                    }
                }
                .padding(.horizontal, 10).padding(.top, 6)
                if isLast, let top = st?["top_50"] as? [[String: Any]], !top.isEmpty {
                    VStack {
                        Spacer()
                        Button {
                            let tracks = top.map { Track(title: $0["title"] as? String ?? "", artist: $0["artist"] as? String ?? "") }
                            _ = Library.shared.newPlaylist("Your Top Songs (\(period))", tracks: tracks, origin: "file")
                            dismiss()
                        } label: {
                            Text("Make a “Your Top Songs” playlist").font(.system(size: 15, weight: .bold)).foregroundColor(.black)
                                .padding(.horizontal, 20).padding(.vertical, 12).background(Capsule().fill(C.green))
                        }
                        .padding(.bottom, 24)
                    }
                }
            } else {
                Text(loaded ? "Couldn't work it out. Try again later." : "Working it out…").foregroundColor(C.dim).frame(maxHeight: .infinity)
                HStack {                                    // always a way out, even with nothing to show
                    Spacer()
                    Button { dismiss() } label: {
                        Image(systemName: "xmark").font(.system(size: 15, weight: .bold)).foregroundColor(.white)
                            .frame(width: 34, height: 34).background(Circle().fill(Color.white.opacity(0.15)))
                    }.accessibilityLabel("Close")
                }.padding(.horizontal, 10).padding(.top, 6)
            }
        }
        .preferredColorScheme(.dark)
        .statusBarHidden()
        .task(id: period) {
            st = try? await Bridge.object("wrapped", [Listens.json(), period])
            loaded = true
            index = 0; progress = 0; shownAt = Date()
        }
        .onReceive(tick) { _ in
            guard !cards.isEmpty, !paused, !isLast else { return }
            progress = min(1, progress + (1.0 / 30) / seconds)
            if progress >= 1 { go(1) }
        }
    }

    private func go(_ step: Int) {
        guard let next = StoryLogic.step(index, cards.count, step) else { if step < 0 { progress = 0; shownAt = Date() }; return }
        withAnimation(.easeInOut(duration: 0.25)) { index = next }
        progress = 0
        shownAt = Date()
    }
}

extension Color {
    /// "#rrggbb" (the Wrapped cards' colours from core/wrapped.py).
    init(hexString: String) {
        let h = hexString.trimmingCharacters(in: CharacterSet(charactersIn: "#"))
        let v = UInt64(h, radix: 16) ?? 0xffffff
        self.init(red: Double((v >> 16) & 0xff) / 255, green: Double((v >> 8) & 0xff) / 255, blue: Double(v & 0xff) / 255)
    }
}

/// One Wrapped card: its colour, soft shapes drifting behind, and the words rising in.
struct StoryCardView: View {
    let card: [String: Any]
    let appear: Date
    @State private var shown = false

    private func s(_ k: String) -> String { card[k] as? String ?? "" }

    var body: some View {
        let bg = Color(hexString: s("bg")), fg = Color(hexString: s("fg")), accent = Color(hexString: s("accent"))
        let seed = s("name").unicodeScalars.reduce(0) { $0 + Int($1.value) }
        GeometryReader { g in
            let u = g.size.width / 100
            ZStack(alignment: .topLeading) {
                bg
                TimelineView(.animation) { tl in
                    Canvas { ctx, size in
                        let t = tl.date.timeIntervalSinceReferenceDate * 0.26
                        for k in 0..<3 {
                            let a = Double(seed) * 0.7 + Double(k) * 2.1
                            let cx = size.width * (0.5 + 0.42 * sin(a + t * Double(k + 1) / 2))
                            let cy = size.height * (0.5 + 0.38 * cos(a * 1.3 + t * 0.8 * Double(k + 1) / 2))
                            let r = size.width * (0.55 - 0.13 * Double(k))
                            let rect = (seed + k) % 2 == 1 ? CGRect(x: cx - r, y: cy - r, width: 2 * r, height: 2 * r)
                                                           : CGRect(x: cx - r, y: cy - r * 0.6, width: 2 * r, height: 1.2 * r)
                            let path = (seed + k) % 2 == 1 ? Path(ellipseIn: rect) : Path(roundedRect: rect, cornerRadius: r * 0.2)
                            ctx.fill(path, with: .color(accent.opacity(k == 0 ? 0.18 : 0.12)))
                        }
                    }
                }
                content(u: u, fg: fg, accent: accent)
                    .padding(.horizontal, 8 * u).padding(.top, 110).padding(.bottom, 100)
                    .frame(width: g.size.width, height: g.size.height, alignment: kindIsBig ? .leading : .topLeading)
                    .opacity(shown ? 1 : 0).offset(y: shown ? 0 : 30)
            }
        }
        .ignoresSafeArea()
        .onAppear { withAnimation(.easeOut(duration: 0.7)) { shown = true } }
    }

    private var kindIsBig: Bool { ["intro", "big"].contains(s("kind")) }

    @ViewBuilder private func content(u: CGFloat, fg: Color, accent: Color) -> some View {
        let lines = card["lines"] as? [String] ?? []
        let items = card["items"] as? [[String: Any]] ?? []
        switch s("kind") {
        case "intro", "big":
            VStack(alignment: .leading, spacing: 10) {
                if !s("kicker").isEmpty { Text(s("kicker")).font(.system(size: 5.6 * u, weight: .bold)).foregroundColor(fg) }
                Text(s("big")).font(.system(size: (s("big").count > 22 ? 11 : s("big").count > 12 ? 14 : 18) * u, weight: .black))
                    .foregroundColor(s("kind") == "big" ? accent : fg).lineLimit(4).minimumScaleFactor(0.5)
                if !s("title").isEmpty { Text(s("title")).font(.system(size: 7.5 * u, weight: .black)).foregroundColor(fg) }
                ForEach(lines, id: \.self) { Text($0).font(.system(size: 4.8 * u, weight: .semibold)).foregroundColor(fg) }
            }
        case "list":
            VStack(alignment: .leading, spacing: 14) {
                Text(s("title")).font(.system(size: 8.5 * u, weight: .black)).foregroundColor(fg).padding(.bottom, 8)
                ForEach(Array(items.enumerated()), id: \.offset) { i, it in
                    HStack(spacing: 0) {
                        Text("\(i + 1)").font(.system(size: 9 * u, weight: .black)).foregroundColor(accent).frame(width: 12 * u, alignment: .leading)
                        VStack(alignment: .leading, spacing: 2) {
                            Text(it["title"] as? String ?? "").font(.system(size: 5.6 * u, weight: .bold)).foregroundColor(fg).lineLimit(1)
                            if let sub = it["sub"] as? String, !sub.isEmpty {
                                Text(sub).font(.system(size: 4 * u)).foregroundColor(fg.opacity(0.7)).lineLimit(1)
                            }
                        }
                    }
                }
            }
        default:
            let nArt = card["artists"] as? Int ?? 0
            VStack(alignment: .leading, spacing: 8) {
                Text(s("kicker")).font(.system(size: 5.4 * u, weight: .black)).foregroundColor(accent).padding(.bottom, 10)
                HStack(alignment: .top) {
                    ForEach(0..<2, id: \.self) { col in
                        let rows = col == 0 ? Array(items.prefix(nArt)) : Array(items.dropFirst(nArt))
                        VStack(alignment: .leading, spacing: 6) {
                            Text(col == 0 ? "Top artists" : "Top songs").font(.system(size: 4.2 * u, weight: .bold)).foregroundColor(fg.opacity(0.7))
                            ForEach(Array(rows.enumerated()), id: \.offset) { k, r in
                                Text("\(k + 1)  \(r["title"] as? String ?? "")").font(.system(size: 4.8 * u, weight: .bold))
                                    .foregroundColor(fg).lineLimit(1)
                            }
                        }.frame(maxWidth: .infinity, alignment: .leading)
                    }
                }
                Text("Minutes listened").font(.system(size: 4.2 * u, weight: .bold)).foregroundColor(fg.opacity(0.7)).padding(.top, 20)
                Text(s("big")).font(.system(size: 18 * u, weight: .black)).foregroundColor(accent)
                ForEach(lines, id: \.self) { Text($0).font(.system(size: 6 * u, weight: .black)).foregroundColor(fg) }
                Spacer()
                Text("SEVBIFY").font(.system(size: 3.8 * u, weight: .bold)).foregroundColor(fg.opacity(0.7))
            }
        }
    }
}
