import XCTest

final class BarUITests: XCTestCase {
    @MainActor
    func testNames() {
        for v in ["app", "a", "b", "c", "d"] {
            let app = XCUIApplication()
            if v != "app" { app.launchEnvironment["TMPV"] = v }
            app.launch()
            _ = app.tabBars.firstMatch.waitForExistence(timeout: 20)
            for b in app.tabBars.buttons.allElementsBoundByIndex { print("TMP ui \(v) label=\(b.label) id=\(b.identifier) selected=\(b.isSelected) \(b.frame)") }
            print("TMP texts \(v) \(app.tabBars.staticTexts.allElementsBoundByIndex.map(\.label))")
        }
    }
}
