import XCTest

/// Recording: from the + to what is in the books.
final class RecordJourney: Journey {
    func testAnExpenseWithEverythingOnIt() async throws {
        try await household()
        start()
        add("Expense")
        type("Amount", "1250.50")
        tap("Add a payee")
        type("Payee", "Taj\n")
        tap("Account: Choose")
        tap("HDFC", part: true)
        tap("Category: Optional", "Dining")
        tap("Envelope: Optional")
        shows("₹1,000 left", part: true)
        tap("Food", part: true)
        shows("₹250.50 short", part: true)
        tap("Add tags", "Find or add a tag")
        type("Find or create a tag", "2")
        shows("letter", part: true)
        type("Find or create a tag", "date night")
        tap("Create date-night")
        type("Find or create a tag", "treat\n")
        tap("date-night")
        tap("Close the search", "Done with tags")
        shows("Tags: treat")
        type("Note", "Anniversary\n")
        let rows = ["Account: HDFC", "Category: Dining", "Tags: treat"].map { shows($0).frame.minY }
        XCTAssertEqual(rows, rows.sorted(), "the account over what it was for, the tags under both")
        tap("Save")
        try await soon("saved") { try await books.newest().row.title == "Taj" }
        let e = try await books.newest()
        same("1250.50", String(e.row.amount.prefix(7)))
        same(["treat"], e.tags)
        same("Anniversary", e.comment)
        same(["Dining"], e.categories?.parts.map(\.name))
        same(["Food"], e.envelopes?.parts.map(\.name))
        same(["HDFC"], e.fromLines.map(\.name))
    }

    /// The + opens an expense with the number pad up, and its Next leads on (it was not drawn there once). The account goes
    /// along to an income and back.
    func testANewEntryIsTypedAtOnceAndNextLeadsToTheAccount() async throws {
        try await household()
        start()
        add("Expense")
        shows("Next")
        XCTAssertTrue(app.keyboards.keys["."].exists)
        app.typeText("75.50")
        press("Next")
        tap("Wallet", part: true)
        tap("Income")
        shows("Account: Wallet")
        tap("Expense")
        shows("Account: Wallet")
        tap("Save")
        try await soon("saved") { try await books.newest().fromLines.map(\.name) == ["Wallet"] }
        same("75.50", String(try await books.newest().row.amount.prefix(5)))
    }

    /// The + tapped on a page has it filled in, and comes back to it (the owner's rule, 2027-01-02).
    func testThePlusFillsInTheAccountCategoryEnvelopeOrTagWhosePageItIsOn() async throws {
        try await household { try await $0.spend("Taj", "900", tags: ["treat"]) }
        start()
        tap("Food", part: true)
        tap("Add")
        shows("Envelope: Food", part: true)
        tap("Close")
        back()
        tab("Accounts")
        tap("Visa", part: true)
        tap("Add")
        chosen("Expense")
        shows("Account: Visa")
        tap("Transfer")
        shows("From: Visa")
        tap("Close")
        tab("Categories")
        tap("Income")
        tap("Salary", part: true)
        tap("Add")
        chosen("Income")
        shows("Category: Salary")
        tap("Close")
        back()
        go("Tags")
        tap("treat", part: true)
        tap("More", "Rename or merge")
        type("Name", "dinner out")
        tap("Rename")
        try await soon("renamed") { try await books.tags().map(\.tag) == ["dinner-out"] }
        tap("Add")
        shows("Tags: dinner-out")
        type("Amount", "60")
        tap("Account: Choose", "HDFC")
        tap("Save")
        try await soon("saved with the tag") { try await books.tags().first?.uses == 2 }
    }

