import XCTest

/// What stands around the pages: closed things, the bell, the envelope kept for credit, and an entry another page owns.
final class AroundJourney: Journey {
    func testClosedAccountsWaitBehindAButton() async throws {
        try await household { api in
            for (name, type) in [("Old", "assets.cash"), ("Car loan", "liabilities.loan")] {
                try await api.newAccount(NewAccount(name: name, type: type, balance: "0", statementDay: nil, dueDay: nil))
                try await api.accountAction(try await api.card(named: name), "close")
            }
        }
        start()
        tab("Accounts")
        shows("Visa", part: true)
        gone("Old · closed", part: true)
        tap("Load more")
        shows("Old · closed", part: true)
        shows("Car loan · closed", part: true)
        tap("Hide closed accounts")
        gone("Old · closed", part: true)
    }

    func testTheBellHasTheBillToPayAndWithNoneSaysWhatIsNext() async throws {
        let calendar = Calendar.current
        func day(_ days: Int) -> Int { min(calendar.component(.day, from: calendar.date(byAdding: .day, value: days, to: Date())!), 28) }
        try await household { api in
            try await api.newAccount(NewAccount(name: "Amex", type: "liabilities.cards", balance: "0", statementDay: day(-5), dueDay: day(1)))
            try await api.spend("Taj", "900", from: "Amex", date: self.ago(10))
        }
        start()
        tap("Coming up", part: true)
        shows("Needs you")
        tap("Pay the Amex bill", part: true)
        shows("Pay bill", part: true)
        back()
        shows("Needs you")
    }

    func testWithNothingDueTheBellSaysSo() async throws {
        try await household()
        start()
        tap("Coming up", part: true)
        shows("Nothing needs you")
        shows("A card’s bill shows here when it is due.", part: true)
    }

    func testAnEnvelopeNeverUsedIsDeletedOneWithEntriesClosed() async throws {
        try await household { try await $0.spend("Taj", "900", envelope: "Food") }
        start()
        for name in ["Car", "Food"] {
            tap(name, part: true)
            tap("More", "Delete envelope")
            shows("Delete this envelope?")
            tap("Cancel")
            tap("More", "Delete envelope", "Delete")
            try await soon("\(name) gone") { try await books.envelopes().rows.allSatisfy { $0.name != name } }
        }
        shows("Make your first envelope")
    }

    func testTheSidePanelOpensAndClosesWithASwipe() async throws {
        try await household()
        start()
        shows("Unallocated", part: true)
        func swipe(_ from: Double, _ to: Double) {
            let edge = app.coordinate(withNormalizedOffset: CGVector(dx: from, dy: 0.6))
            edge.press(forDuration: 0.05, thenDragTo: app.coordinate(withNormalizedOffset: CGVector(dx: to, dy: 0.6)))
        }
        swipe(0.005, 0.8)
        tap("Contacts")
        shows("Asha", part: true)
        tap("Menu", "Tags")
        shows("No tags yet")
        tap("Menu")
        swipe(0.95, 0.1)
        tab("Envelopes")
        shows("Unallocated", part: true)
    }
}
