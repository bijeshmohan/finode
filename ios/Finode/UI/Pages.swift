import SwiftUI

/// Reads a view (again whenever `key` changes) and shows it. The copy the phone kept of it shows at once, and the
/// server's answer replaces it when it comes (2026-12-13: pages open instantly); placeholder shapes only when the phone
/// has no copy yet, the error with Try again only when there is nothing to show. `fresh` waits for the server: for a
/// form whose fields start from what it reads.
struct Loaded<T, Content: View>: View {
    let key: String
    var fresh = false
    let load: () async throws -> T
    @ViewBuilder let content: (T) -> Content
    @State private var state: Load<T> = .loading
    @State private var attempt = 0
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        Group {
            switch state {
            case .loading: Placeholder().transition(.opacity)
            case .failed(let message): LoadError(message: message) { attempt += 1 }.transition(.opacity)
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
        .pageBlock()
    }
}

// MARK: - Accounts

/// Accounts: net worth as the hero, then the accounts under their types in the person's order.
struct AccountsScreen: View {
    let api: Api
    let books: Books
    let changes: Int
    let changed: () -> Void
    @State private var adding = false
    @State private var showClosed = false
    @State private var explaining = false

    var body: some View {
        Loaded(key: "\(changes)", load: { try await api.accounts() }) { (v: AccountsView) in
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
                            .font(.figure(28)).foregroundStyle(Tokens.muted)
                        Text(formatMoney(v.netWorth, books.grouping).replacingOccurrences(of: minus, with: ""))
                            .font(.figure(46, weight: .semibold)).tracking(-1).foregroundStyle(Tokens.text)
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
                .pageBlock()
                .sheet(isPresented: $explaining) { NetWorthSheet(v: v, books: books) }
                // Transactions has no tab: this is the way to it (2026-12-23, when Home was put off).
                NavigationLink(value: Page.transactions) { ListRow(icon: nil, title: "All transactions", line: nil) }
                    .listCardRow(0, of: 1, tiled: false)
                if !v.pinned.isEmpty {
                    SectionHeading(text: "Pinned").pageBlock()
                    ForEach(Array(v.pinned.enumerated()), id: \.element.id) { i, card in
                        accountRow(card, symbol: true).cardRow(first: i == 0, last: i == v.pinned.count - 1, textInset: 38)
                    }
                }
                ForEach(v.kinds.filter { showClosed || !$0.allClosed }) { kind in
                    // The type's SF Symbol leads its heading, once, blue for the budget's types and grey for the rest
                    // (the owner's choice, 2026-12-14); the accounts under it are just names and balances.
                    HStack(alignment: .firstTextBaseline, spacing: 8) {
                        TypeSymbol(icon: kind.icon, inBudget: kind.inBudget ?? true)
                            .font(.title3)
                        SectionHeading(text: kind.name)
                        Spacer()
                        Text(signedMoney(kind.total, books.grouping, books.currency, owedSign(kind.total, owed: kind.owed)))
                            .font(.figure(13)).foregroundStyle(Tokens.muted)
                    }
                    .pageBlock()
                    let cards = kind.cards.filter { showClosed || !$0.closed }
                    // What people owe you (or you owe them) counts in the total: one last row that opens People, so the
                    // rows add up (the owner's choice, 2026-12-22).
                    let people = kind.people.flatMap { sign(of: $0) == .none ? nil : $0 }
                    let rows = cards.count + (people == nil ? 0 : 1)
                    ForEach(Array(cards.enumerated()), id: \.element.id) { i, card in
                        accountRow(card).listCardRow(i, of: rows, tiled: false)
                    }
                    if let people {
                        NavigationLink(value: Page.people) {
                            ListRow(icon: nil, title: "People", line: nil,
                                    figure: signedMoney(people, books.grouping, books.currency, owedSign(people, owed: kind.owed)))
                        }
                        .listCardRow(cards.count, of: rows, tiled: false)
                    }
                }
                if v.hasClosed {
                    Button(showClosed ? "Hide closed accounts" : "Load more") { showClosed.toggle() }
                        .frame(maxWidth: .infinity)
                        .pageBlock()
                }
            }
            .pageList()
        }
        .navigationTitle("Accounts")
        .bigTitle()
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button { adding = true } label: { Image(systemName: "plus") }.accessibilityLabel("New account")
            }
            ToolbarSpacer(.fixed, placement: .topBarTrailing)
        }
        .sheet(isPresented: $adding) { NewAccountSheet(api: api, done: changed) }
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
/// categories. The switch stays under the bar while a long list scrolls (the owner's choice, 2026-12-24). Envelopes are
/// apart from categories and live on the Envelopes tab.
struct CategoriesScreen: View {
    let api: Api
    let books: Books
    let changes: Int
    let changed: () -> Void
    @State private var tab = "income"
    @State private var adding = false
    @State private var chosen: CategoryRowRead?

