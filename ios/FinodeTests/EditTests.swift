import XCTest
@testable import Finode

final class EditTests: XCTestCase {
    private func form(_ kind: String, _ from: [FormRow], _ to: [FormRow], total: String? = nil, mode: String = "simple",
                      contact: String? = nil, envelopes: [EnvelopeStart] = []) -> EntryFormView {
        EntryFormView(date: "2026-12-08", groups: cardGroups, kind: kind, total: total, fromRows: from, toRows: to, mode: mode, contactPage: contact,
                      envelopes: [PickOption(id: "fun", label: "Fun", balance: "100"), PickOption(id: "home", label: "Home", balance: "0")],
                      envelopeRows: envelopes)
    }

    func testAnExpenseStartsWithItsAccountCategoryEnvelopeAndAmount() {
        let start = editStart(form("expense", [FormRow(choice: "bank", amount: "120.00000000")], [FormRow(choice: "food", amount: "120.00000000")],
                                   total: "120.00000000", envelopes: [EnvelopeStart(envelopeId: "fun", amount: "120.00")]))
        XCTAssertEqual(start, .ready(EntryCard(total: "120", from: [CardRow(choice: "bank")], to: [CardRow(choice: "food")],
                                               envelopes: [CardRow(choice: "fun")])))
    }

    func testAnEnvelopeTheFormWasOpenedFromTakesTheWholeAmount() {
        var card = started(form("expense", [FormRow()], [FormRow()], envelopes: [EnvelopeStart(envelopeId: "fun")]))
        XCTAssertEqual(card, EntryCard(envelopes: [CardRow(choice: "fun")]))
        card.from = [CardRow(choice: "bank")]
        card.total = "80"
        XCTAssertEqual(layOut(card, cardGroups).rows[.envelopes]?.map(\.value), ["80"])
    }

    func testASplitKeepsItsAmountsAndTheLastFollowsTheTotal() {
        let start = editStart(form("expense", [FormRow(choice: "bank", amount: "100")],
                                   [FormRow(choice: "food", amount: "60"), FormRow(choice: "emi", amount: "40")], total: "100",
                                   envelopes: [EnvelopeStart(envelopeId: "fun", amount: "30.50")]))
        XCTAssertEqual(start, .ready(EntryCard(total: "100", from: [CardRow(choice: "bank")], to: [CardRow(choice: "food", amount: "60"), CardRow(choice: "emi")],
                                               envelopes: [CardRow(choice: "fun", amount: "30.50")])))
    }

    func testALineOnPlainExpensesWaitsForItsCategory() {
        XCTAssertEqual(editStart(form("expense", [FormRow(choice: "bank", amount: "9")], [FormRow(choice: "the root", amount: "9")], total: "9")),
                       .ready(EntryCard(total: "9", from: [CardRow(choice: "bank")])))
        XCTAssertEqual(editStart(form("expense", [FormRow(choice: "bank", amount: "9")],
                                      [FormRow(choice: "food", amount: "4"), FormRow(choice: "the root", amount: "5")], total: "9")),
                       .ready(EntryCard(total: "9", from: [CardRow(choice: "bank")], to: [CardRow(choice: "food", amount: "4")])))
    }

    func testContactAndGeneralEntriesAreEditedElsewhere() {
        XCTAssertEqual(editStart(form("transfer", [], [], contact: "asha")), .elsewhere("contact"))
        XCTAssertEqual(editStart(form("other", [FormRow(choice: "a")], [FormRow(choice: "b")])), .elsewhere("other"))
    }

    /// Its category and envelope are of your own share, and stay as they are until the share changes.
    func testASharedBillStartsWithWhoSharesItAndYourOwnShare() throws {
        var shared = form("expense", [FormRow(choice: "bank", amount: "900.00")], [FormRow(choice: "food", amount: "200.00"), FormRow(choice: "emi", amount: "100.00")],
                          total: "900.00", mode: "split", envelopes: [EnvelopeStart(envelopeId: "fun", amount: "300.00")])
        shared.expenseShare = Share(kind: "expense", method: "shares", selfValue: "1.00", contacts: [ShareContact(contactId: "asha", value: "2.500")])
        guard case .ready(let card) = editStart(shared) else { return XCTFail("it is changed here") }
        XCTAssertEqual(card.to.map(\.amount), ["200", ""])
        XCTAssertEqual(card.envelopes.map(\.amount), [""])
        let laid = layOut(card, cardGroups, bill: BillShare(mine: "300.00", owed: "600.00"))
        XCTAssertTrue(laid.scaled.isEmpty)
        XCTAssertEqual(laid.rows[.to]?.map(\.value), ["200", "100"])
        XCTAssertEqual(startBill(shared), BillSplit(method: .shares, contacts: ["asha"], values: ["asha": "2.5"], mine: "1"))
    }

    func testSharedIncomeStartsWithEachOnesPart() {
        var shared = form("income", [FormRow()], [FormRow()], total: "1000.00", mode: "split")
        shared.incomeShare = Share(kind: "income", categoryId: "salary", accountId: "bank",
                                   contacts: [ShareContact(contactId: "asha", theirs: "400.00"), ShareContact(contactId: "ravi", received: "100.00")])
        let card = started(shared)
        XCTAssertEqual(card.from.map(\.choice), ["salary"])
        XCTAssertEqual(card.to.map(\.choice), ["bank"])
        XCTAssertEqual(startIncome(shared), IncomeStart(contacts: ["asha", "ravi"], parts: ["asha": "400", "ravi": ""], received: ["ravi": "100"]))
    }

    func testPayingABillStartsAsATransferToTheCardWithTheBill() {
        XCTAssertEqual(started(form("transfer", [FormRow()], [FormRow(choice: "card")], total: "4500.00000000")),
                       EntryCard(kind: .transfer, total: "4500", to: [CardRow(choice: "card")]))
    }

    func testALinePostedLaterKeepsItsDay() {
        let start = editStart(form("expense", [FormRow(choice: "card", amount: "30", postedOn: "2026-12-10")],
                                   [FormRow(choice: "food", amount: "30", postedOn: "2026-12-08")]))
        XCTAssertEqual(start, .ready(EntryCard(total: "30", from: [CardRow(choice: "card", postsOn: "2026-12-10")], to: [CardRow(choice: "food")])))
    }
}
