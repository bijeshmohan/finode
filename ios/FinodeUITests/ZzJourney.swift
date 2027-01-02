import XCTest

final class ZzJourney: Journey {
    func picture(_ name: String) {
        let image = XCUIScreen.main.screenshot().image
        let size = CGSize(width: image.size.width, height: image.size.height)
        let format = UIGraphicsImageRendererFormat()
        format.scale = 1.5
        let small = UIGraphicsImageRenderer(size: size, format: format).image { _ in image.draw(in: CGRect(origin: .zero, size: size)) }
        let all = Array(small.jpegData(compressionQuality: 0.6)!.base64EncodedString())
        for (i, at) in stride(from: 0, to: all.count, by: 3000).enumerated() {
            print("PIC|\(name)|\(i)|" + String(all[at..<min(at + 3000, all.count)]))
        }
    }

    func frames(_ when: String) {
        guard let whole = try? app.snapshot() else { return }
        func walk(_ one: XCUIElementSnapshot) {
            if one.elementType == .toolbar || one.elementType == .keyboard || ["Next", "Note", "pressed", "Envelope: Optional", "Amount"].contains(one.label) {
                print("DIAG|\(when)|\(one.elementType.rawValue)|\(one.label)|\(one.frame)|\(one.identifier)")
            }
            one.children.forEach(walk)
        }
        walk(whole)
    }

    func next(_ which: String) async throws {
        diag = which
        try await household()
        start()
        add(which == "6" ? "Transfer" : "Expense")
        shows("Next")
        if which != "5" { app.typeText("75.50") }
        frames("\(which) before")
        if which == "0" { picture("before") }
        app.buttons["Next"].firstMatch.tap()
        try await Task.sleep(for: .seconds(2))
        frames("\(which) after")
        picture("after\(which)")
        print("DIAG|\(which) wallet|\(app.staticTexts.matching(NSPredicate(format: "label CONTAINS 'Wallet'")).count)")
        guard app.buttons["Next"].exists else { return }
        app.buttons["Next"].firstMatch.press(forDuration: 0.3)
        try await Task.sleep(for: .seconds(2))
        frames("\(which) again")
    }

    func testA0() async throws { try await next("0") }
    func testA1() async throws { try await next("1") }
    func testA2() async throws { try await next("2") }
    func testA3() async throws { try await next("3") }
    func testA4() async throws { try await next("4") }

    func testA5() async throws { try await next("5") }
    func testA6() async throws { try await next("6") }

    func testPictures() async throws {
        try await household()
        start()
        add("Expense")
        picture("new")
        type("Amount", "1740")
        tap("Account: Choose")
        tap("HDFC", part: true)
        tap("Add a payee")
        type("Payee", "Taj\n")
        tap("Category: Optional")
        tap("Dining", part: true)
        tap("Envelope: Optional")
        tap("Food", part: true)
        type("Note", "Dinner after the match, the long way round\n")
        try await Task.sleep(for: .seconds(1))
        picture("record")
        tap("Save")
        try await soon("saved") { try await self.books.newest().row.title == "Taj" }
        tab("Transactions")
        tap("Taj", part: true)
        try await Task.sleep(for: .seconds(2))
        picture("entry")
        back()
        add("Transfer")
        try await Task.sleep(for: .seconds(1))
        picture("transfer")
    }
}
