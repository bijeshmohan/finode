import XCTest

/// Envelopes from the first one on: filled, short, covered, moved, merged, closed.
final class EnvelopesJourney: Journey {
    func testTheFirstAccountThenTheFirstEnvelope() async throws {
        start()
        tap("Add account", "Add account")
        shows("Choose a type")
        tap("Cash")
        tap("Add account")
        shows("Give it a name")
        type("Name", "HDFC")
        type("Balance today", "1000")
        tap("Add account")
        shows("Make your first envelope")
        tap("Groceries")
        type("Note", "Every week")
        tap("Add envelope")
        shows("Put money in an envelope", part: true)
        tap("Groceries", part: true)
        shows("This envelope is empty")
        tap("Fill envelope")
        type("Amount", "200")
        tap("Move money")
        try await soon("filled") { try await books.holds("Groceries") == "200" }
        tap("More", "Edit envelope")
        type("Name", "Food")
        tap("Save changes")
        shows("Food")
        tap("More", "Delete envelope", "Cancel")
        tap("More", "Delete envelope", "Delete")
        try await soon("deleted") { try await books.envelopes().rows.isEmpty }
    }

    func testSeveralAreFilledAtOnceAndAgainAsLastTime() async throws {
        try await household { api in
            try await api.moveEnvelopeMoney(EnvelopeMoveBody(fromEnvelopeId: try await api.envelope(named: "Food"), toEnvelopeId: nil, amount: "1000"))
            try await api.fillEnvelopes([try await api.envelope(named: "Food"): "1000"])
        }
        start()
        tap("Fill envelopes")
        shows("Same as last fill for all")
        press("Fill envelopes")
        shows("Enter an amount for at least one envelope")
        tap("Same as last fill for all")
        type("Fill Car", "500")
        rest()
        press("Fill envelopes")
        try await soon("filled") { try await books.holds("Food") == "2000" }
        tap("Fill envelopes", "Same as last fill · ₹500")
        press("Fill envelopes")
        try await soon("filled again") { try await books.holds("Car") == "1000" }
    }

    func testAShortOneIsCoveredAndMoreThanThereIsAsksFirst() async throws {
        try await household { try await $0.spend("Taj", "1300", envelope: "Food") }
        start()
        tap("Cover Food", "Move money")
        try await soon("covered") { try await books.holds("Food") == "0" }
        tap("Food", part: true)
        tap("Move", "Move money")
        shows("Enter an amount")
        type("Amount", "50")
        rest()
        tap("Move money")
        shows("it will be short. Move it anyway?", part: true)
        tap("Move anyway")
        try await soon("short again") { try await books.holds("Food") == "-50" }
        shows("moved out", part: true)
        tap("Taj", part: true)
        shows("Dining", part: true)
    }

    func testWhatIsOverIsTakenBackFromTheFullestAndAnEntryIsSorted() async throws {
        try await household { api in
            try await api.moveEnvelopeMoney(EnvelopeMoveBody(fromEnvelopeId: nil, toEnvelopeId: try await api.envelope(named: "Car"), amount: "5000"))
            try await api.spend("Rent", "49000")
        }
        start()
        shows("1 entry to sort", part: true)
        tap("Take back", "Move money")
        try await soon("taken back") { try await books.holds("Car") != "5000" }
        tap("Sort")
        shows("Envelope · ₹49,000", part: true)
        tap("Rent", part: true)
        tap("None yet", part: true)
        tap("Add an envelope")
        tap("Envelope", part: true)
        tap("Car", part: true)
        type("Amount", "50000")
        shows("₹1,000 more than the entry", part: true)
        rest()
        tap("Save")
        shows("The rows add up to more than ₹49,000")
        type("Amount", "49000")
        shows("All ₹49,000 is in envelopes", part: true)
        rest()
        tap("Save")
        try await soon("sorted") { try await books.toSort().count == 0 }
        back()
        shows("Everything is sorted")
    }

    func testWhatCreditIsOwedIsKeptAndOneEnvelopeIsMergedIntoAnother() async throws {
        try await household { try await $0.spend("Taj", "400", from: "Visa", envelope: "Food") }
        start()
        tap("Credit Dues", part: true)
        shows("Kept for what you owe on credit", part: true)
        tap("Move")
        type("Amount", "100")
        rest()
        tap("Move money")
        shows("Tap Move anyway to take it all the same.")
        tap("Move anyway")
        shows("Holds ₹300 of ₹400 owed", part: true)
        tap("Cover", "Move money")
        shows("Kept for what you owe on credit", part: true)
        back()
        tap("Food", part: true)
        tap("More", "Merge into…")
        tap("Into", part: true)
        tap("Car", part: true)
        shows("Car after merging", part: true)
        tap("Merge into Car")
        try await soon("merged") { try await books.envelopes().rows.count == 1 }
    }

    func testWithNoEnvelopesYetAnEntrysFirstIsMadeFromItsPage() async throws {
        try await begin { api in
            try await api.newAccount(NewAccount(name: "HDFC", type: "assets.cash", balance: "1000", statementDay: nil, dueDay: nil))
            try await api.spend("Shop", "100", on: nil)
        }
        start()
        tab("Transactions")
        tap("Shop", part: true)
        tap("None yet", part: true)
        shows("Make one for what this was spent on, and the ₹100 comes out of it.")
        tap("New envelope")
        type("Name", "Home")
        tap("Add envelope")
        shows("All ₹100 is in envelopes", part: true)
        tap("Save")
        try await soon("taken out of it") { try await books.holds("Home") == "-100" }
    }

    func testAnotherMonthIsLookedAtByItsBar() async throws {
        let old = ago(months: 2), before = ago(months: 1)
        try await household { api in
            try await api.spend("Old", "10", envelope: "Food", date: old)
            try await api.spend("Older", "20", envelope: "Food", date: self.ago(months: 9))
        }
        start()
        tap("Food", part: true)
        tap(bar(old), part: true)
        shows("Old", part: true)
        tap(bar(before), part: true)
        shows("Nothing in", part: true)
        tap("Go to", part: true)
        shows("Old", part: true)
        // The bars are swiped to older months, let go between two, and stand still on one.
        let months = shows(bar(old), part: true)
        let from = months.coordinate(withNormalizedOffset: CGVector(dx: 0.5, dy: 0.5))
        from.press(forDuration: 0.05, thenDragTo: from.withOffset(CGVector(dx: 210, dy: 0)), withVelocity: .slow, thenHoldForDuration: 0.3)
        tap(bar(ago(months: 6)), part: true)
        shows("Nothing in", part: true)
        tab("Envelopes")
        tap("Coming up")
        shows("Nothing needs you", part: true)
    }
}
