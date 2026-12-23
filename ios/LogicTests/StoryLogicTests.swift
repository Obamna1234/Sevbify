import XCTest
@testable import SevbifyLogic

final class StoryLogicTests: XCTestCase {
    func testBackWorksFromEveryCardIncludingTheLast() {
        let n = 8
        for i in 1..<n { XCTAssertEqual(StoryLogic.step(i, n, -1), i - 1) }
        XCTAssertNil(StoryLogic.step(0, n, -1))
        for i in 0..<(n - 1) { XCTAssertEqual(StoryLogic.step(i, n, 1), i + 1) }
        XCTAssertNil(StoryLogic.step(n - 1, n, 1))
        XCTAssertNil(StoryLogic.step(0, 0, 1))
    }

    func testTheLeftThirdGoesBack() {
        XCTAssertEqual(StoryLogic.tapStep(x: 10, width: 390), -1)
        XCTAssertEqual(StoryLogic.tapStep(x: 129, width: 390), -1)
        XCTAssertEqual(StoryLogic.tapStep(x: 131, width: 390), 1)
        XCTAssertEqual(StoryLogic.tapStep(x: 380, width: 390), 1)
    }
}
