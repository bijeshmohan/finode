import XCTest
@testable import Finode

final class ShareTests: XCTestCase {
    func testAnEqualBillNamesOnlyThePeople() {
        let d = shareDraft(.expense, amount: "900", from: "bank", to: "food", people: ["asha", "ravi"], method: .equal, values: [:], mine: "")
        XCTAssertEqual(d, .ready(Share(kind: "expense", categoryId: "food", accountId: "bank", method: "equal",
                                       people: [SharePerson(contactId: "asha"), SharePerson(contactId: "ravi")])))
    }

    func testABillByAmountsCarriesEveryOnesShare() {
        let d = shareDraft(.expense, amount: "900", from: "bank", to: "food", people: ["asha"], method: .exact, values: ["asha": "400"], mine: "500")
        XCTAssertEqual(d, .ready(Share(kind: "expense", categoryId: "food", accountId: "bank", method: "exact", selfValue: "500",
                                       people: [SharePerson(contactId: "asha", value: "400")])))
        XCTAssertEqual(shareDraft(.expense, amount: "900", from: "bank", to: "food", people: ["asha"], method: .shares, values: [:], mine: "1"),
                       .missing("Give everyone a share"))
        XCTAssertEqual(shareDraft(.expense, amount: "900", from: "bank", to: "food", people: ["asha"], method: .percentage,
                                  values: ["asha": "50"], mine: ""),
                       .missing("Give your own share"))
    }

    func testAnIncomeIsEarnedFromACategoryIntoAnAccountWithEachPersonsPart() {
        let d = shareDraft(.income, amount: "1000", from: "salary", to: "bank", people: ["asha"], method: .equal, values: ["asha": "300"], mine: "")
        XCTAssertEqual(d, .ready(Share(kind: "income", categoryId: "salary", accountId: "bank",
                                       people: [SharePerson(contactId: "asha", theirs: "300")])))
        XCTAssertEqual(shareDraft(.income, amount: "1000", from: "salary", to: "bank", people: ["asha"], method: .equal, values: [:], mine: ""),
                       .missing("Say each person's part"))
    }

    func testWhoPaidOrReceivedGoesWithEachPerson() {
        let bill = shareDraft(.expense, amount: "900", from: "bank", to: "food", people: ["asha"], method: .equal, values: [:], mine: "",
                              paid: ["asha": "900"], selfPaid: "0")
        XCTAssertEqual(bill, .ready(Share(kind: "expense", categoryId: "food", accountId: "bank", method: "equal", selfPaid: "0",
                                          people: [SharePerson(contactId: "asha", paid: "900")])))
        let income = shareDraft(.income, amount: "1000", from: "salary", to: "bank", people: ["asha"], method: .equal,
                                values: ["asha": "300"], mine: "", paid: ["asha": "200"])
        XCTAssertEqual(income, .ready(Share(kind: "income", categoryId: "salary", accountId: "bank",
                                            people: [SharePerson(contactId: "asha", theirs: "300", received: "200")])))
    }
}
