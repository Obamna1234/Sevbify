import XCTest
@testable import SevbifyLogic

/// Importing a link again and choosing several playlists. Each test names the bug it guards against; Android has the
/// same cases in android/app/src/test/java/com/sevbify/app/PlaylistLogicTest.kt, so the two phones can't drift apart.
final class PlaylistLogicTests: XCTestCase {
    private final class Song { let key: String; let note: String; init(_ key: String, _ note: String = "") { self.key = key; self.note = note } }
    private struct Pl: LibraryRow {
        let rowId: String, rowName: String
        var isAlbum = false, rowFolder = "", canPick = true, allDownloaded = false
    }

    private func merge(_ existing: [Song], _ incoming: [Song]) -> [Song] {
        PlaylistLogic.mergeImported(existing: existing, incoming: incoming) { $0.key }
    }

    // MARK: importing a link again

    func testReimportKeepsTheEntriesYouHaveInTheLinksOrder() {
        let a = Song("a", "mine"), b = Song("b", "mine")
        let got = merge([a, b], [Song("b"), Song("c"), Song("a")])
        XCTAssertEqual(got.map(\.key), ["b", "c", "a"])
        XCTAssertTrue(got[0] === b); XCTAssertTrue(got[2] === a)     // your entries (your files), not the link's copies
        XCTAssertEqual(got[1].note, "")                             // the new song is the link's
    }

    func testReimportKeepsSameNamedSongsAsSeparateRows() {
        // Found before beta.54: "Song" and "Song - Remastered" share a key, and both became the one entry you had
        // (on iPhone two rows then shared one id).
        let mine = Song("song", "mine")
        let first = Song("song", "link 1"), second = Song("song", "link 2"), third = Song("song", "link 3")
        let got = merge([mine, Song("other", "mine")], [first, second, Song("other"), third])
        XCTAssertEqual(got.count, 4)
        XCTAssertTrue(got[0] === mine); XCTAssertTrue(got[1] === second); XCTAssertTrue(got[3] === third)
        XCTAssertEqual(Set(got.map { ObjectIdentifier($0) }).count, 4)   // four rows, four different entries
    }

    func testReimportNeverDropsWhatYouHad() {
        let own = Song("my own song", "mine"), gone = Song("left the link", "mine"), extra = Song("a", "second copy")
        let a = Song("a", "mine")
        let got = merge([own, a, gone, extra], [Song("a"), Song("new")])
        XCTAssertEqual(got.map(\.key), ["a", "new", "my own song", "left the link", "a"])
        XCTAssertTrue(got[0] === a); XCTAssertTrue(got[4] === extra)
        XCTAssertEqual(merge([Song("x")], []).map(\.key), ["x"])     // an empty answer loses nothing
        XCTAssertEqual(merge([], [Song("x")]).map(\.key), ["x"])
    }

    func testReimportOfTheSameListChangesNothing() {
        let have = [Song("a"), Song("b"), Song("a")]
        let got = merge(have, [Song("a"), Song("b"), Song("a")])
        XCTAssertEqual(got.count, 3)
        for i in have.indices { XCTAssertTrue(have[i] === got[i]) }
    }

    // MARK: choosing several playlists

    private let rows: [LibraryRow] = [
        Pl(rowId: "liked", rowName: "Liked Songs", canPick: false),
        Pl(rowId: "p1", rowName: "Road Trip", allDownloaded: true),
        Pl(rowId: "p2", rowName: "Gym Mix", rowFolder: "Sport"),
        Pl(rowId: "a1", rowName: "Blue Album", isAlbum: true),
        Pl(rowId: "a2", rowName: "Gym Album", isAlbum: true, rowFolder: "Sport", allDownloaded: true),
    ]

    private func pick(_ chip: String, query: String = "", folders: Bool = true, open: Set<String> = []) -> Set<String> {
        PlaylistLogic.selectable(rows, chip: chip, query: query, foldersDrawn: folders) { open.contains($0) }
    }

    func testEveryChipIsKnownToTheRules() {
        // Found before beta.54 (on Android): the Albums chip showed everything while looking chosen.
        XCTAssertTrue(PlaylistLogic.libraryChips.contains("albums"))
        XCTAssertEqual(Set(PlaylistLogic.libraryChips).count, PlaylistLogic.libraryChips.count)
        let album = Pl(rowId: "a", rowName: "A", isAlbum: true), list = Pl(rowId: "p", rowName: "P")
        for chip in PlaylistLogic.libraryChips where chip != "podcasts" && chip != "downloaded" {
            // every playlist chip really filters: it never lists both an album and a playlist
            XCTAssertNotEqual(PlaylistLogic.matches(album, chip: chip, query: ""), PlaylistLogic.matches(list, chip: chip, query: ""), chip)
        }
    }

    func testEachChipListsOnlyItsOwn() {
        func ids(_ chip: String, _ q: String = "") -> [String] { rows.filter { PlaylistLogic.matches($0, chip: chip, query: q) }.map { $0.rowId } }
        XCTAssertEqual(ids(""), ["liked", "p1", "p2", "a1", "a2"])
        XCTAssertEqual(ids("playlists"), ["liked", "p1", "p2"])
        XCTAssertEqual(ids("albums"), ["a1", "a2"])
        XCTAssertEqual(ids("downloaded"), ["p1", "a2"])
        XCTAssertEqual(ids("podcasts"), [])
        XCTAssertEqual(ids("", "gym"), ["p2", "a2"])
        XCTAssertEqual(ids("albums", "gym"), ["a2"])
    }

