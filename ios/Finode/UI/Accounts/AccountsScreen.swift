import SwiftUI

/// Accounts: net worth as the hero, then the accounts under their types in the person's order. Before the first account
/// the four types stand there instead, each saying what it holds and opening the form on it (the owner's choice,
/// 2026-12-25).
struct AccountsScreen: View {
    let api: Api
    let books: Books
    let changes: Int
    let changed: () -> Void
    @State private var adding: NewAccountOf?
    @State private var showClosed = false
    @State private var explaining = false
    @ScaledMetric(relativeTo: .largeTitle) private var scale: CGFloat = 1

    var body: some View {
        Loaded(key: "\(changes)", load: { try await api.accounts() }) { (v: AccountsView) in
            if v.isNew { first(v) } else { list(v) }
        }
        .navigationTitle("Accounts")
        .bigTitle()
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button { adding = NewAccountOf(type: "") } label: { Image(systemName: "plus") }.accessibilityLabel("New account")
            }
            ToolbarSpacer(.fixed, placement: .topBarTrailing)
        }
        .sheet(item: $adding) { NewAccountSheet(api: api, type: $0.type, done: changed) }
    }

    private func first(_ v: AccountsView) -> some View {
        List {
            Section {
                ForEach(v.kinds) { kind in
                    Button { adding = NewAccountOf(type: kind.type) } label: {
                        HStack(spacing: 14) {
                            TypeSymbol(icon: kind.icon, inBudget: kind.inBudget ?? true).frame(width: 26)
                            VStack(alignment: .leading, spacing: 2) {
                                Text(kind.name).foregroundStyle(Tokens.text)
                                Text(typeSays[kind.type] ?? "").font(.footnote).foregroundStyle(Tokens.muted)
                            }
                            Spacer(minLength: 8)
                            Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(.tertiary)
                                .accessibilityHidden(true)
                        }
                        .contentShape(Rectangle())
                    }
                }
            } header: {
                Text("Add the places your money is. Pick one to start; you can add the rest later.")
                    .font(.subheadline).foregroundStyle(Tokens.muted).textCase(nil).padding(.bottom, 6)
            }
        }
        .pageList()
    }

    private func list(_ v: AccountsView) -> some View {
        List {
            HeroCard {
                HStack {
                    Text("Net worth").font(.subheadline).foregroundStyle(Tokens.muted)
                    if !v.netWorthLines.isEmpty {
                        Button { explaining = true } label: { Image(systemName: "chevron.down").font(.caption.weight(.semibold)).foregroundStyle(Tokens.muted) }
                            .buttonStyle(.borderless)
                            .accessibilityLabel("How net worth is worked out")
                    }
                }
                // The sign is small and grey with the currency (the owner's choice, 2026-12-07).
                HStack(alignment: .lastTextBaseline, spacing: 0) {
                    let symbol = withCurrency("", books.currency)
                    Text(sign(of: v.netWorth).rawValue + (symbol.hasPrefix(" ") ? "" : symbol))
                        .font(.bigFigure(28 * scale)).foregroundStyle(Tokens.muted)
                    Text(formatMoney(v.netWorth, books.grouping).replacingOccurrences(of: minus, with: ""))
                        .font(.bigFigure(46 * scale, weight: .semibold)).tracking(-1).foregroundStyle(Tokens.text)
                        .lineLimit(1).minimumScaleFactor(0.55)
                }
                if let inBudget = v.inBudget, let outside = v.outsideBudget {
                    // The key (the owner's choice, 2026-12-14): a blue dot for the budget, a grey one for Reserve
                    // and Loan; the type symbols below take the same colours.
                    VStack(alignment: .leading, spacing: 2) {
                        KeyLine(color: BudgetColour.of(true), text: "Budget " + signedMoney(inBudget, books.grouping, books.currency, sign(of: inBudget)))
                        KeyLine(color: BudgetColour.of(false), text: "Savings and loans " + signedMoney(outside, books.grouping, books.currency, sign(of: outside)))
                    }
                } else {
                    Text(summary(v)).font(.footnote).foregroundStyle(Tokens.muted)
                }
            }
            // Transactions has no tab: this is the way to it (2026-12-23, when Home was put off).
            NavigationLink(value: Page.transactions) { ListRow(icon: nil, title: "All transactions", line: nil) }
            if !v.pinned.isEmpty {
                Section("Pinned") { ForEach(v.pinned) { accountRow($0, symbol: true) } }
                    .headerProminence(.increased)
            }
            ForEach(v.kinds.filter { showClosed || !$0.allClosed }) { kind in
                // The type's SF Symbol leads its heading, once, blue for the budget's types and grey for the rest
                // (the owner's choice, 2026-12-14); the accounts under it are just names and balances.
                let cards = kind.cards.filter { showClosed || !$0.closed }
                // What people owe you (or you owe them) counts in the total: one last row that opens People, so the
                // rows add up (the owner's choice, 2026-12-22).
                let people = kind.people.flatMap { sign(of: $0) == .none ? nil : $0 }
                Section {
                    ForEach(cards) { accountRow($0) }
                    if let people {
                        NavigationLink(value: Page.people) {
                            ListRow(icon: nil, title: "People", line: nil,
                                    figure: signedMoney(people, books.grouping, books.currency, owedSign(people, owed: kind.owed)))
                        }
                    }
                } header: {
                    HStack(alignment: .firstTextBaseline, spacing: 8) {
                        TypeSymbol(icon: kind.icon, inBudget: kind.inBudget ?? true)
                        TotalHeader(text: kind.name,
                                    total: signedMoney(kind.total, books.grouping, books.currency, owedSign(kind.total, owed: kind.owed)))
                    }
                }
                .headerProminence(.increased)
            }
            if v.hasClosed {
                Button(showClosed ? "Hide closed accounts" : "Load more") { showClosed.toggle() }
                    .frame(maxWidth: .infinity)
                    .onPaper()
            }
        }
        .pageList()
        .sheet(isPresented: $explaining) { NetWorthSheet(v: v, books: books) }
    }

    /// An account's row: its name, its quiet line and its balance; on Pinned, where types mix, led by its type's symbol.
    private func accountRow(_ card: AccountCard, symbol: Bool = false) -> some View {
        NavigationLink(value: Page.account(card.id)) {
            HStack(spacing: 12) {
                if symbol, let icon = card.icon {
                    TypeSymbol(icon: icon, inBudget: card.inBudget ?? true).frame(width: 26)
                }
                ListRow(icon: nil, title: card.name + (card.closed ? " · closed" : ""), line: nil,
                        figure: signedMoney(card.balance, books.grouping, books.currency, owedSign(card.balance, owed: card.owed)))
            }
        }
    }

    private func summary(_ v: AccountsView) -> String {
        var s = signedMoney(v.inAccounts, books.grouping, books.currency, sign(of: v.inAccounts)) + " in your accounts"
        if sign(of: v.owedOnCards) != .none {
            s += " · " + signedMoney(v.owedOnCards, books.grouping, books.currency, owedSign(v.owedOnCards, owed: true)) + " on cards"
        }
        return s
    }
}

