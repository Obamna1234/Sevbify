import AVFoundation
import Combine
import MediaPlayer
import UIKit

/// Sevbify's queue and playback, like the other apps: a context (playlist, album, radio, search...), "Add to
/// queue" songs that play next, shuffle and repeat. Songs you have play from the iPhone; others stream in full
/// while online (found on Bandcamp, then YouTube); a 30-second clip only from the song menu (Preview). Lock screen and Control Centre work.
@MainActor
final class Player: ObservableObject {
    static let shared = Player()

    @Published private(set) var context: [Track] = []
    @Published private(set) var index = 0
    @Published var userQueue: [Track] = []
    @Published private(set) var sourceName = ""
    @Published private(set) var isPlaying = false
    @Published private(set) var loading = false
    @Published var position: Double = 0          // seconds
    @Published private(set) var duration: Double = 0
    @Published var status = ""
    @Published private(set) var isPreview = false

    var shuffle: Bool { Library.shared.settings.shuffle }
    var repeatMode: String { Library.shared.settings.repeatMode }
    var current: Track? { context.indices.contains(index) ? context[index] : nil }
    var upcoming: [Track] { context.indices.contains(index) ? Array(context[(index + 1)...]) : [] }

    private let player = AVPlayer()
    private var original: [Track] = []
    private var generation = 0
    private var failuresInARow = 0
    private var observers: [Any] = []
    private var itemObserver: AnyCancellable?
    private var artwork: (String, MPMediaItemArtwork)?

    private init() {
        try? AVAudioSession.sharedInstance().setCategory(.playback, mode: .default)
        player.automaticallyWaitsToMinimizeStalling = true
        let tick = player.addPeriodicTimeObserver(forInterval: CMTime(seconds: 0.5, preferredTimescale: 600), queue: .main) { [weak self] time in
            Task { @MainActor in
                guard let self else { return }
                if self.player.currentItem != nil { self.position = time.seconds.isFinite ? time.seconds : 0 }   // none yet: keep last time's place
                if let d = self.player.currentItem?.duration.seconds, d.isFinite, d > 0 { self.duration = d }
                self.isPlaying = self.player.timeControlStatus == .playing
                if let t = self.current, t.isItem, self.position > 5 { Library.shared.resume[t.itemKey] = self.position }
                if self.isPlaying, Date().timeIntervalSince(self.lastRemembered) > 10 { self.remember(SessionLogic.playing) }
                if let at = self.sleepAt, Date() >= at { self.sleepAt = nil; self.pause(); self.status = "☾ Sleep timer: music stopped" }
                // Fade between songs (Settings): the end fades out and the next song fades in.
                let fade = Double(UserDefaults.standard.integer(forKey: "sevbify.fade"))
                if fade > 0, let t = self.current, !t.isItem, self.duration > fade * 3 {
                    let left = self.duration - self.position
                    self.player.volume = Float(self.position < fade ? max(0.05, self.position / fade) : (left < fade ? max(0, left / fade) : 1))
                } else if self.player.volume != 1 { self.player.volume = 1 }
            }
        }
        observers.append(tick)
        let nc = NotificationCenter.default
        observers.append(nc.addObserver(forName: .AVPlayerItemDidPlayToEndTime, object: nil, queue: .main) { [weak self] note in
            Task { @MainActor in
                guard let self, (note.object as? AVPlayerItem) === self.player.currentItem else { return }
                if let t = self.current, t.isItem { Library.shared.resume[t.itemKey] = nil; Shows.shared.setPlayed(t, true) }
                self.advance(auto: true)
            }
        })
        observers.append(nc.addObserver(forName: AVAudioSession.interruptionNotification, object: nil, queue: .main) { [weak self] note in
            Task { @MainActor in
                guard let self, let raw = note.userInfo?[AVAudioSessionInterruptionTypeKey] as? UInt,
                      AVAudioSession.InterruptionType(rawValue: raw) == .ended else { return }
                let opts = note.userInfo?[AVAudioSessionInterruptionOptionKey] as? UInt ?? 0
                if AVAudioSession.InterruptionOptions(rawValue: opts).contains(.shouldResume) { self.player.play() }
            }
        })
        setUpRemoteCommands()
        observers.append(nc.addObserver(forName: UIApplication.didBecomeActiveNotification, object: nil, queue: .main) { [weak self] _ in
            Task { @MainActor in self?.cameBack() }
        })
        restoreSession()
    }

