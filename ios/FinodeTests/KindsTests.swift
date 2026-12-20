import XCTest
@testable import Finode

final class KindsTests: XCTestCase {
    private func group(_ title: String, _ ids: String...) -> PickGroup {
        PickGroup(title: title, options: ids.map { PickOption(id: $0, label: $0, balance: nil) })
    }

    private lazy var groups = [
        group("Cash", "bank"), group("Credit", "card"), group("Reserve", "fund"), group("Loan", "home-loan"),
        group("Income", "salary", "redeemed"), group("Expenses", "food", "emi"), group("People", "asha"),
    ]

    func testAnExpenseIsPaidFromAnAccountAndSpentOnACategory() {
        XCTAssertEqual(
            draft(.expense, amount: "30", from: "bank", to: "food", groups),
            .ready([EntryRow(choice: "bank", side: "credit", amount: "30"),
                    EntryRow(choice: "food", side: "debit", amount: "30")]))
    }

    func testAnExpenseCanBeSavedWithoutACategory() {
        XCTAssertEqual(
            draft(.expense, amount: "30", from: "bank", to: nil, groups),
            .ready([EntryRow(choice: "bank", side: "credit", amount: "30"),
                    EntryRow(choice: nil, side: "debit", amount: "30")]))
        XCTAssertEqual(
            draft(.income, amount: "30", from: nil, to: "bank", groups),
            .ready([EntryRow(choice: nil, side: "credit", amount: "30"),
                    EntryRow(choice: "bank", side: "debit", amount: "30")]))
    }

    func testInterestAddedToALoanTakesNoCategory() {
        XCTAssertEqual(
            draft(.expense, amount: "120", from: "home-loan", to: "food", groups),
            .ready([EntryRow(choice: "home-loan", side: "credit", amount: "120"),
                    EntryRow(choice: nil, side: "debit", amount: "120")]))
    }

    func testMoneyCrossingTheBudgetsEdgeTakesNoCategory() {
        XCTAssertEqual(
            draft(.transfer, amount: "500", from: "bank", to: "home-loan", groups),
            .ready([EntryRow(choice: "bank", side: "credit", amount: "500"),
                    EntryRow(choice: "home-loan", side: "debit", amount: "500")]))
        XCTAssertTrue(withPerson(.transfer, from: "bank", to: "asha", groups))
        XCTAssertFalse(withPerson(.transfer, from: "bank", to: "card", groups))
    }

    func testWhatIsMissingIsNamed() {
        XCTAssertEqual(draft(.expense, amount: "0.00", from: "bank", to: "food", groups),
                       .missing("Enter an amount"))
        XCTAssertEqual(draft(.transfer, amount: "5", from: "bank", to: "fund", groups),
                       .ready([EntryRow(choice: "bank", side: "credit", amount: "5"),
                               EntryRow(choice: "fund", side: "debit", amount: "5")]))
    }

    func testTheRowsAreSentInTheServersWords() throws {
        let encoder = JSONEncoder()
        encoder.keyEncodingStrategy = .convertToSnakeCase
        encoder.outputFormatting = .sortedKeys
        let json = String(data: try encoder.encode(EntryRow(choice: nil, side: "debit", amount: "5", categoryId: "x")),
                          encoding: .utf8)
        XCTAssertEqual(json, #"{"amount":"5","category_id":"x","side":"debit"}"#)
    }
}
