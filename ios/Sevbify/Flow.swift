import SwiftUI

/// Playlist ••• → Sort by energy…: three big cards (the same as the computer and Android; the ordering is
/// core/flow_order.py). A new playlist "<name> · Energetic to calm" (etc.) is made in that order. The original
/// playlist isn't touched, and songs in the new one can be moved or removed as usual.
struct FlowView: View {
    let playlist: Playlist
    @EnvironmentObject var lib: Library
    @EnvironmentObject var nav: Nav
    @Environment(\.dismiss) var dismiss
    @State private var mode = "wind_down"
    @ObservedObject private var sorting = EnergySort.shared

    private let cards: [(String, String, String)] = [
        ("wind_down", "Energetic → Easing down → Calm", "The most energetic songs first, settling down to the calmest."),
        ("build", "Calm → Ramping up → Energetic", "Starts with the calmest songs and builds up to the most energetic."),
        ("mix", "Mixed energies throughout", "Calm, in-between and energetic songs spread all the way through."),
    ]
    private let short = ["wind_down": "Energetic to calm", "build": "Calm to energetic", "mix": "Mixed energies"]

    var body: some View {
        ScrollView {
            VStack(alignment: .leading, spacing: 12) {
                Capsule().fill(Color(white: 0.37)).frame(width: 36, height: 4).frame(maxWidth: .infinity).padding(.top, 8)
                HStack(spacing: 12) {
                    PlaylistCover(playlist: playlist, size: 48)
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Sort by energy").font(.title2.bold())
                        Text("\(playlist.name) · " + songCount(playlist.tracks.count)).font(.caption).foregroundColor(C.dim)
                    }
                }
                Text("Sorting by energy makes a copy of this playlist, with the songs arranged in the energy flow you choose. Your original playlist stays exactly as it is.")
                    .font(.subheadline).foregroundColor(C.dim)
                ForEach(cards, id: \.0) { key, name, text in
                    let on = mode == key
                    Button { mode = key } label: {
                        VStack(alignment: .leading, spacing: 2) {
                            EnergyShape(mode: key).stroke(on ? C.green : Color.white,
                                                          style: StrokeStyle(lineWidth: 4, lineCap: .round, lineJoin: .round))
                                .frame(height: 50).padding(.horizontal, 4)
                            HStack { Text("Start"); Spacer(); Text("End") }.font(.system(size: 10)).foregroundColor(.gray)
                            Text(name).font(.headline.weight(.heavy)).padding(.top, 6)
                            Text(text).font(.footnote).foregroundColor(C.dim)
                        }
                        .padding(16)
                        .frame(maxWidth: .infinity, alignment: .leading)
                        .background(RoundedRectangle(cornerRadius: 12).fill(on
                            ? AnyShapeStyle(LinearGradient(colors: [Color(red: 0.12, green: 0.23, blue: 0.16), Color(white: 0.14)],
                                                           startPoint: .top, endPoint: .bottom))
                            : AnyShapeStyle(Color(white: 0.165))))
                        .overlay(RoundedRectangle(cornerRadius: 12).stroke(on ? C.green : Color.clear, lineWidth: 2))
                        .overlay(alignment: .topTrailing) {
                            if on {
                                Image(systemName: "checkmark").font(.caption.weight(.black)).foregroundColor(.black)
                                    .frame(width: 22, height: 22).background(Circle().fill(C.green)).padding(12)
                            }
                        }
                    }.buttonStyle(.plain)
                }
                Text(sorting.running ? "Already sorting “\(sorting.name)”. You can start another one when it's done."
                                     : "You can close this while it sorts; the new playlist appears in Your Library when it's ready.")
                    .font(.caption).foregroundColor(C.dim)
                Button { sorting.start(playlist, mode: mode); dismiss() } label: {
                    Text("Create sorted playlist").font(.headline.weight(.heavy)).foregroundColor(.black)
                        .frame(maxWidth: .infinity).padding(.vertical, 14).background(Capsule().fill(C.green))
                }.buttonStyle(.plain).disabled(sorting.running).opacity(sorting.running ? 0.5 : 1).padding(.top, 4)
                Button("Cancel") { dismiss() }.font(.subheadline.bold()).foregroundColor(.white)
                    .frame(maxWidth: .infinity)
            }
            .padding(.horizontal, 16).padding(.bottom, 20)
        }
        .foregroundColor(.white)
        .background(C.elevated.ignoresSafeArea())
    }
}

