import XCTest
@testable import Finode

let cardGroups: [PickGroup] = [
    ("Cash", ["bank"]), ("Credit", ["card"]), ("Reserve", ["fund"]), ("Loan", ["home-loan"]), ("Contacts", ["asha"]),
    ("Income", ["salary"]), ("Expenses", ["food", "emi"]),
].map { title, ids in PickGroup(title: title, options: ids.map { PickOption(id: $0, label: $0.capitalized, balance: nil) }) }

final class CardTests: XCTestCase {
    private let envelopes = [PickOption(id: "fun", label: "Fun", balance: "6000"), PickOption(id: "home", label: "Home", balance: "2100")]

    private func row(_ choice: String, _ amount: String = "") -> CardRow { CardRow(choice: choice, amount: amount) }
    private func values(_ card: EntryCard, _ part: Part, _ bill: BillShare? = nil) -> [String] {
        layOut(card, cardGroups, bill: bill).rows[part]!.map { "\($0.choice ?? "-") \($0.value)" }
    }
    /// "bank credit 100", then "fun 100" for an envelope; or what is missing.
    private func sent(_ card: EntryCard, _ bill: BillShare? = nil) -> [String] {
        switch draft(card, layOut(card, cardGroups, bill: bill), cardGroups, envelopes: envelopes) {
        case .missing(let what): return [what]
        case .ready(let rows, let parts):
            return rows.map { "\($0.choice ?? "-") \($0.side) \($0.amount)" } + (parts.map { $0.map { "\($0.envelopeId) \($0.amount)" } } ?? ["not said"])
        }
    }

    func testOneCategoryAndOneEnvelopeTakeTheWholeAmount() {
        XCTAssertEqual(sent(EntryCard(total: "1740", from: [row("card")], to: [row("food")], envelopes: [row("fun")])),
                       ["card credit 1740", "food debit 1740", "fun 1740"])
    }

    func testOnlyTheAmountAndTheAccountAreNeeded() {
        XCTAssertEqual(sent(EntryCard(total: "30", from: [row("bank")])), ["bank credit 30", "- debit 30"])
        XCTAssertEqual(sent(EntryCard(kind: .income, total: "30", to: [row("bank")])), ["- credit 30", "bank debit 30"])
        XCTAssertEqual(sent(EntryCard(from: [row("bank")])), ["Enter an amount"])
        XCTAssertEqual(sent(EntryCard(total: "0.00", from: [row("bank")])), ["Enter an amount"])
        XCTAssertEqual(sent(EntryCard(total: "30")), ["Choose where it was paid from"])
        XCTAssertEqual(sent(EntryCard(kind: .transfer, total: "30", from: [row("bank")])), ["Choose both accounts"])
        XCTAssertEqual(sent(EntryCard(kind: .transfer, total: "30", from: [row("bank")], to: [row("bank")])), ["Choose two different accounts"])
    }

    func testTheLastRowTakesTheRestAndFollowsTheTotal() {
        var card = EntryCard(total: "1740", from: [row("card")], to: [row("food", "1200"), row("emi")], envelopes: [row("fun", "1000")])
        XCTAssertEqual(values(card, .to), ["food 1200", "emi 540"])
        XCTAssertEqual(values(card, .envelopes), ["fun 1000", "- 740"])
        XCTAssertEqual(sent(card), ["card credit 1740", "food debit 1200", "emi debit 540", "fun 1000"])
        card.total = "2000.50"
        XCTAssertEqual(values(card, .to), ["food 1200", "emi 800.5"])
        card.total = "1000"
        XCTAssertEqual(layOut(card, cardGroups).over(.to), "200")
        XCTAssertEqual(sent(card), ["Enter an amount for Emi, or take it off"])
        card.to = [row("food", "1000")]
        card.envelopes = [row("fun", "1000"), row("home")]
        XCTAssertEqual(sent(card), ["Enter an amount for Home, or take it off"])
        card.to = [row("food", "1200")]
        XCTAssertEqual(sent(card), ["The rows add up to 200 more than the amount"])
    }

    func testTypingLessLeavesSomeForLater() {
        XCTAssertEqual(sent(EntryCard(total: "500", from: [row("bank")], to: [row("food", "300")])), ["bank credit 500", "food debit 300", "- debit 200"])
    }

