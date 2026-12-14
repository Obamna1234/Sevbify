import SwiftUI

/// One row of a dark sheet: an icon, a title, an optional grey line under it.
/// (No id of its own on purpose: the rows are made again every time the screen behind the sheet redraws, which
/// is several times a second while music plays. With a new id each time, every row was thrown away and rebuilt,
/// and a tap that was in progress was lost: the row did nothing. A row is known by its place in the list.)
struct SheetRow {
    var section = ""            // a small heading drawn above this row
    let icon: String
    let title: String
    var subtitle = ""
    var red = false
    var enabled = true
    var ticked = false          // a green tick at the end (the current choice in a list of choices)
    var label = ""              // the spoken name when it differs from the title ("Import Playlist")
    let action: () -> Void
}

/// Spotify's menus on a phone: a dark sheet that slides up from the bottom, one action per row. Used in place of
/// Apple's grey pop-up menus and action lists (Create, a playlist's •••, the choices for several playlists).
struct DarkSheet: View {
    let title: String
    var subtitle = ""
    let rows: [SheetRow]
    var pending: SheetPending? = nil
    @Environment(\.dismiss) private var dismiss

    private var height: CGFloat {
        let heads = rows.filter { !$0.section.isEmpty }.count
        let tall = rows.filter { !$0.subtitle.isEmpty }.count
        // Generous on purpose: every row should show without scrolling (the last rows of Create were cut off)
        let want = CGFloat(rows.count) * 58 + CGFloat(tall) * 20 + CGFloat(heads) * 42 + (title.isEmpty ? 60 : 110)
        return min(UIScreen.main.bounds.height * 0.86, want)
    }

    var body: some View {
        VStack(alignment: .leading, spacing: 0) {
            if !title.isEmpty {
                VStack(alignment: .leading, spacing: 3) {
                    Text(title).font(.headline).lineLimit(1)
                    if !subtitle.isEmpty { Text(subtitle).font(.footnote).foregroundColor(C.dim).lineLimit(2) }
                }.padding(.horizontal, 20).padding(.top, 26).padding(.bottom, 12)
                Divider().background(C.card)
            } else {
                Color.clear.frame(height: 22)
            }
            ScrollView {
                VStack(alignment: .leading, spacing: 0) {
                    ForEach(rows.indices, id: \.self) { i in
                        let r = rows[i]
                        if !r.section.isEmpty {
                            Text(r.section).font(.footnote.weight(.bold)).foregroundColor(C.dim)
                                .padding(.horizontal, 20).padding(.top, 16).padding(.bottom, 4)
                        }
                        Button {
                            // The action runs once the sheet has really gone (see DarkSheetModifier): opening a page,
                            // another sheet or a question while this one is still sliding away gets lost.
                            if let pending { pending.action = r.action; dismiss() }
                            else { dismiss(); DispatchQueue.main.asyncAfter(deadline: .now() + 0.6) { r.action() } }
                        } label: {
                            HStack(spacing: 16) {
                                Image(systemName: r.icon).font(.system(size: 19)).frame(width: 26)
                                    .foregroundColor(r.red ? Color(red: 1, green: 0.42, blue: 0.42) : (r.enabled ? .white : C.dim))
                                VStack(alignment: .leading, spacing: 2) {
                                    Text(r.title).font(.body)
                                        .foregroundColor(r.red ? Color(red: 1, green: 0.42, blue: 0.42) : (r.enabled ? .white : C.dim))
                                    if !r.subtitle.isEmpty { Text(r.subtitle).font(.caption).foregroundColor(C.dim).lineLimit(2) }
                                }
                                Spacer()
                                if r.ticked { Image(systemName: "checkmark").foregroundColor(C.green) }
                            }
                            .padding(.horizontal, 20).padding(.vertical, 13).contentShape(Rectangle())
                        }
                        .buttonStyle(.plain).disabled(!r.enabled)
                        .accessibilityLabel(r.label.isEmpty ? r.title : r.label)
                    }
                }.padding(.bottom, 16)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity, alignment: .topLeading)
        .background(C.elevated.ignoresSafeArea())
        .presentationDetents([.height(height), .large])
        .presentationDragIndicator(.visible)
        .preferredColorScheme(.dark)
    }
}

/// The row that was tapped, kept until the sheet has finished closing.
final class SheetPending { var action: (() -> Void)? }

private struct DarkSheetModifier: ViewModifier {
    @Binding var isPresented: Bool
    let title: String
    let subtitle: String
    let rows: () -> [SheetRow]
    @State private var pending = SheetPending()

