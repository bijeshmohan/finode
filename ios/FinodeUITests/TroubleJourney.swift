import XCTest

/// What could not be done, said where it was asked for: a phone with no room left, and one that has only the server.
final class TroubleJourney: Journey {
    private let full = "finode couldn’t save that on this phone. Free some space, then try again."

    func testAPhoneWithNoRoomLeftSaysSoWhereverSomethingIsToBeSaved() async throws {
        try await household { try await $0.spend("Taj", "900", envelope: "Food", tags: ["treat"]) }
        noRoom()
        start()
        tap("Car", part: true)
        tap("More", "Delete envelope", "Delete")
        shows("Couldn't delete")
        shows(full)
        tap("OK")
        tab("Transactions")
        tap("Taj", part: true)
        tap("More", "Delete", "Delete")
        shows(full)
        tab("Categories")
        tap("Expense")
        tap("Fuel", part: true)
        tap("More", "Delete category", "Delete")
        shows("Couldn't change this category")
        tap("OK")
        add("Expense")
        type("Amount", "10")
        tap("Account: Choose")
        tap("HDFC", part: true)
        tap("Save")
        shows(full)
        tap("Close")
        same(1, try await books.transactions().rows.filter { $0.title != "Opening balance" }.count)
    }

    func testAPhoneWithNoRoomLeftSaysSoOnContactsTagsAndSettings() async throws {
        try await household { api in
            try await api.spend("Taj", "900", tags: ["treat"])
            try await api.addOpening(try await api.person(named: "Asha"),
                                     OpeningBalance(direction: "receivable", amount: "200", date: await api.today(), description: "Bike"))
        }
        noRoom()
        start()
        go("Contacts")
        tap("Ravi", part: true)
        tap("More", "Archive")
        shows(full)
        back()
        tap("Asha", part: true)
        tap("Bike", part: true)
        tap("Reverse", "Reverse")
        shows(full)
        tap("Close")
        back()
        go("Tags")
        hold("treat")
        tap("Delete tag", "Delete")
        shows(full)
        go("Settings")
        tap("Name", part: true)
        type("First name", "Asha")
        rest()
        tap("Save")
        shows(full)
        back()
        tap("Currency", part: true)
        tap("KWD", part: true)
        shows(full)
        tap("OK")
        back()
        tap("Order of account types")
        shows("Loan", part: true)
        guard !broken else { return }
        let handles = app.buttons.matching(NSPredicate(format: "label BEGINSWITH 'Reorder'"))
        handles.element(boundBy: handles.count - 1).press(forDuration: 0.6, thenDragTo: handles.element(boundBy: 0), withVelocity: .slow, thenHoldForDuration: 0.5)
        shows(full)
        same("INR", try await books.profile().defaultCurrency)
    }

    /// Signed in, and the books on the phone are lost: every page is the server's, and so is what goes wrong with one.
    func testAPhoneWithOnlyTheServerSaysWhatTheServerCouldNotDo() async throws {
        site.books = try Server("household")
        start()
        go("Settings")
        tap("Sync", part: true)
        tap("Sign in")
        type("Email", "asha@example.com")
        type("Password", "long enough\n")
        shows("Signed in as", part: true)
        noPassword(within: 3)
        app.terminate()
        loseBooks()
        site["GET /api/sync"] = (404, "{}")
        for page in try XCTUnwrap((try workedExample("household")["days"] as? [[String: Any]])?.first?["pages"] as? [[String: Any]]) {
            let answer = try JSONSerialization.data(withJSONObject: try XCTUnwrap(page["answer"]), options: .fragmentsAllowed)
            site["GET \(try XCTUnwrap(page["path"] as? String))"] = (200, String(decoding: answer, as: UTF8.self))
        }
        site["GET /api/auth/session"] = (200, #"{"email": "asha@example.com", "today": "2026-09-10"}"#)
        site["GET /api/profile/"] = (200, #"{"default_currency": "INR", "account_type_order": []}"#)
        start(again: true)

        // Merging an envelope: what would come of it is the server's to say.
        tap("Shop", part: true)
        tap("More", "Merge into…")
        tap("Into", part: true)
        tap("Home", part: true)
        shows("Not found", part: true)
        tap("Close")

        // A bill whose share it can't work out is not saved.
        site["POST /api/views/entry-share-preview"] = (400, #"{"detail": "Bob can't share this."}"#)
        add("Expense")
        type("Amount", "100")
        tap("Account: Choose")
        tap("HDFC", part: true)
        tap("Split: just me")
        tap("Bob", part: true)
        shows("Bob can't share this.")
        tap("Done")
        tap("Envelope: Optional")
        tap("Home", part: true)
        tap("Save")
        shows("Bob can't share this.")
        tap("Close")

        // Nothing to back up.
        back()
        go("Settings")
        tap("Back up", part: true)
        shows("Not found", part: true)
    }
}