    // --- carrying on after the app was left or closed -------------------------------------------------------
    /// What you were listening to (or had just chosen), in a small file of its own on this iPhone. It never leaves the
    /// phone and is not part of the profile backup.
    private struct Saved: Codable {
        var state: String, savedAt: Double, source: String, index: Int, position: Double, tracks: [Track]
    }
    private static var sessionFile: URL {
        FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("session.json")
    }
    /// The song you chose that hasn't started yet (its matchKey); "" once it plays or you stop it.
    private var asked = ""
    private var restoredAt: (key: String, seconds: Double)?
    private var lastRemembered = Date.distantPast

    private func remember(_ state: String) {
        guard let range = SessionLogic.window(size: context.count, index: index), current != nil else { return }
        lastRemembered = Date()
        let saved = Saved(state: state, savedAt: Date().timeIntervalSince1970, source: sourceName, index: index - range.lowerBound,
                          position: state == SessionLogic.finding ? 0 : max(0, position), tracks: Array(context[range]))
        let url = Self.sessionFile
        DispatchQueue.global(qos: .utility).async {       // never on the main thread; a full disk must not stop the music
            guard let data = try? JSONEncoder().encode(saved) else { return }
            try? FileManager.default.createDirectory(at: url.deletingLastPathComponent(), withIntermediateDirectories: true)
            try? data.write(to: url, options: .atomic)
        }
    }

    /// The app opened: a song still being found a moment ago is found and played; otherwise the song you were on is
    /// shown again, paused, with its queue (press play to carry on from where it was).
    private func restoreSession() {
        guard let attrs = try? FileManager.default.attributesOfItem(atPath: Self.sessionFile.path),
              (attrs[.size] as? Int ?? 0) < 4_000_000,
              let data = try? Data(contentsOf: Self.sessionFile),
              let saved = try? JSONDecoder().decode(Saved.self, from: data) else { return }      // damaged = no session
        let tracks = Array(saved.tracks.prefix(SessionLogic.keep)).filter { !$0.title.isEmpty }
        let what = SessionLogic.onOpen(state: saved.state, savedAt: saved.savedAt, now: Date().timeIntervalSince1970, songs: tracks.count)
        guard what != "none" else { return }
        original = tracks
        context = tracks
        index = min(max(saved.index, 0), tracks.count - 1)
        sourceName = String(saved.source.prefix(200))
        guard let t = current else { return }
        if what == "continue" { startCurrent(); return }
        duration = Double(t.durationMs) / 1000
        position = SessionLogic.startAt(saved: saved.position, length: duration)
        if position > 0 { restoredAt = (t.matchKey, position) }
    }

    /// Sevbify is in front again: if the song you chose was never found (iOS froze the search while Sevbify was
    /// away, or the connection was cut), find it now.
    private func cameBack() {
        if SessionLogic.retryOnReturn(asked: asked, current: current?.matchKey ?? "", looking: loading, playing: isPlaying) {
            startCurrent()
        }
    }

    // --- choosing what plays ----------------------------------------------------------------------------------
    func play(_ track: Track, in list: [Track], source: String) {
        var items = list.isEmpty ? [track] : list
        var start = items.firstIndex(where: { $0.uid == track.uid }) ?? items.firstIndex(where: { $0.matchKey == track.matchKey }) ?? 0
        original = items
        if shuffle && !items.allSatisfy({ $0.isItem }) {
            let first = items.remove(at: start)
            items = [first] + items.shuffled()
            start = 0
        }
        context = items
        index = start
        sourceName = source
        failuresInARow = 0
        startCurrent()
    }

    func playAll(_ list: [Track], source: String, shuffled: Bool = false) {
        guard !list.isEmpty else { return }
        if shuffled != shuffle { Library.shared.settings.shuffle = shuffled }
        play(shuffled ? list.randomElement()! : list[0], in: list, source: source)
    }

    func addToQueue(_ t: Track) { userQueue.append(t.fresh()); status = "Added to queue" }
    func playNext(_ t: Track) { userQueue.insert(t.fresh(), at: 0); status = "Plays next" }

