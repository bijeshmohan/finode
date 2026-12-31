import XCTest
final class TryJourney: Journey {
    private func picture(_ name: String) async throws {
        try await Task.sleep(for: .seconds(1.5))
        let whole = XCUIScreen.main.screenshot().image, size = CGSize(width: 402, height: 402 * whole.size.height / whole.size.width)
        let small = UIGraphicsImageRenderer(size: size, format: { let f = UIGraphicsImageRendererFormat.default(); f.scale = 1.5; return f }())
            .image { _ in whole.draw(in: CGRect(origin: .zero, size: size)) }
        let words = Array(small.jpegData(compressionQuality: 0.6)!.base64EncodedString())
        for (n, start) in stride(from: 0, to: words.count, by: 900).enumerated() {
            print("PIC|\(name)|\(n)|\(String(words[start..<min(start + 900, words.count)]))|")
        }
        let keys = app.keyboards.firstMatch
        for b in ["Next", "Done", "Tags", "Note", "Hide keyboard"] where app.buttons[b].exists { print("TRYING \(name) \(b) \(app.buttons[b].frame) keys \(keys.exists ? keys.frame : .zero)") }
    }
    func testPictures() async throws {
        try await household()
        start()
        add("Expense")
        try await picture("1-opened")
        app.typeText("900")
        tap("Add a payee")
        try await picture("2-payee")
    }
    func testPicturesOfTheRest() async throws {
        try await household()
        XCUIDevice.shared.appearance = .dark
        start()
        add("Transfer")
        try await picture("3-dark-transfer")
        app.typeText("900")
        app.buttons["Next"].tap()
        try await picture("4-next")
        back()
        try await picture("5-back")
        XCUIDevice.shared.appearance = .light
        start()
        add("Expense")
        app.typeText("900")
        tap("With: just me", "Asha", "Amounts")
        type("Your share", "500")
        try await picture("6-split")
    }
}
