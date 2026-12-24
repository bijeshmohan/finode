import XCTest

/// Temporary: real drags over the Categories page's top, drawn in each way; the app notes every frame.
final class SwitchTrialTests: XCTestCase {
    @MainActor func testDrags() throws {
        for kind in ["real", "neg"] {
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
            for dy in [-90, 90, -65, 65, -45, 45, 60] as [CGFloat] { drag(dy) }
            drag(-150, 600); drag(150, 600)
            drag(-35)
            shoot("part")
            drag(-200)
            shoot("stuck")
            XCTAssertTrue(app.staticTexts["income 5"].exists || app.staticTexts["income 8"].exists)
            app.buttons["Expense"].firstMatch.tap()
            sleep(2)
            XCTAssertTrue(app.staticTexts["expense 1"].isHittable, "A tap on the switch did not change the list")
            shoot("expense")
            drag(120); shoot("after-pull")
            app.terminate()
            let notes = (try? String(contentsOfFile: "/tmp/finode-trial-\(kind).txt", encoding: .utf8)) ?? "none"
            for line in notes.split(separator: "\n") { print("STATE|\(kind)|\(line)") }
        }
    }
}