    func jump(to t: Track) {
        if let i = context.firstIndex(where: { $0.uid == t.uid }) { index = i; startCurrent() }
        else if let i = userQueue.firstIndex(where: { $0.uid == t.uid }) {
            let picked = userQueue.remove(at: i)
            context.insert(picked, at: min(index + 1, context.count)); index += 1; startCurrent()
        }
    }

    // --- controls -------------------------------------------------------------------------------------------
    func toggle() {
        if current == nil { return }
        if player.currentItem == nil { startCurrent(); return }
        if player.timeControlStatus == .playing { player.pause() } else { activate(); player.play() }
        isPlaying.toggle()
        updateNowPlaying()
        remember(isPlaying ? SessionLogic.playing : SessionLogic.paused)
    }

    func pause() { player.pause(); isPlaying = false; asked = ""; updateNowPlaying(); remember(SessionLogic.paused) }

    // --- Sleep timer and speed (podcasts and audiobooks) ---------------------------------------------------
    @Published var sleepAt: Date?
    @Published var sleepAtEnd = false
    @Published var speed: Float = 1

    func setSleep(minutes: Int?) {
        sleepAtEnd = minutes == -1
        sleepAt = (minutes ?? 0) > 0 ? Date().addingTimeInterval(Double(minutes!) * 60) : nil
        status = minutes == nil ? "Sleep timer off" : minutes == -1 ? "☾ Music stops at the end of this one"
            : "☾ Music stops in \(minutes!) minutes"
    }

    func setSpeed(_ s: Float) {
        speed = min(3, max(0.5, s))
        player.defaultRate = current?.isItem == true ? speed : 1       // play() uses it from now on
        if current?.isItem == true, isPlaying { player.rate = speed }
    }

    func next() { radioSkipFeedback(); advance(auto: false) }

    func previous() {
        if position > 3 || index == 0 { seek(to: 0); return }
        index -= 1
        startCurrent()
    }

    func seek(to seconds: Double) {
        player.seek(to: CMTime(seconds: seconds, preferredTimescale: 600))
        position = seconds
        updateNowPlaying()
    }

    /// Smart Shuffle, like Spotify's: shuffle → smart shuffle → off. Smart adds a recommended song after every few of
    /// yours (song radio from a few of them, via the shared core); turning it off takes them out again.
    @Published private(set) var smartShuffle = false
    private var smartIDs = Set<UUID>()

    private func addSmartSongs() {
        let mine = context.filter { !smartIDs.contains($0.uid) && !$0.isItem }
        guard !mine.isEmpty else { return }
        Task {
            guard let recs = try? await Bridge.tracks("recommend", [Bridge.json(mine.prefix(500).map(\.dict)), 20]),
                  smartShuffle, !recs.isEmpty else { return }
            let ok = Library.shared.settings.explicitOk ? recs : recs.filter { !$0.explicit }
            let head = Array(context.prefix(index + 1)), rest = Array(context.dropFirst(index + 1))
            var out: [Track] = [], r = 0
            for (i, t) in rest.enumerated() {
                out.append(t)
                if i % 3 == 2, r < ok.count { smartIDs.insert(ok[r].uid); out.append(ok[r]); r += 1 }
            }
            while r < ok.count && out.count < 3 { smartIDs.insert(ok[r].uid); out.append(ok[r]); r += 1 }
            context = head + out
        }
    }

    func toggleShuffle() {
        if shuffle && !smartShuffle && Library.shared.settings.online && !context.allSatisfy({ $0.isItem }) {
            smartShuffle = true
            status = "Smart Shuffle: recommendations mixed in"
            addSmartSongs()
            return
        }
        if smartShuffle {
            smartShuffle = false
            let cur = current
            context.removeAll { smartIDs.contains($0.uid) && $0.uid != cur?.uid }
            index = context.firstIndex { $0.uid == cur?.uid } ?? 0
            smartIDs.removeAll()
        }
        Library.shared.settings.shuffle.toggle()
        guard let cur = current else { return }
        if shuffle && !context.allSatisfy({ $0.isItem }) {
            let head = Array(context.prefix(index + 1)), rest = Array(context.dropFirst(index + 1)).shuffled()
            context = head + rest
        } else if !original.isEmpty {
            context = original
            index = context.firstIndex(where: { $0.uid == cur.uid }) ?? 0
        }
    }

    func cycleRepeat() {
        let next = ["off": "all", "all": "one"][repeatMode] ?? "off"
        Library.shared.settings.repeatMode = next
    }