    func testYenHaveNoDecimals() async throws {
        try await begin("JPY") { api in
            try await api.newAccount(NewAccount(name: "Yucho", type: "assets.cash", balance: "9000", statementDay: nil, dueDay: nil))
        }
        start()
        add("Expense")
        type("Amount", "1500")
        XCTAssertTrue(app.keyboards.keys["5"].exists)
        XCTAssertFalse(app.keyboards.keys["."].exists, "Yen have no decimals, so their number pad has no point")
        tap("Account: Choose")
        tap("Yucho", part: true)
        tap("Save")
        try await soon("saved") { try await whole(books.newest().row.amount) == "1500" }
        tap("Accounts")
        tap("Yucho", part: true)
        tap("More", "Edit")
        type("Balance today", "8000")
        XCTAssertFalse(app.keyboards.keys["."].exists)
        tap("Save changes")
        try await soon("put right") { try await whole(books.newest().row.amount) == "500" }
    }

    func testOneBillPaidFromTwoAccountsForTwoThingsOutOfTwoEnvelopes() async throws {
        try await household()
        start()
        add("Expense")
        type("Amount", "1000")
        tap("Add a payee")
        type("Payee", "Bazaar")
        type("Amount", "1000")
        tap("Next", "Select")
        shows("0 selected")
        type("Search or add new", "nowhere")
        shows("No Results", part: true)
        type("Search or add new", "")
        tap("HDFC", part: true)
        tap("Wallet", part: true)
        tap("Fund", part: true)
        tap("Fund", part: true)
        tap("Close") // the search, which has the title's place
        shows("2 selected")
        tap("Done")
        type("Amount for HDFC", "1200")
        shows("₹200 over")
        tap("Save")
        shows("Enter an amount for Wallet, or take it off")
        type("Amount for HDFC", "600")
        tap("Done") // the number pad lies over the category
        tap("Category: Optional", "Select", "Dining", "Fuel", "Done")
        type("Amount for Dining", "700")
        tap("Done") // the number pad lies over the envelopes
        tap("Envelope: Optional", "Select")
        tap("Food", part: true)
        tap("Car", part: true)
        tap("Done")
        type("Amount for Car", "300")
        tap("Save")
        try await soon("saved") { try await books.newest().fromLines.count == 2 }
        let e = try await books.newest()
        same(["HDFC": "600", "Wallet": "400"], Dictionary(uniqueKeysWithValues: e.fromLines.map { ($0.name, whole($0.amount)) }))
        same(["Dining": "700", "Fuel": "300"], e.categories.map { Dictionary(uniqueKeysWithValues: $0.parts.map { ($0.name, whole($0.amount)) }) })
        same(["Car", "Food"], e.envelopes?.parts.map(\.name).sorted())
    }

    func testATransferIsTurnedRoundAndACardPostsItOnAnotherDay() async throws {
        try await household()
        start()
        add("Expense")
        type("Amount", "500")
        tap("Income", "Transfer")
        tap("From: Account")
        tap("Visa", part: true)
        tap("To: Account")
        tap("HDFC", part: true)
        tap("More", "Swap From and To")
        shows("From: HDFC")
        shows("To: Visa")
        tap("Date: Today", "Date: Today")
        tap("More", "Posting day")
        tap("Visa posts it on another day", "Same day as the entry", "Visa posts it on another day", "Done")
        shows("Posts", part: true)
        tap("Save")
        try await soon("saved") { try await books.newest().toLines.map(\.name) == ["Visa"] }
    }

    func testMoneyLentOutsideTheBudgetAndTakenBackIntoIt() async throws {
        try await household()
        start()
        add("Transfer")
        type("Amount", "5000")
        tap("From: Account")
        tap("HDFC", part: true)
        tap("To: Account")
        tap("Asha", part: true)
        gone("Envelope: Optional", part: true)
        turn("Inside budget")
        shows("Envelope: Optional", part: true)
        turn("Inside budget")
        gone("Envelope: Optional", part: true)
        turn("Inside budget")
        tap("Save")
        try await soon("lent") { try await whole(books.contact(books.person(named: "Asha")).receivableOutside ?? "") == "5000" }
    }

