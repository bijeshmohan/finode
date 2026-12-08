import XCTest
@testable import Finode

final class BillsTests: XCTestCase {
    private let money: (String) -> String = { "₹" + $0 }

    func testABillIsRemindedOnTheTwoMorningsBeforeAndOnItsDay() {
        let notes = billNotes([DueBill(accountId: "a", card: "HDFC", amount: "500", dueDate: "2026-12-10")], today: "2026-12-08", money: money)
        XCTAssertEqual(notes.map(\.day), ["2026-12-08", "2026-12-09", "2026-12-10"])
        XCTAssertEqual(notes.map(\.title), ["The HDFC bill is due in 2 days", "The HDFC bill is due tomorrow", "The HDFC bill is due today"])
        XCTAssertEqual(notes[0].text, "₹500 to pay. Open finode to pay it.")
    }

    func testMorningsAlreadyGoneAreLeftOut() {
        let notes = billNotes([DueBill(accountId: "a", card: "HDFC", amount: "500", dueDate: "2026-12-09")], today: "2026-12-08", money: money)
        XCTAssertEqual(notes.map(\.day), ["2026-12-08", "2026-12-09"])
    }

    func testAnOverdueBillIsRemindedTheNextMorning() {
        let notes = billNotes([DueBill(accountId: "a", card: "Amex", amount: "10", dueDate: "2026-12-01")], today: "2026-12-08", money: money)
        XCTAssertEqual(notes, [BillNote(id: "bill-a-2026-12-09", day: "2026-12-09", title: "The Amex bill is overdue",
                                        text: "₹10 to pay. Open finode to pay it.")])
    }
}
