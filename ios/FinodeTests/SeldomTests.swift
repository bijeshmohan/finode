import XCTest
@testable import Finode

/// What the books are seldom asked, or seldom have to say.
@MainActor
final class SeldomTests: XCTestCase {
    private var api: Api!
    private var day = ""

    override func setUp() async throws {
        TokenStore().clear()
        api = Api(base: URL(string: "http://127.0.0.1:9")!, changes: Changes(), booksFile: noBooks(), onSession: { _ in })
        _ = await api.open(currency: "INR")
        day = await api.today()
        try await add("HDFC")
        try await api.newCategory(NewCategory(name: "Food", kind: "expense", icon: "gift"))
        try await api.newCategory(NewCategory(name: "Salary", kind: "income", icon: "gift"))
        try await api.addContact(ContactWrite(name: "Asha", phone: "", email: "", notes: ""))
        for name in ["Meals", "Trips"] { try await api.newEnvelope(NewEnvelope(name: name)) }
    }

    private func add(_ name: String, _ type: String = "assets.cash", balance: String = "5000", bill: (Int, Int)? = nil) async throws {
        try await api.newAccount(NewAccount(name: name, type: type, balance: balance, statementDay: bill?.0, dueDay: bill?.1))
    }

    private func account(_ name: String) async throws -> String { try await api.accounts().kinds.flatMap(\.cards).first { $0.name == name }!.id }
    private func category(_ name: String, _ kind: String = "expense") async throws -> String { try await api.categoryChoices(kind).first { $0.label == name }!.id }
    private func envelope(_ name: String) async throws -> String { try await api.envelopes().rows.first { $0.name == name }!.envelopeId }
    private func newest(_ title: String) async throws -> String { try await api.transactions().rows.first { $0.title == title }!.id }

    private func refused(_ says: String, line: UInt = #line, _ work: () async throws -> Void) async {
        do {
            try await work()
            XCTFail("nothing was refused", line: line)
        } catch {
            XCTAssertEqual((error as? ApiError)?.message ?? "\(error)", says, line: line)
        }
    }

    private func bill(_ rows: [(String, String, String)], envelopes: [EnvelopePartBody]? = nil, total: String? = nil, share: Share? = nil,
                      payee: String = "Taj") -> EntryForm {
        EntryForm(kind: "expense", date: day, payee: payee, comment: nil, rows: rows.map { EntryRow(choice: $0.0, side: $0.1, amount: $0.2) },
                  total: total, share: share, envelopes: envelopes)
    }

    func testBillsDueOnOneDayStandByTheirNames() async throws {
        let food = try await category("Food"), days = (5, 20)
        for name in ["Visa", "Amex"] {
            try await add(name, "liabilities.cards", balance: "0", bill: days)
            let ago = Day(local: Calendar.current.date(byAdding: .day, value: -40, to: Day(day)!.localDate)!).iso
            try await api.save(EntryForm(kind: "expense", date: ago, payee: "Taj", comment: nil, rows: [
                EntryRow(choice: try await account(name), side: "credit", amount: "100"), EntryRow(choice: food, side: "debit", amount: "100"),
            ]))
        }
        let todo = try await api.todo()
        XCTAssertEqual((todo.cardBills + [todo.nextBill].compactMap { $0 }).first?.name, "Amex")
    }

    func testAnEntryStartedFromACategoryBeginsOnItsSide() async throws {
        let food = try await category("Food"), salary = try await category("Salary", "income")
        let spent = try await api.entryForm(ask: ["category": food])
        XCTAssertEqual(spent.kind, "expense")
        XCTAssertEqual(spent.toRows?.first?.choice, food)
        let earned = try await api.entryForm(ask: ["category": salary])
        XCTAssertEqual(earned.kind, "income")
        XCTAssertEqual(earned.fromRows?.first?.choice, salary)
    }

