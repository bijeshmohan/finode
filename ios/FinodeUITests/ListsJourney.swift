import XCTest

/// The lists: narrowed, read on, and the tags on them.
final class ListsJourney: Journey {
    func testAFilterOfEachKindNarrowsTheListAndComesOff() async throws {
        try await household { api in
            try await api.spend("Taj", "900", tags: ["treat"])
            try await api.spend("Shell", "300", from: "Wallet", on: "Fuel")
        }
        start()
        tab("Transactions")
        tap("Filter")
        type("Search", "nothing like it")
        shows("No match for “nothing like it”.")
        tap("close")
        tap("HDFC", part: true)
        tap("Category")
        tap("Dining", part: true)
        tap("Merchant")
        tap("Taj", part: true)
        tap("Tag")
        tap("treat", part: true)
        tap("Show")
        gone("Shell", part: true)
        for what in ["Account", "Category", "Merchant", "Tag"] { tap("Clear \(what)") }
        shows("Shell", part: true)
        tap("Filter")
        tap("Wallet", part: true)
        tap("Merchant")
        tap("Taj", part: true)
        tap("Show")
        shows("Nothing matches in", part: true)
        tap("Clear filters")
        shows("Shell", part: true)
        tap("Filter", "Clear all")
        shows("Shell", part: true)
    }

    func testAMonthWithNothingLeadsToOneThatHasSomething() async throws {
        let old = ago(months: 2), between = ago(months: 1), before = ago(months: 3)
        try await household { try await $0.spend("Old", "10", date: old) }
        start()
        tab("Transactions")
        tap(bar(between), part: true)
        shows("The last one before it was on", part: true)
        tap("Go to", part: true)
        shows("Old", part: true)
        tap(bar(before), part: true)
        shows("Your first transaction was on", part: true)
    }

    private func longMonth() async throws {
        // Over the days of last month: a day is never cut in two, so seventy on one day would come all at once.
        let month = ago(months: 1).prefix(7)
        try await household { api in
            for n in 0..<70 { try await api.spend("Tea \(n)", "\(n + 1)", date: month + String(format: "-%02d", n * 28 / 70 + 1)) }
        }
        start()
    }

    /// Down to the first of the seventy, which comes only as the list is scrolled.
    private func toTheFirst(line: UInt = #line) {
        let first = app.staticTexts["Tea 0"]
        for _ in 0..<12 where !first.exists { app.swipeUp(velocity: .fast) }
        XCTAssertTrue(first.waitForExistence(timeout: 5), line: line)
    }

    func testALongMonthIsReadAsItIsScrolled() async throws {
        try await longMonth()
        tab("Transactions")
        tap(bar(ago(months: 1)), part: true)
        shows("Tea 69", part: true)
        XCTAssertFalse(app.staticTexts["Tea 0"].exists)
        toTheFirst()
    }

    func testAnAccountsLongMonthIsReadAsItIsScrolled() async throws {
        try await longMonth()
        tab("Accounts")
        tap("HDFC", part: true)
        tap(bar(ago(months: 1)), part: true)
        shows("Tea 69", part: true)
        toTheFirst()
    }

    func testATagIsRenamedMergedAndDeletedFromItsPage() async throws {
        let last = ago(months: 1)
        try await household { api in
            try await api.spend("Taj", "900", tags: ["treat"])
            try await api.spend("Shell", "300", on: "Fuel", date: last, tags: ["trip"])
        }
        start()
        go("Tags")
        tap("treat", part: true)
        tap("More", "Rename or merge")
        type("Name", "dinner out")
        tap("Rename")
        try await soon("renamed") { try await Set(books.tags().map(\.tag)) == ["trip", "dinner-out"] }
        tap("More", "Filter", "Clear all")
        tap("More", "Delete tag", "Cancel")
        tap("More", "Delete tag", "Delete")
        try await soon("deleted") { try await books.tags().map(\.tag) == ["trip"] }
        app.descendants(matching: .any)["trip"].firstMatch.press(forDuration: 1.2)
        tap("Rename or merge")
        shows("Naming another of your tags merges the two.")
        type("Name", "tour")
        tap("Rename")
        try await soon("renamed in the list") { try await books.tags().map(\.tag) == ["tour"] }
        tap("tour", part: true)
        tap("Go to", part: true)
        shows("Shell", part: true)
    }

    func testAnUnusedTagListLeadsToRecording() async throws {
        start()
        go("Tags")
        shows("No tags yet")
        tap("Record a transaction", "Expense")
        shows("Amount")
    }
}
