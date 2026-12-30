import XCTest
@testable import Finode

/// What the books say of a change that could not be saved, of who recorded an entry, and of what they refuse.
@MainActor
final class SaidTests: XCTestCase {
    private let today = CalendarDay("2026-09-10")!
    private var rows = Rows()
    private var api: Api!

    override func setUp() async throws {
        rows = try Tables().with(workedRows(workedExample("household")), without: []).rows
        api = Api(base: URL(string: "http://127.0.0.1:9")!, changes: Changes(), booksFile: noBooks(), onSession: { _ in })
    }

    private func pages(_ rows: Rows) -> BookPages { BookPages(ledger: Ledger(rows), today: today) }

    func testEveryKindOfChangeHasItsWords() {
        let account = rows.accounts.first { $0.name == "HDFC" }!.id, category = rows.accounts.first { $0.name == "Groceries" }!.id
        let envelope = rows.envelopes.first { $0.systemKey == nil }!, contact = rows.contacts[0]
        let day = "2026-09-10"
        func form(_ payee: String, total: String? = nil) -> EntryForm {
            EntryForm(kind: "expense", date: day, payee: payee, comment: nil, rows: [
                EntryRow(choice: account, side: "credit", amount: "5"), EntryRow(choice: category, side: "debit", amount: "3"),
                EntryRow(choice: nil, side: "debit", amount: "x"),
            ], total: total)
        }
        let books: [(BooksAction, Said)] = [
            (.addAccount(id: "a", date: day, entryId: "t", openingId: "o", account: NewAccount(name: "Axis", type: "assets.cash", balance: "5", statementDay: nil, dueDay: nil)),
             Said(what: "New account", payee: "Axis", amount: "5", date: day)),
            (.addAccount(id: "a", date: day, entryId: "t", openingId: "o", account: NewAccount(name: "Axis", type: "assets.cash", balance: "", statementDay: nil, dueDay: nil)),
             Said(what: "New account", payee: "Axis", date: day)),
            (.changeAccount(id: account, date: day, entryId: "t", openingId: "o", change: AccountUpdate(balance: "7")),
             Said(what: "Changed account", payee: "HDFC", amount: "7", date: day)),
            (.closeAccount(id: account, date: day), Said(what: "Closed account", payee: "HDFC")),
            (.reopenAccount(id: account), Said(what: "Reopened account", payee: "HDFC")),
            (.deleteAccount(id: account), Said(what: "Deleted account", payee: "HDFC")),
            (.addCategory(id: "c", category: NewCategory(name: "Fun", kind: "expense", icon: "gift")), Said(what: "New category", payee: "Fun")),
            (.changeCategory(id: category, change: CategoryUpdate(icon: "gift")), Said(what: "Changed category", payee: "Groceries")),
            (.removeCategory(id: category, date: day), Said(what: "Deleted category", payee: "Groceries")),
            (.reopenCategory(id: category), Said(what: "Reopened category", payee: "Groceries")),
            (.addEnvelope(id: "e", envelope: NewEnvelope(name: "Gifts")), Said(what: "New envelope", payee: "Gifts")),
            (.changeEnvelope(id: envelope.id, change: CategoryUpdate(details: "x")), Said(what: "Changed envelope", payee: envelope.name)),
            (.removeEnvelope(id: envelope.id, date: day, moveId: "m"), Said(what: "Deleted envelope", payee: envelope.name)),
            (.mergeEnvelope(id: envelope.id, into: "gone"), Said(what: "Merged envelopes", payee: "\(envelope.name) into ?")),
            (.renameTag(tag: "fod", name: "food"), Said(what: "Renamed tag", payee: "fod to food")),
            (.deleteTag(tag: "food"), Said(what: "Deleted tag", payee: "food")),
            (.settings(ProfileUpdate(defaultCurrency: "KWD")), Said(what: "Changed settings")),
        ]
        let owed = OpeningBalance(direction: "receivable", amount: "5", date: day)
        let contacts: [(ContactsAction, Said)] = [
            (.add(id: "p", contact: NewContact(name: "Asha")), Said(what: "New contact", payee: "Asha")),
            (.change(id: contact.id, change: ContactChange(phone: "1")), Said(what: "Changed contact", payee: contact.name)),
            (.archive(id: contact.id), Said(what: "Archived contact", payee: contact.name)),
            (.restore(id: contact.id), Said(what: "Restored contact", payee: contact.name)),
            (.remove(id: contact.id), Said(what: "Removed contact", payee: contact.name)),
            (.open(id: "t", contactId: contact.id, openingId: "o", opening: owed), Said(what: "Owed before finode", payee: contact.name, amount: "5", date: day)),
            (.changeOpening(id: "t", basedOn: 0, change: OpeningChange(amount: "6")), Said(what: "Changed what was owed before finode", amount: "6")),
            (.settle(id: "t", contactId: contact.id, settlement: Settlement(direction: "received", amount: "5", date: day, accountId: account)),
             Said(what: "Settled up", payee: contact.name, amount: "5", date: day)),
            (.forgive(id: "t", contactId: contact.id, forgive: Forgive(direction: "receivable", amount: "5", categoryId: nil, date: day)),
             Said(what: "Forgiven", payee: contact.name, amount: "5", date: day)),
        ]
        let entries: [(Action, Said)] = [
            (.record(id: "t", form: form("Taj")), Said(what: "New entry", payee: "Taj", amount: "3.00", kind: "expense", date: day)),
            (.change(id: "t", basedOn: 0, form: form("", total: "9")), Said(what: "Changed", amount: "9", kind: "expense", date: day)),
            (.delete(id: "t", basedOn: 0), Said(what: "Deleted")),
            (.categories(id: "t", basedOn: 0, parts: [CategoryPartBody(categoryId: category, amount: "5"), CategoryPartBody(categoryId: "gone", amount: "1")]),
             Said(what: "Categories: Groceries, ?")),
            (.envelopes(id: "t", basedOn: 0, parts: [EnvelopePartBody(envelopeId: envelope.id, amount: "5")]), Said(what: "Envelopes: \(envelope.name)")),
            (.envelopes(id: "t", basedOn: 0, parts: []), Said(what: "Envelopes: none")),
            (.move(id: "m", move: MoveForm(date: day, fromEnvelopeId: nil, toEnvelopeId: envelope.id, amount: "5")),
             Said(what: "Unallocated to \(envelope.name)", amount: "5", date: day)),
            (.move(id: "m", move: MoveForm(date: day, fromEnvelopeId: "gone", toEnvelopeId: nil, amount: "5")), Said(what: "? to Unallocated", amount: "5", date: day)),
        ]
        let forms = pages(rows).forms
        for (action, words) in entries + books.map({ (.books($0), $1) }) + contacts.map({ (.contacts($0), $1) }) {
            XCTAssertEqual(forms.said(action), words, "\(action)")
        }
    }

