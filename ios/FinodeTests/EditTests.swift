import XCTest
@testable import Finode

final class EditTests: XCTestCase {
    private func form(_ kind: String, _ from: [FormRow], _ to: [FormRow], total: String? = nil, mode: String = "simple",
                      person: String? = nil, envelopes: [EnvelopePartBody] = []) -> EntryFormView {
        EntryFormView(date: "2026-12-08", groups: cardGroups, kind: kind, total: total, fromRows: from, toRows: to, mode: mode, personPage: person,
                      envelopes: [PickOption(id: "fun", label: "Fun", balance: "100"), PickOption(id: "home", label: "Home", balance: "0")],
                      envelopeRows: envelopes)
    }

    func testAnExpenseStartsWithItsAccountCategoryEnvelopeAndAmount() {
        let start = editStart(form("expense", [FormRow(choice: "bank", amount: "120.00000000")], [FormRow(choice: "food", amount: "120.00000000")],
                                   total: "120.00000000", envelopes: [EnvelopePartBody(envelopeId: "fun", amount: "120.00")]))
        XCTAssertEqual(start, .ready(EntryCard(total: "120", from: [CardRow(choice: "bank")], to: [CardRow(choice: "food")],
                                               envelopes: [CardRow(choice: "fun")])))
    }

    func testASplitKeepsItsAmountsAndTheLastFollowsTheTotal() {
        let start = editStart(form("expense", [FormRow(choice: "bank", amount: "100")],
                                   [FormRow(choice: "food", amount: "60"), FormRow(choice: "emi", amount: "40")], total: "100",
                                   envelopes: [EnvelopePartBody(envelopeId: "fun", amount: "30.50")]))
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

    func testSharedPersonAndGeneralEntriesAreEditedElsewhere() {
        XCTAssertEqual(editStart(form("transfer", [], [], person: "asha")), .elsewhere("person"))
        XCTAssertEqual(editStart(form("expense", [], [], mode: "split")), .elsewhere("shared"))
        XCTAssertEqual(editStart(form("other", [FormRow(choice: "a")], [FormRow(choice: "b")])), .elsewhere("other"))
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
