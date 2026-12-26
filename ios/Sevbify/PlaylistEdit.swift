import SwiftUI

/// The row of small buttons under a playlist's header, like Spotify's: Add, Edit, Name and details, Sort, Select.
/// On an iPhone too narrow for all five (or with large text) they go onto two lines: none is ever off screen.
struct PlaylistChips: View {
    let sorted: Bool
    let onAdd: () -> Void
    let onEdit: () -> Void
    let onDetails: () -> Void
    let onSort: () -> Void
    let onSelect: () -> Void

    var body: some View {
        ViewThatFits(in: .horizontal) {
            HStack(spacing: 8) { first; second; Spacer(minLength: 0) }
            VStack(alignment: .leading, spacing: 8) {
                HStack(spacing: 8) { first; Spacer(minLength: 0) }
                HStack(spacing: 8) { second; Spacer(minLength: 0) }
            }
            // very large text: still reachable, by scrolling sideways
            ScrollView(.horizontal, showsIndicators: false) { HStack(spacing: 8) { first; second } }
        }.padding(.horizontal, 16).padding(.bottom, 8)
    }

    @ViewBuilder private var first: some View {
        chip("plus", "Add", action: onAdd)
        chip("pencil", "Edit", action: onEdit)
        chip("", "Name and details", action: onDetails)
    }

    @ViewBuilder private var second: some View {
        chip("arrow.up.arrow.down", "Sort", lit: sorted, action: onSort)
        chip("checkmark.circle", "Select", action: onSelect)
    }

    private func chip(_ icon: String, _ title: String, lit: Bool = false, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 6) {
                if !icon.isEmpty { Image(systemName: icon).font(.footnote) }
                Text(title).font(.subheadline).lineLimit(1).fixedSize()
            }
            .foregroundColor(lit ? C.green : C.text)
            .padding(.horizontal, 12).padding(.vertical, 8).background(C.card).clipShape(Capsule())
        }.buttonStyle(.plain)
    }
}

/// Edit playlist, like Spotify's: drag a song by its handle, take one out with the circle, Undo and Redo, Save.
/// With `selecting`, songs are ticked instead and moved or removed together. Nothing touches the real playlist until
/// Save; leaving with changes asks first.
struct EditPlaylistView: View {
    let id: String
    var selecting = false
    @EnvironmentObject var lib: Library
    @Environment(\.dismiss) private var dismiss
    @State private var base: [Track] = []                       // the songs as they stood when editing began
    @State private var edit = OrderLogic.EditList(count: 0)
    @State private var ticked: Set<Int> = []                    // the ticked songs (their places in `base`)
    @State private var wasSorted = false
    @State private var loaded = false
    @State private var askDiscard = false

    private var tickedRows: Set<Int> { Set(edit.items.indices.filter { ticked.contains(edit.items[$0]) }) }

    private func leave() { if edit.changed { askDiscard = true } else { dismiss() } }

    private func save() {
        // The playlist must still be what was being edited (an import or "Check for new songs" may have changed it).
        guard let now = lib.playlist(id)?.shown, now.map(\.matchKey) == base.map(\.matchKey) else {
            Player.shared.status = "This playlist changed while you were editing, so nothing was saved."
            dismiss(); return
        }
        let next = edit.items.map { now[$0] }
        lib.update(id) { $0.tracks = next; $0.sort = "" }       // the order you made is now its Custom order
        Player.shared.status = "Saved"
        dismiss()
    }

    private func row(_ song: Int) -> some View {
        let t = base[song]
        let on = ticked.contains(song)
        return HStack(spacing: 12) {
            if selecting {
                Image(systemName: on ? "checkmark.circle.fill" : "circle").font(.title3).foregroundColor(on ? C.green : C.dim)
            } else {
                Button {
                    if let at = edit.items.firstIndex(of: song) { edit.remove(at: at) }
                } label: { Image(systemName: "minus.circle").font(.title3).foregroundColor(C.dim) }
                    .buttonStyle(.borderless).accessibilityLabel("Remove \(t.title)")
            }
            Cover(url: t.art, size: 44)
            VStack(alignment: .leading, spacing: 3) {
                Text(t.title).lineLimit(1).foregroundColor(C.text)
                Text(t.artist).font(.subheadline).foregroundColor(C.dim).lineLimit(1)
            }
            Spacer(minLength: 0)
        }
        .contentShape(Rectangle())
        .onTapGesture { if selecting { if on { ticked.remove(song) } else { ticked.insert(song) } } }
        .accessibilityElement(children: selecting ? .combine : .contain)
        .accessibilityAddTraits(selecting && on ? .isSelected : [])
        .listRowBackground(C.bg)
    }

