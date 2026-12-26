import SwiftUI

private func money(_ value: String, _ books: Books) -> String {
    withCurrency(formatMoney(value, books.grouping).replacingOccurrences(of: minus, with: ""), books.currency)
}

/// Settle up with a person: they pay you back what they owe, or you pay back what you owe; the oldest amounts clear
/// first, and never more than is owed.
struct SettleUpSheet: View {
    let api: Api
    let books: Books
    let person: PersonView
    let done: () -> Void
    @State private var amount = ""
    @State private var account: String?

    /// What is owed inside the budget; outside it is settled from the Add screen.
    private var net: String { person.insideNet ?? person.net }
    private var theyOwe: Bool { sign(of: net) == .incoming }

    var body: some View {
        ActionSheet {
            Loaded(key: "settle-" + person.id, load: { try await api.entryForm().groups.filter { budgetGroups.contains($0.title) } }) { (groups: [PickGroup]) in
                ActionForm(title: "Settle up", button: "Settle up", check: {
                    if amount.isEmpty { return "Enter an amount" }
                    if account == nil { return theyOwe ? "Choose where it came in" : "Choose where it went from" }
                    return nil
                }, save: {
                    guard let account else { return }
                    try await api.settle(person.id, Settle(direction: theyOwe ? "received" : "sent", amount: amount, accountId: account))
                }, done: done) {
                    Section {
                        AmountRow(title: "Amount", amount: $amount)
                        PickRow(title: theyOwe ? "Paid into" : "Paid from", groups: groups, books: books, selection: $account)
                    } footer: {
                        Text((theyOwe ? "\(person.name) pays you back" : "You pay \(person.name) back") + ". All of it is \(money(net, books)).")
                    }
                }
            }
        }
        .onAppear { if amount.isEmpty { amount = startAmount(net) } }
    }
}
