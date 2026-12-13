import SwiftUI
import UIKit

/// Settings, grouped like Spotify's: a heading, then rows; each row opens its own page.
struct SettingsView: View {
    @EnvironmentObject var lib: Library

    var body: some View {
        Form {
            if Smoke.value("-SEVRoute") == "pair" { PairSettingsSection() }    // screenshot for the feature tour
            Section("Listening") {
                row("Playback", "Equaliser, fades, autoplay, Canvas", "play.circle") { PlaybackSettingsPage() }
                row("Content and display", "Explicit songs, playlist borders, language", "paintpalette") { ContentSettingsPage() }
            }
            Section("Your music") {
                row("Data-saving and offline", "Where songs come from, downloads", "icloud.and.arrow.down") { OfflineSettingsPage() }
                row("Car", "CarPlay, Bluetooth", "car") { CarSettingsPage() }
                row("Your computer", "Pair with Sevbify on a computer, remote control", "desktopcomputer") { ComputerSettingsPage() }
            }
            Section("Privacy") {
                row("Privacy and profile", "Online features, your Sevbify profile", "lock") { PrivacySettingsPage() }
            }
            Section("Help") {
                row("Help and troubleshooting", "How to use Sevbify, activity log, debug log", "questionmark.circle") { HelpSettingsPage() }
                row("About and updates", "Version, updates, yt-dlp", "info.circle") { AboutSettingsPage() }
            }
        }
        .scrollContentBackground(.hidden).background(C.bg.ignoresSafeArea())
        .navigationTitle("Settings")
    }

    private func row<Page: View>(_ title: String, _ line: String, _ icon: String, @ViewBuilder _ page: @escaping () -> Page) -> some View {
        NavigationLink {
            page().environmentObject(lib)
        } label: {
            Label {
                VStack(alignment: .leading, spacing: 2) {
                    Text(title)
                    Text(line).font(.caption).foregroundColor(C.dim).lineLimit(1)
                }
            } icon: { Image(systemName: icon).foregroundColor(C.text) }
        }
    }
}

private extension View {
    func settingsPage(_ title: String) -> some View {
        self.scrollContentBackground(.hidden).background(C.bg.ignoresSafeArea()).navigationTitle(title)
            .navigationBarTitleDisplayMode(.inline)
    }
}

struct PlaybackSettingsPage: View {
    @EnvironmentObject var lib: Library
    @ObservedObject private var eq = EqualiserSettings.shared
    var body: some View {
        Form {
            Section {
                NavigationLink { EqualiserPage() } label: {
                    LabeledContent("Equaliser", value: eq.on ? eq.preset : "Off")
                }
            } footer: { Text("Sevbify's own equaliser: it shapes only Sevbify's sound, never other apps'.") }
            SoundSection()
            Section("Fade between songs") {
                Picker("Fade", selection: Binding(get: { UserDefaults.standard.integer(forKey: "sevbify.fade") },
                                                  set: { UserDefaults.standard.set($0, forKey: "sevbify.fade") })) {
                    ForEach([0, 3, 6, 9, 12], id: \.self) { Text($0 == 0 ? "Off" : "\($0) s") }
                }
                Text("The end of a song fades out and the next fades in.").font(.caption).foregroundColor(C.dim)
            }
            Section("Playback") {
                Toggle("Autoplay similar songs when your music ends", isOn: $lib.settings.autoplay)
            }
            HiddenSection()
            CanvasSettingsSection()
        }
        .settingsPage("Playback")
    }
}

struct ContentSettingsPage: View {
    @EnvironmentObject var lib: Library
    var body: some View {
        Form {
            Section { Toggle("Allow explicit songs", isOn: $lib.settings.explicitOk) }
            Section("Your Library") {
                Toggle("Show where playlists came from", isOn: $lib.settings.showPlaylistOrigin)
                Text("A coloured border around playlist pictures: grey = made in Sevbify, green = Spotify link, white = Apple Music link, purple = Deezer link, orange = SoundCloud link, pink = Jamendo link, blue = imported from a file.")
                    .font(.caption).foregroundColor(C.dim)
            }
            Section {
                Button("Language") {
                    if let u = URL(string: UIApplication.openSettingsURLString) { UIApplication.shared.open(u) }
                }
            } footer: {
                Text("Sevbify follows your iPhone's language. To use another one just for Sevbify: Settings → Sevbify → Language. Search works in every language either way.")
            }
        }
        .settingsPage("Content and display")
    }
}