    func testAnEntryAnAssistantHadAHandInSaysWhoMadeItAndWhoChangedIt() {
        let id = rows.entries[0].id
        func by(_ made: String?, _ changed: String?) -> [String?] {
            var some = rows
            let was = rows.entries[0]
            some.entries[0] = KeptEntry(id: was.id, date: was.date, payee: was.payee, comment: was.comment, relatedId: was.relatedId,
                                        createdVia: made, updatedVia: changed, source: was.source, created: was.created)
            let entry = pages(some).entries.entry(id)!
            return [entry.addedBy, entry.changedBy]
        }
        XCTAssertEqual(by("web", "web"), [nil, nil])
        for (origin, name) in ["web": "the app", "api": "the API", "import": "an import", "recurring": "a recurring transaction", "x": "x"] {
            XCTAssertEqual(by(origin, "mcp:Claude"), [name, "Claude"])
        }
        XCTAssertEqual(by("mcp:Claude", "mcp:Claude"), ["Claude", nil])
    }

    private func refused(_ says: String, line: UInt = #line, _ work: () async throws -> Void) async {
        do {
            try await work()
            XCTFail("nothing was refused", line: line)
        } catch {
            XCTAssertEqual((error as? ApiError)?.message ?? "\(error)", says, line: line)
        }
    }

    private func account(_ name: String) async throws -> String { try await api.accounts().kinds.flatMap(\.cards).first { $0.name == name }!.id }
    private func category(_ name: String, _ kind: String = "expense") async throws -> String { try await api.categoryChoices(kind).first { $0.label == name }!.id }
    private func form(_ kind: String, _ rows: [EntryRow], payee: String = "Taj", contact: String? = nil, total: String? = nil, share: Share? = nil) async -> EntryForm {
        EntryForm(kind: kind, date: await api.today(), payee: payee, comment: nil, rows: rows, payeeContact: contact, total: total, share: share)
    }

    private func open(_ accounts: String..., contact: Bool = true) async throws {
        _ = await api.open(currency: "INR")
        for name in accounts { try await api.newAccount(NewAccount(name: name, type: "assets.cash", balance: "500", statementDay: nil, dueDay: nil)) }
        if contact { try await api.addContact(ContactWrite(name: "Asha", phone: "", email: "", notes: "")) }
    }

