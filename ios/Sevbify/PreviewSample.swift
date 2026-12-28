import AVFoundation
import Foundation

/// Sort by energy: the start of a song's 30-second preview, decoded by Apple's own decoder to what the shared
/// measurement reads (core/audio_energy.py): 16-bit mono samples at 22050 Hz, at most 15 seconds.
enum PreviewSample {
    static let rate: Double = 22050
    static let seconds: Double = 15
    static let bytes = 250_000

    /// A sample file in the app's caches (named energy-….pcm; the measurement deletes it), or nil.
    static func fetch(_ url: String) async -> URL? {
        guard url.hasPrefix("https://"), let u = URL(string: url), PictureLogic.isOutsideLink(u) else { return nil }
        let dir = FileManager.default.urls(for: .cachesDirectory, in: .userDomainMask)[0].appendingPathComponent("energy")
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        let mp3 = dir.appendingPathComponent("preview-\(UUID().uuidString).mp3")
        let out = dir.appendingPathComponent("energy-\(UUID().uuidString).pcm")
        defer { try? FileManager.default.removeItem(at: mp3) }
        var req = URLRequest(url: u, timeoutInterval: 15)
        req.setValue("bytes=0-\(bytes)", forHTTPHeaderField: "Range")
        // (the guarded session: wherever the link is passed on to is checked too)
        guard let (data, _) = try? await GuardedPictures.shared.session.data(for: req), !data.isEmpty,
              (try? data.prefix(bytes + 1).write(to: mp3)) != nil else { return nil }
        return decode(mp3, to: out) ? out : nil
    }

    private static func decode(_ src: URL, to dst: URL) -> Bool {
        guard let file = try? AVAudioFile(forReading: src),
              let want = AVAudioFormat(commonFormat: .pcmFormatInt16, sampleRate: rate, channels: 1, interleaved: true),
              let conv = AVAudioConverter(from: file.processingFormat, to: want) else { return false }
        let total = AVAudioFrameCount(rate * seconds)
        guard let outBuf = AVAudioPCMBuffer(pcmFormat: want, frameCapacity: total) else { return false }
        let chunk: AVAudioFrameCount = 8192
        var finished = false
        var error: NSError?
        let status = conv.convert(to: outBuf, error: &error) { _, inStatus in
            if finished { inStatus.pointee = .endOfStream; return nil }
            guard let b = AVAudioPCMBuffer(pcmFormat: file.processingFormat, frameCapacity: chunk),
                  (try? file.read(into: b, frameCount: chunk)) != nil, b.frameLength > 0 else {
                finished = true; inStatus.pointee = .endOfStream; return nil
            }
            inStatus.pointee = .haveData
            return b
        }
        guard status != .error, outBuf.frameLength >= AVAudioFrameCount(rate * 2),
              let p = outBuf.int16ChannelData?[0] else { return false }
        let data = Data(bytes: p, count: Int(outBuf.frameLength) * 2)
        return (try? data.write(to: dst)) != nil
    }
}
