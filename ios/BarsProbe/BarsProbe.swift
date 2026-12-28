import XCTest

final class BarsProbe: XCTestCase {
    private func shot(_ app: XCUIApplication, _ name: String) {
        let full = app.screenshot().image
        let size = CGSize(width: full.size.width, height: 560)
        let format = UIGraphicsImageRendererFormat(); format.scale = 1.5
        let small = UIGraphicsImageRenderer(size: size, format: format).image { _ in full.draw(at: .zero) }
        let text = small.jpegData(compressionQuality: 0.6)!.base64EncodedString()
        print("SHOT-BEGIN \(name)")
        var i = text.startIndex
        while i < text.endIndex { let j = text.index(i, offsetBy: 900, limitedBy: text.endIndex) ?? text.endIndex; print("SHOT:\(text[i..<j])"); i = j }
        print("SHOT-END")
    }

    func testBars() {
        let app = XCUIApplication()
        app.launchEnvironment["BARS_PROBE"] = "1"
        app.launch()
        for kind in ["plain", "card", "few"] {
            app.buttons["open \(kind)"].firstMatch.tap()
            let shown = app.staticTexts["shown"].firstMatch
            print("PROBE \(kind) start", shown.waitForExistence(timeout: 5), shown.label)
            sleep(1)
            shot(app, "\(kind)-start")
            let chart = app.descendants(matching: .any)["Months"].firstMatch
            let found = chart.waitForExistence(timeout: 3)
            print("PROBE \(kind) chart", found, found ? "\(chart.elementType.rawValue) \(chart.frame)" : "-", app.windows.firstMatch.frame, shown.frame)
            if kind != "few" { for l in app.debugDescription.split(separator: "\n").prefix(90) { print("PROBE tree", l) } }
            let f = found ? chart.frame : CGRect(x: 16, y: shown.frame.midY - (kind == "card" ? 190 : 167), width: 370, height: 110)
            func at(_ x: CGFloat, _ y: CGFloat = 0.5) -> XCUICoordinate {
                app.coordinate(withNormalizedOffset: .zero).withOffset(CGVector(dx: f.minX + f.width * x, dy: f.minY + f.height * y))
            }
            for i in 0..<6 { at((CGFloat(i) + 0.5) / 6, 0.6).tap(); usleep(500_000); print("PROBE \(kind) tap \(i)", shown.label) }
            at(1.0 / 12, 0.95).tap(); usleep(500_000); print("PROBE \(kind) tap on the first name", shown.label)
            shot(app, "\(kind)-tapped")
            for n in 0..<4 {
                at(0.25).press(forDuration: 0.02, thenDragTo: at(0.8), withVelocity: .fast, thenHoldForDuration: 0)
                if n == 0 {
                    shot(app, "\(kind)-moving")
                    for t in 0..<8 { print("PROBE \(kind) moving \(t)", app.staticTexts["window"].firstMatch.label); usleep(500_000) }
                }
                sleep(1)
                print("PROBE \(kind) swipe \(n) still there:", shown.exists, shown.exists ? shown.label : "-", app.staticTexts["window"].firstMatch.label)
                if !shown.exists { break }
                if n == 0 { shot(app, "\(kind)-swiped") }
            }
            if shown.exists {
                shot(app, "\(kind)-oldest")
                at(0.42, 0.6).tap(); usleep(500_000); print("PROBE \(kind) tap the third after swiping", shown.label, app.staticTexts["window"].firstMatch.label)
                at(0.5).press(forDuration: 0.4, thenDragTo: at(0.3), withVelocity: .slow, thenHoldForDuration: 0.3); sleep(3); shot(app, "\(kind)-dragged"); print("PROBE \(kind) slow drag", shown.label, app.staticTexts["window"].firstMatch.label)
                app.buttons["far"].firstMatch.tap(); sleep(1); print("PROBE \(kind) far", shown.label, app.staticTexts["window"].firstMatch.label)
                shot(app, "\(kind)-far")
                at(0.5, 0.5).press(forDuration: 0.02, thenDragTo: at(0.5, -1.2)); sleep(1); print("PROBE \(kind) page scrolls up from the bars", shown.exists ? "\(shown.frame)" : "gone")
                app.navigationBars.buttons.firstMatch.tap(); sleep(1)
            }
        }
    }
}
