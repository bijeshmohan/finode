import XCTest
@testable import Finode

/// What an entry's page says about it, as frontend/src/features/transactions/TransactionSheet.test.tsx holds the web.
final class SlipTests: XCTestCase {
    private let today = "2026-12-23"
    private let food = DetailLine(name: "Food", amount: "600.00")

    private func hdfc(_ amount: String = "1000.00", on day: String? = nil) -> DetailLine {
        DetailLine(name: "HDFC", amount: amount, postedOn: day, accountId: "hdfc", icon: "banknote", inBudget: true)
    }

    private func entry(_ kind: String, _ from: [DetailLine], _ to: [DetailLine], categories: CategorySplit? = nil,
                       envelopes: EnvelopeSplit? = nil, shared: SharedWith? = nil) -> TransactionDetails {
        TransactionDetails(row: DetailRow(id: "e", title: "Big Bazaar", amount: "1000.00", kind: kind, date: today, icon: ""),
                           fromLabel: "From", fromLines: from, toLabel: "To", toLines: to, comment: nil, tags: [],
                           categories: categories, envelopes: envelopes, sharedWith: shared)
    }

    private func said(_ d: TransactionDetails) -> [String] {
        slipGroups(d, today: today, money: { "₹" + formatMoney($0, .indian) }).map { group in
            group.label + ": " + group.items.map { item in
                [item.name, item.sub, item.amount.map { "[\($0)]" }].compactMap { $0 }.joined(separator: " ")
            }.joined(separator: "; ")
        }
    }

    private func onFood(total: String, left: String) -> CategorySplit {
        CategorySplit(kind: "expense", total: total, split: "600.00", left: left,
                      parts: [CategoryPart(categoryId: "f", name: "Food", icon: "utensils", amount: "600.00")], editable: true)
    }

    func testASplitExpenseSaysEachPartOnceAndWhatIsMissing() {
        let envelopes = EnvelopeSplit(direction: "out", flow: "1000.00", split: "1000.00", left: "0.00", parts: [
            EnvelopePart(envelopeId: "a", name: "Eating out", amount: "700.00", balance: "2058.40"),
            EnvelopePart(envelopeId: "b", name: "Home", amount: "300.00", balance: "-250.00"),
        ])
        let d = entry("expense", [hdfc(on: "2026-12-24")], [food, DetailLine(name: "Uncategorised", amount: "400.00")],
                      categories: onFood(total: "1000.00", left: "400.00"), envelopes: envelopes)
        XCTAssertEqual(said(d), [
            "Account: HDFC on 24 Dec",
            "Category: Food [600.00]; Choose a category [400.00]",
            "Envelope: Eating out ₹2,058.40 left [700.00]; Home ₹250 short [300.00]",
        ])
    }

    func testACategoryThatIsNotChangedHereIsNotOffered() {
        func waiting(editable: Bool) -> TransactionDetails {
            entry("expense", [hdfc()], [DetailLine(name: "Uncategorised", amount: "1000.00")],
                  categories: CategorySplit(kind: "expense", total: "1000.00", split: "0.00", left: "1000.00", parts: [], editable: editable))
        }
        XCTAssertEqual(said(waiting(editable: true)).last, "Category: Choose a category")
        XCTAssertEqual(said(waiting(editable: false)).last, "Category: None yet")
        XCTAssertNil(slipGroups(waiting(editable: false), today: today, money: { $0 }).last?.items[0].goal)
    }

