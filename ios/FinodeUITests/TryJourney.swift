import XCTest
final class TryJourney: Journey {
    func testWhen() async throws {
        try await household()
        for how in ["0", "50", "200", "400", "700", "again", "0", "50", "200", "400", "700", "again"] {
            Journey.how = how
            start()
            tap("Add")
            tap("Expense")
            Thread.sleep(forTimeInterval: 2.5)
            let bar = app.buttons.allElementsBoundByIndex.filter { $0.exists && $0.isHittable && $0.frame.minY > 300 }.map(\.label)
            print("TRYING \(how): keyboard \(app.keyboards.firstMatch.exists) next \(app.buttons["Next"].exists) done \(app.buttons["Done"].exists) \(bar)")
            app.terminate()
        }
    }
}