/// The type a new account's form starts on; empty: none yet.
private struct NewAccountOf: Identifiable {
    let type: String
    var id: String { type }
}

/// What each type holds, said before the first account.
private let typeSays = [
    "assets.cash": "Bank accounts, cash and wallets",
    "liabilities.cards": "Credit cards",
    "assets.investment": "Funds, shares, deposits, EPF",
    "liabilities.loan": "Home, car and other loans",
]

extension AccountsView {
    /// No account at all, closed ones and people's included.
    var isNew: Bool { pinned.isEmpty && kinds.allSatisfy { $0.cards.isEmpty && sign(of: $0.people ?? "0") == .none } }
}

/// A line of the key under net worth: a small dot in its colour, then what it stands for and its total.
private struct KeyLine: View {
    let color: Color
    let text: String
    var body: some View {
        HStack(spacing: 6) {
            Circle().fill(color).frame(width: 7, height: 7).accessibilityHidden(true)
            Text(text).font(.footnote).foregroundStyle(Tokens.muted)
        }
    }
}

/// The sum behind net worth: what is owned, less what is owed.
private struct NetWorthSheet: View {
    let v: AccountsView
    let books: Books

    var body: some View {
        NavigationStack {
            List {
                Section {
                    ForEach(v.netWorthLines) { line in
                        LabeledContent((line.owed ? "less " : "") + line.name,
                                       value: signedMoney(line.amount, books.grouping, books.currency, line.owed ? .outgoing : sign(of: line.amount)))
                    }
                } footer: {
                    Text("Every account at what was paid, Reserve, Loan and people included.")
                }
                LabeledContent("Net worth", value: signedMoney(v.netWorth, books.grouping, books.currency, sign(of: v.netWorth)))
                    .fontWeight(.semibold)
            }
            .navigationTitle("Net worth")
            .navigationBarTitleDisplayMode(.inline)
        }
        .presentationDetents([.medium])
    }
}