    func testSharingABillLeavesItsEnvelopesOnlyThePersonsShare() async throws {
        let hdfc = try await account("HDFC"), food = try await category("Food"), meals = try await envelope("Meals"), trips = try await envelope("Trips")
        let asha = try await api.contacts().rows[0].id
        try await api.save(bill([(hdfc, "credit", "100"), (food, "debit", "100")],
                                envelopes: [EnvelopePartBody(envelopeId: meals, amount: "60"), EnvelopePartBody(envelopeId: trips, amount: "40")]))
        let id = try await newest("Taj")
        try await api.update(id, bill([(hdfc, "credit", "100"), (food, "debit", "50")], total: "100",
                                      share: Share(kind: "expense", method: "equal", contacts: [ShareContact(contactId: asha)])))
        let parts = try await api.entry(id).envelopes?.parts ?? []
        XCTAssertEqual(parts.map(\.name).sorted(), ["Meals", "Trips"])
        XCTAssertEqual(parts.map { amountValue($0.amount) }.sorted(), [20, 30])
    }

    func testASettlementDoesNotBecomeALoan() async throws {
        let hdfc = try await account("HDFC"), asha = try await api.contacts().rows[0].id
        try await api.addOpening(asha, OpeningBalance(direction: "receivable", amount: "100", date: day))
        try await api.settle(asha, theyPay: true, amount: "100", accountId: hdfc)
        let id = try await api.transactions().rows[0].id
        let loan = EntryForm(kind: "transfer", date: day, payee: nil, comment: nil,
                             rows: [EntryRow(choice: hdfc, side: "credit", amount: "100"), EntryRow(choice: asha, side: "debit", amount: "100")])
        await refused("only a loan, a borrowing, or a bill or income shared with contacts can be changed here: use the contact's page!") { try await api.update(id, loan) }
    }

    func testAGiftDoesNotBecomeALoan() async throws {
        let hdfc = try await account("HDFC"), asha = try await api.contacts().rows[0].id, food = try await category("Food")
        var gift = bill([(hdfc, "credit", "50"), (food, "debit", "50")], payee: "Cake")
        gift.payeeContact = asha
        try await api.save(gift)
        let id = try await api.transactions().rows[0].id
        let loan = EntryForm(kind: "transfer", date: day, payee: nil, comment: nil,
                             rows: [EntryRow(choice: hdfc, side: "credit", amount: "50"), EntryRow(choice: asha, side: "debit", amount: "50")])
        await refused("only a loan or a borrowing can be changed here: change the rest on the contact's page!") { try await api.update(id, loan) }
    }

    func testTheFirstBalanceWithAContactMakesTheAccountItIsSetAgainst() async throws {
        let new = Api(base: URL(string: "http://127.0.0.1:9")!, changes: Changes(), booksFile: noBooks(), onSession: { _ in })
        _ = await new.open(currency: "INR")
        try await new.addContact(ContactWrite(name: "Asha", phone: "", email: "", notes: ""))
        let asha = try await new.contacts().rows[0].id
        try await new.addOpening(asha, OpeningBalance(direction: "receivable", amount: "30", date: day))
        let id = try await new.transactions().rows[0].id, entry = try await new.entry(id)
        XCTAssertEqual((entry.fromLines + entry.toLines).map(\.name).sorted(), ["Asha", "Opening Balances"])
        let owed = try await new.contact(asha).receivable
        XCTAssertEqual(amountValue(owed), 30)
    }

    func testForgivingNeedsACategoryOfTheRightKind() async throws {
        let asha = try await api.contacts().rows[0].id, salary = try await category("Salary", "income"), day = day
        try await api.addOpening(asha, OpeningBalance(direction: "receivable", amount: "100", date: day))
        await refused("'Salary' is an income category: it cannot go on a line to Expenses!") {
            try await api.forgive(asha, Forgive(direction: "receivable", amount: "40", categoryId: salary, date: day))
        }
        await refused("the category must be one of your income categories!") {
            try await api.save(EntryForm(kind: "income", date: day, payee: nil, comment: nil, total: "100", share: Share(
                kind: "income", categoryId: "gone", accountId: try await account("HDFC"), contacts: [ShareContact(contactId: asha, theirs: "50")])))
        }
    }