    // --- radio ----------------------------------------------------------------------------------------------
    func startRadio(_ seed: Track, autoplay: Bool = false) {
        status = "Starting \(seed.title) Radio…"
        Task {
            do {
                var songs = try await Bridge.tracks("radio", [seed.artist, seed.title, 50])
                if !Library.shared.settings.explicitOk { songs = songs.filter { !$0.explicit } }
                songs = songs.filter { !Hidden.shared.isHidden($0) }
                guard !songs.isEmpty else { status = "No radio for this song"; return }
                let list = autoplay ? songs : [seed.fresh()] + songs
                Library.shared.settings.shuffle = false
                play(list[0], in: list, source: "\(seed.title) Radio")
                status = autoplay ? "Autoplay: \(seed.title) Radio" : ""
                if !autoplay { Nav.current?.go(.radio("\(seed.title) Radio", list)) }   // its own page, like Spotify
            } catch {
                status = "Radio needs the internet (\(error.localizedDescription))"
            }
        }
    }

    /// Skipping a radio song in its first 30 s: less of that artist for the rest of this radio, like Spotify.
    /// Kept in memory only (nothing saved or sent). Same rule as the Windows and Android apps.
    private func radioSkipFeedback() {
        guard let t = current, sourceName.hasSuffix(" Radio"), userQueue.isEmpty, !t.isItem, index > 0,
              position < 30 else { return }
        let artist = t.artist.trimmingCharacters(in: .whitespaces).lowercased()
        let rest = Array(context.dropFirst(index + 1))
        let kept = rest.filter { $0.artist.trimmingCharacters(in: .whitespaces).lowercased() != artist }
        guard kept.count != rest.count, kept.count >= 5 else { return }
        let removed = Set(rest.filter { !kept.contains($0) }.map { $0.uid })
        context = Array(context.prefix(index + 1)) + kept
        original.removeAll { removed.contains($0.uid) }
        status = "Got it: less \(t.artist) on this radio"
    }

    // --- moving through the queue ---------------------------------------------------------------------------
    private func advance(auto: Bool, failed: Bool = false) {
        if auto && !failed && sleepAtEnd {
            sleepAtEnd = false
            pause()
            status = "☾ Sleep timer: music stopped"
            return
        }
        if failed {
            failuresInARow += 1
            if failuresInARow >= max(1, context.count + userQueue.count) {
                pause()
                status = Library.shared.settings.online ? "Nothing in this list could be played"
                    : "You're offline and none of these songs are downloaded"
                return
            }
        } else { failuresInARow = 0 }
        if auto && repeatMode == "one" && !failed { seek(to: 0); player.play(); return }
        if !userQueue.isEmpty {
            let t = userQueue.removeFirst()
            context.insert(t, at: min(index + 1, context.count))
            index += 1
            startCurrent(); return
        }
        // Hidden songs and artists (Hidden.swift) are skipped when the music moves on by itself or with Next.
        var next = index + 1
        while next < context.count && Hidden.shared.isHidden(context[next]) { next += 1 }
        if next < context.count { index = next; startCurrent(); return }
        if !context.isEmpty && (repeatMode == "all" || (!auto && !failed)),
           let first = context.firstIndex(where: { !Hidden.shared.isHidden($0) }) { index = first; startCurrent(); return }
        let s = Library.shared.settings
        if auto, s.autoplay, s.online, let last = current, !last.isItem {
            startRadio(last, autoplay: true)            // keep playing similar songs, like Spotify
        } else {
            pause()
        }
    }

    // --- getting a song to play -----------------------------------------------------------------------------
    private func activate() { try? AVAudioSession.sharedInstance().setActive(true) }

    /// A streamed song the player was refused (e.g. YouTube refused that link) is looked up once more with a fresh
    /// link before it's skipped.
    private var retriedKey = ""
    private var streamedURL = ""

