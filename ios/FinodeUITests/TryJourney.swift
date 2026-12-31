import XCTest
final class TryJourney: Journey {
    private func says(_ how: String, _ when: String) {
        print("TRYING \(how) \(when): keyboard \(app.keyboards.firstMatch.exists) next \(app.buttons["Next"].exists) done \(app.buttons["Done"].exists)")
    }
    private func look(_ how: String) async throws {
        try await household()
        Journey.how = how
        start()
        tap("Add")
        tap("Expense")
        Thread.sleep(forTimeInterval: 2.5)
        says(how, "opened")
        if how == "0" { print("TRYING SCREEN\n" + screen()) }
        app.typeText("5")
        Thread.sleep(forTimeInterval: 1)
        says(how, "typed")
        tap("Add a payee")
        Thread.sleep(forTimeInterval: 1)
        says(how, "payee")
        type("Amount", "7")
        Thread.sleep(forTimeInterval: 1)
        says(how, "back")
        if app.buttons["Next"].exists { app.buttons["Next"].tap(); Thread.sleep(forTimeInterval: 1); print("TRYING \(how) leads: \(app.staticTexts["HDFC"].exists || app.buttons["HDFC"].exists)") }
    }
    func test0Now() async throws { try await look("0") }
    func test1Field() async throws { try await look("field") }
    func test2List() async throws { try await look("list") }
    func test3Flag() async throws { try await look("flag") }
    func test4Default() async throws { try await look("default") }
    func test5Bar() async throws { try await look("bar") }
    func test6Again() async throws { try await look("again") }
}
