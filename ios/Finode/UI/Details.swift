import SwiftUI

/// An account's or a category's entry: green with a + when money came in, − when it went out. It sits in a day card
/// (`dayCardRow`, at the call), led by the bare icon (2026-12-13).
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
    // A new entry started from this one: "repeat" (the same again) or "related" (a refund of a purchase).
    @State private var starting: Starting?
    @State private var problem: String?
    @State private var splitting: SplitWhat?

    private struct Starting: Identifiable { let id: String }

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
                    if let shared = d.sharedWith {
                        Text(stillOwed(shared, money: money)).font(.footnote).foregroundStyle(Tokens.muted)
                    }
                }
                .pageBlock()
                HStack {
                    Button("Repeat", systemImage: "repeat") { starting = Starting(id: "repeat") }
                    Button("Related", systemImage: "link") { starting = Starting(id: "related") }
                }
                .buttonStyle(.glass)
                .pageBlock()
                Section {
                    ForEach(Array(d.fromLines.enumerated()), id: \.offset) { _, line in
                        ListRow(icon: nil, title: line.name, line: posts(line), figure: formatMoney(line.amount, books.grouping)).pageRow()
                    }
                } header: { SectionHeading(text: d.fromLabel) }
                Section {
                    ForEach(Array(d.toLines.enumerated()), id: \.offset) { _, line in
                        ListRow(icon: nil, title: line.name, line: posts(line), figure: formatMoney(line.amount, books.grouping)).pageRow()
                    }
                } header: { SectionHeading(text: d.toLabel) }
                if let shared = d.sharedWith { splitWith(shared) }
                EntryParts(details: d, books: books) { splitting = $0 }
                if d.sharedWith == nil, let names = d.withNames, !names.isEmpty {
                    Text("With " + names.joined(separator: ", ")).foregroundStyle(Tokens.muted).pageBlock()
                }
                if d.sharedWith == nil, let p = d.person {
                    NavigationLink(value: Page.person(p.id)) { Text("Open \(p.name)'s page") }.pageRow()
                }
                if let r = d.relatedTo {
                    Section { relatedRow(r).dayCardRow(first: true, last: true) } header: { SectionHeading(text: "Related to") }
                }
                if let related = d.related, !related.isEmpty {
                    Section {
                        ForEach(Array(related.enumerated()), id: \.element.id) { i, r in
                            relatedRow(r).dayCardRow(first: i == 0, last: i == related.count - 1)
                        }
                    } header: { SectionHeading(text: "Related entries") }
                }
                if let note = d.comment, !note.isEmpty {
                    Section { Text(note).pageRow() } header: { SectionHeading(text: "Note") }
                }
                if !d.tags.isEmpty {
                    Section { Text(d.tags.joined(separator: " · ")).pageRow() } header: { SectionHeading(text: "Tags") }
                }
                let more: [String] = moreLines(d)
                if !more.isEmpty {
                    Section {
                        ForEach(more, id: \.self) { Text($0).font(.subheadline).foregroundStyle(Tokens.muted).pageRow() }
                    } header: { SectionHeading(text: "More") }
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
            .sheet(item: $splitting) { what in
                SplitSheet(api: api, books: books, what: what, details: d, done: changed)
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
        .sheet(item: $starting) { what in
            AddScreen(api: api, books: books, ask: [what.id: id]) {
                starting = nil
                changed()
            }
        }
    }

    private func money(_ amount: String) -> String { withCurrency(formatMoney(amount, books.grouping), books.currency) }

    /// Who a bill was shared with: each person's share, and whether it has been paid back. A row opens their page.
    private func splitWith(_ shared: SharedWith) -> some View {
        Section {
            ForEach(Array(shared.people.enumerated()), id: \.element.id) { i, p in
                NavigationLink(value: Page.person(p.contactId)) {
                    ListRow(icon: "user", title: p.name, line: standing(p, today: books.today, money: money), figure: money(p.share))
                }
                .listCardRow(i, of: shared.people.count)
            }
        } header: { SectionHeading(text: "Split with") }
    }

    /// Who added or changed it, and where it came from.
    private func moreLines(_ d: TransactionDetails) -> [String] {
        var out: [String] = []
        if let who = d.addedBy { out.append("Added by \(who)") }
        if let who = d.changedBy { out.append("Changed by \(who)") }
        if let source = d.source { out.append("From \(source)") }
        return out
    }

    private func posts(_ line: DetailLine) -> String? { line.postedOn.map { "Posts " + shortDate($0, today: books.today) } }

    private func relatedRow(_ r: DetailRow) -> some View {
        NavigationLink(value: Page.entry(r.id)) {
            ListRow(icon: r.icon.isEmpty ? nil : r.icon, title: r.title, line: shortDate(r.date, today: books.today),
                    figure: signedMoney(r.amount, books.grouping, books.currency, sign(ofKind: r.kind)), bare: true)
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
    @State private var problem: String?

    var body: some View {
        Loaded(key: "\(id)-\(changes)-\(reread)-\(month ?? "")", load: { try await api.category(id, month: month) }) { (v: CategoryView) in
            let thisMonth = String(books.today.prefix(7))
            List {
                if let closedOn = v.closedOn {
                    VStack(alignment: .leading, spacing: 6) {
                        Text("Closed on \(shortDate(closedOn, today: books.today)): nothing new can be labelled with it.")
                            .font(.subheadline).foregroundStyle(Tokens.muted)
                        if let problem { Text(problem).foregroundStyle(Tokens.danger) }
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
                    .pageBlock()
                }
                // A category is what money went on or came in as: no month ahead (envelopes hold the budget).
                MonthButton(month: v.month, thisMonth: thisMonth, max: thisMonth) { month = $0 }
                    .frame(maxWidth: .infinity, alignment: .trailing)
                    .pageBlock()
                HeroCard {
                    if let b = v.budget {
                        Text("Left in \(monthName(v.month))").font(.subheadline).foregroundStyle(Tokens.muted)
                        let negative = b.available.hasPrefix("-")
                        HeroFigure(text: signedMoney(b.available, books.grouping, books.currency, negative ? .outgoing : .none),
                                   color: negative ? Tokens.negative : Tokens.text)
                        if b.of != nil { BudgetBar(percent: b.percent, over: b.over) }
                        Text(formatMoney(b.activity, books.grouping) + (b.of.map { " spent of " + formatMoney($0, books.grouping) } ?? " spent"))
                            .font(.footnote).foregroundStyle(Tokens.muted)
                    } else {
                        Text((v.kind == "income" ? "Earned in " : "Spent in ") + monthName(v.month)).font(.subheadline).foregroundStyle(Tokens.muted)
                        HeroFigure(text: withCurrency(formatMoney(v.total, books.grouping), books.currency))
                    }
                }
                .pageBlock()
                SectionHeading(text: "\(v.entries.count) \(v.entries.count == 1 ? "entry" : "entries")").pageBlock()
                ForEach(byDay(v.entries, date: \.date), id: \.day) { day in
                    Section {
                        ForEach(Array(day.rows.enumerated()), id: \.element.id) { i, r in
                            RegisterRowView(row: r, books: books)
                                .dayCardRow(first: i == 0, last: i == day.rows.count - 1)
                        }
                    } header: {
                        DayHeader(date: day.day, books: books)
                    }
                }
            }
            .pageList()
            .navigationTitle(v.name)
            .navigationSubtitle((v.kind == "income" ? "Income category" : "Expense category") + (v.closedOn != nil ? " · closed" : ""))
        }
        .navigationBarTitleDisplayMode(.large)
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
            List {
                SectionHeading(text: "Needs you").pageBlock()
                if todo.cardBills.isEmpty {
                    Text("Nothing needs you.").foregroundStyle(Tokens.muted).pageBlock()
                }
                ForEach(Array(todo.cardBills.enumerated()), id: \.element.id) { i, b in
                    NavigationLink(value: Page.account(b.accountId)) {
                        ListRow(icon: "liabilities.cards", title: "Pay the \(b.name) bill",
                                line: b.daysToDue < 0 ? "Overdue" : "Due " + shortDate(b.dueDate, today: books.today),
                                figure: withCurrency(formatMoney(b.bill, books.grouping), books.currency),
                                figureColor: b.daysToDue < 0 ? Tokens.negative : Tokens.text)
                    }
                    .listCardRow(i, of: todo.cardBills.count)
                }
                SectionHeading(text: "Coming up this month").pageBlock()
                if coming.days.isEmpty { Text("Nothing else this month.").foregroundStyle(Tokens.muted).pageBlock() }
                ForEach(coming.days) { day in
                    Section {
                        ForEach(Array(day.rows.enumerated()), id: \.offset) { i, r in
                            ListRow(icon: r.icon.isEmpty ? nil : r.icon, title: r.title,
                                    line: r.line.map { $0.joint + $0.text }.joined(),
                                    figure: signedMoney(r.amount, books.grouping, books.currency, sign(ofKind: r.kind)),
                                    figureColor: r.kind == "income" ? Tokens.positive : Tokens.text,
                                    tint: r.tint, bare: true)
                                .dayCardRow(first: i == 0, last: i == day.rows.count - 1)
                        }
                    } header: {
                        DayHeader(date: day.date, books: books)
                    }
                }
            }
            .pageList()
        }
        .navigationTitle("To-do")
        .navigationBarTitleDisplayMode(.large)
    }
}

/// Home's way to People: who owes what.
struct PeopleLink: View {
    let view: PeopleView
    let books: Books

    var body: some View {
        let line = view.label + " " + withCurrency(formatMoney(view.difference, books.grouping), books.currency)
        NavigationLink(value: Page.people) {
            ListRow(icon: "user", title: "People", line: line)
                .padding(.horizontal, 14)
                .background(Tokens.surface, in: RoundedRectangle(cornerRadius: 22, style: .continuous))
        }
        .buttonStyle(.plain)
    }
}
