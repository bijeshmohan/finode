import XCTest

final class KindProbe: XCTestCase {
    private func shot(_ app: XCUIApplication, _ name: String) {
        let full = app.screenshot().image
        let format = UIGraphicsImageRendererFormat(); format.scale = 2
        let small = UIGraphicsImageRenderer(size: CGSize(width: full.size.width, height: 420), format: format).image { _ in full.draw(at: .zero) }
        let text = small.jpegData(compressionQuality: 0.75)!.base64EncodedString()
        print("SHOT-BEGIN \(name)")
        var i = text.startIndex
        while i < text.endIndex { let j = text.index(i, offsetBy: 900, limitedBy: text.endIndex) ?? text.endIndex; print("SHOT:\(text[i..<j])"); i = j }
        print("SHOT-END")
    }

    func testMenu() {
        for (name, look) in [("light", XCUIDevice.Appearance.light), ("dark", .dark)] {
            XCUIDevice.shared.appearance = look
            let app = XCUIApplication()
            app.launchArguments = ["-appearance", name]
            app.launch()
            sleep(4)
            let add = app.buttons["Add"].firstMatch
            print("PROBE add", add.waitForExistence(timeout: 20))
            if !add.exists { print("PROBE tree", app.debugDescription); shot(app, "\(name)-start"); continue }
            add.tap()
            let expense = app.buttons["Expense"].firstMatch
            print("PROBE expense", expense.waitForExistence(timeout: 10))
            expense.tap()
            let kind = app.buttons["Kind: Expense"].firstMatch
            print("PROBE kind", kind.waitForExistence(timeout: 15))
            if !kind.exists { print("PROBE tree", app.debugDescription); shot(app, "\(name)-form"); continue }
            sleep(2)
            kind.tap(); sleep(2)
            shot(app, "\(name)-menu")
            app.buttons["Transfer"].firstMatch.tap(); sleep(1)
            print("PROBE turned", app.buttons["Kind: Transfer"].firstMatch.exists)
        }
    }
}
