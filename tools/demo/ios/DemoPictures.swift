// Photographs the real iPhone app (the demo build: made-up music, covers and podcast) for each step of the how-to
// video and the release pictures. A UI test that taps the same buttons a person would; it's added to the Xcode
// project only in .github/workflows/demo-pictures.yml (never part of the published app).
// The pictures go to the folder in the DEMO_OUT environment variable. A step that can't be done is written to
// steps.txt and leaves its picture out: nothing is drawn in its place.
import XCTest

extension XCUIElement {
    /// A tap at the element's centre: never fails the test (XCTest's own tap does when it thinks the element is
    /// covered, which stops the rest of the pictures).
    func press() { coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap() }
}

final class DemoPictures: XCTestCase {
    let app = XCUIApplication()
    var out = ProcessInfo.processInfo.environment["DEMO_OUT"] ?? NSTemporaryDirectory()
    var log = ""

    func note(_ s: String) {
        log += s + "\n"
        try? log.write(toFile: out + "/steps.txt", atomically: true, encoding: .utf8)
    }

    func snap(_ name: String, wait: Double = 1.5) {
        Thread.sleep(forTimeInterval: wait)
        let shot = XCUIScreen.main.screenshot()
        try? shot.pngRepresentation.write(to: URL(fileURLWithPath: out + "/\(name).png"))
        let a = XCTAttachment(screenshot: shot)              // also kept in the test results
        a.name = name
        a.lifetime = .keepAlways
        add(a)
        note("picture \(name)")
    }

    /// The first element with this label (button, text, cell, anything), waiting up to `timeout` seconds.
    func find(_ label: String, timeout: Double = 6) -> XCUIElement? {
        // a list row reads "Road Trip, Playlist • 8 songs": its label starts with the name
        let q = app.descendants(matching: .any).matching(NSPredicate(format: "label == %@ OR identifier == %@ OR label BEGINSWITH %@",
                                                                     label, label, label + ","))
        let el = q.firstMatch
        if el.waitForExistence(timeout: timeout) { return el }
        // A library row can read differently (with "Show where songs came from" on, the name is followed by the
        // origin line, not a comma): any element whose label starts with the name, buttons and cells first.
        let starts = NSPredicate(format: "label BEGINSWITH %@", label)
        for kind in [XCUIElement.ElementType.button, .cell, .staticText, .any] {
            let other = app.descendants(matching: kind).matching(starts).firstMatch
            // only one that can really be tapped: a row hidden behind the mini player would send the tap to the player
            if other.waitForExistence(timeout: 0.5), other.isHittable { note("found '\(label)' by the start of its name"); return other }
        }
        return nil
    }

    @discardableResult
    func tap(_ label: String, timeout: Double = 6) -> Bool {
        // The first one XCTest can tap (a row's label starts with the name: "Road Trip, Playlist • 8 songs")
        let pred = NSPredicate(format: "label == %@ OR identifier == %@ OR label BEGINSWITH %@", label, label, label + ",")
        let end = Date().addingTimeInterval(timeout)
        repeat {
            for q in [app.buttons.matching(pred), app.staticTexts.matching(pred), app.cells.matching(pred)] {
                for i in 0..<min(q.count, 10) {
                    let el = q.element(boundBy: i)
                    if el.exists && el.isHittable {
                        el.press(); note("tap '\(label)'"); Thread.sleep(forTimeInterval: 1); return true
                    }
                }
            }
            Thread.sleep(forTimeInterval: 0.5)
        } while Date() < end
        note("!! couldn't find '\(label)'")
        return false
    }