    private func startCurrent() {
        guard let t = current else { return }
        let line = "\(t.artist) - \(t.title)"
        Task { _ = try? await Bridge.call("log_event", ["play", line]) }     // the debug log, on this iPhone only
        Task { try? await Task.sleep(nanoseconds: 5_000_000_000); await MainActor.run { SmartDownloads.shared.check() } }
        prefetchAround()
        CanvasLoop.shared.songChanged(t)
        player.defaultRate = t.isItem ? speed : 1              // podcasts and audiobooks keep your speed
        if retriedKey != t.matchKey + ":retry" { retriedKey = "" }
        generation += 1
        let gen = generation
        player.pause()
        player.replaceCurrentItem(with: nil)
        if restoredAt?.key != t.matchKey { restoredAt = nil }
        position = restoredAt?.seconds ?? Double(Library.shared.resume[t.itemKey] ?? 0)
        duration = Double(t.durationMs) / 1000
        // Chosen in the app (not a skip from CarPlay or the lock screen, which must keep moving through the queue).
        asked = UIApplication.shared.applicationState == .active ? t.matchKey : ""
        remember(SessionLogic.finding)
        loading = true
        isPreview = false
        status = ""
        updateNowPlaying()
        if !t.isItem { Library.shared.addRecent(t) }
        // Skipping with CarPlay / the steering wheel / headphones while another app is in front: nothing plays while
        // the next song is found, and iOS may freeze an app that isn't playing. Ask for time to finish (ended below).
        let bgTime = BackgroundTime("Sevbify next song")
        Task {
            defer { bgTime.end() }
            do {
                let (asset, preview) = try await resolve(t)
                guard gen == generation else { return }
                let item = AVPlayerItem(asset: asset)
                if EqualiserTap.isOn, let mix = await EqualiserTap.audioMix(for: asset) { item.audioMix = mix }  // Settings → Equaliser
                guard gen == generation else { return }
                itemObserver = item.publisher(for: \.status).receive(on: DispatchQueue.main).sink { [weak self] st in
                    Task { @MainActor in
                        guard let self, gen == self.generation else { return }
                        if st == .failed {
                            if !t.isItem, !self.streamedURL.isEmpty, self.retriedKey.isEmpty {
                                self.retriedKey = t.matchKey + ":retry"
                                let failedURL = self.streamedURL
                                self.status = "That link didn't play, trying another…"
                                Task {
                                    _ = try? await Bridge.call("link_failed", [failedURL])
                                    await MainActor.run { self.startCurrent() }
                                }
                                return
                            }
                            self.loading = false
                            self.status = "Couldn't play \(t.title): \(item.error?.localizedDescription ?? "unknown error")"
                            self.advance(auto: true, failed: true)
                        } else if st == .readyToPlay {
                            self.loading = false
                        }
                    }
                }
                activate()
                player.replaceCurrentItem(with: item)
                if let at = Library.shared.resume[t.itemKey], at > 5 {
                    _ = await player.seek(to: CMTime(seconds: at, preferredTimescale: 600))
                } else if let r = restoredAt, r.key == t.matchKey, !t.isItem {       // the song from last time: where it was
                    _ = await player.seek(to: CMTime(seconds: r.seconds, preferredTimescale: 600))
                }
                restoredAt = nil
                guard gen == generation else { return }
                player.play()
                isPlaying = true
                asked = ""
                remember(SessionLogic.playing)
                isPreview = preview
                if preview { status = "30-second preview (full song not found)" }
                updateNowPlaying()
            } catch {
                guard gen == generation else { return }
                loading = false
                // Not found while Sevbify was away (iOS cuts a hidden app's connection): it is found again when you
                // are back, instead of skipping through the queue behind your back.
                if asked == t.matchKey && UIApplication.shared.applicationState != .active {
                    status = "Will carry on when you're back in Sevbify"
                    return
                }
                asked = ""
                status = "Couldn't play \(t.title): \(error.localizedDescription)"
                advance(auto: true, failed: true)
            }
        }
    }

    private struct NoSource: LocalizedError {
        let errorDescription: String?
    }

    /// While a song plays, find the next three songs (and the one before) online in the background, like Spotify
    /// loading the next song early: the shared core remembers each result for 30 minutes, so Next / Previous start
    /// straight away instead of after the search. Only the lookup; no audio is downloaded. A tap on Next while a
    /// lookup is still running joins it instead of starting again.
    /// A page of songs is open (a playlist, an album, search results): look up the first few streamed songs while
    /// you look, so tapping one starts at once (like the computer and Android). A newer page or a play replaces it.
    private var warmGen = 0
    func warmUp(_ songs: [Track]) {
        let lib = Library.shared
        guard lib.settings.online, lib.settings.streamFull else { return }
        let todo = songs.filter { !$0.isItem && $0.streamUrl.isEmpty && lib.localFor($0) == nil }.prefix(3)
        guard !todo.isEmpty else { return }
        warmGen += 1
        let gen = warmGen
        Task.detached(priority: .utility) { [weak self] in
            try? await Task.sleep(nanoseconds: 800_000_000)
            for t in todo {
                guard let self, await self.warmGen == gen else { return }
                _ = try? await Bridge.object("resolve", [t.artist, t.title, t.durationMs, ""])
            }
        }
    }

