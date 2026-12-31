import XCTest

/// Accounts and categories: made, looked at, changed, closed and deleted.
final class AccountsJourney: Journey {
    func testBeforeTheFirstAccountTheTypesStandThereEachOpeningItsForm() async throws {
        start()
        tab("Accounts")
        shows("Add the places your money is. Pick one to start; you can add the rest later.")
        tap("Credit", part: true)
        shows("Statement day", part: true)
        tap("Close")
        tap("Cash", part: true)
        type("Name", "HDFC")
        rest()
        tap("Add account")
        shows("Net worth")
        tap("How net worth is worked out")
        shows("Every account at what was paid, Reserve, Loan and contacts included.")
        tap("dismiss popup")
    }

    func testACardIsMadeWithItsBillDaysChangedAndItsBillPaid() async throws {
        let before = ago(28), old = ago(months: 3)
        try await household { api in
            try await api.spend("Old", "70", from: "Visa", date: old)
            try await api.spend("Taj", "900.40", from: "Visa", date: before)
            try await api.updateAccount(try await api.card(named: "Visa"), AccountUpdate(billRounding: "nearest"))
        }
        start()
        tab("Accounts")
        tap("Visa", part: true)
        shows("Spent so far", part: true)
        let ends = try await books.account(books.card(named: "Visa")).cycle!.cycles!.filter { !$0.current }.map(\.end).sorted()
        tap(bar(ends.last!), part: true)
        shows("paid since", part: true)
        tap("This cycle", part: true)
        tap("Pay bill")
        shows("To: Visa")
        tap("From: Account")
        tap("HDFC", part: true)
        tap("Save")
        shows("in all", part: true)
        tap("More", "Edit")
        type("Name", "Visa Gold")
        type("Note", "Fuel only")
        type("Statement day", "7")
        type("Due day", "25")
        rest()
        tap("The bank rounds the bill", part: true)
        tap("Up")
        tap("Save changes")
        shows("Visa Gold")
        shows("Fuel only")
        let now = try await books.accountForm(accountId: books.card(named: "Visa Gold"))
        same([7, 25], [now.statementDay, now.dueDay])
        same("up", now.billRounding)
    }

    func testAnAccountIsClosedOpenedAgainAndDeletedOnlyWhenNothingIsInIt() async throws {
        try await household()
        start()
        tab("Accounts")
        tap("Wallet", part: true)
        tap("More", "Close")
        shows("still holds", part: true)
        tap("More", "Delete")
        shows("Delete Wallet?")
        tap("Cancel")
        tap("More", "Delete", "Delete")
        shows("has entries, so it can't be deleted", part: true)
        back()
        tap("Visa", part: true)
        tap("More", "Close")
        shows("closed", part: true)
        back()
        tap("Load more")
        shows("Visa", part: true)
        tap("Hide closed accounts", "Load more")
        tap("Visa", part: true)
        tap("More", "Reopen")
        tap("More", "Delete", "Delete")
        shows("Net worth")
        gone("Visa", part: true)
    }

    func testAnAccountsMonthWithoutEntriesLeadsToTheNearestThatHasSome() async throws {
        let old = ago(months: 2), last = ago(months: 1), soon = ago(-1)
        try await household { api in
            try await api.spend("Old", "10", date: old)
            try await api.spend("Rent", "700", date: soon)
        }
        start()
        tab("Accounts")
        tap("HDFC", part: true)
        shows("Coming up")
        tap(bar(last), part: true)
        shows("Nothing in", part: true)
        tap("Go to", part: true)
        shows("Balance", part: true)
    }

    func testAnAccountNeverUsedSaysWhatWillShowThere() async throws {
        try await household()
        start()
        tab("Accounts")
        tap("New account")
        tap("Loan")
        shows("Outside your budget", part: true)
        type("Name", "Car loan")
        rest()
        tap("Add account")
        tap("Car loan", part: true)
        shows("No transactions yet")
        tap("Record a transaction")
        shows("Car loan", part: true)
        type("Amount", "300")
        tap("Category: Optional", "Dining")
        tap("Save")
        shows("Balance", part: true)
        try await soon("recorded") { try await books.newest().fromLines.map(\.name) == ["Car loan"] }
    }

    func testACardsOlderBillsAreLookedAtAndAQuietCycleLeadsToTheNearest() async throws {
        let old = ago(months: 3)
        try await household { try await $0.spend("Old", "70", from: "Visa", date: old) }
        start()
        tab("Accounts")
        tap("Visa", part: true)
        shows("Spent so far", part: true)
        let cycles = try await books.account(books.card(named: "Visa")).cycle!.cycles!.sorted { $0.end < $1.end }
        let with = cycles.first { $0.end >= old }!, last = cycles[cycles.count - 2]
        tap(bar(last.end), part: true)
        shows("Nothing", part: true)
        tap("Go to", part: true)
        shows("Old", part: true)
        shows("Was due", part: true)
        XCTAssertTrue(app.descendants(matching: .any).matching(NSPredicate(format: "label BEGINSWITH %@", bar(with.end))).firstMatch.exists)
    }

    func testACategorysQuietMonthLeadsToTheNearestAndAnUnusedOneToRecording() async throws {
        let old = ago(months: 2), last = ago(months: 1)
        try await household { try await $0.spend("Old", "10", date: old) }
        start()
        tab("Categories")
        tap("Expense")
        tap("Dining", part: true)
        tap(bar(last), part: true)
        shows("Nothing in", part: true)
        tap("Go to", part: true)
        shows("Old", part: true)
        back()
        tap("Fuel", part: true)
        tap("Record an expense")
        shows("Category: Fuel")
        type("Amount", "40")
        tap("From: Account")
        tap("HDFC", part: true)
        tap("Save")
        shows("₹40 spent", part: true)
    }

    func testACategoryIsMadeLookedAtChangedClosedRestoredAndDeleted() async throws {
        try await household { try await $0.spend("Taj", "120") }
        start()
        tab("Categories")
        tap("Expense", "New category", "Add category")
        shows("Give it a name")
        type("Name", "Books")
        rest()
        tap("Add category")
        shows("Choose an icon")
        tap("croissant", "Rose", "Automatic", "Violet", "Add category")
        tap("Books", part: true)
        shows("What you spend on Books shows here, month by month.")
        tap("Record an expense")
        shows("Category: Books")
        tap("Close")
        tap("More", "Edit category")
        type("Name", "Reading")
        rest()
        tap("Save changes")
        shows("Reading")
        tap("More", "Delete category", "Cancel")
        tap("More", "Delete category", "Delete")
        tap("Dining", part: true)
        shows("₹120 spent", part: true)
        tap("More", "Delete category", "Delete")
        tap("Income")
        tap("Salary", part: true)
        shows("Record an income")
        let left = try await books.categories(tab: "expense").rows.map(\.name)
        XCTAssertFalse(left.contains("Dining"))
        XCTAssertFalse(left.contains("Reading"))
    }

    func testAKindWithNoCategoriesSaysWhatOneIsFor() async throws {
        start()
        tab("Categories")
        shows("No income categories")
        tap("Expense")
        shows("No expense categories")
        tap("Add category")
        shows("New expense category")
        tap("Close")
    }
}
