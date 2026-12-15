import XCTest
@testable import Finode

final class AccountsTests: XCTestCase {
    private let names: (String) -> String = { $0.uppercased() }

    func testTheLastAccountTakesTheRest() {
        let shares = [AccountShare(account: "bank", amount: "88000"), AccountShare(account: "epf")]
        XCTAssertEqual(restOf("100000", shares), "12000")
        XCTAssertEqual(shareAmounts("100000", shares), ["88000", "12000"])
    }

    func testIncomeIntoTwoAccountsIsOneLineFromIncomeAndOneIntoEach() {
        let shares = [AccountShare(account: "bank", amount: "88000", postsOn: "2026-12-16"), AccountShare(account: "epf")]
        XCTAssertEqual(severalDraft("100000", side: "debit", shares, other: nil, names: names), .ready([
            EntryRow(choice: nil, side: "credit", amount: "100000"),
            EntryRow(choice: "bank", side: "debit", amount: "88000", postedOn: "2026-12-16"),
            EntryRow(choice: "epf", side: "debit", amount: "12000"),
        ]))
    }

    func testABillFromTwoAccountsIsOneLineOutOfEachAndOneToExpenses() {
        let shares = [AccountShare(account: "bank", amount: "20000"), AccountShare(account: "fd")]
        XCTAssertEqual(severalDraft("100000", side: "credit", shares, other: nil, names: names), .ready([
            EntryRow(choice: "bank", side: "credit", amount: "20000"),
            EntryRow(choice: "fd", side: "credit", amount: "80000"),
            EntryRow(choice: nil, side: "debit", amount: "100000"),
        ]))
    }

    func testEveryAccountButTheLastNeedsAnAmountAndTheRestMustBeLeft() {
        XCTAssertEqual(severalDraft("100", side: "credit", [AccountShare(account: "bank"), AccountShare(account: "fd")], other: nil, names: names),
                       .missing("Say how much goes to BANK"))
        XCTAssertEqual(severalDraft("100", side: "credit", [AccountShare(account: "bank", amount: "100"), AccountShare(account: "fd")], other: nil,
                                    names: names), .missing("The accounts take more than the amount"))
        XCTAssertEqual(severalDraft("", side: "credit", [AccountShare(account: "bank", amount: "1"), AccountShare(account: "fd")], other: nil,
                                    names: names), .missing("Enter an amount"))
    }
}
