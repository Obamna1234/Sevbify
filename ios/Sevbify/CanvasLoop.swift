import AVFoundation
import CryptoKit
import Network
import SwiftUI

/// Canvas on iPhone, like the PC (core/canvas_loops.py) and Android: a silent 8-second loop from the song's official
/// music video. The shared core finds the video and where the loop starts; the clip is cut here with Apple's own
/// export tool (no re-encoding), so only those seconds are fetched. Streamed songs' clips live in a size-limited
/// cache; a downloaded song keeps its clip so it loops offline. Settings → Canvas turns it off.
@MainActor
final class CanvasLoop: ObservableObject {
    static let shared = CanvasLoop()
    @Published var current: URL?
    @Published var showCover = false          // you chose "Cover" in Now Playing (until you choose Canvas again)
    @AppStorage("sevbify.canvas.on") var on = true
    @AppStorage("sevbify.canvas.limit") var limitMb = 200
    @AppStorage("sevbify.canvas.keep") var keepDownloads = true
    let player = AVQueuePlayer()
    private var looper: AVPlayerLooper?
    private var busy = Set<String>()
    private var noLoop = Set<String>()        // looked at this session: its music video is only a still picture
    private var swept = false

    /// Now Playing (where the loop shows) is on screen. On mobile data or a hotspot a new clip is only fetched while
    /// it is: in a pocket or a car nobody sees the loop, so it costs data for nothing. On Wi-Fi it's fetched ahead,
    /// as before, so it's ready when you open Now Playing.
    var watching = false {
        didSet { if watching && !oldValue && current == nil { songChanged(Player.shared.current) } }
    }
    private var metered = true
    private let monitor = NWPathMonitor()

    private init() {
        player.isMuted = true
        monitor.pathUpdateHandler = { path in
            let m = path.isExpensive || path.isConstrained
            Task { @MainActor in CanvasLoop.shared.metered = m }
        }
        monitor.start(queue: DispatchQueue(label: "sevbify.canvas"))
    }