    private func prefetchAround() {
        warmGen += 1                                   // you played something: the page's warm-up stops
        let lib = Library.shared
        guard lib.settings.online, lib.settings.streamFull else { return }
        let ahead = Array((userQueue + upcoming).prefix(3)) + (index > 0 && context.indices.contains(index - 1) ? [context[index - 1]] : [])
        let todo = ahead.filter { !$0.isItem && $0.streamUrl.isEmpty && lib.localFor($0) == nil }
        guard !todo.isEmpty else { return }
        let gen = generation
        Task.detached(priority: .utility) { [weak self] in
            try? await Task.sleep(nanoseconds: 300_000_000)
            for t in todo {
                guard let self, await self.generation == gen else { return }      // a new song: its own prefetch runs
                _ = try? await Bridge.object("resolve", [t.artist, t.title, t.durationMs, ""])
            }
        }
    }

    /// (what to play, is it only a preview)
    private func resolve(_ t: Track) async throws -> (AVURLAsset, Bool) {
        let lib = Library.shared
        streamedURL = ""
        if let local = lib.localFor(t), let url = lib.url(for: local), FileManager.default.fileExists(atPath: url.path) {
            return (AVURLAsset(url: url), false)
        }
        guard lib.settings.online else { throw NoSource(errorDescription: "you're offline and it isn't downloaded") }
        if !t.streamUrl.isEmpty {
            // A link from outside (an episode from a feed, a chapter, a link from an imported file) is never given to
            // the player as it is: the player would follow whatever the site answers, also to a device on your own
            // network. It is played THROUGH Sevbify's core: an address on this iPhone (127.0.0.1), where the core
            // fetches the sound with every connection and redirect checked.
            return (Player.plainAsset(try await Player.checkedStream(httpsFirst(t.streamUrl))), false)
        }
        if t.source == "youtube", !t.pageUrl.isEmpty {
            let o = try await Bridge.object("youtube_stream", [t.pageUrl, false])
            return (try asset(o), false)
        }
        // Always the full song: a 30-second clip only plays from the song menu's Preview, never in its place.
        do {
            let o = try await Bridge.object("resolve", [t.artist, t.title, t.durationMs, t.source == "soundcloud" ? t.pageUrl : ""])
            streamedURL = (o["url"] as? String) ?? ""
            return (try asset(o), false)
        } catch {
            #if DEBUG
            NSLog("Sevbify: full song not found for %@: %@", t.title, error.localizedDescription)
            #endif
            throw NoSource(errorDescription: "full song not found")
        }
    }

    private func asset(_ o: [String: Any]) throws -> AVURLAsset {
        guard let s = o["url"] as? String, let url = URL(string: s) else { throw NoSource(errorDescription: "no link") }
        let headers = (o["headers"] as? [String: String]) ?? [:]
        return AVURLAsset(url: url, options: headers.isEmpty ? nil : ["AVURLAssetHTTPHeaderFieldsKey": headers])
    }

    /// The address on this iPhone (served by the core's checked relay) to play an outside link from. Throws if the
    /// link isn't on the open internet.
    /// A sound file from outside (through the checked relay), opened so that only what is IN that file is played: a
    /// file that says "my sound is at another address" is not followed there (it fails to load instead).
    static func plainAsset(_ url: URL) -> AVURLAsset {
        AVURLAsset(url: url, options: [AVURLAssetReferenceRestrictionsKey: AVAssetReferenceRestrictions.forbidAll.rawValue])
    }

    static func checkedStream(_ link: String) async throws -> URL {
        let o = try await Bridge.object("checked_stream", [link])
        guard let s = o["url"] as? String, let url = URL(string: s) else {
            throw NoSource(errorDescription: "its link couldn't be checked")
        }
        return url
    }

    private func httpsFirst(_ s: String) -> String { s.hasPrefix("http://") ? "https://" + s.dropFirst(7) : s }

