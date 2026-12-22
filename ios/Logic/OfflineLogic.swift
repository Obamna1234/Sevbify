import Foundation

/// When the web parts of the app (Browse all, web search, Podcasts, Audiobooks) may be used. The same rule as on Android
/// (OfflineLogic.kt) and the PC (core/offline_logic.py), with the same tests (ios/LogicTests/OfflineLogicTests.swift).
enum OfflineLogic {
    /// The web parts work only when the "online features" setting is on AND the phone can really reach the internet.
    static func webOn(settingOnline: Bool, connected: Bool) -> Bool { settingOnline && connected }

    /// Why the web parts are off, in words for the Search page; empty when they're on.
    static func reason(settingOnline: Bool, connected: Bool) -> String {
        if !settingOnline { return "Online features are off: showing your own music only." }
        if !connected { return "You're offline: showing your own music only." }
        return ""
    }

    /// "Try again" only makes sense when the connection (not the setting) is what's missing.
    static func canTryAgain(settingOnline: Bool, connected: Bool) -> Bool { settingOnline && !connected }

    /// The search box's hint: it says what it will search.
    static func searchHint(web: Bool) -> String { web ? "What do you want to listen to?" : "Search your own music" }
}