    var body: some View {
        Loaded(key: "\(tab)-\(changes)", load: { try await api.categories(tab: tab) }) { (v: CategoriesView) in
            ScrollViewReader { scroll in
                List {
                    Section {
                        if v.rows.isEmpty { Text("No \(tab) categories yet.").foregroundStyle(Tokens.muted).pageBlock() }
                        ForEach(Array(v.rows.enumerated()), id: \.element.id) { i, c in
                            Button { chosen = c } label: {
                                ListRow(icon: c.icon.isEmpty ? nil : c.icon, title: c.name, line: c.details, tint: c.tint)
                            }
                            .buttonStyle(.plain)
                            .listCardRow(i, of: v.rows.count)
                        }
                        Button { adding = true } label: {
                            Label("Add \(tab) category", systemImage: "plus").font(.subheadline)
                        }
                        .pageBlock()
                    } header: {
                        // The list's own header, not a bar over it: it stays pinned while the list scrolls, and the big
                        // title still follows the page's scroll, which it does only when the list fills the page.
                        Picker("Kind of category", selection: $tab) {
                            Text("Income").tag("income")
                            Text("Expense").tag("expense")
                        }
                        .pickerStyle(.segmented)
                        .padding(.horizontal, 20)
                        .padding(.vertical, 8)
                        .background(Tokens.bg)
                        .listRowInsets(EdgeInsets())
                    }
                }
                .pageList()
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
        .sheet(item: $chosen) { c in CategorySheet(api: api, books: books, category: c, tab: tab, done: changed) }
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

/// A category's sheet, as on the web: its icon, name, kind and note, then Edit, its entries and Delete (asked first; one
/// with entries is closed instead). The built-in Uncategorised has no Delete.
private struct CategorySheet: View {
    let api: Api
    let books: Books
    let category: CategoryRowRead
    let tab: String
    let done: () -> Void
    @State private var editing = false
    @State private var asking = false
    @State private var problem: String?
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            List {
                Section {
                    HStack(spacing: 12) {
                        if !category.icon.isEmpty { IconTile(name: category.icon, tint: category.tint) }
                        VStack(alignment: .leading) {
                            Text(category.name).font(.headline)
                            Text(tab == "income" ? "Income category" : "Expense category").font(.subheadline).foregroundStyle(Tokens.muted)
                        }
                    }
                    if let details = category.details { Text(details) }
                }
                Section {
                    Button("Edit", systemImage: "pencil") { editing = true }
                    NavigationLink {
                        CategoryScreen(api: api, books: books, id: category.id, changes: 0, changed: done)
                    } label: {
                        Label("Entries", systemImage: "list.bullet")
                    }
                    if !category.builtIn {
                        Button("Delete", systemImage: "trash", role: .destructive) { asking = true }
                    }
                } footer: {
                    if let problem { Text(problem).foregroundStyle(Tokens.danger) }
                }
            }
            .navigationTitle(category.name)
            .navigationBarTitleDisplayMode(.inline)
        }
        .presentationDetents([.medium, .large])
        .sheet(isPresented: $editing) {
            CategoryFormSheet(api: api, tab: tab, categoryId: category.id) {
                done()
                dismiss()
            }
        }
        .alert("Delete \(category.name)?", isPresented: $asking) {
            Button("Delete", role: .destructive) {
                Task {
                    do {
                        _ = try await api.deleteCategory(category.id)
                        done()
                        dismiss()
                    } catch {
                        problem = error.localizedDescription
                    }
                }
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("An unused category goes for good. One with entries is closed instead; Restore brings it back.")
        }
    }
}