struct OfflineSettingsPage: View {
    @EnvironmentObject var lib: Library
    private func setSource(_ bandcamp: Bool, _ youtube: Bool) {
        let v = bandcamp && youtube ? "Bandcamp + YouTube" : (bandcamp ? "Bandcamp only" : "YouTube only")
        lib.settings.source = v
        Task { _ = try? await Bridge.call("set_source", [v]) }
    }
    var body: some View {
        let bandcamp = lib.settings.source != "YouTube only"
        let youtube = lib.settings.source != "Bandcamp only"
        return Form {
            Section {
                // At least one stays on: switching the last one off switches the other one on.
                Toggle(isOn: Binding(get: { bandcamp }, set: { on in setSource(on, youtube || !on) })) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("Bandcamp")
                        Text("Tried first. Artists get paid there.").font(.caption).foregroundColor(C.dim)
                    }
                }.tint(C.green)
                Toggle(isOn: Binding(get: { youtube }, set: { on in setSource(bandcamp || !on, on) })) {
                    VStack(alignment: .leading, spacing: 2) {
                        Text("YouTube")
                        Text("Used when a song isn't on Bandcamp.").font(.caption).foregroundColor(C.dim)
                    }
                }.tint(C.green)
            } header: { Text("Download and stream from") } footer: { Text("At least one stays on.") }
            Section {
                Picker("Download quality", selection: $lib.settings.songQuality) {
                    Text("Best (original audio)").tag("best")
                    Text("Data saver (smaller)").tag("small")
                }
            } header: { Text("Downloads") } footer: {
                Text("Songs are saved in Files ▸ On My iPhone ▸ Sevbify ▸ Music. Downloads keep going while music plays; if you close Sevbify, unfinished ones wait for next time.")
            }
            SmartDownloadsSection()
        }
        .settingsPage("Data-saving and offline")
    }
}

struct CarSettingsPage: View {
    var body: some View {
        Form { Section("Car") { Text(CarPlayInfo.text).font(.footnote).foregroundColor(C.dim) } }.settingsPage("Car")
    }
}

struct ComputerSettingsPage: View {
    var body: some View {
        Form {
            if Smoke.value("-SEVRoute") != "pair" { PairSettingsSection() }
            RemoteControlSection()
        }
        .settingsPage("Your computer")
    }
}

struct PrivacySettingsPage: View {
    @EnvironmentObject var lib: Library
    var body: some View {
        Form {
            Section {
                Toggle("Online features", isOn: Binding(get: { lib.settings.online }, set: { v in
                    lib.settings.online = v
                    Task { _ = try? await Bridge.call("set_online", [v]) }
                }))
            } footer: {
                Text("No account, no ads, no tracking, nothing sold. Online, Sevbify only contacts what each feature needs: Deezer (search, radio, genres), Wikipedia (artist info), DuckDuckGo (only a finished search whose results look wrong, for “Did you mean”), Apple (podcast directory), Bandcamp and YouTube (full songs, downloads), Spotify, Apple Music or Deezer only when you import a link, song.link when you share, and GitHub for updates.")
            }
            ProfileSection()
        }
        .settingsPage("Privacy and profile")
    }
}

