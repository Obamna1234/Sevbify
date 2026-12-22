import XCTest
@testable import SevbifyLogic

/// The offline Search page's rule. Android has the same cases in OfflineLogicTest.kt and the PC in
/// tests/test_offline_logic.py, so the three apps can't drift apart.
final class OfflineLogicTests: XCTestCase {
    func testTheWebPartsNeedBothTheSettingAndARealConnection() {
        XCTAssertTrue(OfflineLogic.webOn(settingOnline: true, connected: true))
        XCTAssertFalse(OfflineLogic.webOn(settingOnline: true, connected: false))     // Wi-Fi dropped with the app open
        XCTAssertFalse(OfflineLogic.webOn(settingOnline: false, connected: true))
        XCTAssertFalse(OfflineLogic.webOn(settingOnline: false, connected: false))
    }

    func testThePageSaysWhyTheWebPartsAreOff() {
        XCTAssertEqual(OfflineLogic.reason(settingOnline: true, connected: true), "")
        XCTAssertEqual(OfflineLogic.reason(settingOnline: true, connected: false), "You're offline: showing your own music only.")
        XCTAssertEqual(OfflineLogic.reason(settingOnline: false, connected: true), "Online features are off: showing your own music only.")
        XCTAssertEqual(OfflineLogic.reason(settingOnline: false, connected: false), "Online features are off: showing your own music only.")
    }

    func testTryAgainIsOnlyForAMissingConnectionNotForTheSetting() {
        XCTAssertTrue(OfflineLogic.canTryAgain(settingOnline: true, connected: false))
        XCTAssertFalse(OfflineLogic.canTryAgain(settingOnline: true, connected: true))
        XCTAssertFalse(OfflineLogic.canTryAgain(settingOnline: false, connected: false))
    }

    func testTheSearchBoxSaysWhatItSearches() {
        XCTAssertEqual(OfflineLogic.searchHint(web: true), "What do you want to listen to?")
        XCTAssertEqual(OfflineLogic.searchHint(web: false), "Search your own music")
    }
}
