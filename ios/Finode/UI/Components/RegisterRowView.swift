import SwiftUI

/// An account's or a category's entry: green with a + when money came in, − when it went out. It sits in a day card
/// (a section of the list, at the call), led by the bare icon (2026-12-13).
struct RegisterRowView: View {
    let row: RegisterRow
    let books: Books
    var showBalance = false

    var body: some View {
        let s: Sign = row.inflow ? .incoming : (row.outflow ? .outgoing : .none)
        NavigationLink(value: Page.entry(row.id)) {
            ListRow(icon: row.icon.flatMap { $0.isEmpty ? nil : $0 }, title: row.title,
                    line: row.sub.isEmpty ? nil : row.sub,
                    figure: signedMoney(row.amount, books.grouping, books.currency, s),
                    figureColor: s == .incoming ? Tokens.positive : Tokens.text,
                    subFigure: showBalance ? row.balance.map { formatMoney($0, books.grouping) } : nil,
                    tint: row.tint, bare: true)
        }
    }
}