/// The sort itself, outside the sheet: it carries on when the sheet is closed (shown above the mini player with ✕ to
/// stop it), and the new playlist is only made once every song is placed, so a half-sorted playlist never exists to
/// be played or shuffled. One at a time, like the computer and Android.
@MainActor
final class EnergySort: ObservableObject {
    static let shared = EnergySort()
    @Published private(set) var running = false
    @Published private(set) var name = ""
    @Published private(set) var done = 0
    @Published private(set) var total = 0
    @Published private(set) var measuring = false          // listening to the songs (after "Measure now")
    /// Asking whether to measure: (songs, MB). Answered with answer(_:).
    @Published private(set) var question: (Int, Int)?
    private var reply: CheckedContinuation<Bool, Never>?
    private var task: Task<Void, Never>?

    func answer(_ measure: Bool) {
        question = nil
        let r = reply; reply = nil
        r?.resume(returning: measure)
    }
    private let short = ["wind_down": "Energetic to calm", "build": "Calm to energetic", "mix": "Mixed energies"]

    func start(_ playlist: Playlist, mode: String) {
        guard !running else { return }
        let songs = playlist.tracks
        running = true; name = playlist.name; done = 0; total = songs.count
        task = Task { @MainActor in
            defer { running = false; measuring = false; question = nil }
            do {
                var feats: [Any] = []
                var start = 0
                while start < songs.count {
                    try Task.checkCancellation()
                    let chunk = Array(songs[start..<min(start + 20, songs.count)])
                    feats.append(contentsOf: try await Bridge.list("flow_features", [Bridge.json(chunk.map(\.dict))]))
                    start += chunk.count
                    done = min(start, songs.count)
                }
                // For an accurate order: listen to a 15-second piece of each song not measured yet (asked each
                // time; what's measured is remembered, so the same songs are never fetched twice).
                let todo = feats.indices.filter { i in
                    let f = feats[i] as? [String: Any] ?? [:]
                    return !((f["deezer_id"] as? String) ?? "").isEmpty && !((f["measured"] as? Bool) ?? false)
                }
                if !todo.isEmpty {
                    let go = await withCheckedContinuation { (c: CheckedContinuation<Bool, Never>) in
                        reply = c
                        question = (todo.count, max(1, todo.count * 250_000 / 1_000_000))
                    }
                    if go {
                        measuring = true; done = 0; total = todo.count
                        for i in todo {
                            try Task.checkCancellation()
                            let f = feats[i] as? [String: Any] ?? [:]
                            let url = (try? await Bridge.call("flow_preview", [f["deezer_id"] as? String ?? ""])) as? String ?? ""
                            let pcm = url.isEmpty ? nil : await PreviewSample.fetch(url)
                            if let m = try? await Bridge.object("flow_measure", [Bridge.json(songs[i].dict), Bridge.json(f), pcm?.path ?? ""]),
                               !m.isEmpty { feats[i] = m }
                            if let pcm { try? FileManager.default.removeItem(at: pcm) }
                            done += 1
                        }
                        measuring = false
                    }
                }
                try Task.checkCancellation()
                let res = try await Bridge.object("flow_order", [Bridge.json(songs.map(\.dict)), Bridge.json(feats), mode, true, "calm"])
                let order = (res["order"] as? [Int]) ?? []
                guard order.count == songs.count else { throw NSError(domain: "Sort by energy", code: 1) }
                let lib = Library.shared
                let pl = lib.newPlaylist("\(playlist.name) · \(short[mode] ?? "Sorted")", tracks: order.map { songs[$0].fresh() })
                let modeName = res["mode_name"] as? String ?? ""
                lib.update(pl.id) { $0.description = "“\(playlist.name)” sorted by energy: \(modeName). Drag songs to change it." }
                Player.shared.status = "Made “\(pl.name)” (in Your Library). Your original playlist wasn't changed."
            } catch is CancellationError {
                Player.shared.status = "Stopped sorting “\(playlist.name)” by energy"
            } catch {
                Player.shared.status = "Sorting by energy didn't work: \(error.localizedDescription)"
            }
        }
    }