    func testAnEnvelopeCoversOnlyWhatLeftCashAndCredit() {
        let bill = EntryCard(total: "100000", from: [row("bank", "20000"), row("fund")], to: [row("food")], envelopes: [row("fun")])
        XCTAssertEqual(sent(bill), ["bank credit 20000", "fund credit 80000", "food debit 100000", "fun 20000"])
        let interest = EntryCard(total: "120", from: [row("home-loan")], to: [row("emi")], envelopes: [row("fun")])
        XCTAssertNil(layOut(interest, cardGroups).way)
        XCTAssertEqual(sent(interest), ["home-loan credit 120", "emi debit 120"])
        let salary = EntryCard(kind: .income, total: "1000", from: [row("salary")], to: [row("bank", "800"), row("fund")])
        XCTAssertEqual(layOut(salary, cardGroups).way, .into)
        XCTAssertEqual(layOut(salary, cardGroups).whole[.envelopes], "800")
    }

    func testATransferHasAnEnvelopeOnlyWhenItCrossesTheBudgetsEdge() {
        for total in ["", "500"] {
            func way(_ from: String, _ to: String) -> Way? {
                layOut(EntryCard(kind: .transfer, total: total, from: [row(from)], to: [row(to)]), cardGroups).way
            }
            XCTAssertNil(way("bank", "card"))
            XCTAssertEqual(way("bank", "fund"), .out)
            XCTAssertEqual(way("fund", "bank"), .into)
            XCTAssertNil(way("bank", "asha"))
        }
        XCTAssertEqual(sent(EntryCard(kind: .transfer, total: "5", from: [row("bank")], to: [row("asha")])), ["bank credit 5", "asha debit 5", "not said"])
    }

    func testOfASharedBillOnlyYourShareIsSorted() {
        let card = EntryCard(total: "3000", from: [row("bank")], to: [row("food")], envelopes: [row("fun")])
        XCTAssertEqual(sent(card, BillShare(mine: "1000", owed: "2000")), ["bank credit 3000", "food debit 1000", "fun 1000"])
        let none = BillShare(mine: "0", owed: "3000")
        XCTAssertEqual(sent(card, none), ["bank credit 3000"])
        XCTAssertEqual(partsShown(.expense, layOut(card, cardGroups, bill: none)), [.from])
        // Not worked out yet: the rows stay, without figures.
        XCTAssertEqual(partsShown(.expense, layOut(card, cardGroups, bill: BillShare())), [.from, .to, .envelopes])
        XCTAssertEqual(values(card, .to, BillShare()), ["food "])
    }

    func testABillSharedAfterItsRowsWereFilledInScalesThem() {
        let card = EntryCard(total: "3000", from: [row("bank")], to: [row("food", "2000"), row("emi", "1000")], envelopes: [row("fun", "2000"), row("home")])
        let bill = BillShare(mine: "1000.00", owed: "2000.00")
        XCTAssertEqual(sent(card, bill), ["bank credit 3000", "food debit 666.67", "emi debit 333.33", "fun 666.67", "home 333.33"])
        XCTAssertEqual(layOut(card, cardGroups, bill: bill).scaled, [.to, .envelopes])
        // Taking the contacts off brings back what was typed.
        XCTAssertEqual(values(card, .to), ["food 2000", "emi 1000"])
        // One changed there is of the share, and grows back with the rest.
        var changed = card
        changed.takeDrawn(.to, layOut(card, cardGroups, bill: bill))
        changed.to[0].amount = "700"
        changed.to[1].amount = ""
        XCTAssertEqual(values(changed, .to, bill), ["food 700", "emi 300"])
        XCTAssertEqual(layOut(changed, cardGroups, bill: bill).scaled, [.envelopes])
        XCTAssertEqual(values(changed, .to), ["food 2100", "emi 900"])
    }

    func testRowsAreScaledInTheDecimalsOfTheCurrency() {
        var card = EntryCard(total: "3000", from: [row("bank")], to: [row("food", "2000"), row("emi", "1000")])
        card.places = 0
        XCTAssertEqual(values(card, .to, BillShare(mine: "1000", owed: "2000")), ["food 667", "emi 333"])
        card.places = 3
        XCTAssertEqual(values(card, .to, BillShare(mine: "1000", owed: "2000")), ["food 666.667", "emi 333.333"])
    }