    nonisolated static func norm(_ s: String) -> String {
        s.lowercased().components(separatedBy: CharacterSet.alphanumerics.inverted).filter { !$0.isEmpty }.joined(separator: " ")
    }
    nonisolated static func key(_ artist: String, _ title: String) -> String {
        let d = Insecure.SHA1.hash(data: Data("\(norm(artist))|\(norm(title))".utf8))
        return String(d.map { String(format: "%02x", $0) }.joined().prefix(24))
    }
    private var cacheDir: URL {
        let u = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0].appendingPathComponent("canvas")
        try? FileManager.default.createDirectory(at: u, withIntermediateDirectories: true)
        return u
    }
    private var keptDir: URL {
        let u = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0].appendingPathComponent("canvas-kept")
        try? FileManager.default.createDirectory(at: u, withIntermediateDirectories: true)
        var v = URLResourceValues(); v.isExcludedFromBackup = true
        var copy = u; try? copy.setResourceValues(v)
        return u
    }

    func clip(for t: Track) -> URL? {
        let k = Self.key(t.artist, t.title)
        for dir in [keptDir, cacheDir] {
            let f = dir.appendingPathComponent("\(k).mp4")
            if let size = (try? FileManager.default.attributesOfItem(atPath: f.path)[.size]) as? Int, size > 10_000 {
                try? FileManager.default.setAttributes([.modificationDate: Date()], ofItemAtPath: f.path)
                return f
            }
        }
        return nil
    }

    func songChanged(_ t: Track?) {
        current = nil
        if !swept { swept = true; sweepStills() }
        guard let t, !t.isItem, on else { stop(); return }
        if let f = clip(for: t) { show(f); return }
        stop()
        guard Library.shared.settings.online, !t.artist.isEmpty, t.artist != "Unknown Artist" else { return }
        // iPhone almost full: no new loops (the ones already kept still play). Under 500 MB free.
        let free = (try? cacheDir.resourceValues(forKeys: [.volumeAvailableCapacityForImportantUsageKey]))?
            .volumeAvailableCapacityForImportantUsage ?? Int64.max
        guard free > 500 * 1_048_576 else { return }
        let k = Self.key(t.artist, t.title)
        guard watching || !metered else { return }           // on mobile data: fetched when Now Playing is opened
        guard !busy.contains(k), !noLoop.contains(k) else { return }
        busy.insert(k)
        Task {
            defer { busy.remove(k) }
            guard let src = try? await Bridge.object("canvas_source", [t.artist, t.title, t.durationMs]),
                  let urlString = src["url"] as? String, urlString.hasPrefix("https://"), let url = URL(string: urlString)
            else { return }
            let headers = src["headers"] as? [String: String] ?? [:]
            let start = src["start"] as? Double ?? 30
            let out = cacheDir.appendingPathComponent("\(k).mp4")
            let made = await Self.cut(url: url, headers: headers, start: start, to: out)
            if made == .made {
                trim()
                if lib(isDownloaded: t) { keep(t) }
                if let now = Player.shared.current, Self.key(now.artist, now.title) == k { show(out) }
            } else if made == .still {
                noLoop.insert(k)                      // a still picture: not fetched again and again for nothing
            }                                         // (a failed download is tried again next time, as before)
        }
    }

    /// True when a clip's picture doesn't move. A video is a few whole pictures (key frames) with the changes between
    /// them; in a video of a still picture the changes are almost empty, however big the pictures are. (beta.53
    /// showed the cover of "The Turk" by Quakers as its Canvas: its music video is the cover, standing still, and it
    /// was too detailed for the size rule alone.) Can't tell: false, the clip is kept.
    nonisolated static func isStill(_ file: URL) async -> Bool {
        let asset = AVURLAsset(url: file)
        guard let track = try? await asset.loadTracks(withMediaType: .video).first,
              let reader = try? AVAssetReader(asset: asset) else { return false }
        let output = AVAssetReaderTrackOutput(track: track, outputSettings: nil)      // frames as stored, not decoded
        output.alwaysCopiesSampleData = false
        guard reader.canAdd(output) else { return false }
        reader.add(output)
        guard reader.startReading() else { return false }
        var moving = 0, between = 0, frames = 0
        var first = Double.infinity, last = 0.0
        while frames < 4000, let sample = output.copyNextSampleBuffer() {
            frames += 1
            guard CMSampleBufferGetNumSamples(sample) > 0 else { continue }
            let t = CMSampleBufferGetPresentationTimeStamp(sample).seconds
            if t.isFinite { first = min(first, t); last = max(last, t) }
            let notes = CMSampleBufferGetSampleAttachmentsArray(sample, createIfNecessary: false) as? [[CFString: Any]]
            if (notes?.first?[kCMSampleAttachmentKey_NotSync] as? Bool) == true {
                moving += CMSampleBufferGetTotalSampleSize(sample)
                between += 1
            }
        }
        reader.cancelReading()
        guard between > 0, first.isFinite else { return false }       // every frame a whole picture: can't tell this way
        guard PlaylistLogic.stillPicture(movingBytes: moving, seconds: last - first) else { return false }
        // Little between the pictures can also be a dark or very calm video. Three frames from across the clip
        // settle it: a still only when they look the same. (Frames can't be read: the rule above decides.)
        return await framesSame(file) ?? true
    }

    /// Do three frames from across the clip show the same picture? nil when they can't be read.
    nonisolated static func framesSame(_ file: URL) async -> Bool? {
        let asset = AVURLAsset(url: file)
        guard let length = try? await asset.load(.duration), length.seconds.isFinite, length.seconds >= 2 else { return nil }
        let maker = AVAssetImageGenerator(asset: asset)
        maker.appliesPreferredTrackTransform = true
        maker.maximumSize = CGSize(width: 96, height: 96)
        maker.requestedTimeToleranceBefore = .zero            // the frame at that moment, not the nearest key picture
        maker.requestedTimeToleranceAfter = .zero
        var shots: [[UInt8]] = []
        for part in [0.1, 0.5, 0.9] {
            let at = CMTime(seconds: length.seconds * part, preferredTimescale: 600)
            guard let frame = try? maker.copyCGImage(at: at, actualTime: nil), let px = small(frame) else { return nil }
            shots.append(px)
        }
        return PlaylistLogic.samePictures(shots)
    }

    /// A frame as 32 x 18 pixels of four bytes (red, green, blue, unused).
    nonisolated static func small(_ image: CGImage) -> [UInt8]? {
        let w = 32, h = 18
        guard let ctx = CGContext(data: nil, width: w, height: h, bitsPerComponent: 8, bytesPerRow: w * 4,
                                  space: CGColorSpaceCreateDeviceRGB(),
                                  bitmapInfo: CGImageAlphaInfo.noneSkipLast.rawValue) else { return nil }
        ctx.interpolationQuality = .medium
        ctx.draw(image, in: CGRect(x: 0, y: 0, width: w, height: h))
        guard let data = ctx.data else { return nil }
        let bytes = data.bindMemory(to: UInt8.self, capacity: w * h * 4)
        return Array(UnsafeBufferPointer(start: bytes, count: w * h * 4))
    }

    /// Once after updating: clips kept from before the check above that are really still pictures are removed.
    private func sweepStills() {
        let flag = "sevbify.canvas.stillsChecked1"
        guard !UserDefaults.standard.bool(forKey: flag) else { return }
        let dirs = [cacheDir, keptDir]
        Task {
            var gone: [String] = []
            for dir in dirs {
                let files = (try? FileManager.default.contentsOfDirectory(at: dir, includingPropertiesForKeys: nil)) ?? []
                for f in files where f.pathExtension == "mp4" && !f.lastPathComponent.hasSuffix(".part.mp4") {
                    if await Self.isStill(f) {
                        try? FileManager.default.removeItem(at: f)
                        gone.append(f.lastPathComponent)
                    }
                }
            }
            UserDefaults.standard.set(true, forKey: flag)
            if let showing = current, gone.contains(showing.lastPathComponent) { current = nil; stop() }
        }
    }

    private func lib(isDownloaded t: Track) -> Bool { Library.shared.isDownloaded(t) }

    enum Cut { case made, still, failed }

    nonisolated static func cut(url: URL, headers: [String: String], start: Double, to out: URL) async -> Cut {
        let asset = AVURLAsset(url: url, options: ["AVURLAssetHTTPHeaderFieldsKey": headers])
        guard let export = AVAssetExportSession(asset: asset, presetName: AVAssetExportPresetPassthrough) else { return .failed }
        let part = out.deletingLastPathComponent().appendingPathComponent(out.lastPathComponent + ".part.mp4")
        try? FileManager.default.removeItem(at: part)
        export.outputURL = part
        export.outputFileType = .mp4
        export.timeRange = CMTimeRange(start: CMTime(seconds: start, preferredTimescale: 600),
                                       duration: CMTime(seconds: 8, preferredTimescale: 600))
        await export.export()
        guard export.status == .completed,
              let size = (try? FileManager.default.attributesOfItem(atPath: part.path)[.size]) as? Int else {
            try? FileManager.default.removeItem(at: part)
            return .failed                                    // the download didn't work: tried again next time
        }
        guard size > 200_000, size < 8_000_000 else {         // under ~200 KB for 8 s: a still picture, not a Canvas
            try? FileManager.default.removeItem(at: part)
            return size <= 200_000 ? .still : .failed
        }
        if await isStill(part) {                              // a detailed still can be bigger than that
            try? FileManager.default.removeItem(at: part)
            return .still
        }
        try? FileManager.default.removeItem(at: out)
        return (try? FileManager.default.moveItem(at: part, to: out)) != nil ? .made : .failed
    }

    func keep(_ t: Track) {
        guard keepDownloads else { return }
        let k = Self.key(t.artist, t.title)
        let from = cacheDir.appendingPathComponent("\(k).mp4"), to = keptDir.appendingPathComponent("\(k).mp4")
        if FileManager.default.fileExists(atPath: from.path), !FileManager.default.fileExists(atPath: to.path) {
            try? FileManager.default.copyItem(at: from, to: to)
        }
    }

    func trim() {
        let fm = FileManager.default
        guard var files = try? fm.contentsOfDirectory(at: cacheDir, includingPropertiesForKeys: [.contentModificationDateKey, .fileSizeKey])
            .filter({ $0.pathExtension == "mp4" }) else { return }
        files.sort { ((try? $0.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate) ?? .distantPast)
                   < ((try? $1.resourceValues(forKeys: [.contentModificationDateKey]).contentModificationDate) ?? .distantPast) }
        var total = files.reduce(0) { $0 + ((try? $1.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0) }
        for f in files where total > limitMb * 1_048_576 {
            total -= (try? f.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0
            try? fm.removeItem(at: f)
        }
    }

    var sizeMb: Double {
        let files = (try? FileManager.default.contentsOfDirectory(at: cacheDir, includingPropertiesForKeys: [.fileSizeKey])) ?? []
        return Double(files.reduce(0) { $0 + ((try? $1.resourceValues(forKeys: [.fileSizeKey]).fileSize) ?? 0) }) / 1_048_576
    }

    func clear() { try? FileManager.default.removeItem(at: cacheDir) }

    private func show(_ f: URL) {
        current = f
        looper = nil
        player.removeAllItems()
        looper = AVPlayerLooper(player: player, templateItem: AVPlayerItem(url: f))
        player.play()
    }

    func stop() { looper = nil; player.pause(); player.removeAllItems() }
}

/// The loop, filling a tall frame (the middle of the wide clip), like Spotify's Canvas.
struct CanvasLoopView: UIViewRepresentable {
    final class View: UIView {
        override class var layerClass: AnyClass { AVPlayerLayer.self }
        var playerLayer: AVPlayerLayer { layer as! AVPlayerLayer }
    }
    func makeUIView(context: Context) -> View {
        let v = View()
        v.playerLayer.player = CanvasLoop.shared.player
        v.playerLayer.videoGravity = .resizeAspectFill
        return v
    }
    func updateUIView(_ uiView: View, context: Context) {}
}

struct CanvasSettingsSection: View {
    @ObservedObject var canvas = CanvasLoop.shared
    var body: some View {
        Section("Canvas") {
            Toggle("Canvas from music videos", isOn: $canvas.on).tint(C.green)
            Toggle("Keep Canvas with downloaded songs", isOn: $canvas.keepDownloads).tint(C.green)
            Picker("Storage limit", selection: $canvas.limitMb) {
                ForEach([50, 100, 200, 500], id: \.self) { Text("\($0) MB") }
            }
            Button("Clear Canvas storage (\(Int(canvas.sizeMb)) MB)") { canvas.clear(); canvas.objectWillChange.send() }
            Text("When a song has an official music video on YouTube, a silent 8-second loop of it plays in Now playing (about 1 MB; only those seconds are fetched). Found with the same YouTube search Sevbify uses for songs.")
                .font(.caption).foregroundColor(C.dim)
        }
    }
}