    // --- lock screen / Control Centre -----------------------------------------------------------------------
    private func setUpRemoteCommands() {
        let c = MPRemoteCommandCenter.shared()
        c.playCommand.addTarget { [weak self] _ in Task { @MainActor in self?.activate(); self?.player.play(); self?.isPlaying = true }; return .success }
        c.pauseCommand.addTarget { [weak self] _ in Task { @MainActor in self?.pause() }; return .success }
        c.togglePlayPauseCommand.addTarget { [weak self] _ in Task { @MainActor in self?.toggle() }; return .success }
        c.nextTrackCommand.addTarget { [weak self] _ in Task { @MainActor in self?.next() }; return .success }
        c.previousTrackCommand.addTarget { [weak self] _ in Task { @MainActor in self?.previous() }; return .success }
        c.changePlaybackPositionCommand.addTarget { [weak self] e in
            if let e = e as? MPChangePlaybackPositionCommandEvent { Task { @MainActor in self?.seek(to: e.positionTime) } }
            return .success
        }
        // Podcasts and audiobooks: 15 seconds back / forward on the lock screen, like Spotify's.
        c.skipBackwardCommand.preferredIntervals = [15]
        c.skipForwardCommand.preferredIntervals = [15]
        c.skipBackwardCommand.addTarget { [weak self] _ in
            Task { @MainActor in if let s = self { s.seek(to: max(0, s.position - 15)) } }; return .success
        }
        c.skipForwardCommand.addTarget { [weak self] _ in
            Task { @MainActor in if let s = self { s.seek(to: min(max(0, s.duration - 1), s.position + 15)) } }; return .success
        }
        // Liked Songs from the lock screen and Control Centre.
        c.likeCommand.localizedTitle = "Add to Liked Songs"
        c.likeCommand.localizedShortTitle = "Like"
        c.likeCommand.addTarget { [weak self] _ in
            Task { @MainActor in
                if let t = self?.current, !t.isItem { Library.shared.toggleLike(t); self?.updateNowPlaying() }
            }
            return .success
        }
    }

    private func updateNowPlaying() {
        guard let t = current else { MPNowPlayingInfoCenter.default().nowPlayingInfo = nil; return }
        var info: [String: Any] = [
            MPMediaItemPropertyTitle: t.title, MPMediaItemPropertyArtist: t.artist,
            MPMediaItemPropertyAlbumTitle: t.album,
            MPMediaItemPropertyPlaybackDuration: duration,
            MPNowPlayingInfoPropertyElapsedPlaybackTime: position,
            MPNowPlayingInfoPropertyPlaybackRate: isPlaying ? Double(t.isItem ? speed : 1) : 0.0,
            MPNowPlayingInfoPropertyDefaultPlaybackRate: Double(t.isItem ? speed : 1),
        ]
        let c = MPRemoteCommandCenter.shared()
        c.skipBackwardCommand.isEnabled = t.isItem
        c.skipForwardCommand.isEnabled = t.isItem
        c.likeCommand.isEnabled = !t.isItem
        c.likeCommand.isActive = !t.isItem && Library.shared.isLiked(t)
        if let (key, art) = artwork, key == t.art { info[MPMediaItemPropertyArtwork] = art }
        MPNowPlayingInfoCenter.default().nowPlayingInfo = info
        let wanted = t.art
        if !wanted.isEmpty && artwork?.0 != wanted, let url = safeImageURL(wanted) {
            Task {
                let found: UIImage?
                if url.isFileURL { found = UIImage(contentsOfFile: url.path) } else { found = await GuardedPictures.image(url) }
                guard let img = found else { return }
                let art = MPMediaItemArtwork(boundsSize: img.size) { _ in img }
                artwork = (wanted, art)
                if current?.art == wanted { updateNowPlaying() }
            }
        }
    }
}


/// A little time from iOS to finish something while Sevbify is in the background (always ended: when done, or when
/// iOS says the time is up, whichever comes first). Both happen on the main thread.
final class BackgroundTime: @unchecked Sendable {
    private var id = UIBackgroundTaskIdentifier.invalid

    init(_ name: String) {
        id = UIApplication.shared.beginBackgroundTask(withName: name) { [weak self] in self?.end() }
    }

    func end() {
        guard id != .invalid else { return }
        UIApplication.shared.endBackgroundTask(id)
        id = .invalid
    }
}