    func testAnAccountACategoryAndAnEnvelopeAreMadeOnTheWay() async throws {
        try await household()
        start()
        add("Expense")
        type("Amount", "75")
        tap("Account: Choose")
        type("Search or add new", "Meal card")
        tap("New account “Meal card”")
        tap("Cash")
        type("Name", "Meal card")
        type("Balance today", "300")
        tap("Add account")
        shows("Account: Meal card")
        tap("Category: Optional")
        type("Search or add new", "Snacks")
        tap("New category “Snacks”", "croissant", "Add category")
        shows("Category: Snacks")
        tap("Envelope: Optional")
        type("Search or add new", "Snacks")
        tap("New envelope “Snacks”", "Add envelope")
        shows("Envelope: Snacks", part: true)
        tap("Save")
        try await soon("saved") { try await books.newest().fromLines.map(\.name) == ["Meal card"] }
    }

    func testAGiftToAContactIsNamedAfterAnAtSignAndAPayeePaidBeforeIsOffered() async throws {
        try await household { try await $0.spend("Taj Hotel", "10") }
        start()
        add("Expense")
        type("Amount", "20")
        tap("Add a payee")
        type("Payee", "taj")
        tap("Taj Hotel")
        tap("Payee: Taj Hotel")
        type("Payee", "@as")
        tap("Asha", part: true)
        shows("In Asha's activity, nothing owed", part: true)
        tap("Take Asha off")
        tap("Payee", part: true)
        type("Payee", "@ra")
        tap("Ravi", part: true)
        tap("Account: Choose")
        tap("HDFC", part: true)
        tap("Save")
        try await soon("a gift") {
            let ravi = try await books.contact(books.person(named: "Ravi"))
            return ravi.activity.count == 1 && ravi.open.isEmpty
        }
    }

    func testABillSharedEquallyThenByAmountsCoversOnlyOnesOwnShare() async throws {
        try await household()
        start()
        add("Expense")
        type("Amount", "900")
        tap("Account: Choose")
        tap("HDFC", part: true)
        tap("Split: just me")
        tap("Asha")
        shows("Asha owes you", part: true)
        tap("Ravi")
        shows("Asha and Ravi owe you", part: true)
        tap("Amounts")
        type("Your share", "500")
        tap("Hide keyboard")
        tap("Ravi")
        type("Asha's share", "400")
        tap("Done")
        shows("Split with Asha, ₹400")
        shows("Your share ₹500")
        tap("Category: Optional", "Dining", "Envelope: Optional")
        tap("Food", part: true)
        tap("Save")
        try await soon("shared") { try await whole(books.newest().sharedWith?.yourShare ?? "") == "500" }
        let e = try await books.newest()
        same("500", e.categories.map { whole($0.total) })
        same("500", e.envelopes.map { whole($0.parts[0].amount) })
        // And changed again from its page.
        tab("Transactions")
        tap("Shared bill", part: true)
        tap("Edit", "Split with Asha, ₹400", "%")
        type("Your share", "50")
        type("Asha's share", "50")
        tap("Done")
        shows("Split with Asha, ₹450")
        tap("Save")
        try await soon("changed") { try await whole(books.newest().sharedWith?.yourShare ?? "") == "450" }
    }