    func body(content: Content) -> some View {
        content.sheet(isPresented: $isPresented, onDismiss: {
            let run = pending.action
            pending.action = nil
            run?()
        }) { DarkSheet(title: title, subtitle: subtitle, rows: rows(), pending: pending) }
    }
}

extension View {
    /// Present a dark sheet of actions. `rows` is read when the sheet opens, so it shows things as they are then.
    func darkSheet(isPresented: Binding<Bool>, title: String = "", subtitle: String = "", rows: @escaping () -> [SheetRow]) -> some View {
        modifier(DarkSheetModifier(isPresented: isPresented, title: title, subtitle: subtitle, rows: rows))
    }
}

/// The colour behind a playlist's or album's header: the average colour of its cover, darkened a little, fading
/// into the page (Spotify's fade). Worked out once per cover from the same picture the page already shows.
@MainActor
final class CoverTint: ObservableObject {
    static let shared = CoverTint()
    @Published private(set) var colours: [String: Color] = [:]
    private var asked = Set<String>()
    private var failed: [String: Int] = [:]          // a cover that couldn't be read is asked for again, three times at most

    func colour(for url: String) -> Color? {
        if let c = colours[url] { return c }
        guard !url.isEmpty, !asked.contains(url), let u = safeImageURL(url) else { return nil }
        asked.insert(url)
        Task {
            var img: UIImage?
            if u.isFileURL { img = LocalCovers.image(u) }
            else if let data = await CoverTint.fetch(u) { img = UIImage(data: data) }
            guard let cg = img?.cgImage, let c = CoverTint.average(cg) else {
                failed[url, default: 0] += 1
                if failed[url, default: 0] < 3 { asked.remove(url) }      // e.g. offline for a moment: try at the next look
                return
            }
            colours[url] = c
        }
        return nil
    }

    /// The picture's bytes, giving up as soon as it turns out bigger than a cover should be (nothing that big is kept).
    static func fetch(_ u: URL, limit: Int = 8_000_000) async -> Data? {
        guard let (bytes, response) = try? await URLSession.shared.bytes(from: u) else { return nil }
        if response.expectedContentLength > Int64(limit) { return nil }
        var data = Data()
        data.reserveCapacity(max(0, min(limit, Int(response.expectedContentLength))))
        do {
            for try await b in bytes {
                data.append(b)
                if data.count > limit { return nil }
            }
        } catch { return nil }
        return data
    }

    /// The whole picture drawn into one pixel is its average colour.
    static func average(_ cg: CGImage) -> Color? {
        guard let ctx = CGContext(data: nil, width: 1, height: 1, bitsPerComponent: 8, bytesPerRow: 4,
                                  space: CGColorSpaceCreateDeviceRGB(),
                                  bitmapInfo: CGImageAlphaInfo.premultipliedLast.rawValue) else { return nil }
        ctx.interpolationQuality = .medium
        ctx.draw(cg, in: CGRect(x: 0, y: 0, width: 1, height: 1))
        guard let p = ctx.data?.assumingMemoryBound(to: UInt8.self) else { return nil }
        return Color(red: Double(p[0]) / 255 * 0.7, green: Double(p[1]) / 255 * 0.7, blue: Double(p[2]) / 255 * 0.7)
    }
}
