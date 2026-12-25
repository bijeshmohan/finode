import SwiftUI

/// Reads a view (again whenever `key` changes) and shows it. The copy the phone kept of it shows at once, and the
/// server's answer replaces it when it comes (2026-12-13: pages open instantly); placeholder shapes only when the phone
/// has no copy yet, the error with Try again only when there is nothing to show. `fresh` waits for the server: for a
/// form whose fields start from what it reads.
struct Loaded<T, Content: View>: View {
    let key: String
    var fresh = false
    /// What the page is about ("account"), when it can have been deleted meanwhile.
    var gone: String? = nil
    let load: () async throws -> T
    @ViewBuilder let content: (T) -> Content
    @State private var state: Load<T> = .loading
    @State private var attempt = 0
    /// The server says there is no such thing.
    @State private var missing = false
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        Group {
            switch state {
            case .loading: Placeholder().transition(.opacity)
            case .failed(let message):
                if let gone, missing {
                    GoneError(what: gone).transition(.opacity)
                } else {
                    LoadError(message: message) { attempt += 1 }.transition(.opacity)
                }
            case .loaded(let value): content(value).transition(.arrive)
            }
        }
        .animation(reduceMotion ? nil : .easeOut(duration: 0.35), value: state.phase)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Tokens.bg)
        .task(id: "\(key)-\(attempt)") {
            let opened = await openSaved(state, fresh: fresh, load)
            // A read another has replaced says nothing: a list scrolled on meanwhile would shrink back.
            if Task.isCancelled { return }
            state = opened
            do {
                let value = try await load()
                if !Task.isCancelled { state = .loaded(value) }
            } catch {
                if Task.isCancelled { return }
                // What is showing stays (the phone's copy, offline); the error only where there is nothing.
                if case .loaded = state { return }
                missing = [404, 422].contains((error as? ApiError)?.status)
                state = .failed(error.localizedDescription)
            }
        }
    }
}

/// What a page shows while the server is asked: the phone's copy of the same read when it has one, else what already
/// shows when it is the same page read again (after a change), else the placeholder.
@MainActor
func openSaved<T>(_ current: Load<T>, fresh: Bool, _ load: () async throws -> T) async -> Load<T> {
    if !fresh, let copy = await savedCopy(load) { return .loaded(copy) }
    if case .loaded = current { return current }
    return .loading
}

/// The end of a list with more to come: the next part comes by itself as this nears the screen, with nothing to tap (the
/// owner's choice, 2026-12-24, replacing "Show more"). A button only when that failed. Give it an `id` with how many
/// rows are listed, so that each part ends in a new one, which appears only when the person gets there.
struct LoadsMore: View {
    let failed: Bool
    let retry: () -> Void
    let more: () -> Void

    /// The row whose appearing asks for the next part, some way before the end, so that the scroll rarely meets it.
    static func early<Row: Identifiable>(_ rows: [Row]) -> Row.ID? { rows.dropLast(10).last?.id }

    var body: some View {
        Group {
            if failed {
                VStack(spacing: 8) {
                    Text("Couldn’t load the rest.").font(.footnote).foregroundStyle(Tokens.muted)
                    Button("Try again", action: retry)
                }
            } else {
                ProgressView().accessibilityLabel("Loading").onAppear(perform: more)
            }
        }
        .frame(maxWidth: .infinity)
        .onPaper()
    }
}

// MARK: - Accounts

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

/// The budget's colour and the rest's (the owner's choice, 2026-12-14): the blue tile ink for Cash and Credit, the slate
/// (grey) one for Reserve and Loan.
enum BudgetColour {
    static func of(_ inBudget: Bool) -> Color {
        (Tokens.tints[inBudget ? "blue" : "slate"] ?? (Tokens.text, Tokens.muted)).1
    }
}

/// An account type's SF Symbol, bare, in the budget's colour or the rest's. The server names the type by its icon in
/// the shared set (category-icons.json `types`); here each becomes the system's own symbol.
struct TypeSymbol: View {
    let icon: String
    let inBudget: Bool

    static func name(for icon: String) -> String {
        switch icon {
        case "banknote": "banknote"
        case "credit-card": "creditcard"
        case "trending-up": "chart.line.uptrend.xyaxis"
        case "landmark": "building.columns"
        default: "circle.dashed"
        }
    }

    var body: some View {
        Image(systemName: TypeSymbol.name(for: icon))
            .foregroundStyle(BudgetColour.of(inBudget))
            .accessibilityHidden(true)
    }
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

// MARK: - Categories

/// Categories: a sliding switch at the top picks Income or Expense (the owner's choice, 2026-12-20), then that kind's
/// categories. The switch stays under the bar while a long list scrolls, and only the
/// bar's + adds a category, with no line for it after the list. A category opens its own page, the only place it is
/// changed or deleted (the owner's choices, 2026-12-24). Envelopes are apart from categories and live on the
/// Envelopes tab.
struct CategoriesScreen: View {
    let api: Api
    let changes: Int
    let changed: () -> Void
    @State private var tab = "income"
    @State private var adding = false

    /// The switch, on Liquid Glass: what scrolls behind it shows through. Not `interactive()`: the control answers a touch
    /// with glass of its own, and the two together lost some taps (2026-12-24).
    private var kinds: some View {
        Picker("Kind of category", selection: $tab) {
            Text("Income").tag("income")
            Text("Expense").tag("expense")
        }
        .pickerStyle(.segmented)
        .glassEffect(.regular, in: Capsule())
        .padding(.horizontal, 20)
        .padding(.top, titleGap)
        .padding(.bottom, 8)
    }

    var body: some View {
        Loaded(key: "\(tab)-\(changes)", load: { try await api.categories(tab: tab) }) { (v: CategoriesView) in
            ScrollViewReader { scroll in
                List {
                    ForEach(v.rows) { c in
                        NavigationLink(value: Page.category(c.id)) {
                            ListRow(icon: c.icon.isEmpty ? nil : c.icon, title: c.name, tint: c.tint, compact: true)
                        }
                    }
                }
                // Glass that keeps with the big title and stays under the bar as the list scrolls, rows fading out behind it
                // (the owner's asks, 2026-12-24).
                .pageList(under: kinds)
                .whenEmpty(v.rows.isEmpty, under: 60) {
                    EmptyPage(symbol: "tag", title: "No \(v.tab) categories",
                              text: v.tab == "income" ? "Say where money comes from, such as Salary." : "Say what money went on, such as Food.") {
                        Button("Add category") { adding = true }.buttonStyle(.inkProminent)
                    }
                }
                // The other kind's list starts at its top. Its first row asked for at the bottom of the screen: the list
                // cannot go that far, so it stops at its very top (asked for at the top, the row hides under the switch).
                .onChange(of: v.tab) {
                    if let first = v.rows.first { scroll.scrollTo(first.id, anchor: .bottom) }
                }
            }
        }
        .navigationTitle("Categories")
        .bigTitle()
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button { adding = true } label: { Image(systemName: "plus") }.accessibilityLabel("New category")
            }
            ToolbarSpacer(.fixed, placement: .topBarTrailing)
        }
        .sheet(isPresented: $adding) { NewCategorySheet(api: api, tab: tab, done: changed) }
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
