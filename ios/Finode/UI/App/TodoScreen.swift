import SwiftUI

/// The to-do bell: card bills due and rules that failed, then what is coming up to the end of the month.
struct TodoScreen: View {
    let api: Api
    let books: Books
    let changes: Int

    var body: some View {
        Loaded(key: "\(changes)", load: { (try await api.todo(), try await api.comingUp()) }) { (pair: (TodoView, ComingUpView)) in
            let (todo, coming) = pair
            // Nothing at all: the page says so once, in its middle, and what comes next.
            let nothing = todo.cardBills.isEmpty && coming.days.isEmpty
            List {
                if !nothing {
                    Section("Needs you") {
                        if todo.cardBills.isEmpty { Text("Nothing needs you. " + nextBill(todo)).foregroundStyle(Tokens.muted) }
                        ForEach(todo.cardBills) { b in
                            NavigationLink(value: Page.account(b.accountId)) {
                                ListRow(icon: "liabilities.cards", title: "Pay the \(b.name) bill",
                                        line: b.daysToDue < 0 ? "Overdue" : "Due " + shortDate(b.dueDate, today: books.today),
                                        figure: withCurrency(formatMoney(b.bill, books.grouping), books.currency),
                                        figureColor: b.daysToDue < 0 ? Tokens.negative : Tokens.text)
                            }
                        }
                    }
                    .headerProminence(.increased)
                    // Its days follow, each a section with its own heading.
                    Section("Coming up this month") {
                        if coming.days.isEmpty { Text("Nothing else this month.").foregroundStyle(Tokens.muted) }
                    }
                    .headerProminence(.increased)
                }
                ForEach(coming.days) { day in
                    Section {
                        ForEach(Array(day.rows.enumerated()), id: \.offset) { _, r in
                            ListRow(icon: r.icon.isEmpty ? nil : r.icon, title: r.title,
                                    line: r.line.map { $0.joint + $0.text }.joined(),
                                    figure: signedMoney(r.amount, books.grouping, books.currency, sign(ofKind: r.kind)),
                                    figureColor: r.kind == "income" ? Tokens.positive : Tokens.text,
                                    tint: r.tint, bare: true)
                        }
                    } header: {
                        DayHeader(date: day.date, books: books)
                    }
                }
            }
            .pageList()
            .whenEmpty(nothing) { EmptyPage(symbol: "checkmark.circle", title: "Nothing needs you", text: nextBill(todo)) }
        }
        .navigationTitle("To-do")
        .bigTitle()
    }

    private func nextBill(_ todo: TodoView) -> String {
        guard let next = todo.nextBill else { return "A card’s bill shows here when it is due." }
        let amount = withCurrency(formatMoney(next.bill, books.grouping), books.currency)
        return "Next is the \(next.name) bill, \(amount) on \(longDate(next.dueDate, today: books.today))."
    }
}