    private var tools: some View {
        HStack(spacing: 4) {
            Text(wasSorted ? "Saving keeps this order as the playlist's Custom order." : songCount(edit.items.count))
                .font(.caption).foregroundColor(C.dim).fixedSize(horizontal: false, vertical: true)
            Spacer(minLength: 8)
            Button { edit.undo() } label: { Image(systemName: "arrow.uturn.backward").frame(width: 40, height: 40) }
                .disabled(!edit.canUndo).accessibilityLabel("Undo")
            Button { edit.redo() } label: { Image(systemName: "arrow.uturn.forward").frame(width: 40, height: 40) }
                .disabled(!edit.canRedo).accessibilityLabel("Redo")
        }.tint(C.text).padding(.horizontal, 16)
    }

    private var selectBar: some View {
        HStack(spacing: 8) {
            bar("arrow.up.to.line", "To the top") { edit.moveMany(tickedRows, to: 0) }
            bar("arrow.down.to.line", "To the bottom") { edit.moveMany(tickedRows, to: edit.items.count) }
            bar("trash", "Remove") { edit.removeMany(tickedRows); ticked = [] }
        }.padding(.horizontal, 12).padding(.vertical, 8).background(C.elevated)
    }

    private func bar(_ icon: String, _ title: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            VStack(spacing: 3) {
                Image(systemName: icon)
                Text(title).font(.caption).lineLimit(1).minimumScaleFactor(0.7)
            }.frame(maxWidth: .infinity).padding(.vertical, 6)
        }.buttonStyle(.plain).foregroundColor(ticked.isEmpty ? C.dim.opacity(0.5) : C.text).disabled(ticked.isEmpty)
    }

    /// "Discard changes?" drawn by Sevbify, not as Apple's pop-up: Apple always prints the safe button in heavy
    /// type, which the owner found too loud. Same words and colours as on Android, both buttons in ordinary weight.
    private var discardQuestion: some View {
        ZStack {
            Color.black.opacity(0.55).ignoresSafeArea().onTapGesture { askDiscard = false }
                .accessibilityHidden(true)
            VStack(alignment: .leading, spacing: 12) {
                Text("Discard changes?").font(.title3.weight(.semibold)).foregroundColor(C.text)
                    .accessibilityAddTraits(.isHeader)
                Text("If you go back now, the changes you made to this playlist won't be saved.")
                    .font(.subheadline).foregroundColor(C.dim).fixedSize(horizontal: false, vertical: true)
                HStack(spacing: 24) {
                    Spacer(minLength: 0)
                    Button("Keep editing") { askDiscard = false }.foregroundColor(C.text)
                    Button("Discard") { askDiscard = false; dismiss() }.foregroundColor(.red)
                }.font(.body).padding(.top, 6)
            }
            .padding(22).frame(maxWidth: 320)
            .background(C.elevated).clipShape(RoundedRectangle(cornerRadius: 18))
            .padding(.horizontal, 28)
            .accessibilityElement(children: .contain).accessibilityAddTraits(.isModal)
        }
    }

    var body: some View {
        NavigationStack {
            VStack(spacing: 0) {
                tools
                if edit.items.isEmpty {
                    Text("No songs left. Save to empty the playlist, or Undo.").foregroundColor(C.dim).padding(16)
                }
                List {
                    ForEach(edit.items, id: \.self) { song in row(song) }
                        .onMove { from, to in
                            // SwiftUI gives the place before the row is lifted out; the rule wants it after.
                            if let f = from.first { edit.move(from: f, to: to > f ? to - 1 : to) }
                        }
                }
                .listStyle(.plain).scrollContentBackground(.hidden)
                .environment(\.editMode, .constant(selecting ? .inactive : .active))
                if selecting { selectBar }
            }
            .background(C.bg.ignoresSafeArea())
            .navigationTitle(selecting ? (ticked.count == 1 ? "1 selected" : "\(ticked.count) selected") : "Edit playlist")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) {
                    Button { leave() } label: { Image(systemName: "xmark") }.accessibilityLabel("Close").tint(.white)
                }
                ToolbarItem(placement: .confirmationAction) {
                    Button("Save") { save() }.disabled(!(edit.changed || wasSorted)).tint(C.green)     // a sorted view can be kept as it is
                }
            }
        }
        .overlay { if askDiscard { discardQuestion } }          // over the title bar too
        .interactiveDismissDisabled(edit.changed)
        .preferredColorScheme(.dark)
        .onAppear {
            if loaded { return }
            loaded = true
            let pl = lib.playlist(id)
            base = pl?.shown ?? []
            wasSorted = OrderLogic.sortOrCustom(pl?.sort ?? "") != "custom"
            edit = OrderLogic.EditList(count: base.count)
        }
    }
}
