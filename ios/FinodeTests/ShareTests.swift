import XCTest
@testable import Finode

final class ShareTests: XCTestCase {
    func testAnEqualBillNamesOnlyTheContacts() {
        XCTAssertEqual(billShare("900", BillSplit(contacts: ["asha", "ravi"])),
                       .ready(Share(kind: "expense", method: "equal",
                                    contacts: [ShareContact(contactId: "asha"), ShareContact(contactId: "ravi")])))
        XCTAssertEqual(billShare("", BillSplit(contacts: ["asha"])), .missing("Enter an amount"))
        XCTAssertEqual(billShare("900", BillSplit()), .missing("Choose who shares it"))
    }

    func testABillByAmountsCarriesEveryOnesShare() {
        XCTAssertEqual(billShare("900", BillSplit(method: .exact, contacts: ["asha"], values: ["asha": "400"], mine: "500")),
                       .ready(Share(kind: "expense", method: "exact", selfValue: "500",
                                    contacts: [ShareContact(contactId: "asha", value: "400")])))
        XCTAssertEqual(billShare("900", BillSplit(method: .shares, contacts: ["asha"], mine: "1")), .missing("Give everyone a share"))
        XCTAssertEqual(billShare("900", BillSplit(method: .percentage, contacts: ["asha"], values: ["asha": "50"])),
                       .missing("Give your own share"))
    }

    func testAnotherWayToSplitForgetsWhatWasTyped() {
        var split = BillSplit(method: .exact, contacts: ["asha"], values: ["asha": "400"], mine: "500")
        split.use(.percentage)
        XCTAssertEqual(split, BillSplit(method: .percentage, contacts: ["asha"]))
        split.toggle("asha")
        split.toggle("ravi")
        XCTAssertEqual(split.contacts, ["ravi"])
    }

    func testAnIncomeIsEarnedFromACategoryIntoAnAccountWithEachContactsPart() {
        XCTAssertEqual(incomeShare("1000", from: "salary", to: "bank", contacts: ["asha"], values: ["asha": "300"], received: ["asha": "200"]),
                       .ready(Share(kind: "income", categoryId: "salary", accountId: "bank",
                                    contacts: [ShareContact(contactId: "asha", theirs: "300", received: "200")])))
        XCTAssertEqual(incomeShare("1000", from: "salary", to: "bank", contacts: ["asha"], values: [:]), .missing("Say each contact's part"))
        // One who only received some of it has no part to say.
        XCTAssertEqual(incomeShare("1000", from: "salary", to: "bank", contacts: ["asha"], values: ["asha": ""], received: ["asha": "200"]),
                       .ready(Share(kind: "income", categoryId: "salary", accountId: "bank", contacts: [ShareContact(contactId: "asha", received: "200")])))
    }

    func testAnEntrysPageSaysWhoStillOwesYou() {
        let asha = SharedContact(contactId: "a", name: "Asha", share: "1000", direction: "receivable", outstanding: "1000")
        let ravi = SharedContact(contactId: "r", name: "Ravi", share: "1000", direction: "receivable", outstanding: "0", settledOn: "2026-12-24")
        XCTAssertEqual(standing(asha, today: "2026-12-25", money: { $0 }), "owes you")
        XCTAssertEqual(standing(ravi, today: "2026-12-25", money: { $0 }), "paid 24 Dec")
        XCTAssertEqual(namesOf(["Asha", "Ravi", "Meera"]), "Asha, Ravi and Meera")
    }
}
