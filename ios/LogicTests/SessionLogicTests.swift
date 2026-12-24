import XCTest
@testable import SevbifyLogic

final class SessionLogicTests: XCTestCase {
    func testASongStillBeingFoundCarriesOnWhenYouAreBackSoon() {
        XCTAssertEqual(SessionLogic.onOpen(state: "finding", savedAt: 1, now: 1 + 120, songs: 5), "continue")
        XCTAssertEqual(SessionLogic.onOpen(state: "finding", savedAt: 1, now: 1 + 900, songs: 5), "continue")
        XCTAssertEqual(SessionLogic.onOpen(state: "finding", savedAt: 1, now: 1 + 960, songs: 5), "paused")
        XCTAssertEqual(SessionLogic.onOpen(state: "finding", savedAt: 5, now: 1, songs: 5), "paused")
    }

    func testWhatWasPlayingOrPausedComesBackPausedAndNothingSavedIsNothing() {
        XCTAssertEqual(SessionLogic.onOpen(state: "playing", savedAt: 0, now: 10, songs: 3), "paused")
        XCTAssertEqual(SessionLogic.onOpen(state: "paused", savedAt: 0, now: 400 * 86400, songs: 3), "paused")
        XCTAssertEqual(SessionLogic.onOpen(state: "playing", savedAt: 0, now: 10, songs: 0), "none")
        XCTAssertEqual(SessionLogic.onOpen(state: "", savedAt: 0, now: 10, songs: 3), "none")
        XCTAssertEqual(SessionLogic.onOpen(state: "something else", savedAt: 0, now: 10, songs: 3), "none")
    }

    func testALongQueueKeepsTheSongsAroundTheOnePlaying() {
        XCTAssertNil(SessionLogic.window(size: 0, index: 0))
        XCTAssertEqual(SessionLogic.window(size: 10, index: 4), 0...9)
        XCTAssertEqual(SessionLogic.window(size: 300, index: 299), 0...299)
        XCTAssertEqual(SessionLogic.window(size: 1000, index: 0), 0...299)
        XCTAssertEqual(SessionLogic.window(size: 1000, index: 500), 450...749)
        XCTAssertEqual(SessionLogic.window(size: 1000, index: 999), 700...999)
        XCTAssertEqual(SessionLogic.window(size: 1000, index: 5000), 700...999)
        let w = SessionLogic.window(size: 2000, index: 1234)!
        XCTAssertTrue(w.contains(1234) && w.count == 300)
    }

    func testBackInTheAppTheChosenSongIsFoundAgainOnlyWhenItIsStillWanted() {
        XCTAssertTrue(SessionLogic.retryOnReturn(asked: "k", current: "k", looking: false, playing: false))
        XCTAssertFalse(SessionLogic.retryOnReturn(asked: "", current: "k", looking: false, playing: false))
        XCTAssertFalse(SessionLogic.retryOnReturn(asked: "k", current: "other", looking: false, playing: false))
        XCTAssertFalse(SessionLogic.retryOnReturn(asked: "k", current: "k", looking: true, playing: false))
        XCTAssertFalse(SessionLogic.retryOnReturn(asked: "k", current: "k", looking: false, playing: true))
    }

    func testARestoredSongStartsWhereItWasUnlessThatIsTheStartOrTheEnd() {
        XCTAssertEqual(SessionLogic.startAt(saved: 60, length: 200), 60)
        XCTAssertEqual(SessionLogic.startAt(saved: 3, length: 200), 0)
        XCTAssertEqual(SessionLogic.startAt(saved: 190, length: 200), 0)
        XCTAssertEqual(SessionLogic.startAt(saved: 60, length: 0), 60)
    }
}
