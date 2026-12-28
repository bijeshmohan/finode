import SwiftUI

/// One month's entries, newest first, under a heading per day; the rest loads as it scrolls. As on the web: the
/// Filter sheet (account, category, merchant, tag) with what is set shown at the top, the count of what matched and
/// what it came to, and what is dated ahead in one card at the top of the current month. With a `tag` it is that tag's own
/// page: the month, then a menu that filters, renames (or merges) and deletes it (the owner's ask, 2026-12-25).
struct TransactionsScreen: View {
    let api: Api
    let books: Books
    let changes: Int
    /// Only the entries carrying this tag (from the Tags page).
    var tag: String? = nil
    var changed: () -> Void = {}
    /// The tag's name once it is renamed here.
    @State private var renamed: String?
    @State private var renaming: String?
    @State private var deleting: String?
    @State private var problem: String?
    @Environment(\.dismiss) private var dismiss
    @State private var month = ""
    @State private var filter = ListFilter()
    @State private var started = false
    @State private var load: Load<TransactionsView> = .loading
    /// The month and filter `load` is of.
    @State private var loaded = ""
    /// How many entries scrolling has come to. The whole list is read again with every change to the books, never added
    /// to, as on an account's page.
    @State private var shown = 0
    @State private var moreFailed = false
    @State private var attempt = 0
    @State private var filtering = false
    @State private var choosingMonth = false
    /// Which months the bars show.
    @State private var barsFrom: Double?
    @State private var upcomingOpen = false
    @Environment(\.record) private var record

    private var thisMonth: String { String(books.today.prefix(7)) }

    private var called: String? { renamed ?? tag }

