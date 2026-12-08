import XCTest
@testable import Finode

final class EditTests: XCTestCase {
    private func form(_ kind: String, _ from: [FormRow], _ to: [FormRow], total: String? = nil, mode: String = "simple",
                      person: String? = nil) -> EntryFormView {
        EntryFormView(date: "2026-12-08", groups: [], kind: kind, total: total, fromRows: from, toRows: to, mode: mode, personPage: person)
    }

    func testAnExpenseStartsWithItsAccountCategoryAndAmount() {
        let start = editStart(form("expense", [FormRow(choice: "bank", amount: "120.00000000")],
                                   [FormRow(choice: "food", amount: "120.00000000")], total: "120.00000000"))
        XCTAssertEqual(start, .ready(kind: .expense, amount: "120.00", from: "bank", to: "food", category: nil, lines: nil))
    }

    func testATransferIntoALoanKeepsItsCategory() {
        let start = editStart(form("transfer", [FormRow(choice: "bank", amount: "500")], [FormRow(choice: "loan", amount: "500", categoryId: "emi")]))
        XCTAssertEqual(start, .ready(kind: .transfer, amount: "500", from: "bank", to: "loan", category: "emi", lines: nil))
    }

    func testASplitExpenseStartsAsLines() {
        let start = editStart(form("expense", [FormRow(choice: "bank", amount: "100")],
                                   [FormRow(choice: "food", amount: "60"), FormRow(choice: "fuel", amount: "40")], total: "100"))
        XCTAssertEqual(start, .ready(kind: .expense, amount: "100", from: "bank", to: nil, category: nil,
                                     lines: [SplitLine(category: "food", amount: "60"), SplitLine(category: "fuel", amount: "40")]))
    }

    func testSharedPersonAndGeneralEntriesAreEditedElsewhere() {
        XCTAssertEqual(editStart(form("transfer", [], [], person: "asha")), .elsewhere("person"))
        XCTAssertEqual(editStart(form("expense", [], [], mode: "split")), .elsewhere("shared"))
        XCTAssertEqual(editStart(form("other", [FormRow(choice: "a")], [FormRow(choice: "b")])), .elsewhere("other"))
    }

    func testPayingABillStartsAsATransferToTheCardWithTheBill() {
        let start = newStart(form("transfer", [], [FormRow(choice: "card", amount: "4500.00000000")], total: "4500.00000000"))
        XCTAssertEqual(start, .ready(kind: .transfer, amount: "4500.00", from: nil, to: "card", category: nil, lines: nil))
    }

    func testABlankFormHasNoStart() {
        XCTAssertNil(newStart(form("expense", [], [])))
    }

    func testACardLinePostedLaterKeepsItsDay() {
        let start = editStart(form("expense", [FormRow(choice: "card", amount: "30", postedOn: "2026-11-02")], [FormRow(choice: "food", amount: "30")]))
        XCTAssertEqual(start, .ready(kind: .expense, amount: "30", from: "card", to: "food", category: nil, lines: nil, postedOn: "2026-11-02"))
    }

    func testOnlyTheAccountsLineTakesAnotherPostingDay() {
        let rows = [EntryRow(choice: "card", side: "credit", amount: "30"), EntryRow(choice: "food", side: "debit", amount: "30")]
        XCTAssertEqual(withPostingDay(rows, account: "card", day: "2026-11-01", date: "2026-11-01"), rows)
        XCTAssertEqual(withPostingDay(rows, account: "card", day: nil, date: "2026-11-01"), rows)
        XCTAssertEqual(withPostingDay(rows, account: "card", day: "2026-11-03", date: "2026-11-01"),
                       [EntryRow(choice: "card", side: "credit", amount: "30", postedOn: "2026-11-03"), rows[1]])
    }
}
