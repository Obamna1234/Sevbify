import PhotosUI
import SwiftUI

/// Playlist ••• → Cover picture…: everything about the cover in one place (the same as Android's).
/// - Previous covers: the last 3 (one tap puts one back; no time limit). An imported playlist's own cover is one.
/// - From your photos: Apple's photo picker (only the photo you pick is given to Sevbify).
/// - From songs in this playlist: every album cover in it, with a search box (artist, album or song).
/// - Automatic: Spotify's 2x2 of song covers.
struct CoverSheetView: View {
    let id: String
    @EnvironmentObject var lib: Library
    @Environment(\.dismiss) var dismiss
    @State private var picked: PhotosPickerItem?
    @State private var query = ""

    private var coversDir: URL { Library.support.appendingPathComponent("covers") }

    var body: some View {
        if let pl = lib.playlist(id) {
            ScrollView {
                VStack(alignment: .leading, spacing: 14) {
                    Capsule().fill(Color(white: 0.37)).frame(width: 36, height: 4).frame(maxWidth: .infinity).padding(.top, 8)
                    HStack(spacing: 12) {
                        PlaylistCover(playlist: pl, size: 56)
                        VStack(alignment: .leading, spacing: 2) {
                            Text("Cover picture").font(.title3.bold())
                            Text(pl.name).font(.caption).foregroundColor(C.dim).lineLimit(1)
                        }
                    }
                    let previous = pl.coverHistory.filter { $0 != pl.coverUrl }
                    if !previous.isEmpty {
                        Text("Previous covers").font(.subheadline.bold())
                        HStack(spacing: 12) {
                            ForEach(previous, id: \.self) { url in
                                Button { use(url, "Previous cover put back") } label: {
                                    VStack(alignment: .leading, spacing: 4) {
                                        PlaylistCover(playlist: { var p = pl; p.coverUrl = url; return p }(), size: 84)
                                        Text(url.isEmpty ? "Automatic" : "Earlier").font(.caption2).foregroundColor(C.dim)
                                    }
                                }.buttonStyle(.plain)
                            }
                        }
                    }
                    HStack(spacing: 12) {
                        PhotosPicker(selection: $picked, matching: .images) {
                            Label("From your photos", systemImage: "photo.on.rectangle").font(.subheadline)
                                .frame(maxWidth: .infinity).padding(.vertical, 14)
                                .background(RoundedRectangle(cornerRadius: 10).fill(Color(white: 0.165)))
                        }
                        Button { use("", "Using the playlist's song covers") } label: {
                            Label("Automatic", systemImage: "square.grid.2x2").font(.subheadline)
                                .frame(maxWidth: .infinity).padding(.vertical, 14)
                                .background(RoundedRectangle(cornerRadius: 10).fill(pl.coverUrl.isEmpty ? C.green.opacity(0.18) : Color(white: 0.165)))
                        }.buttonStyle(.plain)
                    }
                    let arts = songArts(pl)
                    if !arts.isEmpty {
                        Text("From songs in this playlist").font(.subheadline.bold()).padding(.top, 4)
                        if arts.count > 9 {
                            HStack {
                                Image(systemName: "magnifyingglass").foregroundColor(C.dim)
                                TextField("Search artist, album or song", text: $query).textInputAutocapitalization(.never)
                            }.padding(10).background(RoundedRectangle(cornerRadius: 8).fill(Color(white: 0.165)))
                        }
                        let q = query.trimmingCharacters(in: .whitespaces)
                        let shown = q.isEmpty ? arts : arts.filter { t in
                            [t.artist, t.album, t.title].contains { $0.localizedCaseInsensitiveContains(q) } }
                        LazyVGrid(columns: Array(repeating: GridItem(.flexible(), spacing: 8), count: 3), spacing: 10) {
                            ForEach(shown, id: \.art) { t in
                                Button { use(t.art, "Cover changed to “\(t.album.isEmpty ? t.title : t.album)”") } label: {
                                    VStack(alignment: .leading, spacing: 2) {
                                        GeometryReader { g in Cover(url: t.art, size: g.size.width, corner: 6) }
                                            .aspectRatio(1, contentMode: .fit)
                                            .overlay(RoundedRectangle(cornerRadius: 6).stroke(pl.coverUrl == t.art ? C.green : .clear, lineWidth: 3))
                                        Text(t.album.isEmpty ? t.title : t.album).font(.caption2).lineLimit(1)
                                        Text(t.artist).font(.caption2).foregroundColor(C.dim).lineLimit(1)
                                    }
                                }.buttonStyle(.plain)
                            }
                        }
                        if shown.isEmpty { Text("No covers match “\(q)”.").font(.caption).foregroundColor(C.dim) }
                    }
                }
                .padding(.horizontal, 16).padding(.bottom, 20)
            }
            .foregroundColor(.white)
            .background(C.elevated.ignoresSafeArea())
            .onChange(of: picked) { item in
                guard let item else { return }
                Task { await usePhoto(item) }
            }
        }
    }

    /// One picture per album (the same album's songs share it).
    private func songArts(_ pl: Playlist) -> [Track] {
        var seenArt = Set<String>(), seenAlbum = Set<String>(), out: [Track] = []
        for t in pl.tracks where !t.art.isEmpty {
            let album = "\(t.artist)|\(t.album)".lowercased()
            if seenArt.contains(t.art) || (!t.album.isEmpty && seenAlbum.contains(album)) { continue }
            seenArt.insert(t.art); seenAlbum.insert(album); out.append(t)
        }
        return out
    }

    private func use(_ url: String, _ what: String) {
        var dropped: String?
        lib.update(id) { dropped = $0.setCover(url) }
        if let d = dropped { deleteChosen(d) }
        Player.shared.status = what
        dismiss()
    }

    private func deleteChosen(_ cover: String) {
        // Only a copy made of a photo you picked (<playlist>-<time>.jpg in covers/) is ever deleted: a cover link
        // from an imported profile or shared playlist can't point this at the folder itself or anything else.
        let name = String(cover.dropFirst(6))
        guard name.range(of: "^[A-Za-z0-9-]+-[0-9]+\\.jpg$", options: .regularExpression) != nil else { return }
        try? FileManager.default.removeItem(at: coversDir.appendingPathComponent(name))
    }

    private func usePhoto(_ item: PhotosPickerItem) async {
        defer { picked = nil }
        guard let data = try? await item.loadTransferable(type: Data.self), let img = UIImage(data: data) else {
            Player.shared.status = "Couldn't use that picture"; return
        }
        let side = min(img.size.width, img.size.height)
        let r = UIGraphicsImageRenderer(size: CGSize(width: 640, height: 640))
        let square = r.jpegData(withCompressionQuality: 0.88) { _ in
            let scale = 640 / side
            img.draw(in: CGRect(x: -(img.size.width - side) / 2 * scale, y: -(img.size.height - side) / 2 * scale,
                                width: img.size.width * scale, height: img.size.height * scale))
        }
        try? FileManager.default.createDirectory(at: coversDir, withIntermediateDirectories: true)
        let name = "\(id)-\(Int(Date().timeIntervalSince1970)).jpg"
        do {
            try square.write(to: coversDir.appendingPathComponent(name))
            use("cover:" + name, "Cover picture changed. Cover picture… has the previous one.")
        } catch { Player.shared.status = "Couldn't save that picture" }
    }
}
