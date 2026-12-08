import SwiftUI

/// Reads a view (again whenever `key` changes) and shows it; a spinner meanwhile, the error with Try again on failure.
struct Loaded<T, Content: View>: View {
    let key: String
    let load: () async throws -> T
    @ViewBuilder let content: (T) -> Content
    @State private var state: Load<T> = .loading
    @State private var attempt = 0

    var body: some View {
        Group {
            switch state {
            case .loading: ProgressView()
            case .failed(let message): LoadError(message: message) { attempt += 1 }
            case .loaded(let value): content(value)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Tokens.bg)
        .task(id: "\(key)-\(attempt)") {
            do {
                state = .loaded(try await load())
            } catch {
                state = .failed(error.localizedDescription)
            }
        }
    }
}

// MARK: - Budgets

/// Budgets: Ready to assign as the hero, then each category's spent of what there was, with its bar.
struct BudgetsScreen: View {
    let api: Api
    let books: Books
    let changes: Int

    var body: some View {
        Loaded(key: "\(changes)", load: { try await api.budget() }) { (v: BudgetView) in
            List {
                HeroCard {
                    HStack {
                        Text("Ready to assign").font(.subheadline).foregroundStyle(Tokens.muted)
                        Spacer()
                        Pill(text: monthName(v.month))
                    }
                    let negative = v.readyToAssign.hasPrefix("-")
                    HeroFigure(text: signedMoney(v.readyToAssign, books.grouping, books.currency, negative ? .outgoing : .none),
                               color: negative ? Tokens.negative : Tokens.text)
                    Text("Assign and move money on the web for now.").font(.footnote).foregroundStyle(Tokens.muted)
                }
                .pageBlock()
                SectionHeading(text: "What's left").pageBlock()
                if v.rows.isEmpty {
                    Text("No budget yet this month.").foregroundStyle(Tokens.muted).pageBlock()
                }
                ForEach(v.rows) { row in
                    NavigationLink(value: Page.category(row.categoryId)) {
                    VStack(spacing: 8) {
                        HStack(spacing: 12) {
                            IconTile(name: row.icon.isEmpty ? "circle-dashed" : row.icon, size: 36)
                            Text(row.name).foregroundStyle(Tokens.text).lineLimit(1)
                            Spacer(minLength: 8)
                            HStack(spacing: 0) {
                                Text(formatMoney(row.activity, books.grouping)).foregroundStyle(row.over ? Tokens.negative : Tokens.text)
                                if let of = row.of { Text(" / " + formatMoney(of, books.grouping)).foregroundStyle(Tokens.muted) }
                            }
                            .font(.figure(15))
                        }
                        if row.of != nil { BudgetBar(percent: row.percent, over: row.over) }
                    }
                    }
                    .padding(.vertical, 8)
                    .pageRow()
                    .listRowSeparator(.hidden)
                }
            }
            .pageList()
        }
        .navigationTitle("Budgets")
        .navigationBarTitleDisplayMode(.large)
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

    var body: some View {
        Loaded(key: "\(changes)", load: { try await api.accounts() }) { (v: AccountsView) in
            List {
                HeroCard {
                    Text("Net worth").font(.subheadline).foregroundStyle(Tokens.muted)
                    // The sign is small and grey with the currency (the owner's choice, 2026-12-07).
                    HStack(alignment: .lastTextBaseline, spacing: 0) {
                        let symbol = withCurrency("", books.currency)
                        Text(sign(of: v.netWorth).rawValue + (symbol.hasPrefix(" ") ? "" : symbol))
                            .font(.figure(22)).foregroundStyle(Tokens.muted)
                        Text(formatMoney(v.netWorth, books.grouping).replacingOccurrences(of: minus, with: ""))
                            .font(.figure(36)).foregroundStyle(Tokens.text).lineLimit(1).minimumScaleFactor(0.6)
                    }
                    Text(summary(v)).font(.footnote).foregroundStyle(Tokens.muted)
                }
                .pageBlock()
                ForEach(v.kinds.filter { !$0.allClosed }) { kind in
                    let outside = kind.type == "assets.investment" || kind.type == "liabilities.loan"
                    HStack(alignment: .firstTextBaseline) {
                        SectionHeading(text: kind.name + (outside ? " · outside the budget" : ""))
                        Spacer()
                        Text(signedMoney(kind.total, books.grouping, books.currency, owedSign(kind.total, owed: kind.owed)))
                            .font(.figure(13)).foregroundStyle(Tokens.muted)
                    }
                    .pageBlock()
                    ForEach(kind.cards.filter { !$0.closed }) { card in
                        NavigationLink(value: Page.account(card.id)) {
                            ListRow(icon: card.icon, title: card.name, line: note(card),
                                    figure: signedMoney(card.balance, books.grouping, books.currency, owedSign(card.balance, owed: card.owed)))
                        }
                        .pageRow()
                    }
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
        case "empty": return "No entries yet"
        default: return "No entry since \(on)"
        }
    }
}

// MARK: - Categories

/// Categories: spending and earning, each a plain list by name.
struct CategoriesScreen: View {
    let api: Api
    let changes: Int
    let changed: () -> Void
    @State private var tab = "expense"
    @State private var adding = false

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
                ForEach(v.rows) { c in
                    NavigationLink(value: Page.category(c.id)) {
                        ListRow(icon: c.icon.isEmpty ? nil : c.icon, title: c.name, line: c.details)
                    }
                    .pageRow()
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
    }
}

// MARK: - Settings

/// Settings: who is signed in, and signing out. The rest of the settings are on the web for now.
struct SettingsScreen: View {
    let api: Api
    let books: Books
    let who: Who
    @AppStorage("appLock") private var lockOn = false

    var body: some View {
        List {
            Section("You") {
                LabeledContent("Signed in as", value: who.email ?? "")
                LabeledContent("Currency", value: books.currency ?? "")
            }
            Section {
                NavigationLink(value: Page.recurring) { Label("Recurring", systemImage: "repeat") }
            } footer: {
                Text("Entries that repeat on a schedule: skip, pause or delete them.")
            }
            if AppLock.available {
                Section {
                    Toggle("Lock finode", isOn: $lockOn)
                } footer: {
                    Text("Ask for \(AppLock.method) when finode opens, and when you come back after a minute away.")
                }
            }
            Section {
                Text("Your other settings, import, export and backup are in finode on the web.")
                    .font(.footnote).foregroundStyle(Tokens.muted)
                    .listRowBackground(Color.clear)
            }
            Section {
                Button("Sign out", role: .destructive) { Task { await api.signOut() } }
                    .frame(maxWidth: .infinity)
            }
        }
        .listStyle(.insetGrouped)
        .scrollContentBackground(.hidden)
        .background(Tokens.bg)
        .navigationTitle("Settings")
        .navigationBarTitleDisplayMode(.large)
    }
}