    func cancel() { answer(false); task?.cancel() }
}

/// Above the mini player while a sort runs: "Sorting “Road trip” by energy · 120 of 1999", a progress line and ✕.
struct EnergySortBar: View {
    @ObservedObject private var sorting = EnergySort.shared

    var body: some View {
        if sorting.running {
            VStack(alignment: .leading, spacing: 6) {
                HStack {
                    Text(sorting.measuring ? "Listening to “\(sorting.name)” · \(sorting.done) of \(sorting.total) songs"
                                           : "Sorting “\(sorting.name)” by energy · \(sorting.done) of \(sorting.total)")
                        .font(.caption).lineLimit(1)
                    Spacer()
                    Button { sorting.cancel() } label: { Image(systemName: "xmark").font(.caption.bold()).foregroundColor(C.dim) }
                        .accessibilityLabel("Stop sorting")
                }
                GeometryReader { g in
                    ZStack(alignment: .leading) {
                        Capsule().fill(Color(white: 0.24))
                        Capsule().fill(C.green).frame(width: g.size.width * CGFloat(sorting.total > 0 ? Double(sorting.done) / Double(sorting.total) : 0))
                    }
                }.frame(height: 4)
            }
            .foregroundColor(.white)
            .padding(.horizontal, 12).padding(.vertical, 8)
            .background(RoundedRectangle(cornerRadius: 8).fill(Color(white: 0.165)))
            .padding(.horizontal, 8).padding(.bottom, 4)
            .alert("Measure how the songs sound?", isPresented: Binding(get: { sorting.question != nil }, set: { if !$0 { sorting.answer(false) } })) {
                Button("Measure now") { sorting.answer(true) }
                Button("Quick estimate", role: .cancel) { sorting.answer(false) }
            } message: {
                let (n, mb) = sorting.question ?? (0, 0)
                Text("For an accurate order, Sevbify can listen to a 15-second piece of the \(n) song\(n == 1 ? "" : "s") it hasn't measured yet (about \(mb) MB, once; remembered after that). Otherwise it uses a quicker estimate from genre and tempo.")
            }
        }
    }
}

/// How the energy moves from the first song (left) to the last (right); y 0 = energetic.
struct EnergyShape: Shape {
    let mode: String
    func path(in r: CGRect) -> Path {
        let pts: [(CGFloat, CGFloat)]
        switch mode {
        case "build": pts = [(0, 0.8), (0.25, 0.76), (0.45, 0.55), (0.7, 0.3), (1, 0.12)]
        case "mix": pts = [(0, 0.5), (0.09, 0.2), (0.18, 0.7), (0.27, 0.3), (0.36, 0.82), (0.45, 0.15), (0.55, 0.6),
                           (0.64, 0.25), (0.73, 0.78), (0.82, 0.2), (0.91, 0.66), (1, 0.4)]
        default: pts = [(0, 0.12), (0.25, 0.16), (0.45, 0.38), (0.7, 0.62), (1, 0.8)]
        }
        let p = pts.map { CGPoint(x: r.minX + $0.0 * r.width, y: r.minY + $0.1 * r.height) }
        var path = Path()
        path.move(to: p[0])
        for (a, b) in zip(p, p.dropFirst()) {
            if mode == "mix" { path.addLine(to: b) }
            else { let m = (a.x + b.x) / 2; path.addCurve(to: b, control1: CGPoint(x: m, y: a.y), control2: CGPoint(x: m, y: b.y)) }
        }
        return path
    }
}
