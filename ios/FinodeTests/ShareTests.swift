import XCTest
@testable import Finode

final class ShareTests: XCTestCase {
    func testAnEqualBillNamesOnlyThePeople() {
        XCTAssertEqual(billShare("900", BillSplit(people: ["asha", "ravi"])),
                       .ready(Share(kind: "expense", method: "equal",
                                    people: [SharePerson(contactId: "asha"), SharePerson(contactId: "ravi")])))
        XCTAssertEqual(billShare("", BillSplit(people: ["asha"])), .missing("Enter an amount"))
        XCTAssertEqual(billShare("900", BillSplit()), .missing("Choose who shares it"))
    }

    func testABillByAmountsCarriesEveryOnesShare() {
        XCTAssertEqual(billShare("900", BillSplit(method: .exact, people: ["asha"], values: ["asha": "400"], mine: "500")),
                       .ready(Share(kind: "expense", method: "exact", selfValue: "500",
                                    people: [SharePerson(contactId: "asha", value: "400")])))
        XCTAssertEqual(billShare("900", BillSplit(method: .shares, people: ["asha"], mine: "1")), .missing("Give everyone a share"))
        XCTAssertEqual(billShare("900", BillSplit(method: .percentage, people: ["asha"], values: ["asha": "50"])),
                       .missing("Give your own share"))
    }

    func testAnotherWayToSplitForgetsWhatWasTyped() {
        var split = BillSplit(method: .exact, people: ["asha"], values: ["asha": "400"], mine: "500")
        split.use(.percentage)
        XCTAssertEqual(split, BillSplit(method: .percentage, people: ["asha"]))
        split.toggle("asha")
        split.toggle("ravi")
        XCTAssertEqual(split.people, ["ravi"])
    }

    func testABillIsPaidFromOneAccountOrSeveral() {
        XCTAssertEqual(paidFrom("3000", account: "bank", several: [], names: { $0 }),
                       .ready([EntryRow(choice: "bank", side: "credit", amount: "3000")]))
        XCTAssertEqual(paidFrom("3000", account: nil, several: [], names: { $0 }), .missing("Choose where it was paid from"))
        let two = [AccountShare(account: "bank", amount: "2000"), AccountShare(account: "card")]
        XCTAssertEqual(paidFrom("3000", account: "bank", several: two, names: { $0 }),
                       .ready([EntryRow(choice: "bank", side: "credit", amount: "2000"),
                               EntryRow(choice: "card", side: "credit", amount: "1000")]))
    }

    func testAnIncomeIsEarnedFromACategoryIntoAnAccountWithEachPersonsPart() {
        XCTAssertEqual(incomeShare("1000", from: "salary", to: "bank", people: ["asha"], values: ["asha": "300"], received: ["asha": "200"]),
                       .ready(Share(kind: "income", categoryId: "salary", accountId: "bank",
                                    people: [SharePerson(contactId: "asha", theirs: "300", received: "200")])))
        XCTAssertEqual(incomeShare("1000", from: "salary", to: "bank", people: ["asha"], values: [:]), .missing("Say each person's part"))
    }

    func testAnEntrysPageSaysWhoStillOwesYou() {
        let asha = SharedPerson(contactId: "a", name: "Asha", share: "1000", direction: "receivable", outstanding: "1000")
        let ravi = SharedPerson(contactId: "r", name: "Ravi", share: "1000", direction: "receivable", outstanding: "0", settledOn: "2026-12-24")
        let shared = SharedWith(yourShare: "1000", stillOwed: "1000", people: [asha, ravi])
        XCTAssertEqual(stillOwed(shared, money: { "₹" + $0 }), "Your share is ₹1000. Asha still owes you ₹1000.")
        XCTAssertEqual(standing(asha, today: "2026-12-25", money: { $0 }), "Owes you")
        XCTAssertEqual(standing(ravi, today: "2026-12-25", money: { $0 }), "Paid you back · 24 Dec")
        XCTAssertEqual(namesOf(["Asha", "Ravi", "Meera"]), "Asha, Ravi and Meera")
    }
}