    func testSelectAllTakesOnlyWhatIsOnScreen() {
        XCTAssertEqual(pick(""), ["p1", "a1"])                                    // Liked Songs never; closed folder: no
        XCTAssertEqual(pick("", open: ["Sport"]), ["p1", "p2", "a1", "a2"])
        XCTAssertEqual(pick("albums"), ["a1"])
        XCTAssertEqual(pick("albums", open: ["Sport"]), ["a1", "a2"])
        XCTAssertEqual(pick("", query: "gym", folders: false), ["p2", "a2"])       // searching: no folders are drawn
        XCTAssertEqual(pick("downloaded", folders: false), ["p1", "a2"])           // the grid has no folders either
        XCTAssertEqual(pick("podcasts"), [])
        XCTAssertFalse(pick("playlists", open: ["Sport"]).contains("liked"))
    }

    func testATickTheListStoppedShowingIsDropped() {
        let ticked: Set<String> = ["p1", "p2", "a2"]
        XCTAssertEqual(PlaylistLogic.keepOnly(ticked, shown: pick("")), ["p1"])                       // the folder was closed
        XCTAssertEqual(PlaylistLogic.keepOnly(ticked, shown: pick("albums", open: ["Sport"])), ["a2"])
        XCTAssertEqual(PlaylistLogic.keepOnly(ticked, shown: pick("", open: ["Sport"])), ticked)
        XCTAssertEqual(PlaylistLogic.keepOnly(ticked, shown: []), [])
    }

    func testMergedSongsComeOnceEachInOrder() {
        let songs = [Song("a", "1"), Song("b"), Song("a", "2"), Song("c"), Song("b")]
        let once = PlaylistLogic.onceEach(songs) { $0.key }
        XCTAssertEqual(once.map(\.key), ["a", "b", "c"])
        XCTAssertEqual(once[0].note, "1")                                         // the first of each stays
        XCTAssertEqual(PlaylistLogic.repeats(songs) { $0.key }, 2)
        XCTAssertEqual(PlaylistLogic.repeats(once) { $0.key }, 0)
        XCTAssertEqual(PlaylistLogic.repeats([Song]()) { $0.key }, 0)
    }

    func testQuestionsSayWhatTheyActOn() {
        XCTAssertEqual(PlaylistLogic.names(["A"]), "“A”")
        XCTAssertEqual(PlaylistLogic.names(["A", "B", "C"]), "“A”, “B”, “C”")
        XCTAssertEqual(PlaylistLogic.names(["A", "B", "C", "D", "E"]), "“A”, “B”, “C” and 2 more")
        XCTAssertEqual(PlaylistLogic.mergedName(["A", "B"]), "A + B")
        XCTAssertEqual(PlaylistLogic.mergedName(["A", "B", "C", "D"]), "A + 3 more")
        XCTAssertEqual(PlaylistLogic.mergedName([String(repeating: "x", count: 70), String(repeating: "y", count: 70)]).count, 80)
        XCTAssertEqual(PlaylistLogic.mergedName([]), "")
    }

    func testOneIsNeverPlural() {
        // Found before beta.54: "1 playlists", "1 songs added to the queue".
        XCTAssertEqual(PlaylistLogic.count(1, "playlist"), "1 playlist")
        XCTAssertEqual(PlaylistLogic.count(2, "playlist"), "2 playlists")
        XCTAssertEqual(PlaylistLogic.count(0, "song"), "0 songs")
        XCTAssertEqual(PlaylistLogic.count(1, "album"), "1 album")
    }

    func testAStillPictureIsNotACanvas() {
        // beta.53 showed a cover standing still as the Canvas of "The Turk" by Quakers.
        XCTAssertTrue(PlaylistLogic.stillPicture(movingBytes: 0, seconds: 8.0))
        XCTAssertTrue(PlaylistLogic.stillPicture(movingBytes: 40_000, seconds: 8.0))       // a still: a few KB a second between pictures
        XCTAssertTrue(PlaylistLogic.stillPicture(movingBytes: 119_000, seconds: 8.0))
        XCTAssertFalse(PlaylistLogic.stillPicture(movingBytes: 121_000, seconds: 8.0))
        XCTAssertFalse(PlaylistLogic.stillPicture(movingBytes: 400_000, seconds: 8.0))     // a calm video at low quality
        XCTAssertFalse(PlaylistLogic.stillPicture(movingBytes: 1_500_000, seconds: 8.0))   // an ordinary music video
        XCTAssertTrue(PlaylistLogic.stillPicture(movingBytes: 1_500_000, seconds: 0.5))    // too short to be a loop
    }

    func testFramesThatLookTheSameAreOnePicture() {
        func picture(_ value: (Int) -> Int) -> [UInt8] {
            var out: [UInt8] = []
            for i in 0..<(32 * 18) { let v = UInt8(value(i)); out += [v, v, v, 0] }
            return out
        }
        let cover = picture { $0 % 200 }
        let again = picture { $0 % 200 + 1 }                           // the same picture after compression
        let other = picture { ($0 * 7) % 255 }
        XCTAssertEqual(PlaylistLogic.pictureDifference(cover, cover), 0.0, accuracy: 0.0001)
        XCTAssertEqual(PlaylistLogic.pictureDifference(cover, again), 1.0, accuracy: 0.0001)
        XCTAssertTrue(PlaylistLogic.samePictures([cover, again, cover]))
        XCTAssertFalse(PlaylistLogic.samePictures([cover, again, other]))       // one frame differs: it moves
        XCTAssertFalse(PlaylistLogic.samePictures([cover]))                     // one frame says nothing
        XCTAssertFalse(PlaylistLogic.samePictures([cover, [UInt8](repeating: 0, count: 40)]))   // not the same size
    }
}
