import SwiftUI

/// What an account's, a category's or an envelope's page says for a month (or a card's billing cycle) with nothing in it:
/// when the nearest entry was, and the way there (the owner's choice, 2026-12-27; ui-look.md, "Empty screens"). The web
/// and Android say the same.
struct EmptyPeriod: Equatable {
    let title: String
    let text: String
    /// Where the button leads, by its name ("November"); nil: there is nowhere to go.
    let there: String?

    /// `nearest`: the day the server or the phone's own books named. `noun`: an envelope's lines are entries.
    init(month: String, nearest: String, today: String, noun: String = "transaction") {
        let thisMonth = String(today.prefix(7))
        title = "Nothing in \(monthLabel(month, thisMonth: thisMonth))"
        text = EmptyPeriod.when(nearest, start: month, current: month == thisMonth, today: today, noun: noun)
        there = monthLabel(String(nearest.prefix(7)), thisMonth: thisMonth)
    }

    init(cycle: CardCycle, nearest: String, today: String) {
        title = cycle.current ? "Nothing in this cycle yet" : "Nothing in this cycle"
        text = EmptyPeriod.when(nearest, start: cycle.start, current: cycle.current, today: today, noun: "transaction")
        there = EmptyPeriod.cycle(of: nearest, in: cycle).map { cycleLabel($0.start, $0.end, current: $0.current, today: today) }
    }

    /// The card's cycle a day falls in.
    static func cycle(of day: String, in shown: CardCycle) -> CycleChoice? {
        shown.cycles?.first { $0.start <= day && day <= $0.end }
    }

    private static func when(_ nearest: String, start: String, current: Bool, today: String, noun: String) -> String {
        let day = longDate(nearest, today: today)
        // "2026-12-03" sorts after "2026-12": a day in or after the month.
        if nearest > start { return "The first \(noun) was on \(day)." }
        return current ? "The last \(noun) was on \(day)." : "The last one before it was on \(day)."
    }
}

struct EmptyPeriodPage: View {
    let says: EmptyPeriod
    let go: () -> Void

    var body: some View {
        EmptyPage(symbol: "calendar", title: says.title, text: says.text) {
            if let there = says.there { Button("Go to \(there)", action: go).buttonStyle(.glass) }
        }
    }
}

extension View {
    /// An empty page in a list, under the page's card: straight on the page's paper.
    func underCard() -> some View {
        self.frame(maxWidth: .infinity).padding(.vertical, 20).onPaper()
    }
}