    var body: some View {
        Group {
            switch load {
            case .loading: Placeholder(hero: false, rows: 8)
            case .failed(let message): LoadError(message: message) { attempt += 1 }
            case .loaded(let view): list(view)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Tokens.bg)
        .navigationTitle(called ?? "Transactions")
        .navigationSubtitle(subtitle)
        .bigTitle()
        .toolbar {
            if called == nil {
                ToolbarItem(placement: .topBarTrailing) {
                    Button { filtering = true } label: {
                        Label(filter.count > 0 ? "Filter · \(filter.count)" : "Filter",
                              systemImage: filter.count > 0 ? "line.3.horizontal.decrease.circle.fill" : "line.3.horizontal.decrease.circle")
                    }
                }
                ToolbarSpacer(.fixed, placement: .topBarTrailing)
            }
            // The month alone, in its own glass button: it opens the month wheel.
            ToolbarItem(placement: .topBarTrailing) {
                Button { choosingMonth = true } label: {
                    MonthButtonLabel(text: monthLabel(current, thisMonth: thisMonth))
                }
                .accessibilityLabel("\(monthName(current)) \(current.prefix(4)), choose a month")
            }
            // A tag's bar is an account's, a category's and an envelope's: the month, then what can be done.
            if let called {
                ToolbarSpacer(.fixed, placement: .topBarTrailing)
                ToolbarItem(placement: .topBarTrailing) {
                    Menu {
                        Button("Filter", systemImage: "line.3.horizontal.decrease") { filtering = true }
                        Button("Rename or merge", systemImage: "pencil") { renaming = called }
                        Button("Delete tag", systemImage: "trash", role: .destructive) { deleting = called }
                    } label: {
                        Image(systemName: "ellipsis")
                    }
                    .accessibilityLabel("More")
                }
            }
        }
        .sheet(isPresented: $choosingMonth) {
            MonthSheet(month: current, thisMonth: thisMonth, max: thisMonth) { picked in
                choosingMonth = false
                if picked != current { (month, shown) = (picked == thisMonth ? "" : picked, 0) }
            }
        }
        .sheet(isPresented: $filtering) {
            FilterSheet(api: api, current: filter) { (filter, shown) = ($0, 0) }
        }
        .tagActions(api, renaming: $renaming, deleting: $deleting) { now in
            if let now {
                if filter.tag == called { filter.tag = now }
                renamed = now
                changed()
            } else {
                changed()
                dismiss()
            }
        } failed: { problem = $0 }
        .alert("Couldn't change this tag", isPresented: Binding(get: { problem != nil }, set: { if !$0 { problem = nil } })) {
            Button("OK", role: .cancel) {}
        } message: {
            Text(problem ?? "")
        }
        .onAppear {
            if !started { filter.tag = tag; started = true }
        }
        .task(id: "\(place)-\(shown)-\(changes)-\(attempt)-\(started)") {
            guard started else { return }
            // The phone's copy of this month at once; the placeholder only when it has none (2026-12-13).
            let read = { [api, current, filter, shown] in try await api.transactions(month: current, shown: shown, filter: filter) }
            let asked = place
            let copy = await savedCopy(read)
            // A read another has replaced says nothing: a list scrolled on meanwhile would shrink back.
            if Task.isCancelled { return }
            if let copy {
                (load, loaded) = (.loaded(copy), asked)
            } else if loaded != asked {
                (load, loaded) = (.loading, "")
            }
            do {
                let view = try await read()
                if Task.isCancelled { return }
                (load, loaded, moreFailed) = (.loaded(view), asked, false)
            } catch {
                if Task.isCancelled { return }
                if case .loaded(let view) = load {
                    moreFailed = view.rows.count < min(shown, view.total)
                    return
                }
                load = .failed(error.localizedDescription)
            }
        }
    }

    private var current: String { month.isEmpty ? thisMonth : month }
    private var place: String { "\(current)-\(filter.hashValue)" }

    private var subtitle: String {
        let name = monthName(current) + (current.prefix(4) == thisMonth.prefix(4) ? "" : " \(current.prefix(4))")
        guard case .loaded(let view) = load else { return name }
        let count = view.summary?.count ?? view.total
        var line = "\(name) · \(count) \(count == 1 ? "transaction" : "transactions")"
        if let s = view.summary, let total = s.total {
            line += " · \(withCurrency(formatMoney(total, books.grouping), books.currency)) \(s.word)"
        }
        return line
    }

    @ViewBuilder
    private func list(_ view: TransactionsView) -> some View {
        let rows = view.rows
        // In the middle of the page when it is all there is, else under what is there.
        let alone = rows.isEmpty && view.upcoming.isEmpty && view.applied.isEmpty
        let early = rows.count < view.total ? LoadsMore.early(rows) : nil
        let more = { shown = rows.count + ListPages.page }
        let bars = PeriodBar.months(view.months)
        List {
            if !bars.isEmpty {
                PeriodBars(bars: bars, selected: view.month, books: books, start: $barsFrom) { (month, shown) = ($0 == thisMonth ? "" : $0, 0) }
                    .onPaper()
            }
            ForEach(view.applied) { a in
                HStack {
                    Text("\(a.label): \(a.name)")
                    Spacer()
                    Button { clear(a.key) } label: { Image(systemName: "xmark.circle.fill") }
                        .buttonStyle(.borderless)
                        .accessibilityLabel("Clear \(a.label)")
                }
            }
            if !view.upcoming.isEmpty {
                Section {
                    DisclosureGroup(isExpanded: $upcomingOpen) {
                        ForEach(view.upcoming) { u in
                            NavigationLink(value: Page.entry(u.id)) {
                                ListRow(icon: u.icon.isEmpty ? nil : u.icon, title: u.title,
                                        line: shortDate(u.date, today: books.today) + " · " + u.line.map { $0.joint + $0.text }.joined(),
                                        figure: signedMoney(u.amount, books.grouping, books.currency, sign(ofKind: u.kind)),
                                        tint: u.tint, bare: true)
                            }
                        }
                    } label: {
                        Text("\(view.upcoming.count) upcoming" + (view.upcomingTotal.map { " · \(withCurrency(formatMoney($0, books.grouping), books.currency)) in all" } ?? ""))
                    }
                }
            }
            if rows.isEmpty && !alone { nothing(view).padding(.vertical, 40).onPaper() }
            let spent = Dictionary((view.days ?? []).map { ($0.date, $0.spent) }, uniquingKeysWith: { a, _ in a })
            ForEach(byDay(rows, date: \.date), id: \.day) { day in
                Section {
                    ForEach(day.rows) { r in
                        NavigationLink(value: Page.entry(r.id)) { EntryRowView(row: r, books: books) }
                            .onAppear { if r.id == early { more() } }
                    }
                } header: {
                    DayHeader(date: day.day, books: books, spent: spent[day.day])
                }
            }
            if rows.count < view.total {
                LoadsMore(failed: moreFailed, retry: { attempt += 1 }, more: more).id("more-\(rows.count)")
            }
        }
        .pageList()
        .whenEmpty(alone, under: bars.isEmpty ? 0 : barsRoom) { nothing(view) }
        // Another month or filter starts at its top, not as far down as the last one was read.
        .id(place)
    }

    /// A month with nothing in it leads to the nearest one that has something; a filter that finds nothing is named, with
    /// the way to take it off; and with nothing recorded at all, the page says what it is for.
    @ViewBuilder
    private func nothing(_ view: TransactionsView) -> some View {
        let empty = EmptyMonth(view, today: books.today, tag: called)
        EmptyPage(symbol: empty.symbol, title: empty.title, text: empty.text) {
            switch empty.way {
            case .record: Button("Record a transaction") { record.run() }.buttonStyle(.inkProminent)
            case .clear(let many): Button(many ? "Clear filters" : "Clear filter") { (filter, shown) = (ListFilter(), 0) }.buttonStyle(.glass)
            case .month(let there):
                Button("Go to \(monthLabel(there, thisMonth: thisMonth))") { (month, shown) = (there == thisMonth ? "" : there, 0) }
                    .buttonStyle(.glass)
            case .none: EmptyView()
            }
        }
    }

    private func clear(_ key: String) {
        shown = 0
        switch key {
        case "account": filter.account = nil
        case "category": filter.category = nil
        case "merchant": filter.merchant = nil
        default: filter.tag = nil
        }
    }
}

/// What a month's list says when it has nothing, and the one way on from there.
struct EmptyMonth {
    enum Way: Equatable { case record, clear(many: Bool), month(String), none }

