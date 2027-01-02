import XCTest

/// Contacts: what they owe and are owed, from the first one on.
final class ContactsJourney: Journey {
    private func with(_ name: String) {
        start()
        go("Contacts")
        tap(name, part: true)
    }

    private func contact(_ name: String) async throws -> ContactView { try await books.contact(books.person(named: name)) }

    func testAContactIsMetWithWhatTheyOweChangedArchivedAndRestored() async throws {
        try await begin { api in
            try await api.newAccount(NewAccount(name: "HDFC", type: "assets.cash", balance: "500", statementDay: nil, dueDay: nil))
            try await api.newCategory(NewCategory(name: "Gifts", kind: "income", icon: "gift"))
        }
        start()
        go("Contacts")
        shows("No contacts yet")
        tap("Add contact", "Add contact")
        shows("Give them a name")
        type("Name", "Meera")
        type("Phone (optional)", "98450")
        type("Email (optional)", "meera@example.com")
        type("Notes (optional)", "From college")
        rest()
        tap("You owe them")
        type("Amount", "300")
        rest()
        tap("Add contact")
        tap("Meera", part: true)
        shows("You owe Meera", part: true)
        shows("98450 · meera@example.com", part: true)
        shows("From college", part: true)
        tap("More", "Edit")
        type("Phone (optional)", "")
        type("Name", "Meera R")
        rest()
        tap("Save changes")
        shows("Meera R")
        tap("More", "Meera R let you off")
        shows("You owe Meera R", part: true)
        tap("Let off")
        shows("Choose a category")
        tap("Earned as", part: true)
        tap("Gifts")
        tap("Let off")
        shows("All settled up")
        tap("More", "Archive")
        shows("Everyone is archived")
        tap("Show archived")
        tap("Meera R", part: true)
        shows("archived", part: true)
        tap("More", "Restore Meera R")
        try await soon("restored") { try await books.contacts().rows.count == 1 }
    }

    func testSomeoneNeverDealtWithIsRemovedSomeoneDealtWithIsArchived() async throws {
        try await household { api in
            let asha = try await api.person(named: "Asha")
            try await api.addOpening(asha, OpeningBalance(direction: "receivable", amount: "100", date: await api.today()))
            try await api.forgive(asha, Forgive(direction: "receivable", amount: "100", categoryId: nil, date: await api.today()))
        }
        with("Ravi")
        shows("Nothing with Ravi yet")
        tap("More", "Remove", "Cancel")
        tap("More", "Remove", "Remove")
        tap("Asha", part: true)
        tap("More", "Remove", "Remove")
        try await soon("one archived, one gone") { try await books.contacts(show: "archived").rows.map(\.name) == ["Asha"] }
        same([], try await books.contacts().rows.map(\.name))
    }

    func testWhatIsOwedIsLentSettledInPartAndForgiven() async throws {
        try await household()
        with("Asha")
        tap("Lend")
        type("Amount", "1000")
        tap("From: Account")
        tap("HDFC", part: true)
        turn("Inside budget") // from a contact's page it starts outside; while an amount is typed its keys lie over this
        tap("Save")
        shows("Asha owes you", part: true)
        tap("Settle")
        shows("Asha pays you back", part: true)
        type("Amount", "")
        rest()
        tap("Settle up")
        shows("Enter an amount")
        type("Amount", "400")
        rest()
        tap("Settle up")
        shows("Choose where it came in")
        tap("Paid into", part: true)
        tap("HDFC", part: true)
        tap("Settle up")
        shows("400 of 1,000 paid", part: true)
        same("600", whole(try await contact("Asha").receivable))
        tap("More", "Forgive Asha")
        type("Amount", "600")
        type("Note (optional)", "Birthday")
        rest()
        tap("Spent as", part: true)
        tap("Dining")
        tap("Forgive")
        shows("All settled up")
    }

    func testAnOpeningBalanceIsAddedLookedAtChangedAndReversed() async throws {
        try await household()
        with("Asha")
        tap("More", "Add an opening balance")
        shows("it counts in Unallocated.", part: true)
        tap("Outside the budget")
        shows("a large loan", part: true)
        tap("Save")
        shows("Enter an amount")
        type("Amount", "2000")
        type("Note (optional)", "Bike")
        rest()
        tap("Save")
        shows("Owes you ₹2,000 outside the budget", part: true)
        tap("Bike", part: true)
        tap("Edit")
        shows("Outside the budget.")
        tap("You owe Asha")
        type("Amount", "1500")
        rest()
        tap("Save")
        shows("You owe ₹1,500 outside the budget", part: true)
        same("1500", whole(try await contact("Asha").payableOutside ?? ""))
        tap("Bike", part: true)
        tap("Reverse", "Cancel", "Reverse", "Reverse")
        try await soon("reversed") { try await whole(contact("Asha").payableOutside ?? "") == "0" }
    }

    func testWhatIsOwedOutsideTheBudgetIsSettledAndForgivenThere() async throws {
        try await household { api in
            let asha = try await api.person(named: "Asha"), ravi = try await api.person(named: "Ravi"), day = await api.today()
            try await api.addOpening(asha, OpeningBalance(direction: "receivable", amount: "2000", date: day, outside: true))
            try await api.addOpening(asha, OpeningBalance(direction: "payable", amount: "50", date: day))
            try await api.addOpening(ravi, OpeningBalance(direction: "payable", amount: "700", date: day, outside: true))
        }
        with("Asha")
        shows("You owe ₹50 inside the budget", part: true)
        tap("Lend or borrow", "Lend", "Close")
        tap("Settle outside")
        chosen("Transfer")
        type("Amount", "500")
        tap("Into: Account")
        tap("HDFC", part: true)
        tap("Save")
        try await soon("settled outside") { try await whole(contact("Asha").receivableOutside ?? "") == "1500" }
        tap("More", "Forgive Asha (outside the budget)", "Forgive")
        tap("Settle")
        shows("You pay Asha back", part: true)
        tap("Settle up")
        shows("Choose where it went from")
        tap("Paid from", part: true)
        tap("HDFC", part: true)
        tap("Settle up")
        shows("All settled up")
        back()
        tap("Ravi", part: true)
        tap("More", "Ravi let you off (outside the budget)", "Let off")
        shows("All settled up")
    }

    func testTheListIsNarrowedToWhoOwesAndWhoIsOwed() async throws {
        try await household { api in
            try await api.addOpening(try await api.person(named: "Asha"), OpeningBalance(direction: "receivable", amount: "200", date: await api.today()))
        }
        start()
        go("Contacts")
        shows("Settled up", part: true)
        tap("You owe")
        shows("You owe no one.")
        tap("Owe you")
        gone("Ravi", part: true)
        tap("Asha", part: true)
        tap("Lend", "Close")
        tap("Borrow", "Close")
        tap("Expense")
        shows("Split with Asha", part: true)
        tap("Close")
    }
}
