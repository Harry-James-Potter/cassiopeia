import XCTest

/// Goes through the app with the demo listings and keeps a screenshot of each screen (CI publishes them to ci/screens).
final class CassiopeiaUITests: XCTestCase {
    override func setUp() {
        continueAfterFailure = true
    }

    private func keep(_ app: XCUIApplication, _ name: String) {
        let shot = XCTAttachment(screenshot: app.screenshot())
        shot.name = name
        shot.lifetime = .keepAlways
        add(shot)
    }

    private func launch(_ extra: [String] = []) -> XCUIApplication {
        let app = XCUIApplication()
        app.launchArguments = ["-UITesting"] + extra
        app.launch()
        return app
    }

    /// A tab, whether iOS shows it in the tab bar or apart (Ask, on iOS 26).
    private func tab(_ app: XCUIApplication, _ name: String) -> XCUIElement {
        let inBar = app.tabBars.buttons[name]
        return inBar.exists ? inBar : app.buttons[name].firstMatch
    }

    func testScreens() {
        let app = launch()
        let zola = app.buttons["row-zola-t3"]
        XCTAssertTrue(zola.waitForExistence(timeout: 20))
        sleep(1)
        keep(app, "01-listings")

        zola.tap()
        sleep(2)
        keep(app, "02-detail")
        app.swipeUp()
        sleep(1)
        keep(app, "03-detail-checklist")
        app.swipeUp()
        app.swipeUp()
        sleep(1)
        keep(app, "04-detail-more")
        app.navigationBars.buttons.element(boundBy: 0).tap()
        sleep(1)

        let ile = app.buttons["row-iledenantes-t3"]
        if ile.waitForExistence(timeout: 5) {
            ile.swipeRight()
            sleep(1)
            keep(app, "05-swipe-shortlist")
            if ile.exists { ile.swipeRight() }
            sleep(1)
        }

        let house = app.buttons.matching(NSPredicate(format: "label BEGINSWITH %@", "House with a table tennis room")).firstMatch
        if house.waitForExistence(timeout: 5) {
            house.tap()
            sleep(1)
            keep(app, "06-house-watch")
            let sebastien = app.buttons["row-sebastien-house"]
            if sebastien.waitForExistence(timeout: 5) {
                sebastien.tap()
                sleep(2)
                app.swipeUp()
                sleep(1)
                keep(app, "07-house-detail")
                app.swipeUp()
                sleep(1)
                keep(app, "08-house-room")
                app.navigationBars.buttons.element(boundBy: 0).tap()
                sleep(1)
            }
        }

        let watches = tab(app, "Watches")
        if watches.waitForExistence(timeout: 5) {
            watches.tap()
            sleep(1)
            keep(app, "09-watches")
            let card = app.buttons["watch-ping-house"].firstMatch
            if card.waitForExistence(timeout: 5) {
                card.tap()
                sleep(1)
                keep(app, "10-watch")
            }
        }

        let ask = tab(app, "Ask")
        if ask.waitForExistence(timeout: 5) {
            ask.tap()
            sleep(1)
            keep(app, "11-ask")
            let suggestion = app.buttons["Which one should I visit first?"].firstMatch
            if suggestion.waitForExistence(timeout: 5) {
                suggestion.tap()
                sleep(3)
                keep(app, "12-ask-answer")
            }
        }

        let you = tab(app, "You")
        if you.waitForExistence(timeout: 5) {
            you.tap()
            sleep(1)
            keep(app, "13-you")
            app.swipeUp()
            sleep(1)
            keep(app, "14-you-more")
        }
    }

    func testDark() {
        let app = launch(["-Dark"])
        let zola = app.buttons["row-zola-t3"]
        XCTAssertTrue(zola.waitForExistence(timeout: 20))
        sleep(1)
        keep(app, "21-dark-listings")
        zola.tap()
        sleep(2)
        app.swipeUp()
        sleep(1)
        keep(app, "22-dark-detail")
    }

    func testSapphire() {
        let app = launch(["-Palette", "sapphire"])
        XCTAssertTrue(app.buttons["row-zola-t3"].waitForExistence(timeout: 20))
        sleep(1)
        keep(app, "31-sapphire-listings")
    }

    func testOpening() {
        // XCTest waits for the app to settle after launch, which is after the animation: hold the last frame.
        let app = launch(["-Opening", "-OpeningHold"])
        sleep(1)
        keep(app, "00-opening")
        app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5)).tap()
        XCTAssertTrue(app.buttons["row-zola-t3"].waitForExistence(timeout: 20))
        sleep(1)
        keep(app, "00-opening-after")
    }
}