    func testMoneyWithAContactHasEnvelopesOnlyOutsideTheBudget() {
        let lend = EntryCard(kind: .transfer, total: "500", from: [row("bank")], to: [row("asha")], envelopes: [row("fun")])
        func said(_ card: EntryCard, outside: Bool) -> [String] {
            guard case .ready(_, let parts) = draft(card, layOut(card, cardGroups, outside: outside), cardGroups, envelopes: envelopes) else { return ["missing"] }
            return parts?.map { "\($0.envelopeId) \($0.amount)" } ?? ["not said"]
        }
        XCTAssertEqual(said(lend, outside: false), ["not said"])
        XCTAssertEqual(said(lend, outside: true), ["fun 500"])
        XCTAssertEqual(layOut(lend, cardGroups, outside: true).way, .out)
        var borrow = lend
        borrow.swap()
        XCTAssertEqual(layOut(borrow, cardGroups, outside: true).way, .into)
        XCTAssertEqual(said(borrow, outside: true), [])
        // No account of one's own yet: the row is there from the start.
        XCTAssertEqual(layOut(EntryCard(kind: .transfer, total: "500", to: [row("asha")]), cardGroups, outside: true).way, .out)
        XCTAssertEqual(layOut(EntryCard(kind: .transfer, total: "500", from: [row("asha")]), cardGroups, outside: true).way, .into)
        // From a fund the budget never sees it.
        let fund = EntryCard(kind: .transfer, total: "500", from: [row("fund")], to: [row("asha")])
        XCTAssertNil(layOut(fund, cardGroups, outside: true).way)
        XCTAssertEqual(said(fund, outside: true), [])
    }

    func testAnotherKindKeepsWhatItOffers() {
        var card = EntryCard(total: "30", from: [row("bank")], to: [row("food")], envelopes: [row("fun")])
        card.turn(.transfer, cardGroups)
        XCTAssertEqual(card, EntryCard(kind: .transfer, total: "30", from: [row("bank")]))
        card.swap()
        XCTAssertEqual(card.to, [row("bank")])
    }

    func testTheAccountGoesAlongBetweenAnExpenseAndAnIncome() {
        var card = EntryCard(total: "30", from: [row("bank")], to: [row("food")], envelopes: [row("fun")])
        card.turn(.income, cardGroups)
        XCTAssertEqual(card, EntryCard(kind: .income, total: "30", to: [row("bank")]))
        card.turn(.expense, cardGroups)
        XCTAssertEqual(card, EntryCard(total: "30", from: [row("bank")]))
    }

    func testATransfersOnlyAccountGoesAlongToTheSideTheNewKindHasItOn() {
        func turned(_ card: EntryCard, _ kind: Kind) -> EntryCard { var next = card; next.turn(kind, cardGroups); return next }
        let into = EntryCard(kind: .transfer, total: "30", to: [row("bank")]), outOf = EntryCard(kind: .transfer, total: "30", from: [row("bank")])
        XCTAssertEqual(turned(into, .expense), EntryCard(total: "30", from: [row("bank")]))
        XCTAssertEqual(turned(outOf, .income), EntryCard(kind: .income, total: "30", to: [row("bank")]))
        let both = EntryCard(kind: .transfer, total: "30", from: [row("card")], to: [row("bank")])
        XCTAssertEqual(turned(both, .expense).from, [row("card")])
        XCTAssertEqual(turned(both, .income).to, [row("bank")])
    }

    func testTickingSeveralKeepsWhatWasTyped() {
        var card = EntryCard(total: "100", to: [row("food", "60"), row("emi")])
        card.tick(["food", "rent", "emi"], .to)
        XCTAssertEqual(card.to, [row("food", "60"), row("emi"), row("rent")])
        card.tick(["food"], .to)
        XCTAssertEqual(card.to, [row("food")])
        card.choose("rent", .to, row: card.to[0].id)
        card.choose("emi", .to, row: nil)
        XCTAssertEqual(card.to, [row("rent"), row("emi")])
    }

    func testMovingTheDatePastAPostingDayPutsTheLineBackOnIt() {
        var card = EntryCard(from: [CardRow(choice: "bank", postsOn: "2026-12-10"), CardRow(choice: "card", postsOn: "2026-12-20")])
        card.dated("2026-12-12")
        XCTAssertEqual(card.from.map(\.postsOn), [nil, "2026-12-20"])
    }

    func testWhatAnEnvelopeWouldHold() {
        XCTAssertTrue(envelopeAfter("6000", "1740") == ("4260", false))
        XCTAssertTrue(envelopeAfter("500", "1740") == ("1240", true))
        XCTAssertTrue(envelopeAfter("-120", "100", back: true) == ("20", true))
    }
}