    let symbol: String
    let title: String
    let text: String
    let way: Way

    /// `tag`: the list is a tag's own page, which stays on its tag.
    init(_ view: TransactionsView, today: String, tag: String? = nil) {
        let thisMonth = String(today.prefix(7))
        let name = monthLabel(view.month, thisMonth: thisMonth)
        let ofTag = view.applied.count == 1 && view.applied[0].key == "tag" ? view.applied[0].name : nil
        if let ofTag, let nearest = view.nearest {
            // A tag's list is a page of its own: its quiet month says where the tag was used, as a category's does.
            let says = EmptyPeriod(month: view.month, nearest: nearest, today: today, noun: "\(ofTag) transaction")
            (symbol, title, text, way) = ("calendar", says.title, says.text, .month(String(nearest.prefix(7))))
        } else if let only = view.applied.first {
            let many = view.applied.count > 1
            symbol = "magnifyingglass"
            title = many ? "Nothing matches in \(name)" : "No \(only.name) in \(name)"
            if !many && only.key == "tag" && only.name == tag {
                (text, way) = ("Try another month.", .none)
            } else {
                (text, way) = ("Try another month, or take the \(many ? "filters" : "filter") off.", .clear(many: many))
            }
        } else if let nearest = view.nearest {
            let (there, day) = (String(nearest.prefix(7)), longDate(nearest, today: today))
            symbol = "calendar"
            title = "Nothing in \(name)"
            text = there > view.month ? "Your first transaction was on \(day)."
                : view.month == thisMonth ? "Your last transaction was on \(day)." : "The last one before it was on \(day)."
            way = .month(there)
        } else {
            symbol = "list.bullet"
            title = "No transactions yet"
            text = "What you spend, earn and move between accounts shows here."
            way = .record
        }
    }
}

/// The Filter sheet: Account, Category, Merchant and Tag, each a list you can search; one choice each.
private struct FilterSheet: View {
    let api: Api
    let current: ListFilter
    let apply: (ListFilter) -> Void
    @State private var draft = ListFilter()
    @State private var tab = "account"
    @State private var search = ""
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        NavigationStack {
            Loaded(key: "filters", load: { (try await api.transactionFilters(), try await api.tags()) }) { (pair: (FilterOptions, [TagRead])) in
                let (options, tags) = pair
                List {
                    Picker("Filter by", selection: $tab) {
                        Text("Account").tag("account")
                        Text("Category").tag("category")
                        Text("Merchant").tag("merchant")
                        Text("Tag").tag("tag")
                    }
                    .pickerStyle(.segmented)
                    let found = choices(options, tags)
                    if found.isEmpty {
                        let wanted = search.trimmingCharacters(in: .whitespaces)
                        Text(wanted.isEmpty ? noChoices[tab] ?? "" : "No match for “\(wanted)”.").foregroundStyle(Tokens.muted)
                    }
                    ForEach(found, id: \.0) { choice in
                        Button { pick(choice.0) } label: {
                            HStack {
                                VStack(alignment: .leading) {
                                    Text(choice.1).foregroundStyle(Tokens.text)
                                    if !choice.2.isEmpty { Text(choice.2).font(.footnote).foregroundStyle(Tokens.muted) }
                                }
                                Spacer()
                                if chosen == choice.0 { Image(systemName: "checkmark") }
                            }
                        }
                    }
                }
                .searchable(text: $search)
            }
            .navigationTitle("Filter")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .cancellationAction) { Button("Clear all") { apply(ListFilter()); dismiss() } }
                ToolbarItem(placement: .confirmationAction) { Button("Show") { apply(draft); dismiss() } }
            }
        }
        .onAppear { draft = current }
    }

    /// What each list says while there is nothing in it to choose.
    private let noChoices = [
        "account": "No accounts yet.",
        "category": "No categories yet.",
        "merchant": "No merchants yet. A payee you record shows here.",
        "tag": "No tags yet. A tag you add to a transaction shows here.",
    ]

    private var chosen: String? {
        switch tab {
        case "account": draft.account
        case "category": draft.category
        case "merchant": draft.merchant
        default: draft.tag
        }
    }

    private func pick(_ id: String) {
        let value: String? = chosen == id ? nil : id
        switch tab {
        case "account": draft.account = value
        case "category": draft.category = value
        case "merchant": draft.merchant = value
        default: draft.tag = value
        }
    }

    private func choices(_ options: FilterOptions, _ tags: [TagRead]) -> [(String, String, String)] {
        let all: [(String, String, String)]
        switch tab {
        case "account": all = options.accounts.map { ($0.id, $0.name, $0.sub) }
        case "category": all = options.categories.map { ($0.id, $0.name, $0.sub) }
        case "merchant": all = options.merchants.map { ($0, $0, "") }
        default: all = tags.map { ($0.tag, $0.tag, "\($0.uses) entries") }
        }
        let q = search.trimmingCharacters(in: .whitespaces).lowercased()
        return q.isEmpty ? all : all.filter { $0.1.lowercased().contains(q) }
    }
}