    func testAnIncomePartOfWhichIsAContactsAndPartOfWhichTheyReceived() async throws {
        try await household()
        start()
        add("Income")
        type("Amount", "3000")
        tap("Split: just me")
        shows("Share an income you received with the contacts you choose.")
        tap("Shared with, Choose", "Asha", "Done")
        shows("Choose a category for shared income")
        type("Amount", "1000")
        turn("Someone else received some of it for you")
        shows("Asha received")
        turn("Someone else received some of it for you")
        tap("Done")
        tap("Account: Choose")
        tap("HDFC", part: true)
        tap("Category: Optional", "Salary")
        shows("Yours ₹2,000")
        tap("Split with Asha", part: true)
        shows("Asha (you hold it for them)")
        // Ravi has no part of it, and half of it was paid to them.
        tap("Shared with, Asha", "Ravi", "Done")
        shows("Say each contact's part")
        turn("Someone else received some of it for you")
        type("Amount", "1500")
        shows("Ravi owes you")
        tap("Done")
        tap("Save")
        try await soon("held for Asha") { try await whole(books.contact(books.person(named: "Asha")).payable) == "1000" }
        same("1500", whole(try await books.contact(books.person(named: "Ravi")).receivable))
    }

    func testTheFirstContactIsMadeWhileSharing() async throws {
        try await begin { try await $0.newAccount(NewAccount(name: "HDFC", type: "assets.cash", balance: "500", statementDay: nil, dueDay: nil)) }
        start()
        add("Expense")
        type("Amount", "100")
        tap("Split: just me")
        shows("No contacts yet")
        tap("Add contact")
        type("Name", "Meera")
        tap("Add contact")
        shows("Meera owes you", part: true)
        tap("Done")
        shows("Split with Meera, ₹50")
        tap("Close")
        add("Income")
        tap("Split: just me")
        shows("Split with contacts")
    }

    func testTheFirstContactIsMadeWhileSharingAnIncomeAndGoesAloneOnTheirSide() async throws {
        try await begin { api in
            for name in ["HDFC", "Wallet"] {
                try await api.newAccount(NewAccount(name: name, type: "assets.cash", balance: "500", statementDay: nil, dueDay: nil))
            }
        }
        start()
        add("Income")
        type("Amount", "100")
        tap("Split: just me")
        shows("No contacts yet")
        tap("Add contact")
        type("Name", "Meera")
        tap("Add contact")
        shows("Shared with, Meera")
        tap("Done", "Close")
        add("Transfer")
        type("Amount", "100")
        tap("From: Account", "Select")
        tap("HDFC", part: true)
        tap("Meera", part: true)
        tap("Done")
        shows("A contact goes alone on their side.")
    }

    func testAnEntryTakesTenTagsAndNoMore() async throws {
        let ten = (1...10).map { "tag-\($0)" }.map { $0.replacingOccurrences(of: "tag-10", with: "tag-ten") }
        try await household { try await $0.spend("Taj", "900", tags: ten) }
        start()
        tab("Transactions")
        tap("Taj", part: true)
        shows("tag-ten")
        tap("Edit")
        tap("Tags:", part: true)
        tap("Find or add a tag")
        shows("An entry can have at most 10 tags")
        tap("Close the search", "Done with tags", "Close")
    }

    func testAnEntryIsRepeatedRelatedChangedAndDeletedFromItsPage() async throws {
        try await household { try await $0.spend("Taj", "900", envelope: "Food", tags: ["treat"]) }
        start()
        tab("Transactions")
        tap("Taj", part: true)
        tap("More", "Related")
        shows("Related: Taj")
        type("Amount", "50")
        tap("Account: Choose")
        tap("HDFC", part: true)
        tap("Related: Taj", "Not related")
        tap("Save")
        try await soon("a second one") { try await books.transactions().rows.contains { whole($0.amount) == "50" } }
        tap("More", "Repeat")
        shows("Account: HDFC")
        tap("Tags: treat", "treat", "Done with tags")
        tap("Save")
        try await soon("a third one") { try await books.newest().tags.isEmpty }
        tap("Edit")
        type("Amount", "950")
        tap("Save")
        try await soon("changed") { try await books.transactions().rows.contains { whole($0.amount) == "950" } }
        tap("More", "Delete")
        shows("Delete this entry?")
        tap("Cancel")
        tap("More", "Delete", "Delete")
        try await soon("deleted") { try await !books.transactions().rows.contains { whole($0.amount) == "950" } }
    }
}
