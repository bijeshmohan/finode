import XCTest

/// Temporary: real drags over the Categories page's top, drawn in each way; the app notes every frame.
final class SwitchTrialTests: XCTestCase {
    @MainActor func testDrags() throws {
        for kind in ["real", "plain", "geo", "geoNoBar", "geoFlat", "geoPad", "zeroPad", "soft", "split"] {
            let app = XCUIApplication()
            app.launchArguments = ["-trial", kind]
            app.launch()
            sleep(2)
            func drag(_ dy: CGFloat, _ speed: CGFloat = 80) {
                let from = app.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.6))
                from.press(forDuration: 0.05, thenDragTo: from.withOffset(CGVector(dx: 0, dy: dy)), withVelocity: XCUIGestureVelocity(speed), thenHoldForDuration: 0.3)
                sleep(1)
            }
            func shoot(_ name: String) {
                let text = Array(app.screenshot().image.jpegData(compressionQuality: 0.3)!.base64EncodedString())
                for (n, from) in stride(from: 0, to: text.count, by: 900).enumerated() {
                    print("SHOT|\(kind)-\(name)|\(n)|\(String(text[from..<min(from + 900, text.count)]))")
                }
            }
            app.buttons["Expense"].firstMatch.tap()
            sleep(2)
            print("STATE|\(kind)|TAP at rest \(app.staticTexts["expense 3"].exists)")
            for dy in [-65, 65, -45, 60] as [CGFloat] { drag(dy) }
            drag(-300)
            app.buttons["Income"].firstMatch.tap()
            sleep(2)
            print("STATE|\(kind)|TAP stuck \(app.staticTexts["income 3"].exists || app.staticTexts["income 7"].exists)")
            drag(-260)
            shoot("stuck")
            app.terminate()
            let notes = (try? String(contentsOfFile: "/tmp/finode-trial-\(kind).txt", encoding: .utf8)) ?? "none"
            for line in notes.split(separator: "\n") { print("STATE|\(kind)|\(line)") }
        }
    }
}