    /// An item in an open menu (+ or •••). Menu items can't say whether they're tappable (asking fails the test),
    /// so the newest one on screen is tapped.
    @discardableResult
    func tapMenu(_ label: String, timeout: Double = 6) -> Bool {
        let end = Date().addingTimeInterval(timeout)
        repeat {
            let q = app.buttons.matching(NSPredicate(format: "label == %@", label))
            for i in stride(from: min(q.count, 12) - 1, through: 0, by: -1) {
                let el = q.element(boundBy: i)
                if el.exists && !el.frame.isEmpty && app.frame.contains(CGPoint(x: el.frame.midX, y: el.frame.midY)) {
                    el.press(); note("menu '\(label)'"); Thread.sleep(forTimeInterval: 1); return true
                }
            }
            Thread.sleep(forTimeInterval: 0.5)
        } while Date() < end
        note("!! no menu item '\(label)'")
        return false
    }

    /// Close a sheet by tapping the dimmed page above it.
    func closeSheet() {
        app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.07)).tap()
        Thread.sleep(forTimeInterval: 1.5)
    }

    @discardableResult
    func tapAny(_ labels: [String]) -> Bool {
        for l in labels where find(l, timeout: 2) != nil { if tap(l, timeout: 1) { return true } }
        note("!! none of \(labels)")
        return false
    }

    func settings() {
        tab("Your Library")
        toRoot()
        tap("Settings")
    }

    func tab(_ name: String) {
        let b = app.tabBars.buttons[name]
        if b.waitForExistence(timeout: 4) { b.press() } else { tap(name) }
        Thread.sleep(forTimeInterval: 1)
    }

    func back() {
        let b = app.navigationBars.buttons.element(boundBy: 0)
        if b.exists && b.isHittable { b.press(); Thread.sleep(forTimeInterval: 1) }
    }

    /// Open Now playing from the mini player (the lowest text on screen with the song's name).
    func openNowPlaying() {
        let q = app.staticTexts.matching(NSPredicate(format: "label == %@", "Golden Hour Drive"))
        var best: XCUIElement? = nil
        for i in 0..<min(q.count, 10) {
            let el = q.element(boundBy: i)
            if el.exists && (best == nil || el.frame.midY > best!.frame.midY) { best = el }
        }
        if let b = best { b.press() } else { app.coordinate(withNormalizedOffset: CGVector(dx: 0.35, dy: 0.855)).tap() }
        Thread.sleep(forTimeInterval: 1)
    }

    /// Close Now playing (its ⌄ is at the top: scroll back up first).
    func closeNowPlaying() {
        for _ in 0..<4 {
            let c = app.buttons["Close"]
            if c.exists && c.isHittable { c.press(); Thread.sleep(forTimeInterval: 1); return }
            app.swipeDown()
            Thread.sleep(forTimeInterval: 0.6)
        }
    }

    func step(_ name: String, _ body: () -> Void) {
        note("== \(name)")
        recover()
        body()
    }

    /// Whatever the step before left open is closed first, so one missed tap can't spoil every step after it.
    func recover() {
        let alert = app.alerts.firstMatch
        if alert.exists {
            let cancel = alert.buttons["Cancel"]
            note("closing a note: \(alert.label)")
            if cancel.exists { cancel.tap() } else { alert.buttons.firstMatch.tap() }
            Thread.sleep(forTimeInterval: 1)
        }
        let close = app.buttons["Close"]                       // Now Playing left open
        if close.exists && close.isHittable { close.press(); Thread.sleep(forTimeInterval: 1) }
        let stop = app.buttons["Stop choosing"]                // Your Library left in choosing mode
        if stop.exists && stop.isHittable { stop.tap(); Thread.sleep(forTimeInterval: 1) }
    }

    /// Back to the first page of the current tab.
    func toRoot() {
        for _ in 0..<5 {
            if app.buttons["Create"].exists && app.buttons["Create"].isHittable { return }
            let back = app.navigationBars.buttons.element(boundBy: 0)
            if back.exists && back.isHittable && back.label != "Settings" { back.press() }
            else {                                          // iOS's own swipe back from the left edge
                app.coordinate(withNormalizedOffset: CGVector(dx: 0.01, dy: 0.5))
                    .press(forDuration: 0.05, thenDragTo: app.coordinate(withNormalizedOffset: CGVector(dx: 0.85, dy: 0.5)))
            }
            Thread.sleep(forTimeInterval: 1)
        }
    }

    /// Create → Import → one of Profile / Playlist / Album / Song link / Files. The row reads "Playlist, Spotify · …"
    /// (or just "Playlist", the same as the new-playlist row above it), so the last match is the Import one.
    /// An import page is showing: every kind has "Looking for something else?", and Files has "Choose a file".
    func onImportPage(_ wait: Double) -> Bool {
        if app.staticTexts["Looking for something else?"].waitForExistence(timeout: wait) { return true }
        return app.buttons["Choose a file"].exists
    }

    @discardableResult
    func openImport(_ title: String) -> Bool {
        // A note can pop up over the Create menu at any moment (the demo's YouTube never answers, so the app says a fix
        // may be available). Then the rows can't be reached: close the note and open the menu once more.
        for attempt in 0..<2 {
            if openImportOnce(title) { return true }
            let alert = app.alerts.firstMatch
            guard attempt == 0, alert.exists else { break }
            note("closing a note: \(alert.label)"); alert.buttons.firstMatch.tap(); Thread.sleep(forTimeInterval: 1)
            if find("Import Playlist", timeout: 1) != nil { closeSheet() }
        }
        closeSheet()
        note("!! no Import choice '\(title)'")
        return false
    }

    func openImportOnce(_ title: String) -> Bool {
        var open = false
        for _ in 0..<3 where !open {                       // a page that is still sliding in can swallow the first try
            tab("Your Library")
            toRoot()
            if app.alerts.firstMatch.exists { note("alert: \(app.alerts.firstMatch.label)"); app.alerts.firstMatch.buttons.firstMatch.tap() }
            open = tap("Create", timeout: 4)
            Thread.sleep(forTimeInterval: 1)
            // the "songs were checked" note of the import before can arrive now and close the menu
            let ok = app.alerts.firstMatch.exists ? app.alerts.firstMatch.buttons.firstMatch : app.buttons["OK"]
            if ok.exists {
                note("closing a note: \(app.alerts.firstMatch.label)"); ok.tap(); open = false; Thread.sleep(forTimeInterval: 1)
                if find("Import Playlist", timeout: 1) != nil { closeSheet() }     // the menu stayed open under the note
            }
            if !open { Thread.sleep(forTimeInterval: 2) }
        }
        guard open else { return false }
        // Create is a dark sheet of ordinary buttons now: the import rows are called "Import Profile", "Import Playlist"…
        if find("Import " + title, timeout: 3) == nil { app.swipeUp(); Thread.sleep(forTimeInterval: 1) }   // a short screen
        if tap("Import " + title, timeout: 5) {
            if app.alerts.firstMatch.waitForExistence(timeout: 1.5) {            // a note arriving as the page opens
                note("closing a note: \(app.alerts.firstMatch.label)"); app.alerts.firstMatch.buttons.firstMatch.tap()
            }
            if onImportPage(10) { note("import '\(title)'"); return true }
        }
        return false
    }

    /// Types a link into the open import screen and presses its main button (Find / Find playlists / Import).
    @discardableResult
    func typeLink(_ link: String) -> Bool {
        let field = app.textFields.firstMatch
        guard field.waitForExistence(timeout: 5) else { note("!! no link field"); return false }
        field.press()
        field.typeText(link + "\n")                       // Return puts the keyboard away
        Thread.sleep(forTimeInterval: 1)
        return true
    }

    @discardableResult
    func pressFirst(_ titles: [String]) -> Bool {
        for t in titles {
            let b = app.buttons[t]
            if b.exists && b.isHittable { b.press(); note("tap '\(t)'"); return true }
        }
        note("!! none of \(titles)")
        return false
    }

    func importLink(_ link: String, picture: String? = nil) {
        guard openImport("Playlist"), typeLink(link) else { return }
        if let p = picture { snap(p) }
        guard pressFirst(["Find", "Import"]) else { return }
        if find("Found", timeout: 12) != nil {              // a plain link shows what it is first
            if let p = picture { snap(p + "_found") }
            pressFirst(["Import"])
        }
        Thread.sleep(forTimeInterval: 5)
    }

    func testDemoPictures() throws {
        continueAfterFailure = true
        try? FileManager.default.createDirectory(atPath: out, withIntermediateDirectories: true)
        app.launch()
        Thread.sleep(forTimeInterval: 15)                         // Python starts on the first launch

        step("first start") {
            snap("first_notice")
            tap("Got it", timeout: 20)
            if find("Quick tour", timeout: 10) != nil {
                snap("welcome")
                tap("Quick tour")
                snap("tour_1", wait: 2)
                tap("Next")
                snap("tour_2")
                tap("Video")
                snap("tour_video_start", wait: 1)
                snap("tour_video_playing", wait: 5)
                tap("Close")
            } else { note("!! no welcome card") }
        }

        let links = (ProcessInfo.processInfo.environment["DEMO_LINKS"] ?? "").split(separator: "\n").map(String.init)
        step("playlists") {
            for (k, l) in links.enumerated() where l.hasPrefix("sevbify://playlist") {
                importLink(l, picture: k == 0 ? "shared_link" : nil)
                if k == 0 { snap("playlist_saved", wait: 2) }
            }
        }

        step("playlist order") {
            // The playlist's own buttons: the chips, Sort by, Edit playlist (a song taken out, then the Discard
            // question) and Select with one song ticked. Nothing is saved.
            tab("Your Library")
            toRoot()
            // Road Trip first: it is near the top of the list (a row low on the screen sits behind the mini player)
            for _ in 0..<4 {                                   // the row can be under the mini player: bring it up
                if let el = find("Road Trip", timeout: 1), el.isHittable, el.frame.maxY < app.frame.height * 0.78 { break }
                app.swipeUp()
                Thread.sleep(forTimeInterval: 0.5)
            }
            guard tap("Road Trip") else { snap("playlist_missing", wait: 0.5); return }
            guard find("Name and details", timeout: 5) != nil else { note("!! the playlist page with its buttons didn't open"); return }
            snap("playlist_chips", wait: 2)
            if tap("Add") { snap("playlist_add", wait: 2.5); app.swipeDown(); app.swipeDown() }
            if tap("Sort") {
                snap("playlist_sort", wait: 2)
                tap("Title")
                snap("playlist_sorted", wait: 2)
                if tap("Sort") { tap("Custom order"); Thread.sleep(forTimeInterval: 1.5) }
            }
            if tap("Edit") {
                snap("playlist_edit", wait: 2)
                let remove = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Remove ")).firstMatch
                if remove.waitForExistence(timeout: 3) { remove.tap() } else { note("!! no take-out circle in Edit playlist") }
                snap("playlist_edit_removed", wait: 1.5)
                tap("Close")
                snap("playlist_discard", wait: 1.5)
                tap("Discard")
                Thread.sleep(forTimeInterval: 1.5)
            }
            if tap("Select") {
                Thread.sleep(forTimeInterval: 1)
                let row = app.cells.element(boundBy: 1)
                if row.waitForExistence(timeout: 3) { row.tap() } else { note("!! no rows in Select") }
                snap("playlist_select", wait: 1.5)
                tap("Close")
                if app.alerts.firstMatch.waitForExistence(timeout: 2) { tap("Discard") }
                Thread.sleep(forTimeInterval: 1)
            }
            back()
        }

        step("search") {
            tab("Search")
            snap("search_a")
            let f = app.searchFields.firstMatch
            if f.waitForExistence(timeout: 5) { f.press(); f.typeText("golden hour\n") }
            Thread.sleep(forTimeInterval: 6)
            snap("search_b")
        }

        step("now playing") {
            tab("Your Library")
            toRoot()
            tap("Road Trip")
            snap("nowplaying_a", wait: 2)
            tap("Play")
            snap("playing_playlist", wait: 4)
            openNowPlaying()
            snap("nowplaying_b", wait: 4)
            closeNowPlaying()
        }

        step("saved") {
            if tap("Add to Liked Songs") { snap("saved_a") }
            if tap("Saved in…") { snap("saved_b", wait: 2); tap("Done") }
        }

        step("listen") {
            openNowPlaying()
            for _ in 0..<6 { Thread.sleep(forTimeInterval: 35); tap("Next", timeout: 2) }
            closeNowPlaying()
        }

        step("discover") {
            tab("Home")
            snap("home", wait: 2)
            for _ in 0..<3 where find("Made for you", timeout: 1) == nil { app.swipeUp() }
            if find("Made for you", timeout: 1) != nil { snap("discover_a") } else { note("!! no Made for you yet") }
        }

        step("import") {
            importLink("https://www.deezer.com/playlist/1234567", picture: "import_a")
            snap("import_b", wait: 4)
        }

        step("import profile") {
            guard openImport("Profile") else { return }
            snap("import_profile_a")
            guard typeLink("https://www.deezer.com/profile/4242") else { return }
            pressFirst(["Find playlists"])
            if find("Found", timeout: 15) != nil { snap("import_profile_found") }
            let go = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Import ")).firstMatch
            if go.waitForExistence(timeout: 15) {
                snap("import_profile_choose")
                let goLabel = go.label                     // it is gone once pressed
                go.press(); note("tap '\(goLabel)'")
                Thread.sleep(forTimeInterval: 2)
                snap("import_profile_bar")
                let bar = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Importing ")).firstMatch
                if bar.exists && bar.isHittable { bar.press(); Thread.sleep(forTimeInterval: 1) }
                for l in ["Cancel import", "Done"] where find(l, timeout: 1) != nil { snap("import_profile_progress"); break }
                if find("Done", timeout: 40) != nil { snap("import_profile_summary"); tap("Done") }
            } else { note("!! no playlists to choose") }
        }

        step("import other kinds") {
            for (t, name) in [("Album", "import_album"), ("Song link", "import_song"), ("Files", "import_files")] {
                if openImport(t) { snap(name) }
            }
            if openImport("Song link"), typeLink("not a link") {
                pressFirst(["Find"])
                snap("import_bad_link", wait: 2)
            }
        }

        step("share") {
            tab("Your Library")
            toRoot()
            for _ in 0..<3 where find("Neon Nights", timeout: 1) == nil { app.swipeUp() }
            guard tap("Neon Nights") else { return }
            tap("Play")
            Thread.sleep(forTimeInterval: 4)
            openNowPlaying()
            if tap("Share") { snap("share_sheet", wait: 2); app.swipeDown(velocity: .fast) }
            closeNowPlaying()
        }

        step("pick playlists") {
            tab("Your Library")
            toRoot()
            app.swipeDown(); app.swipeDown(); Thread.sleep(forTimeInterval: 1)      // back to the top: the chips scroll with the list
            snap("library_list")
            if tap("Show as grid") { snap("library_grid"); tap("Show as list") }
            if tapAny(["Sort: Recents", "Sort: Recently added", "Sort: Alphabetical"]) {
                snap("library_sort", wait: 2); closeSheet()
            }
            if tap("Albums") { snap("library_albums"); tap("Show everything") }
            Thread.sleep(forTimeInterval: 1.5)
            guard tap("Choose playlists") else { return }
            Thread.sleep(forTimeInterval: 1.5)
            for name in ["Road Trip", "Focus Flow"] { tap(name); Thread.sleep(forTimeInterval: 0.5) }
            snap("pick_b")
            if tap("More") { snap("pick_more", wait: 2); closeSheet() }
            if tap("Add to folder") { snap("pick_folder", wait: 2); closeSheet() }
            if tap("Delete") { snap("pick_delete", wait: 2); tap("Cancel") }
            tap("Stop choosing")
            if tap("Focus Flow"), tap("Playlist menu") { snap("playlist_menu", wait: 2); closeSheet() }
        }

        step("origins") {
            settings()
            tap("Content and display")
            for _ in 0..<4 where find("Show where playlists came from", timeout: 1) == nil { app.swipeUp() }
            let sw = app.switches["Show where playlists came from"]
            if sw.waitForExistence(timeout: 3) {
                snap("origins_setting")
                if (sw.value as? String) != "1" { sw.coordinate(withNormalizedOffset: CGVector(dx: 0.92, dy: 0.5)).tap() }
                Thread.sleep(forTimeInterval: 1)
                snap("origins_setting_on")
            }
            tab("Your Library")
            toRoot()
            snap("origins_a", wait: 2)
        }

        step("offline") {
            tab("Your Library")
            toRoot()
            tap("On this phone")
            snap("offline_a")
            tap("On this phone")
        }

        step("energy") {
            tab("Your Library")
            toRoot()
            tap("Chill Evenings")
            if tap("Playlist menu") && tapMenu("Sort by energy…") {
                snap("energy_a", wait: 2)
                tap("Create sorted playlist")
                if find("Measure now", timeout: 15) != nil { snap("energy_ask"); tap("Measure now") }
                snap("energy_running", wait: 6)
                _ = find("Chill Evenings · Energetic to calm", timeout: 150)
                snap("energy_b", wait: 2)
            }
            back()
        }

        step("blend") {
            for l in links where l.hasPrefix("sevbify://taste") {
                importLink(l, picture: "blend_a")
                snap("blend_b", wait: 4)
            }
            tab("Your Library")
            if tap("Create") { snap("create_sheet"); app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.2)).tap() }
        }

        step("podcast") {
            tab("Your Library")
            toRoot()
            // the Podcasts row ("Podcasts, 1 followed"), not the Podcasts chip above it
            let podcasts = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "Podcasts, ")).firstMatch
            if podcasts.waitForExistence(timeout: 5) { podcasts.press(); note("tap the Podcasts row"); Thread.sleep(forTimeInterval: 1) }
            else { note("!! no Podcasts row") }
            snap("podcast_browse", wait: 3)
            var f = app.searchFields.firstMatch
            if !f.waitForExistence(timeout: 3) { f = app.textFields.firstMatch }
            if f.waitForExistence(timeout: 3) { f.press(); Thread.sleep(forTimeInterval: 1); f.typeText("the quiet hour\n") }
            Thread.sleep(forTimeInterval: 5)
            snap("podcast_search")
            if tap("The Quiet Hour") {
                snap("podcast_a", wait: 3)
                tap("Follow")
                snap("podcast_followed")
            }
            back(); back()
            snap("podcast_b")
        }

        step("search rows") {
            // Further down a search, like Spotify's: Show all songs, then the Albums and Playlists rows; an album opens.
            tab("Search")
            if find("Songs", timeout: 2) == nil {
                let sf = app.searchFields.firstMatch
                if sf.waitForExistence(timeout: 5) { sf.press(); sf.typeText("golden hour\n") }
                Thread.sleep(forTimeInterval: 6)
            }
            for _ in 0..<6 {
                if let el = find("Summer Static (Deluxe)", timeout: 1), el.isHittable { break }
                app.swipeUp()
                Thread.sleep(forTimeInterval: 0.5)
            }
            snap("search_rows")
            if tap("Summer Static (Deluxe)", timeout: 4) {
                snap("search_album", wait: 4)
                let back = app.navigationBars.buttons.element(boundBy: 0)
                if back.exists && back.isHittable { back.press() }
                Thread.sleep(forTimeInterval: 1)
            }
        }

        step("find more") {
            // Under a playlist's songs: Find more → search → Add.
            tab("Your Library")
            toRoot()
            for _ in 0..<4 {                                   // the row can be under the mini player: bring it up
                if let el = find("Road Trip", timeout: 1), el.isHittable, el.frame.maxY < app.frame.height * 0.78 { break }
                app.swipeUp()
                Thread.sleep(forTimeInterval: 0.5)
            }
            snap("find_more_library", wait: 0.5)
            if tap("Road Trip") {
                Thread.sleep(forTimeInterval: 2)
                for _ in 0..<10 {
                    if let el = find("Find more", timeout: 1), el.isHittable { break }
                    app.swipeUp()
                    Thread.sleep(forTimeInterval: 0.5)
                }
                if tap("Find more") {
                    var tf = app.textFields["Search for songs"]
                    if !tf.waitForExistence(timeout: 4) { tf = app.textFields.firstMatch }
                    if tf.waitForExistence(timeout: 2) { tf.press(); tf.typeText("low\n") } else { note("!! no Find more field") }
                    Thread.sleep(forTimeInterval: 7)
                    snap("find_more")                                // the page brought the search to the top by itself
                    if tap("Add", timeout: 4) { snap("find_more_added") }
                }
            }
        }

        step("pair and profile") {
            settings()
            snap("settings")
            tap("Your computer")
            snap("pair_a")
            settings()
            tap("Privacy and profile")
            for _ in 0..<8 where find("Export profile…", timeout: 1) == nil { app.swipeUp() }
            snap("profile_b")
            settings()
            for _ in 0..<3 where find("About and updates", timeout: 1) == nil { app.swipeUp() }
            app.swipeUp()                                   // clear of the tab bar
            tap("Help and troubleshooting")
            snap("settings_help")
            settings()
            tap("Playback")
            tap("Equaliser")
            snap("equaliser")
        }
        step("preview") {
            tab("Search")
            let sf = app.searchFields.firstMatch
            if sf.waitForExistence(timeout: 5) { sf.press(); sf.typeText("golden hour\n") }
            Thread.sleep(forTimeInterval: 5)
            let more = app.buttons.matching(identifier: "More").firstMatch
            if more.waitForExistence(timeout: 5) {
                more.press()
                snap("preview_menu")
                if tap("Preview (30 s)") {
                    snap("preview_a", wait: 4)
                    snap("preview_b", wait: 6)
                    tapMenu("Close")                                   // the card's own Close button (the newest)
                    snap("preview_closed", wait: 2)                    // what's on screen after Close
                    try? app.debugDescription.write(toFile: out + "/after_preview_close.txt", atomically: true, encoding: .utf8)
                    for _ in 0..<3 where app.buttons["Play full song"].exists {
                        note("preview still open: pulling the card down")
                        app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.08))
                            .press(forDuration: 0.05, thenDragTo: app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.95)))
                        Thread.sleep(forTimeInterval: 1.5)
                    }
                }
            }
        }

        step("change source link") {
            for _ in 0..<2 where !(app.buttons["Create"].exists && app.buttons["Create"].isHittable) { closeSheet() }   // a menu the step before may have left open
            tab("Your Library")
            toRoot()
            for _ in 0..<3 where find("Neon Nights", timeout: 1) == nil { app.swipeUp() }
            guard tap("Neon Nights"), tap("Playlist menu") else { return }
            guard tap("Change source link") else { closeSheet(); return }
            snap("change_source_a", wait: 2)
            if typeLink("https://example.com/list.txt"), tap("Check link") { snap("change_source_refused", wait: 3) }
            tap("Cancel")
        }
        step("wrapped") {
            for _ in 0..<2 where !(app.buttons["Create"].exists && app.buttons["Create"].isHittable) { closeSheet() }
            tab("Home")
            toRoot()
            guard tap("Profile and settings"), tap("Your Wrapped") else { return }
            snap("wrapped_a", wait: 3)
            tap("All time")
            Thread.sleep(forTimeInterval: 2)
            for _ in 0..<14 where !app.staticTexts["SEVBIFY"].exists {
                app.coordinate(withNormalizedOffset: CGVector(dx: 0.8, dy: 0.5)).tap()
                Thread.sleep(forTimeInterval: 1.0)
            }
            snap("wrapped_last", wait: 1)
            tap("Close")
        }

        note("done")
    }
}
