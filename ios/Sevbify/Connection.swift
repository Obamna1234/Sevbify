import Foundation
import Network

/// Whether the iPhone can reach the internet right now, kept up to date while the app runs (Wi-Fi drops, plane mode,
/// coming back online). It only asks iOS about the connection: nothing is sent anywhere. Screens watch `connected`.
final class Connection: ObservableObject {
    static let shared = Connection()
    @Published private(set) var connected = true            // true until iOS says otherwise: no flash of "offline" at start
    private let monitor = NWPathMonitor()

    private init() {
        monitor.pathUpdateHandler = { [weak self] path in
            let ok = path.status != .unsatisfied            // "needs a connection first" (a VPN that starts on demand) is not offline
            DispatchQueue.main.async { self?.connected = ok }
        }
        monitor.start(queue: DispatchQueue(label: "sevbify.connection"))
    }

    /// Ask iOS again now ("Try again").
    func recheck() { connected = monitor.currentPath.status != .unsatisfied }
}
