import Foundation

/// Which picture links the iPhone app asks for. A picture's link comes from outside (a podcast feed, an imported
/// file), so it may only lead to the open internet: never to a device at home (a router, a printer, a camera), not at
/// first and not after being passed on. The same idea as NetGuard on Android and core/online/net.py on the PC.
/// Tests: ios/LogicTests/PictureLogicTests.swift.
enum PictureLogic {
    private static let homeEndings = [".local", ".localhost", ".lan", ".home", ".internal", ".intranet", ".corp", ".home.arpa",
                                      ".localdomain", ".box", ".svc", ".ip", ".router", ".gateway", ".private", ".test", ".invalid"]

    /// True for a host NAME on the open internet. A number in place of a name (an address written out, in any of its
    /// spellings) is never accepted for a picture: real covers come from named sites.
    static func isOutsideHost(_ host: String) -> Bool {
        let h = host.lowercased()
        guard !h.isEmpty, h.count <= 253, !h.hasPrefix("."), !h.hasSuffix(".") else { return false }
        if h == "localhost" || !h.contains(".") { return false }
        if h.contains(":") || h.contains("[") || h.contains("%") { return false }          // an IPv6 address
        if h.unicodeScalars.contains(where: { !$0.isASCII }) { return false }
        guard h.allSatisfy({ $0.isLetter || $0.isNumber || $0 == "-" || $0 == "_" || $0 == "." }) else { return false }
        if homeEndings.contains(where: { h.hasSuffix($0) }) { return false }
        let last = h.split(separator: ".").last.map(String.init) ?? ""
        if last.isEmpty || last.allSatisfy({ $0.isNumber }) || last.hasPrefix("0x") { return false }   // 192.168.1.1, 1.0x7f...
        return true
    }

    /// True for a picture link the app may ask for over the network: https, a named host on the open internet, no
    /// sign-in part.
    static func isOutsideLink(_ url: URL) -> Bool {
        guard url.scheme?.lowercased() == "https", let host = url.host, url.user == nil, url.password == nil else { return false }
        return isOutsideHost(host)
    }
}
