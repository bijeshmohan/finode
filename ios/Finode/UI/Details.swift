import SwiftUI

/// An account's or a category's entry: green with a + when money came in, − when it went out.
private struct RegisterRowView: View {
    let row: RegisterRow
    let books: Books
    var showBalance = false

    var body: some View {
        let s: Sign = row.inflow ? .incoming : (row.outflow ? .outgoing : .none)
        NavigationLink(value: Page.entry(row.id)) {
            ListRow(icon: row.icon.flatMap { $0.isEmpty ? nil : $0 }, title: row.title,
                    line: [shortDate(row.date, today: books.today), row.sub].filter { !$0.isEmpty }.joined(separator: " · "),
                    figure: signedMoney(row.amount, books.grouping, books.currency, s),
                    figureColor: s == .incoming ? Tokens.positive : Tokens.text,
                    subFigure: showBalance ? row.balance.map { formatMoney($0, books.grouping) } : nil)
        }
        .pageRow()
    }
}

// MARK: - Entry

/// One entry: its figure as the hero, where the money came from and went, the note and tags; Delete asks first.
struct EntryScreen: View {
    let api: Api
    let books: Books
    let id: String
    let changes: Int
    let changed: () -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var asking = false
    @State private var editing = false
    @State private var problem: String?

    var body: some View {
        Loaded(key: "\(id)-\(changes)", load: { try await api.entry(id) }) { (d: TransactionDetails) in
            List {
                HeroCard {
                    HStack(spacing: 12) {
                        IconTile(name: d.row.icon.isEmpty ? "circle-dashed" : d.row.icon, size: 48)
                        Text(d.row.title).font(.title3.weight(.semibold)).foregroundStyle(Tokens.text)
                    }
                    HeroFigure(text: signedMoney(d.row.amount, books.grouping, books.currency, sign(ofKind: d.row.kind)),
                               color: d.row.kind == "income" ? Tokens.positive : Tokens.text)
                    Text(friendlyDate(d.row.date, today: books.today)).font(.footnote).foregroundStyle(Tokens.muted)
                }
                .pageBlock()
                Section {
                    ForEach(Array(d.fromLines.enumerated()), id: \.offset) { _, line in
                        ListRow(icon: nil, title: line.name, figure: formatMoney(line.amount, books.grouping)).pageRow()
                    }
                } header: { SectionHeading(text: d.fromLabel) }
                Section {
                    ForEach(Array(d.toLines.enumerated()), id: \.offset) { _, line in
                        ListRow(icon: nil, title: line.name, figure: formatMoney(line.amount, books.grouping)).pageRow()
                    }
                } header: { SectionHeading(text: d.toLabel) }
                if let note = d.comment, !note.isEmpty {
                    Section { Text(note).pageRow() } header: { SectionHeading(text: "Note") }
                }
                if !d.tags.isEmpty {
                    Section { Text(d.tags.joined(separator: " · ")).pageRow() } header: { SectionHeading(text: "Tags") }
                }
                if let problem { Text(problem).foregroundStyle(Tokens.danger).pageBlock() }
                Button("Delete entry", role: .destructive) { asking = true }
                    .buttonStyle(.glass)
                    .controlSize(.large)
                    .frame(maxWidth: .infinity)
                    .pageBlock()
            }
            .pageList()
            .alert("Delete this entry?", isPresented: $asking) {
                Button("Delete", role: .destructive) { delete() }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text("\(d.row.title), \(signedMoney(d.row.amount, books.grouping, books.currency, sign(ofKind: d.row.kind))) on \(shortDate(d.row.date, today: books.today)), is deleted for good. This can't be undone.")
            }
        }
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button("Edit") { editing = true }
            }
        }
        .sheet(isPresented: $editing) {
            AddScreen(api: api, books: books, editId: id) {
                editing = false
                changed()
            }
        }
    }

    private func delete() {
        Task {
            do {
                try await api.deleteEntry(id)
                changed()
                dismiss()
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}

// MARK: - Account

/// An account: its balance (or a card's bill) as the hero, then its entries newest first with the running balance.
struct AccountScreen: View {
    let api: Api
    let books: Books
    let id: String
    let changes: Int
    @State private var extra: [RegisterRow] = []
    @State private var next: Int?

    var body: some View {
        Loaded(key: "\(id)-\(changes)", load: { try await api.account(id) }) { (v: AccountView) in
            List {
                HeroCard {
                    if let bill = v.bill {
                        HStack {
                            Text("Bill to pay").font(.subheadline).foregroundStyle(Tokens.muted)
                            Spacer()
                            Pill(text: "Due " + shortDate(bill.dueDate, today: books.today))
                        }
                        HeroFigure(text: withCurrency(formatMoney(bill.bill, books.grouping), books.currency))
                        Text("Statement of \(shortDate(bill.statementDate, today: books.today)). Owed in all \(signedMoney(bill.owedTotal, books.grouping, books.currency, owedSign(bill.owedTotal, owed: true))).")
                            .font(.footnote).foregroundStyle(Tokens.muted)
                    } else {
                        Text("Balance today").font(.subheadline).foregroundStyle(Tokens.muted)
                        HeroFigure(text: signedMoney(v.balance, books.grouping, books.currency, sign(of: v.balance)))
                    }
                }
                .pageBlock()
                SectionHeading(text: "Entries").pageBlock()
                if v.entries.isEmpty { Text("No entries yet.").foregroundStyle(Tokens.muted).pageBlock() }
                ForEach(v.entries + extra) { RegisterRowView(row: $0, books: books, showBalance: true) }
                if let offset = next ?? (v.hasMore ? v.nextOffset : nil) {
                    Button("Show more") {
                        Task {
                            if let page = try? await api.account(id, offset: offset) {
                                extra += page.entries
                                next = page.hasMore ? page.nextOffset : -1
                            }
                        }
                    }
                    .opacity(offset < 0 ? 0 : 1)
                    .frame(maxWidth: .infinity)
                    .pageBlock()
                }
            }
            .pageList()
            .navigationTitle(v.name)
            .navigationSubtitle(v.sub)
        }
        .navigationBarTitleDisplayMode(.large)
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
    @State private var assigning = false
    @State private var moving = false

    var body: some View {
        Loaded(key: "\(id)-\(changes)", load: { try await api.category(id) }) { (v: CategoryView) in
            List {
                HeroCard {
                    if let b = v.budget {
                        Text("Left in \(v.name)").font(.subheadline).foregroundStyle(Tokens.muted)
                        let negative = b.available.hasPrefix("-")
                        HeroFigure(text: signedMoney(b.available, books.grouping, books.currency, negative ? .outgoing : .none),
                                   color: negative ? Tokens.negative : Tokens.text)
                        if b.of != nil { BudgetBar(percent: b.percent, over: b.over) }
                        Text(formatMoney(b.activity, books.grouping) + (b.of.map { " spent of " + formatMoney($0, books.grouping) } ?? " spent"))
                            .font(.footnote).foregroundStyle(Tokens.muted)
                    } else {
                        Text(v.kind == "income" ? "Earned this month" : "Spent this month").font(.subheadline).foregroundStyle(Tokens.muted)
                        HeroFigure(text: withCurrency(formatMoney(v.total, books.grouping), books.currency))
                    }
                }
                .pageBlock()
                if v.budget != nil {
                    HStack(spacing: 10) {
                        Button { assigning = true } label: { Text("Assign").frame(maxWidth: .infinity) }
                            .buttonStyle(.glassProminent)
                        Button { moving = true } label: { Text("Move money").frame(maxWidth: .infinity) }
                            .buttonStyle(.glass)
                    }
                    .controlSize(.large)
                    .pageBlock()
                }
                SectionHeading(text: "\(v.entries.count) \(v.entries.count == 1 ? "entry" : "entries")").pageBlock()
                ForEach(v.entries) { RegisterRowView(row: $0, books: books) }
            }
            .pageList()
            .navigationTitle(v.name)
            .navigationSubtitle((v.kind == "income" ? "Earning · " : "Spending · ") + monthName(v.month))
            .sheet(isPresented: $assigning) { AssignSheet(api: api, books: books, category: v, done: changed) }
            .sheet(isPresented: $moving) { MoveSheet(api: api, books: books, category: v, done: changed) }
        }
        .navigationBarTitleDisplayMode(.large)
    }
}

// MARK: - People

private func owesLine(_ net: String, _ name: String? = nil) -> String {
    switch sign(of: net) {
    case .incoming: return name.map { "\($0) owes you" } ?? "Owes you"
    case .outgoing: return name.map { "You owe \($0)" } ?? "You owe"
    case .none: return "Settled up"
    }
}

private func unsigned(_ value: String, _ books: Books) -> String {
    withCurrency(formatMoney(value, books.grouping).replacingOccurrences(of: minus, with: ""), books.currency)
}

/// People: what everyone owes and is owed, then each person.
struct PeopleScreen: View {
    let api: Api
    let books: Books
    let changes: Int

    var body: some View {
        Loaded(key: "\(changes)", load: { try await api.people() }) { (v: PeopleView) in
            List {
                HeroCard {
                    Text(v.label).font(.subheadline).foregroundStyle(Tokens.muted)
                    HeroFigure(text: withCurrency(formatMoney(v.difference, books.grouping), books.currency))
                    if v.waiting > 0 {
                        Text("\(v.waiting) \(v.waiting == 1 ? "bill" : "bills") from linked people to accept. Open the person to answer.")
                            .font(.footnote).foregroundStyle(Tokens.muted)
                    }
                }
                .pageBlock()
                SectionHeading(text: "People").pageBlock()
                if v.rows.isEmpty { Text("No one yet.").foregroundStyle(Tokens.muted).pageBlock() }
                ForEach(v.rows) { p in
                    NavigationLink(value: Page.person(p.id)) {
                        ListRow(icon: "user", title: p.name,
                                line: [owesLine(p.net), p.sub].filter { !$0.isEmpty }.joined(separator: " · "),
                                figure: unsigned(p.net, books))
                    }
                    .pageRow()
                }
            }
            .pageList()
        }
        .navigationTitle("People")
        .navigationBarTitleDisplayMode(.large)
    }
}

/// A person: who owes whom as the hero, bills waiting, then what was done together.
struct PersonScreen: View {
    let api: Api
    let books: Books
    let id: String
    let changes: Int
    let changed: () -> Void
    @State private var settling = false
    @State private var accepting: Proposal?

    var body: some View {
        Loaded(key: "\(id)-\(changes)", load: { try await api.person(id) }) { (v: PersonView) in
            List {
                HeroCard {
                    Text(owesLine(v.net, v.name)).font(.subheadline).foregroundStyle(Tokens.muted)
                    HeroFigure(text: unsigned(v.net, books))
                    if v.link?.state == "linked" {
                        Label("Linked · \(v.name) uses finode", systemImage: "link").font(.footnote).foregroundStyle(Tokens.muted)
                    }
                }
                .pageBlock()
                if sign(of: v.net) != .none {
                    Button { settling = true } label: { Text("Settle up").frame(maxWidth: .infinity) }
                        .buttonStyle(.glassProminent)
                        .controlSize(.large)
                        .pageBlock()
                }
                if !v.waiting.isEmpty {
                    SectionHeading(text: "Bills to accept").pageBlock()
                    ForEach(v.waiting) { p in
                        Button { accepting = p } label: {
                            ListRow(icon: "user", title: p.description, line: "Your share · tap to accept",
                                    figure: withCurrency(formatMoney(p.share, books.grouping), books.currency))
                        }
                        .buttonStyle(.plain)
                        .pageRow()
                    }
                }
                SectionHeading(text: "Together").pageBlock()
                if v.activity.isEmpty { Text("Nothing yet.").foregroundStyle(Tokens.muted).pageBlock() }
                ForEach(v.activity) { a in
                    NavigationLink(value: Page.entry(a.transactionId)) {
                        ListRow(icon: nil, title: a.title,
                                line: [shortDate(a.date, today: books.today), a.sub ?? ""].filter { !$0.isEmpty }.joined(separator: " · "),
                                figure: withCurrency(formatMoney(a.amount, books.grouping), books.currency),
                                figureColor: a.income ? Tokens.positive : Tokens.text)
                    }
                    .pageRow()
                }
            }
            .pageList()
            .navigationTitle(v.name)
            .sheet(isPresented: $settling) { SettleUpSheet(api: api, books: books, person: v, done: changed) }
            .sheet(item: $accepting) { p in AcceptBillSheet(api: api, books: books, proposal: p, done: changed) }
        }
        .navigationBarTitleDisplayMode(.large)
    }
}

// MARK: - To-do and Coming up

/// The to-do bell: card bills due and rules that failed, then what is coming up to the end of the month.
struct TodoScreen: View {
    let api: Api
    let books: Books
    let changes: Int

    var body: some View {
        Loaded(key: "\(changes)", load: { (try await api.todo(), try await api.comingUp()) }) { (pair: (TodoView, ComingUpView)) in
            let (todo, coming) = pair
            List {
                SectionHeading(text: "Needs you").pageBlock()
                if todo.cardBills.isEmpty && todo.failingRules.isEmpty {
                    Text("Nothing needs you.").foregroundStyle(Tokens.muted).pageBlock()
                }
                ForEach(todo.cardBills) { b in
                    NavigationLink(value: Page.account(b.accountId)) {
                        ListRow(icon: "liabilities.cards", title: "Pay the \(b.name) bill",
                                line: b.daysToDue < 0 ? "Overdue" : "Due " + shortDate(b.dueDate, today: books.today),
                                figure: withCurrency(formatMoney(b.bill, books.grouping), books.currency),
                                figureColor: b.daysToDue < 0 ? Tokens.negative : Tokens.text)
                    }
                    .pageRow()
                }
                ForEach(todo.failingRules) { r in ListRow(icon: nil, title: r.name, line: r.error).pageRow() }
                SectionHeading(text: "Coming up this month").pageBlock()
                if coming.days.isEmpty { Text("Nothing else this month.").foregroundStyle(Tokens.muted).pageBlock() }
                ForEach(coming.days) { day in
                    Section {
                        ForEach(Array(day.rows.enumerated()), id: \.offset) { _, r in
                            ListRow(icon: r.icon.isEmpty ? nil : r.icon, title: r.title,
                                    line: r.line.map { $0.joint + $0.text }.joined(),
                                    figure: signedMoney(r.amount, books.grouping, books.currency, sign(ofKind: r.kind)),
                                    figureColor: r.kind == "income" ? Tokens.positive : Tokens.text)
                                .pageRow()
                        }
                    } header: {
                        Text(friendlyDate(day.date, today: books.today)).font(.footnote.weight(.semibold)).foregroundStyle(Tokens.muted)
                    }
                }
            }
            .pageList()
        }
        .navigationTitle("To-do")
        .navigationBarTitleDisplayMode(.large)
    }
}

/// Home's way to People: who owes what, and bills waiting.
struct PeopleLink: View {
    let view: PeopleView
    let books: Books

    var body: some View {
        let line = (view.waiting > 0 ? ["\(view.waiting) \(view.waiting == 1 ? "bill" : "bills") to accept"] : [])
            + [view.label + " " + withCurrency(formatMoney(view.difference, books.grouping), books.currency)]
        NavigationLink(value: Page.people) {
            ListRow(icon: "user", title: "People", line: line.joined(separator: " · "))
                .padding(.horizontal, 14)
                .background(Tokens.surface, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
        }
        .buttonStyle(.plain)
    }
}