struct AboutSettingsPage: View {
    @EnvironmentObject var lib: Library
    @State private var ytdlp = ""
    @State private var python = ""
    @State private var updating = false
    @State private var updateMessage = ""
    @State private var appUpdate = ""
    var body: some View {
        Form {
            Section("About") {
                LabeledContent("Sevbify", value: Bundle.main.object(forInfoDictionaryKey: "SevbifyVersion") as? String ?? "")
                LabeledContent("Python", value: python)
                Text("Built with AI help (Anthropic's Claude). Not affiliated with Spotify, YouTube, Bandcamp, Apple or Deezer.")
                    .font(.caption).foregroundColor(C.dim)
            }
            Section {
                Button("Check for Sevbify updates") {
                    Task { appUpdate = await AppUpdates.shared.check(manual: true) }
                }
                Button("Add Sevbify to SideStore") { AppUpdates.shared.openStore("sidestore") }
                Button("Add Sevbify to AltStore") { AppUpdates.shared.openStore("altstore") }
                if !appUpdate.isEmpty { Text(appUpdate).font(.caption).foregroundColor(C.dim) }
            } header: { Text("Sevbify updates") } footer: {
                Text("Once Sevbify's source is added, SideStore or AltStore offer each new version like an App Store update. Sevbify also tells you once when a new version is out.")
            }
            Section {
                LabeledContent("yt-dlp (finds full songs)", value: ytdlp)
                Button(updating ? "Checking…" : "Update yt-dlp") {
                    updating = true
                    Task {
                        if let o = try? await Bridge.object("update_ytdlp") { updateMessage = o["message"] as? String ?? "" }
                        else { updateMessage = "Couldn't check for an update" }
                        updating = false
                        await refresh()
                    }
                }.disabled(updating)
                if !updateMessage.isEmpty { Text(updateMessage).font(.caption).foregroundColor(C.dim) }
            } header: { Text("Updates") } footer: {
                Text("YouTube changes often; a newer yt-dlp (the official release, checksum-checked) fixes most \"couldn't find the full song\" problems. It's used after Sevbify restarts.")
            }
        }
        .settingsPage("About and updates")
        .task { await refresh() }
    }

    private func refresh() async {
        if let o = try? await Bridge.object("ytdlp_info") { ytdlp = o["version"] as? String ?? "" }
        if let o = try? await Bridge.object("python_info") { python = "\(o["python"] ?? "") (\(o["platform"] ?? ""))" }
        if python.isEmpty, let e = Bridge.startError { python = e }
    }
}

/// Settings → Help and troubleshooting: how to use Sevbify, then the things to look at (or send) when something goes
/// wrong, each with Copy so no file has to be opened. Everything stays on this iPhone.
struct HelpSettingsPage: View {
    @State private var lines: [String] = []

    private var head: String {
        let version = Bundle.main.object(forInfoDictionaryKey: "SevbifyVersion") as? String ?? ""
        return "Sevbify \(version) on iOS \(UIDevice.current.systemVersion)\n\n"
    }

    var body: some View {
        Form {
            Section {
                Button { Tour.shared.showAgain() } label: {
                    Label {
                        VStack(alignment: .leading, spacing: 2) {
                            Text("How to use Sevbify").font(.body.weight(.bold)).foregroundColor(C.text)
                            Text("A short video and a picture tour.").font(.caption).foregroundColor(C.dim)
                        }
                    } icon: { Image(systemName: "play.circle.fill").font(.title).foregroundColor(C.green) }
                }
            }
            Section {
                if lines.isEmpty {
                    Text("Nothing yet. Your next import is written here.").font(.footnote).foregroundColor(C.dim)
                } else {
                    ForEach(Array(lines.enumerated()), id: \.offset) { item in
                        Text(item.element).font(.caption.monospaced()).foregroundColor(C.dim)
                    }
                }
                Button("Copy") { Task { await copy("activity_text", "Activity log copied") } }.foregroundColor(C.green)
                Button("Save as .txt") { Task { await save("activity_text", "sevbify-activity-log.txt") } }
                Button("Clear", role: .destructive) { Task { _ = try? await Bridge.call("activity_clear"); await load() } }
            } header: { Text("Activity log") } footer: { Text("Imports, in plain words: what came in, what didn't and why.") }
            Section {
                Button("Copy") { Task { await copy("debug_log_text", "Debug log copied") } }.foregroundColor(C.green)
                Button("Save as .txt") {
                    Task {
                        let f = FileManager.default.temporaryDirectory.appendingPathComponent("sevbify-debug-log.txt")
                        if (try? await Bridge.call("problem_report", [f.path])) != nil { Share.present([f]) }
                        else { Player.shared.status = "Couldn't make the debug log" }
                    }
                }
            } header: { Text("Debug log") } footer: {
                Text("The technical details to send when something breaks, kept only on this iPhone (links shortened, no email addresses). Nothing is sent anywhere.")
            }
        }
        .settingsPage("Help and troubleshooting")
        .task { await load() }
    }

    private func load() async {
        let rows = (try? await Bridge.list("activity_recent", [8])) ?? []
        lines = rows.map { r in
            let when = String((r["when"] as? String ?? "").dropFirst(5))
            return when + "  " + (r["text"] as? String ?? "")
        }
    }

