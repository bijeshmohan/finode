import XCTest

/// Temporary: real drags over the Categories page's top, drawn in each way; the app notes every frame.
final class SwitchTrialTests: XCTestCase {
    @MainActor func testDrags() throws {
        for kind in ["real", "when", "native", "always", "dark"] {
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
            func taps(_ at: String) {
                for n in 0..<8 {
                    let kind2 = n % 2 == 0 ? "Expense" : "Income"
                    app.buttons[kind2].firstMatch.tap()
                    usleep(1_200_000)
                    print("STATE|\(kind)|TAP \(at) \(n) \(app.buttons[kind2].firstMatch.isSelected) \(app.staticTexts["\(kind2.lowercased()) 3"].exists)")
                }
            }
            shoot("a-launch")
            if kind == "dark" || kind == "always" { drag(-300); shoot("d-stuck"); app.terminate(); continue }
            taps("rest")
            shoot("b-tapped")
            for dy in [-90, 90, -65, 65, -45, 60, 90, -150, 200] as [CGFloat] { drag(dy) }
            shoot("c-back")
            drag(-300)
            shoot("d-stuck")
            drag(250); drag(250); shoot("e-again")
            drag(-45); shoot("f-part")
            app.terminate()
            let notes = (try? String(contentsOfFile: "/tmp/finode-trial-\(kind).txt", encoding: .utf8)) ?? "none"
            for line in notes.split(separator: "\n") { print("STATE|\(kind)|\(line)") }
        }
    }
}
