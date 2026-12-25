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

// MARK: - Entry

/// One entry: everything about it on one card (`SlipCard`), Edit and a menu with the rest above it; Delete asks first.
struct EntryScreen: View {
    let api: Api
    let books: Books
    let id: String
    let changes: Int
    let changed: () -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var asking = false
    @State private var editing = false
    // A new entry started from this one: "repeat" (the same again) or "related" (a refund of a purchase).
    @State private var starting: Starting?
    @State private var problem: String?
    @State private var splitting: SplitWhat?

    private struct Starting: Identifiable { let id: String }

    var body: some View {
        Loaded(key: "\(id)-\(changes)", gone: "transaction", load: { try await api.entrySeen(id) }) { (read: (seen: String?, details: TransactionDetails)) in
            let d = read.details
            // A scroll view, not a list: the card's rows each lead somewhere of their own.
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    SlipCard(details: d, books: books) { splitting = $0 }
                    if let problem { Text(problem).foregroundStyle(Tokens.danger).padding(.horizontal, 4) }
                }
                .padding(.horizontal, 20)
                .padding(.top, titleGap)
                .padding(.bottom, 4)
            }
            .background(Tokens.bg)
            .contentMargins(.bottom, 32, for: .scrollContent)
            .toolbar {
                // What was done with a person is changed and reversed from their page; only the bill itself is edited here.
                if let p = d.person, d.loanLike != true {
                    ToolbarItem(placement: .topBarTrailing) {
                        NavigationLink("Open \(p.name)", value: Page.person(p.id))
                    }
                } else {
                    ToolbarItem(placement: .topBarTrailing) {
                        Button("Edit") { editing = true }
                    }
                    if d.person == nil {
                        ToolbarSpacer(.fixed, placement: .topBarTrailing)
                        ToolbarItem(placement: .topBarTrailing) {
                            Menu {
                                Button("Repeat", systemImage: "repeat") { starting = Starting(id: "repeat") }
                                Button("Related", systemImage: "link") { starting = Starting(id: "related") }
                                Button("Delete", systemImage: "trash", role: .destructive) { asking = true }
                            } label: {
                                Image(systemName: "ellipsis")
                            }
                            .accessibilityLabel("More")
                        }
                    }
                }
            }
            .alert("Delete this entry?", isPresented: $asking) {
                Button("Delete", role: .destructive) { delete(read.seen) }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text("\(d.row.title), \(signedMoney(d.row.amount, books.grouping, books.currency, sign(ofKind: d.row.kind))) on \(shortDate(d.row.date, today: books.today)), is deleted for good. This can't be undone.")
            }
            .sheet(item: $splitting) { what in
                SplitSheet(api: api, books: books, what: what, details: d, seen: read.seen, done: changed)
            }
        }
        .navigationBarTitleDisplayMode(.inline)
        .sheet(isPresented: $editing) {
            AddScreen(api: api, books: books, editId: id) {
                editing = false
                changed()
            }
        }
        .sheet(item: $starting) { what in
            AddScreen(api: api, books: books, ask: [what.id: id]) {
                starting = nil
                changed()
            }
        }
    }

    private func delete(_ seen: String?) {
        Task {
            do {
                try await api.deleteEntry(id, seen: seen)
                changed()
                dismiss()
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}

// MARK: - Category

/// A category this month: what is left of its budget as the hero (or what it took in), then its entries.
struct CategoryScreen: View {
    let api: Api
    let books: Books
    let id: String
    let changes: Int
    let changed: () -> Void
    @State private var month: String?
    @State private var reread = 0
    @State private var editing = false
    @State private var asking = false
    @State private var problem: String?
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        Loaded(key: "\(id)-\(changes)-\(reread)-\(month ?? "")", gone: "category", load: { try await api.category(id, month: month) }) { (v: CategoryView) in
            let thisMonth = String(books.today.prefix(7))
            List {
                if let closedOn = v.closedOn {
                    VStack(alignment: .leading, spacing: 8) {
                        Text("Closed on \(shortDate(closedOn, today: books.today)): nothing new can be labelled with it.")
                            .font(.subheadline).foregroundStyle(Tokens.muted)
                        Button("Restore category") {
                            Task {
                                do {
                                    try await api.reopenCategory(v.id)
                                    reread += 1
                                    changed()
                                } catch {
                                    problem = error.localizedDescription
                                }
                            }
                        }
                    }
                }
                HeroCard(notes: ["\(v.entries.count) \(v.entries.count == 1 ? "entry" : "entries")"]) {
                    // Its month leads the card, as on an account's page. A category is what money went on or came in as:
                    // no month ahead (envelopes hold the budget).
                    MonthButton(month: v.month, thisMonth: thisMonth, max: thisMonth) { month = $0 }
                    if let b = v.budget {
                        Text("Left in \(monthName(v.month))").font(.subheadline).foregroundStyle(Tokens.muted)
                        let negative = b.available.hasPrefix("-")
                        HeroFigure(text: signedMoney(b.available, books.grouping, books.currency, negative ? .outgoing : .none),
                                   color: negative ? Tokens.negative : Tokens.text)
                        if b.of != nil { BudgetBar(percent: b.percent, over: b.over) }
                        Text(formatMoney(b.activity, books.grouping) + (b.of.map { " spent of " + formatMoney($0, books.grouping) } ?? " spent"))
                            .font(.footnote).foregroundStyle(Tokens.muted)
                    } else {
                        HStack(spacing: 10) {
                            IconTile(name: v.icon, size: 32, tint: v.tint)
                            Text((v.kind == "income" ? "Earned in " : "Spent in ") + monthName(v.month)).font(.subheadline).foregroundStyle(Tokens.muted)
                        }
                        HeroFigure(text: withCurrency(formatMoney(v.total, books.grouping), books.currency))
                    }
                }
                if v.entries.isEmpty { Text("Nothing in \(monthLabel(v.month, thisMonth: thisMonth)).").foregroundStyle(Tokens.muted) }
                ForEach(byDay(v.entries, date: \.date), id: \.day) { day in
                    Section {
                        ForEach(day.rows) { RegisterRowView(row: $0, books: books) }
                    } header: {
                        DayHeader(date: day.day, books: books)
                    }
                }
            }
            .pageList()
            .navigationTitle(v.name)
            .navigationSubtitle((v.kind == "income" ? "Income category" : "Expense category") + (v.closedOn != nil ? " · closed" : ""))
            // A category is changed and deleted here and nowhere else (the owner's choice, 2026-12-24). The built-in
            // Uncategorised has no menu.
            .toolbar {
                if !v.builtIn {
                    ToolbarItem(placement: .topBarTrailing) {
                        Menu {
                            Button("Edit category", systemImage: "pencil") { editing = true }
                            if v.canDelete {
                                Button("Delete category", systemImage: "trash", role: .destructive) { asking = true }
                            }
                        } label: {
                            Image(systemName: "ellipsis")
                        }
                        .accessibilityLabel("More")
                    }
                }
            }
            .sheet(isPresented: $editing) {
                CategoryFormSheet(api: api, tab: v.kind, categoryId: v.id) { reread += 1; changed() }
            }
            .alert("Delete \(v.name)?", isPresented: $asking) {
                Button("Delete", role: .destructive) {
                    Task {
                        do {
                            _ = try await api.deleteCategory(v.id)
                            changed()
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
        .bigTitle()
        .alert("Couldn't change this category", isPresented: Binding(get: { problem != nil }, set: { if !$0 { problem = nil } })) {
            Button("OK", role: .cancel) {}
        } message: {
            Text(problem ?? "")
        }
    }
}

// MARK: - People

// MARK: - To-do and Coming up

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
