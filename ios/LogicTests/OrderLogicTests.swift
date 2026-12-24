import XCTest
@testable import SevbifyLogic

final class OrderLogicTests: XCTestCase {
    func testSongsGetTheTimeTheyWereAddedAndOldOnesCountInTheirOrder() {
        XCTAssertEqual(OrderLogic.stamp(keys: ["a", "b"], added: [:], now: 500, tracked: false), ["a": 0, "b": 0])
        XCTAssertEqual(OrderLogic.stamp(keys: ["a", "b", "c"], added: ["a": 0, "b": 0], now: 900, tracked: true), ["a": 0, "b": 0, "c": 900])
        XCTAssertEqual(OrderLogic.stamp(keys: ["c", "c"], added: ["a": 5, "c": 900], now: 1000, tracked: true), ["c": 900])
        XCTAssertEqual(OrderLogic.stamp(keys: ["a"], added: ["a": -7], now: 1000, tracked: true), ["a": 0])
        XCTAssertEqual(OrderLogic.stamp(keys: [], added: ["a": 5], now: 1, tracked: true), [:])
        XCTAssertEqual(OrderLogic.stamp(keys: ["a"], added: ["a": .nan], now: 7, tracked: true), ["a": 7])
    }

    private let keys = ["k0", "k1", "k2", "k3"]
    private let titles = ["banana", "Apple", "cherry", "apple"]
    private let artists = ["Zed", "amy", "Amy", "Bob"]
    private let albums = ["B side", "a side", "C side", ""]

    private func order(_ by: String, _ added: [String: Double] = [:]) -> [Int] {
        OrderLogic.order(by: by, keys: keys, titles: titles, artists: artists, albums: albums, added: added)
    }

    func testSortByOrders() {
        XCTAssertEqual(order("custom"), [0, 1, 2, 3])
        XCTAssertEqual(order("something else"), [0, 1, 2, 3])
        XCTAssertEqual(order("title"), [1, 3, 0, 2])
        XCTAssertEqual(order("artist"), [1, 2, 3, 0])
        XCTAssertEqual(order("album"), [3, 1, 0, 2])
        XCTAssertEqual(order("added"), [3, 2, 1, 0])
        XCTAssertEqual(order("added", ["k1": 900, "k3": 500]), [1, 3, 2, 0])
        XCTAssertEqual(order("added", ["k1": 900, "k2": 900]), [2, 1, 3, 0])
        XCTAssertEqual(OrderLogic.order(by: "title", keys: [], titles: [], artists: [], albums: [], added: [:]), [])
        XCTAssertEqual(OrderLogic.sortOrCustom("drop table"), "custom")
        XCTAssertEqual(Set(OrderLogic.sorts), Set(OrderLogic.sortNames.keys))
    }

    func testEditingMovesRemovesAndCanBeUndoneAndRedone() {
        var e = OrderLogic.EditList(count: 5)
        XCTAssertFalse(e.changed || e.canUndo || e.canRedo)
        e.move(from: 0, to: 2);  XCTAssertEqual(e.items, [1, 2, 0, 3, 4])
        e.remove(at: 1);         XCTAssertEqual(e.items, [1, 0, 3, 4])
        e.move(from: 3, to: 0);  XCTAssertEqual(e.items, [4, 1, 0, 3])
        XCTAssertTrue(e.changed && e.canUndo && !e.canRedo)
        e.undo();                XCTAssertEqual(e.items, [1, 0, 3, 4])
        e.undo();                XCTAssertEqual(e.items, [1, 2, 0, 3, 4])
        XCTAssertTrue(e.canRedo)
        e.redo();                XCTAssertEqual(e.items, [1, 0, 3, 4])
        e.remove(at: 0);         XCTAssertEqual(e.items, [0, 3, 4])
        XCTAssertFalse(e.canRedo)
        e.undo(); e.undo(); e.undo()
        XCTAssertEqual(e.items, [0, 1, 2, 3, 4])
        XCTAssertFalse(e.changed || e.canUndo)
        e.undo();                XCTAssertEqual(e.items, [0, 1, 2, 3, 4])
        e.move(from: 9, to: 0); e.remove(at: 9); e.move(from: 2, to: 2)
        XCTAssertFalse(e.changed || e.canUndo)
        e.move(from: 0, to: 99); XCTAssertEqual(e.items, [1, 2, 3, 4, 0])
    }

    func testTickedSongsMoveAndGoTogether() {
        var e = OrderLogic.EditList(count: 6)
        e.moveMany([1, 4], to: 0);   XCTAssertEqual(e.items, [1, 4, 0, 2, 3, 5])
        e.moveMany([0, 1], to: 99);  XCTAssertEqual(e.items, [0, 2, 3, 5, 1, 4])
        e.moveMany([4, 5], to: 2);   XCTAssertEqual(e.items, [0, 2, 1, 4, 3, 5])
        e.removeMany([0, 5]);        XCTAssertEqual(e.items, [2, 1, 4, 3])
        e.moveMany([], to: 0);       XCTAssertEqual(e.items, [2, 1, 4, 3])
        e.undo();                    XCTAssertEqual(e.items, [0, 2, 1, 4, 3, 5])
        XCTAssertEqual(OrderLogic.EditList(count: -3).items, [])
    }
}
