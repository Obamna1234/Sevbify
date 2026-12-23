import SwiftUI

/// Playlist ••• → Change source link: paste a link, see what it is, then use it. Everything is read BEFORE anything
/// changes (a failure leaves the playlist and its old link alone); then the playlist takes the link and is refreshed
/// from it, which never drops a song. The checking of the pasted text is the shared Python's (import_sources.pick_link).
struct ChangeSourceView: View {
    let id: String
    @EnvironmentObject var lib: Library
    @Environment(\.dismiss) private var dismiss
    @State private var text = ""
    @State private var busy = false
    @State private var said = ""
    @State private var bad = false
    @State private var head: [String: Any]? = nil

    private var kind: String { lib.playlist(id)?.kind == "album" ? "album" : "playlist" }

    var body: some View {
        VStack(alignment: .leading, spacing: 14) {
            Text("Change source link").font(.headline)
            Text("Paste a link to a \(kind) (Spotify, Deezer, Apple Music, SoundCloud, YouTube, Jamendo or Bandcamp).")
                .font(.footnote).foregroundColor(C.dim)
            TextField("https://…", text: $text)
                .textInputAutocapitalization(.never).autocorrectionDisabled().keyboardType(.URL)
                .padding(10).background(C.card).cornerRadius(8)
                .onChange(of: text) { _ in
                    if text.count > 4001 { text = String(text.prefix(4001)) }
                    head = nil; said = ""; bad = false
                }
            if !said.isEmpty { Text(said).foregroundColor(bad ? Color(red: 0.95, green: 0.37, blue: 0.42) : C.text).font(.subheadline) }
            HStack {
                Spacer()
                Button("Cancel") { dismiss() }.foregroundColor(C.text).padding(.horizontal, 12)
                Button(head == nil ? "Check link" : "Use this link") { go() }
                    .disabled(text.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty || busy)
                    .foregroundColor(.black).padding(.horizontal, 16).padding(.vertical, 8)
                    .background(C.green).clipShape(Capsule())
            }
            Spacer()
        }
        .padding(20)
        .background(C.elevated.ignoresSafeArea())
        .presentationDetents([.medium])
    }

    private func go() {
        if let h = head {
            let c = lib.changeSource(id, head: h)
            dismiss()
            Player.shared.status = c.problem.isEmpty ? "Source link changed. \(c.added) song\(c.added == 1 ? "" : "s") added."
                                                     : "⚠ " + c.problem
            return
        }
        busy = true; bad = false; said = "Reading the link…"
        let pasted = text, wanted = kind
        Task {
            defer { busy = false }
            do {
                let others = lib.playlists.filter { $0.id != id && !$0.sourceLink.isEmpty }.map(\.sourceLink)
                let othersJson = (try? JSONSerialization.data(withJSONObject: others)).map { String(decoding: $0, as: UTF8.self) } ?? "[]"
                let pick = try await Bridge.object("source_link_pick", [pasted, wanted, lib.playlist(id)?.sourceLink ?? "", othersJson])
                if text != pasted { return }                 // the box was changed meanwhile: this answer is for another link
                guard pick["ok"] as? Bool == true, let link = pick["link"] as? String else {
                    said = pick["reason"] as? String ?? "That isn't a link Sevbify can read"; bad = true; return
                }
                let why = SourceLogic.problem(current: lib.playlist(id)?.sourceLink ?? "", new: link,
                                              others: lib.playlists.filter { $0.id != id && !$0.sourceLink.isEmpty }.map(\.sourceLink))
                if !why.isEmpty { said = why; bad = true; return }
                let r = try await Bridge.object("import_one", [link, lib.settings.jamendoId])
                if text != pasted { return }
                guard r["ok"] as? Bool == true, let p = r["playlist"] as? [String: Any] else {
                    said = r["reason"] as? String ?? "Couldn't read that link"; bad = true; return
                }
                head = p
                let n = (p["tracks"] as? [Any])?.count ?? 0
                said = "\(pick["label"] as? String ?? "Link"): \(p["name"] as? String ?? "")\n\(n) song\(n == 1 ? "" : "s"). Nothing is removed from your playlist."
            } catch {
                if text == pasted { said = "Couldn't read that link: \(error.localizedDescription)"; bad = true }
            }
        }
    }
}
