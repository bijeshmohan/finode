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
            state = await openSaved(state, fresh: fresh, load)
            do {
                state = .loaded(try await load())
            } catch {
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

// MARK: - Budgets

/// Budgets: Ready to assign as the hero, then each category's spent of what there was, with its bar.
struct BudgetsScreen: View {
    let api: Api
    let books: Books
    let changes: Int
    var changed: () -> Void = {}
    @State private var month: String?
    @State private var reread = 0
    @State private var explaining = false
    @State private var problem: String?
    @State private var categorising = false

    var body: some View {
        Loaded(key: "\(changes)-\(reread)-\(month ?? "")", load: { try await api.budget(month: month) }) { (v: BudgetView) in
            let thisMonth = String(books.today.prefix(7))
            List {
                HeroCard {
                    HStack {
                        Text("Ready to assign").font(.subheadline).foregroundStyle(Tokens.muted)
                        Button { explaining = true } label: { Image(systemName: "chevron.down").font(.caption.weight(.semibold)).foregroundStyle(Tokens.muted) }
                            .buttonStyle(.borderless)
                            .accessibilityLabel("What Ready to assign is made of")
                        Spacer()
                        // Budgets can look ahead: money is assigned to later months here.
                        MonthButton(month: v.month, thisMonth: thisMonth) { month = $0 == thisMonth ? nil : $0 }
                    }
                    let negative = v.readyToAssign.hasPrefix("-")
                    HeroFigure(text: signedMoney(v.readyToAssign, books.grouping, books.currency, negative ? .outgoing : .none),
                               color: negative ? Tokens.negative : Tokens.text)
                    if sign(of: v.overspent) != .none {
                        Text("Overspent \(withCurrency(formatMoney(v.overspent, books.grouping), books.currency)) in all")
                            .font(.footnote).foregroundStyle(Tokens.negative)
                    }
                    if !v.hasBudgetAccounts {
                        Text("Add a Cash or Credit account to start a budget.").font(.footnote).foregroundStyle(Tokens.muted)
                    }
                }
                .pageBlock()
                .sheet(isPresented: $explaining) { BudgetSumSheet(sum: v.sum, books: books) }
                if let waiting = v.toCategorise, waiting.count > 0 {
                    CategoriseCard(waiting: waiting, books: books) { categorising = true }
                        .pageBlock()
                }
                HStack(spacing: 10) {
                    if sign(of: v.copyable) != .none {
                        Button { copy(v.month) } label: { Text("Copy last month's amounts").frame(maxWidth: .infinity) }
                            .buttonStyle(.glassProminent)
                    }
                    NavigationLink(value: Page.todo) { Text("Coming up").frame(maxWidth: .infinity) }
                        .buttonStyle(.glass)
                }
                .controlSize(.large)
                .pageBlock()
                if let problem { Text(problem).foregroundStyle(Tokens.danger).pageBlock() }
                SectionHeading(text: "What's left").pageBlock()
                if v.rows.isEmpty {
                    Text("No budget yet this month.").foregroundStyle(Tokens.muted).pageBlock()
                }
                // The rows sit together on one rounded card (2026-12-13, the iOS grouped idiom of the mock-up), parted
                // by hairlines that start after the icon.
                ForEach(Array(v.rows.enumerated()), id: \.element.id) { index, row in
                    NavigationLink(value: Page.category(row.categoryId)) {
                        BudgetLine(row: row, books: books)
                    }
                    .padding(.vertical, 10)
                    .cardRow(first: index == 0, last: index == v.rows.count - 1)
                }
            }
            .pageList()
        }
        .navigationTitle("Budgets")
        .navigationBarTitleDisplayMode(.large)
        .sheet(isPresented: $categorising, onDismiss: { reread += 1 }) {
            CategoriseSheet(api: api, books: books, changed: changed)
        }
    }

    private func copy(_ month: String) {
        Task {
            do {
                try await api.copyBudget(month: month)
                problem = nil
                reread += 1
                changed()
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}

/// What Ready to assign is made of.
private struct BudgetSumSheet: View {
    let sum: BudgetSum
    let books: Books

    var body: some View {
        NavigationStack {
            List {
                LabeledContent("Money in your budget's accounts", value: signedMoney(sum.moneyInAccounts, books.grouping, books.currency, sign(of: sum.moneyInAccounts)))
                LabeledContent("less set aside for card bills", value: signedMoney(sum.reservedForCards, books.grouping, books.currency, .none))
                LabeledContent("Available to assign", value: signedMoney(sum.available, books.grouping, books.currency, sign(of: sum.available)))
                LabeledContent("less assigned to later months", value: signedMoney(sum.assignedToLaterMonths, books.grouping, books.currency, .none))
            }
            .navigationTitle("Ready to assign")
            .navigationBarTitleDisplayMode(.inline)
        }
        .presentationDetents([.medium])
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
                    ForEach(Array(cards.enumerated()), id: \.element.id) { i, card in
                        accountRow(card).listCardRow(i, of: cards.count, tiled: false)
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
        .navigationBarTitleDisplayMode(.large)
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
                ListRow(icon: nil, title: card.name + (card.closed ? " · closed" : ""), line: note(card),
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

    private func note(_ card: AccountCard) -> String? {
        guard let n = card.note else { return nil }
        let on = n.on.map { shortDate($0, today: books.today) } ?? ""
        switch n.kind {
        case "overdue": return "Bill overdue"
        case "due": return "Bill due \(on)"
        default: return nil  // only a card's bill is said under a balance (the owner's choice, 2026-12-15)
        }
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

/// Categories: spending and earning, each a plain list by name.
struct CategoriesScreen: View {
    let api: Api
    let books: Books
    let changes: Int
    let changed: () -> Void
    @State private var tab = "expense"
    @State private var adding = false
    @State private var chosen: CategoryRowRead?

    var body: some View {
        Loaded(key: "\(tab)-\(changes)", load: { try await api.categories(tab: tab) }) { (v: CategoriesView) in
            List {
                Picker("Kind", selection: $tab) {
                    Text("Spending").tag("expense")
                    Text("Earning").tag("income")
                }
                .pickerStyle(.segmented)
                .pageBlock()
                if v.rows.isEmpty { Text("None yet.").foregroundStyle(Tokens.muted).pageBlock() }
                ForEach(Array(v.rows.enumerated()), id: \.element.id) { i, c in
                    Button { chosen = c } label: {
                        ListRow(icon: c.icon.isEmpty ? nil : c.icon, title: c.name, line: c.details, tint: c.tint)
                    }
                    .buttonStyle(.plain)
                    .listCardRow(i, of: v.rows.count)
                }
            }
            .pageList()
        }
        .navigationTitle("Categories")
        .navigationBarTitleDisplayMode(.large)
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
/// with entries or a rule is closed instead). The built-in Uncategorised has no Delete.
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
                            Text(tab == "income" ? "Earning" : "Spending").font(.subheadline).foregroundStyle(Tokens.muted)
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
            Text("An unused category goes for good. One with entries or a recurring rule is closed instead; Restore brings it back.")
        }
    }
}

/// A Budgets row (2026-12-12, as on the web): the name and what is left in words ("₹710 left", or "₹100 over" in red),
/// then the bar beside what was spent of what there was ("290 of 1,000"), quieter. A row with nothing to spend shows
/// only what was spent. `available` is the server's: what is left, below zero when over.
struct BudgetLine: View {
    let row: BudgetRowRead
    let books: Books

    var body: some View {
        let money = { (value: String) in formatMoney(value, books.grouping) }
        VStack(spacing: 6) {
            HStack(spacing: 12) {
                IconTile(name: row.icon.isEmpty ? "circle-dashed" : row.icon, size: 36, tint: row.tint)
                Text(row.name).foregroundStyle(Tokens.text).lineLimit(1)
                Spacer(minLength: 8)
                Group {
                    if row.of == nil {
                        Text(money(row.activity)).foregroundStyle(Tokens.text)
                    } else {
                        let short = row.available.hasPrefix("-")
                        let left = withCurrency(money(short ? String(row.available.dropFirst()) : row.available), books.currency)
                        Text(left + (short ? " over" : " left")).foregroundStyle(short ? Tokens.negative : Tokens.text)
                    }
                }
                .font(.figure(15, weight: .semibold))
                .lineLimit(1)
                .minimumScaleFactor(0.7)
                .layoutPriority(1)
            }
            if let of = row.of {
                HStack(spacing: 12) {
                    BudgetBar(percent: row.percent, over: row.over)
                    Text(money(row.activity) + " of " + money(of))
                        .font(.figure(13))
                        .foregroundStyle(Tokens.muted)
                        .lineLimit(1)
                        .fixedSize()
                }
                .padding(.leading, 48)
            }
        }
    }
}