    func testWhatWasUsedIsClosedOrArchivedAndWhatNeverWasGoes() async throws {
        let meals = try await envelope("Meals"), trips = try await envelope("Trips")
        try await api.fillEnvelopes([meals: "50"])
        let used = try await api.deleteEnvelope(meals), unused = try await api.deleteEnvelope(trips)
        XCTAssertEqual(used.outcome, "closed")
        XCTAssertEqual(unused.outcome, "deleted")
        let asha = try await api.contacts().rows[0].id
        try await api.addContact(ContactWrite(name: "Ravi", phone: "", email: "", notes: ""))
        let ravi = try await api.contacts().rows.first { $0.name == "Ravi" }!.id
        try await api.addOpening(asha, OpeningBalance(direction: "payable", amount: "100", date: day))
        try await api.settle(asha, theyPay: false, amount: "100", accountId: try await account("HDFC"))
        let known = try await api.removeContact(asha), unknown = try await api.removeContact(ravi)
        XCTAssertEqual(known, "archived")
        XCTAssertEqual(unknown, "deleted")
    }

    func testTwoCardsDueTheSameDayAreInOrderOfTheirNames() async throws {
        let dayOfMonth = CalendarDay(day)!.day
        for name in ["Visa", "Amex"] { try await add(name, "liabilities.cards", balance: "900", bill: (max(1, dayOfMonth - 1), min(28, dayOfMonth + 1))) }
        let todo = try await api.todo()
        let names = todo.cardBills.map(\.name) + [todo.nextBill?.name].compactMap { $0 }
        XCTAssertEqual(names, names.sorted())
    }

    func testATextThatBeginsLikeAFormulaIsNoneInASpreadsheet() async throws {
        let hdfc = try await account("HDFC"), food = try await category("Food")
        try await api.save(bill([(hdfc, "credit", "5"), (food, "debit", "5")], payee: "=SUM(A1)"))
        let (_, file) = try await api.export("csv")
        XCTAssertTrue(String(decoding: file, as: UTF8.self).contains("'=SUM(A1)"))
    }

    func testEnvelopesWithAsMuchInThemAreInOrderOfTheirNames() async throws {
        let choices = try await api.entryForm().envelopes?.map(\.label), rows = try await api.envelopes().rows.map(\.name)
        XCTAssertEqual(choices, ["Meals", "Trips"])
        XCTAssertEqual(rows, ["Meals", "Trips"])
    }

    func testALineOfAnEnvelopeSaysWhatItWas() {
        func title(_ kind: String, other: String? = nil, payee: String? = nil) -> String {
            EnvelopeLine(date: "2026-09-10", kind: kind, amount: "1", balance: "1", otherName: other, payee: payee).title
        }
        XCTAssertEqual(["fill", "take_back", "move_in", "refund", "reserved", "repaid", "spend"].map { title($0) },
                       ["Filled from Unallocated", "Back to Unallocated", "Moved from Unallocated", "Refund", "Spent on credit", "Repaid", "Spent"])
        XCTAssertEqual(title("move_out", other: "Trips"), "Moved to Trips")
        XCTAssertEqual(title("spend", payee: "Taj"), "Taj")
    }

    func testWhatMergingEnvelopesDoesIsSaidFirst() {
        func says(_ entries: Int, _ fills: Int) -> String {
            EnvelopeMerge(source: "Fun", into: "Trips", balanceMoved: "1", intoBalance: "1", balanceAfter: "2", entriesMoved: entries, fillsMoved: fills).says
        }
        XCTAssertTrue(says(1, 1).hasPrefix("Trips takes over 1 entry and 1 fill or move from Fun, and Fun is deleted."))
        XCTAssertTrue(says(2, 0).hasPrefix("Trips takes over 2 entries and 0 fills and moves from Fun"))
    }

    func testTheWaysToShareAndADayHaveTheirWords() {
        XCTAssertEqual([SplitMethod.equal, .exact, .percentage, .shares].map(\.label), ["Equally", "Amounts", "%", "Shares"])
        XCTAssertEqual(longDate("2026-09-10", today: "2026-12-30"), "10 September")
        XCTAssertEqual(longDate("2025-09-10", today: "2026-12-30"), "10 September 2025")
        XCTAssertEqual(longDate("soon", today: "2026-12-30"), "soon")
        XCTAssertEqual(ListFilter(account: "a", tag: "food").count, 2)
    }

    func testAnActionALaterVersionMadeIsNotMisread() {
        for text in [#"{"do": "fly", "id": "a"}"#, #"{"do": "fly_contact", "id": "a"}"#] {
            XCTAssertThrowsError(try Api.decoder.decode(Action.self, from: Data(text.utf8)))
        }
    }
}
