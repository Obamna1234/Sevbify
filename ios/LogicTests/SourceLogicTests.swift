import XCTest
@testable import SevbifyLogic

/// Android has the same cases in SourceLogicTest.kt and the PC in tests/test_source_link.py.
final class SourceLogicTests: XCTestCase {
    func testAPlaylistCanNotTakeItsOwnLinkOrOneAnotherPlaylistAlreadyUses() {
        XCTAssertEqual(SourceLogic.problem(current: "https://a/1", new: "https://a/1", others: []), "That is already this playlist's link")
        XCTAssertEqual(SourceLogic.problem(current: "https://a/1", new: "https://a/2", others: ["https://a/2"]), "Another playlist already comes from that link")
        XCTAssertEqual(SourceLogic.problem(current: "https://a/1", new: "https://a/2", others: ["https://a/3"]), "")
        XCTAssertEqual(SourceLogic.problem(current: "https://a/1", new: "https://b/9", others: []), "")
    }

    func testOnlyAPlainHttpsLinkOfASensibleLengthIsKept() {
        XCTAssertTrue(SourceLogic.keepable("https://open.spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M"))
        XCTAssertFalse(SourceLogic.keepable(""))
        XCTAssertFalse(SourceLogic.keepable("http://open.spotify.com/playlist/x"))
        XCTAssertFalse(SourceLogic.keepable("javascript:alert(1)"))
        XCTAssertFalse(SourceLogic.keepable("file:///etc/passwd"))
        XCTAssertFalse(SourceLogic.keepable("https://open.spotify.com/" + String(repeating: "p", count: 600)))
        XCTAssertTrue(SourceLogic.keepable("https://" + String(repeating: "p", count: 492)))        // exactly 500 characters
        XCTAssertFalse(SourceLogic.keepable("https://" + String(repeating: "p", count: 493)))
    }

    func testTheDownloadedChipSaysWhatItLists() {
        XCTAssertEqual(PlaylistLogic.chipLabel("downloaded"), "On this phone")
        XCTAssertEqual(PlaylistLogic.chipLabel("playlists"), "Playlists")
        XCTAssertEqual(PlaylistLogic.chipLabel("podcasts"), "Podcasts")
    }
}