    private func text(_ call: String) async -> String? {
        guard let t = (try? await Bridge.call(call)) as? String else { return nil }
        return head + t
    }

    private func copy(_ call: String, _ said: String) async {
        guard let t = await text(call) else { Player.shared.status = "Couldn't copy the log"; return }
        UIPasteboard.general.string = t
        Player.shared.status = said
    }

    private func save(_ call: String, _ name: String) async {
        guard let t = await text(call) else { Player.shared.status = "Couldn't make the file"; return }
        let f = FileManager.default.temporaryDirectory.appendingPathComponent(name)
        do { try t.write(to: f, atomically: true, encoding: .utf8); Share.present([f]) }
        catch { Player.shared.status = "Couldn't make the file" }
    }
}

/// For the automatic build: start with a screen open (-SEVTab search -SEVQuery "chris zabriskie") and, with
/// -SEVSmoke, check Python and the online features and write the result to Documents/smoke.json.
enum Smoke {
    static var args: [String] { ProcessInfo.processInfo.arguments }
    static func value(_ name: String) -> String? {
        guard let i = args.firstIndex(of: name), i + 1 < args.count else { return nil }
        return args[i + 1]
    }
    static var initialQuery: String { value("-SEVQuery") ?? "" }

    @MainActor static func runIfAsked() {
        if let tab = value("-SEVTab") {
            Library.shared.settings.noticeAccepted = true
            Library.shared.settings.tourSeen = !args.contains("-SEVTour") && !args.contains("-SEVWelcome")  // screenshots: only when asked
            Nav.current?.tab = tab == "search" ? .search : (tab == "library" ? .library : .home)
            if args.contains("-SEVTour") { Tour.shared.showAgain() }
            if args.contains("-SEVWelcome") { Tour.shared.showOnFirstStart() }
            if let r = value("-SEVRoute"), r == "settings" || r == "pair" { Nav.current?.go(.settings) }
        }
        if value("-SEVPlay") != nil { Task { await playFirstSearchResult() } }
        guard args.contains("-SEVSmoke") else { return }
        Task.detached {
            var out: [String: Any] = [:]
            out["python_start"] = Bridge.startError ?? "ok"
            out["python_info"] = (try? Bridge.callSync("python_info")) ?? "failed"
            do {
                let found = try Bridge.callSync("search", ["chris zabriskie", 5]) as? [[String: Any]] ?? []
                out["search"] = found.map { "\($0["artist"] ?? "") - \($0["title"] ?? "")" }
            } catch { out["search"] = "failed: \(error.localizedDescription)" }
            do {
                let g = try Bridge.callSync("genres") as? [[String: Any]] ?? []
                out["genres"] = g.count
            } catch { out["genres"] = "failed: \(error.localizedDescription)" }
            do {
                let r = try Bridge.callSync("radio", ["Chris Zabriskie", "Candlepower", 10]) as? [[String: Any]] ?? []
                out["radio"] = r.count
            } catch { out["radio"] = "failed: \(error.localizedDescription)" }
            out["pair_self_test"] = PairCrypto.selfTest() ? "ok" : "FAILED"
            out["equaliser_self_test"] = EqualiserTap.selfTest() ? "ok" : "FAILED"
            do {
                let o = try Bridge.callSync("resolve", ["Perturbator", "Future Club", 0]) as? [String: Any] ?? [:]
                out["full_song"] = "\(o["source"] ?? "") \((o["url"] as? String)?.prefix(40) ?? "")"
            } catch { out["full_song"] = "failed: \(error.localizedDescription)" }
            let local = await MainActor.run { Library.shared.localSongs.count }
            out["local_songs"] = local
            let data = (try? JSONSerialization.data(withJSONObject: out, options: [.prettyPrinted, .sortedKeys])) ?? Data()
            try? data.write(to: Library.documents.appendingPathComponent("smoke.json"))
        }
    }

    @MainActor static func playFirstSearchResult() async {
        let q = initialQuery.isEmpty ? "chris zabriskie" : initialQuery
        guard let songs = try? await Bridge.tracks("search", [q, 10]), let first = songs.first else { return }
        Player.shared.play(first, in: songs, source: "Search: \(q)")
        if value("-SEVPlay") == "open" { Nav.current?.nowPlaying = true }
    }
}
