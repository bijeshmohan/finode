import SwiftUI

/// One month's entries, newest first, under a heading per day; "Show more" reads the next page. As on the web: the
/// Filter sheet (account, category, merchant, tag) with what is set shown at the top, the count of what matched and
/// what it came to, and what is dated ahead in one card at the top of the current month.
struct TransactionsScreen: View {
    let api: Api
    let books: Books
    let changes: Int
    /// Only the entries carrying this tag (from the Tags page).
    var tag: String? = nil
    @State private var month = ""
    @State private var filter = ListFilter()
    @State private var started = false
    @State private var load: Load<(view: TransactionsView, rows: [TransactionRow])> = .loading
    @State private var attempt = 0
    @State private var loadingMore = false
    @State private var filtering = false
    @State private var choosingMonth = false
    @State private var upcomingOpen = false

    private var thisMonth: String { String(books.today.prefix(7)) }

    var body: some View {
        Group {
            switch load {
            case .loading: Placeholder(hero: false, rows: 8)
            case .failed(let message): LoadError(message: message) { attempt += 1 }
            case .loaded(let page): list(page.view, page.rows)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Tokens.bg)
        .navigationTitle(tag.map { "#\($0)" } ?? "Transactions")
        .navigationSubtitle(subtitle)
        .navigationBarTitleDisplayMode(.large)
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button { filtering = true } label: {
                    Label(filter.count > 0 ? "Filter · \(filter.count)" : "Filter",
                          systemImage: filter.count > 0 ? "line.3.horizontal.decrease.circle.fill" : "line.3.horizontal.decrease.circle")
                }
            }
            ToolbarSpacer(.fixed, placement: .topBarTrailing)
            // The month alone, in its own glass button: it opens the month wheel.
            ToolbarItem(placement: .topBarTrailing) {
                Button { choosingMonth = true } label: {
                    MonthButtonLabel(text: monthLabel(current, thisMonth: thisMonth))
                }
                .accessibilityLabel("\(monthName(current)) \(current.prefix(4)), choose a month")
            }
        }
        .sheet(isPresented: $choosingMonth) {
            MonthSheet(month: current, thisMonth: thisMonth, max: thisMonth) { picked in
                choosingMonth = false
                if picked != current { month = picked == thisMonth ? "" : picked }
            }
        }
        .sheet(isPresented: $filtering) {
            FilterSheet(api: api, current: filter) { filter = $0 }
        }
        .onAppear {
            if !started { filter.tag = tag; started = true }
        }
        .task(id: "\(current)-\(changes)-\(attempt)-\(filter.hashValue)-\(started)") {
            guard started else { return }
            // The phone's copy of this month at once; the placeholder only when it has none (2026-12-13).
            let read = { [api, current, filter] in try await api.transactions(month: current, filter: filter) }
            if let copy = await savedCopy(read) { load = .loaded((copy, copy.rows)) } else { load = .loading }
            do {
                let view = try await read()
                load = .loaded((view, view.rows))
            } catch {
                if case .loaded = load { return }
                load = .failed(error.localizedDescription)
            }
        }
    }

    private var current: String { month.isEmpty ? thisMonth : month }

    private var subtitle: String {
        let name = monthName(current) + (current.prefix(4) == thisMonth.prefix(4) ? "" : " \(current.prefix(4))")
        guard case .loaded(let page) = load else { return name }
        let count = page.view.summary?.count ?? page.view.total
        var line = "\(name) · \(count) \(count == 1 ? "transaction" : "transactions")"
        if let s = page.view.summary, let total = s.total {
            line += " · \(withCurrency(formatMoney(total, books.grouping), books.currency)) \(s.word)"
        }
        return line
    }

    /// The days in the order the rows came (newest first).
    private func days(_ rows: [TransactionRow]) -> [(String, [TransactionRow])] {
        var order: [String] = []
        var byDay: [String: [TransactionRow]] = [:]
        for row in rows {
            if byDay[row.date] == nil { order.append(row.date) }
            byDay[row.date, default: []].append(row)
        }
        return order.map { ($0, byDay[$0]!) }
    }

    @ViewBuilder
    private func list(_ view: TransactionsView, _ rows: [TransactionRow]) -> some View {
        List {
            ForEach(view.applied) { a in
                HStack {
                    Text("\(a.label): \(a.name)")
                    Spacer()
                    Button { clear(a.key) } label: { Image(systemName: "xmark.circle.fill") }
                        .buttonStyle(.borderless)
                        .accessibilityLabel("Clear \(a.label)")
                }
                .pageBlock()
            }
            // Entries saved offline show at the top of the whole list (not a tag's or a filter's) until finode has them.
            if tag == nil && view.applied.isEmpty { WaitingToSync(api: api, books: books) }
            if !view.upcoming.isEmpty {
                HeroCard {
                    Button { upcomingOpen.toggle() } label: {
                        HStack {
                            Text("\(view.upcoming.count) upcoming" + (view.upcomingTotal.map { " · \(withCurrency(formatMoney($0, books.grouping), books.currency)) in all" } ?? ""))
                            Spacer()
                            Image(systemName: upcomingOpen ? "chevron.up" : "chevron.down")
                        }
                    }
                    .buttonStyle(.plain)
                    if upcomingOpen {
                        ForEach(view.upcoming) { u in
                            NavigationLink(value: Page.entry(u.id)) {
                                ListRow(icon: u.icon.isEmpty ? nil : u.icon, title: u.title,
                                        line: shortDate(u.date, today: books.today) + " · " + u.line.map { $0.joint + $0.text }.joined(),
                                        figure: signedMoney(u.amount, books.grouping, books.currency, sign(ofKind: u.kind)),
                                    tint: u.tint)
                            }
                        }
                    }
                }
                .pageBlock()
            }
            if rows.isEmpty {
                Text(filter.count > 0 ? "Nothing matches in \(monthName(current))." : "Nothing recorded in \(monthName(current)).")
                    .foregroundStyle(Tokens.muted)
                    .pageBlock()
            }
            ForEach(days(rows), id: \.0) { entry in
                Section {
                    ForEach(entry.1) { r in
                        NavigationLink(value: Page.entry(r.id)) { EntryRowView(row: r, books: books) }.pageRow()
                    }
                } header: {
                    Text(friendlyDate(entry.0, today: books.today)).font(.footnote.weight(.semibold)).foregroundStyle(Tokens.muted)
                }
            }
            if rows.count < view.total {
                Button(loadingMore ? "Loading…" : "Show more (\(view.total - rows.count))") { more(view, rows) }
                    .disabled(loadingMore)
                    .frame(maxWidth: .infinity)
                    .pageBlock()
            }
        }
        .pageList()
    }

    private func clear(_ key: String) {
        switch key {
        case "account": filter.account = nil
        case "category": filter.category = nil
        case "merchant": filter.merchant = nil
        default: filter.tag = nil
        }
    }

    private func more(_ view: TransactionsView, _ rows: [TransactionRow]) {
        loadingMore = true
        Task {
            do {
                let next = try await api.transactions(month: current, offset: rows.count, filter: filter)
                load = .loaded((view, rows + next.rows))
            } catch {
                load = .failed(error.localizedDescription)
            }
            loadingMore = false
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
                    ForEach(choices(options, tags), id: \.0) { choice in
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
        default: all = tags.map { ($0.tag, "#\($0.tag)", "\($0.uses) entries") }
        }
        let q = search.trimmingCharacters(in: .whitespaces).lowercased()
        return q.isEmpty ? all : all.filter { $0.1.lowercased().contains(q) }
    }
}