    func testACardsBillComesOutOfCreditDuesAndAnOpeningBalanceOutOfUnallocated() {
        let card = DetailLine(name: "Visa", amount: "1000.00", accountId: "visa", icon: "credit-card", inBudget: true)
        let paid = EnvelopeSplit(direction: "none", flow: "0.00", split: "0.00", left: "0.00", parts: [], dues: "1000.00")
        XCTAssertEqual(said(entry("transfer", [hdfc()], [card], envelopes: paid)), ["From: HDFC", "Into: Visa", "Envelope: Credit Dues"])

        let opening = DetailLine(name: "Opening Balances", amount: "1000.00", accountId: "o", icon: "flag")
        let out = EnvelopeSplit(direction: "out", flow: "1000.00", split: "0.00", left: "1000.00", parts: [])
        let owed = entry("transfer", [card], [opening], envelopes: out)
        XCTAssertEqual(said(owed).last, "Envelope: Unallocated")
        XCTAssertNil(slipGroups(owed, today: today, money: { $0 })[1].items[0].goal)
    }

    func testASharedBillNamesItsContactsOnceAndIncomeStartsWithWhereItWent() {
        let asha = DetailLine(name: "Asha", amount: "400.00", accountId: "x", icon: "user", contactId: "asha", inBudget: true)
        let shared = SharedWith(yourShare: "600.00", stillOwed: "400.00", contacts: [
            SharedContact(contactId: "asha", name: "Asha", share: "400.00", direction: "receivable", outstanding: "400.00"),
        ])
        XCTAssertEqual(said(entry("expense", [hdfc()], [food, asha], categories: onFood(total: "600.00", left: "0.00"), shared: shared)),
                       ["Split: Asha owes you [400.00]", "Account: HDFC", "Category: Food [600.00]"])

        let epf = DetailLine(name: "EPF", amount: "200.00", accountId: "epf", icon: "trending-up", inBudget: false)
        XCTAssertEqual(said(entry("income", [DetailLine(name: "Salary", amount: "1000.00")], [hdfc("800.00"), epf])),
                       ["Account: HDFC [800.00]; EPF [200.00]"])
    }

    func testARelatedEntryIsNamedWithItsDayAndLedTo() {
        var d = entry("expense", [hdfc()], [food], categories: onFood(total: "1000.00", left: "0.00"))
        d.relatedTo = DetailRow(id: "bill", title: "Taj", amount: "1000.00", kind: "expense", date: "2026-12-01", icon: "")
        XCTAssertEqual(said(d).last, "Related: Taj 1 Dec [1000.00]")
        guard case .entry("bill") = slipGroups(d, today: today, money: { $0 }).last?.items[0].goal else { return XCTFail("It leads nowhere") }
    }

    func testRelatedRowsStandInOneCard() {
        let shared = SharedWith(yourShare: "600.00", stillOwed: "400.00", contacts: [
            SharedContact(contactId: "asha", name: "Asha", share: "400.00", direction: "receivable", outstanding: "400.00"),
        ])
        let out = EnvelopeSplit(direction: "out", flow: "1000.00", split: "0.00", left: "1000.00", parts: [])
        var d = entry("expense", [hdfc()], [food], categories: onFood(total: "600.00", left: "0.00"), envelopes: out, shared: shared)
        d.relatedTo = DetailRow(id: "bill", title: "Taj", amount: "1000.00", kind: "expense", date: "2026-12-01", icon: "")
        func cards(_ d: TransactionDetails) -> [String] { slipGroups(d, today: today, money: { $0 }).map { "\($0.place) \($0.label)" } }
        XCTAssertEqual(cards(d), ["top Split", "accounts Account", "accounts Category", "envelope Envelope", "related Related"])
        let icici = DetailLine(name: "ICICI", amount: "1000.00", accountId: "icici", icon: "banknote", inBudget: true)
        XCTAssertEqual(cards(entry("transfer", [hdfc()], [icici])), ["accounts From", "accounts Into"])
    }

    func testRowsStandCloserOnlyWhenAnEntryIsLong() {
        XCTAssertEqual(SlipFit(items: 3, words: 0), .list)
        XCTAssertEqual(SlipFit(items: 9, words: 1), .list)
        XCTAssertEqual(SlipFit(items: 10, words: 1), .closer)
        XCTAssertEqual(SlipFit(items: 12, words: 0), .closer)
        XCTAssertEqual(SlipFit(items: 13, words: 0), .closest)
    }
}