    func testWhatCannotBeIsRefusedInWords() async throws {
        try await open("HDFC", "Wallet")
        for name in ["Food", "Fun"] { try await api.newCategory(NewCategory(name: name, kind: "expense", icon: "gift")) }
        try await api.newCategory(NewCategory(name: "Salary", kind: "income", icon: "gift"))
        let asha = try await api.contacts().rows[0].id, day = await api.today()
        try await api.addOpening(asha, OpeningBalance(direction: "receivable", amount: "100", date: day))
        let hdfc = try await account("HDFC"), wallet = try await account("Wallet"), food = try await category("Food")
        try await api.save(await form("expense", [EntryRow(choice: hdfc, side: "credit", amount: "50"), EntryRow(choice: food, side: "debit", amount: "50")]))
        let taj = try await api.transactions().rows.first { $0.title == "Taj" }!.id
        let salary = try await category("Salary", "income"), fun = try await category("Fun")
        await refused("'Salary' is an income category: this entry needs an expense one!") { try await api.setEntryCategories(taj, [SplitPart(id: salary, amount: "50")]) }
        try await api.save(await form("expense", [EntryRow(choice: hdfc, side: "credit", amount: "5"), EntryRow(choice: fun, side: "debit", amount: "5")], payee: "Fair"))
        _ = try await api.deleteCategory(fun)
        await refused("'Fun' is closed: restore it first, or choose another!") { try await api.setEntryCategories(taj, [SplitPart(id: fun, amount: "50")]) }
        await refused("a contact can be named on an expense or an income only: use a transfer to lend or borrow!") {
            try await api.save(await form("transfer", [EntryRow(choice: hdfc, side: "credit", amount: "5"), EntryRow(choice: wallet, side: "debit", amount: "5")], contact: asha))
        }
        try await api.forgive(asha, Forgive(direction: "receivable", amount: "40", categoryId: food, date: day))
        let forgiven = try await api.transactions().rows.first { $0.title != "Taj" && $0.amount.contains("40") }!.id
        await refused("This is part of what you did with a contact: change it from their page.") { try await api.setEntryCategories(forgiven, []) }
        let notes = try await api.contactEntry(asha, forgiven).notes
        XCTAssertTrue(notes.contains("You let go of what Asha owed you: it counts as spending in its category."), "\(notes)")
    }

    func testASharedIncomeOrBillThatDoesNotAddUpIsRefusedInWords() async throws {
        try await open("HDFC")
        let hdfc = try await account("HDFC"), asha = try await api.contacts().rows[0].id
        func income(_ contact: ShareContact) async -> EntryForm {
            await form("income", [], total: "100", share: Share(kind: "income", accountId: hdfc, contacts: [contact]))
        }
        await refused("amounts can have at most 2 decimal places!") { try await api.save(await income(ShareContact(contactId: asha, theirs: "5.001"))) }
        await refused("the money received adds up to 150, not the total 100: say where the rest went!") {
            try await api.save(await income(ShareContact(contactId: asha, received: "150")))
        }
        await refused("the accounts add up to 60, not the bill's 100: say what each one paid!") {
            try await api.save(await form("expense", [EntryRow(choice: hdfc, side: "credit", amount: "60")], total: "100",
                                          share: Share(kind: "expense", method: "equal", contacts: [ShareContact(contactId: asha)])))
        }
        await refused("amounts can have at most 2 decimal places!") {
            _ = try await api.sharePreview(SharePreviewAsk(total: "5.001", date: await api.today(), payee: "", share: Share(kind: "expense", method: "equal", contacts: [ShareContact(contactId: asha)])))
        }
    }

    func testAnEntryThatMixesMoneyInAndOutIsSortedElsewhere() throws {
        let entry = rows.entries.first { one in rows.lines.filter { $0.transactionId == one.id }.count == 2 }!
        func root(_ name: String) -> String { rows.accounts.first { $0.name == name && $0.parentId == nil }!.id }
        var mixed = rows
        mixed.lines = rows.lines.map { line in
            guard line.transactionId == entry.id else { return line }
            return KeptLine(id: line.id, transactionId: line.transactionId, accountId: root(line.side == "debit" ? "Expenses" : "Income"), side: line.side,
                            amount: line.amount, postedOn: line.postedOn, created: line.created)
        }
        mixed.dealings = rows.dealings.filter { $0.transactionId != entry.id }
        XCTAssertThrowsError(try mixed.with(.categories(id: entry.id, basedOn: 0, parts: []), now: Date(timeIntervalSince1970: 0), today: today.iso)) {
            XCTAssertEqual(($0 as? Refused)?.message, "This entry mixes money in and out: change its categories on Edit.")
        }
    }

    func testADayThatIsNoneIsTakenForNone() {
        XCTAssertNil(CalendarDay("2026-02-30"))
        XCTAssertNil(CalendarDay("2026-13-01"))
        XCTAssertNil(CalendarDay("soon"))
    }
}
