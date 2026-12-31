import XCTest

/// What few do, and seldom: a file taken in, the types put in another order, an entry of a day to come.
final class SeldomJourney: Journey {
    func testABackupIsRestoredOnlyIntoEmptyBooks() async throws {
        let other = Api(base: URL(string: site.address)!, changes: Changes(), booksFile: try written("other.db", Data())) { _ in }
        let opened = await other.open(currency: "INR")
        XCTAssertTrue(opened)
        try await other.newAccount(NewAccount(name: "Purse", type: "assets.cash", balance: "75", statementDay: nil, dueDay: nil))
        let backup = try await other.backup()
        start(file: try written(backup.name, backup.file))
        go("Settings")
        tap("Restore a backup")
        shows("1 entries, 0 tags", part: true)
        tap("Cancel")
        tap("Restore a backup")
        tap("Restore")
        try await soon("restored") { try await books.accounts().kinds.flatMap(\.cards).map(\.name) == ["Purse"] }
        tap("Restore a backup")
        shows("This file can't be restored")
        shows("There is something in your books already. A backup opens only in empty ones.")
        tap("Cancel")
        shows("Your data")
    }

    func testAFileThatIsNoBackupIsRefused() async throws {
        start(file: try written("holiday.json", Data("not books".utf8)))
        go("Settings")
        tap("Restore a backup")
        shows("This file can't be restored")
        tap("Cancel")
        shows("Your data")
    }

    func testAnotherProgramsFileIsReadByTheServer() async throws {
        let found = #"{"errors": [], "warnings": ["1 line was skipped"], "new_accounts": ["HDFC"], "new_categories": ["Food"], "transactions": 2, "date_from": "2026-01-01", "date_to": "2026-02-01"}"#
        site["POST /api/import"] = (200, found)
        start(file: try written("bank.csv", Data("date,amount".utf8)))
        go("Settings")
        tap("Sync", part: true)
        tap("Sign in")
        type("Email", "asha@example.com")
        type("Password", "long enough\n")
        shows("Signed in as", part: true)
        noPassword(within: 2)
        back()
        tap("Import")
        shows("2 entries, 2026-01-01 to 2026-02-01")
        shows("New accounts: HDFC")
        shows("New categories: Food")
        shows("1 line was skipped")
        site["POST /api/import"] = (200, found.replacingOccurrences(of: #""errors": []"#, with: #""errors": ["Line 3 has no date"]"#))
        press("Import")
        shows("Line 3 has no date")
        site["POST /api/import"] = (200, found)
        press("Import")
        gone("New accounts: HDFC")
        site["POST /api/import"] = (500, "{}")
        tap("Import")
        shows("finode is having trouble. Please try again.")
        for page in ["AI assistants", "Delete your account"] { visits(page) }
    }

    func testTheTypesArePutInAnotherOrder() async throws {
        try await household()
        start()
        go("Settings")
        tap("Order of account types")
        shows("Loan", part: true)
        let handles = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Reorder'"))
        let last = handles.element(boundBy: handles.count - 1), first = handles.element(boundBy: 0)
        func moved() async throws -> Bool {
            let order = try await books.profile().accountTypeOrder
            return !order.isEmpty && order.last != "liabilities.loan"
        }
        // A press while the page still slides in picks nothing up, and the drag after it moves nothing.
        for _ in 0..<3 where (try? await moved()) != true {
            last.press(forDuration: 0.8, thenDragTo: first, withVelocity: .slow, thenHoldForDuration: 0.5)
            try await Task.sleep(for: .seconds(1))
        }
        try await soon("Loan moved up", moved)
    }

    func testAnEntryOfADayToComeWaitsAboveTheOthers() async throws {
        let later = ago(-2)
        try await household { try await $0.spend("Dentist", "800", date: later) }
        start()
        tab("Transactions")
        tap("1 upcoming", part: true)
        tap("Dentist", part: true)
        shows("Dining", part: true)
        tap("More", "Delete", "Cancel")
        shows("Dining", part: true)
    }

    func testWhatWasSpentIsSplitBetweenTwoCategoriesFromTheEntrysPage() async throws {
        try await household { try await $0.spend("Taj", "900") }
        start()
        tab("Transactions")
        tap("Taj", part: true)
        tap("Dining", part: true)
        shows("All ₹900 has a category")
        type("Amount", "600")
        rest()
        shows("₹300 with no category yet")
        tap("Add a category", "Save")
        shows("Choose a category for each row")
        tap("Category, Choose")
        tap("Fuel", part: true)
        shows("All ₹900 has a category")
        tap("Save")
        try await soon("split") {
            try await books.newest().categories?.parts.map { "\($0.name) \(whole($0.amount))" }.sorted() == ["Dining 600", "Fuel 300"]
        }
    }

    func testAClosedCategoryAndEnvelopeKeepTheirNamesInTheSplit() async throws {
        try await household { api in
            try await api.spend("Taj", "900")
            let e = try await api.newest(), food = try await api.envelope(named: "Food")
            try await api.setEntryEnvelopes(e.row.id, [SplitPart(id: food, amount: "900")])
            _ = try await api.deleteCategory(try XCTUnwrap(e.categories?.parts.first?.id))
            _ = try await api.deleteEnvelope(food)
        }
        start()
        tab("Transactions")
        tap("Taj", part: true)
        tap("Food", part: true)
        shows("Envelope, Food")
        type("Amount", "800")
        tap("Save")
        try await soon("kept") { try await books.newest().envelopes?.parts.map { "\($0.name) \(whole($0.amount))" } == ["Food 800"] }
        tap("Dining", part: true)
        shows("Category, Dining")
        type("Amount", "600")
        tap("Save")
        try await soon("kept") { try await books.newest().categories?.parts.map { "\($0.name) \(whole($0.amount))" } == ["Dining 600"] }
    }

    func testAFilterWithNothingToChooseSaysWhy() async throws {
        try await begin { try await $0.newAccount(NewAccount(name: "HDFC", type: "assets.cash", balance: "500", statementDay: nil, dueDay: nil)) }
        start()
        tab("Transactions")
        tap("Filter")
        tap("Merchant")
        shows("No merchants yet.", part: true)
        tap("Tag")
        shows("No tags yet.", part: true)
        tap("Show")
        shows("HDFC", part: true)
    }
}
