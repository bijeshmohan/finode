import SwiftUI

/// Where the phone keeps Home's last greeting.
enum SavedGreeting {
    static let key = "homeGreeting"
}

/// Home: the month's budget at a glance (what is left, per day, and the pace against last month), Next 7 days, Where it
/// went, net worth, a new person's first steps, and the month's latest entries (the owner's choice, 2026-12-13).
struct HomeScreen: View {
    let api: Api
    let books: Books
    let changes: Int
    let open: (Page) -> Void
    /// A first step's key (account, spend, budget): where it leads.
    var onStep: (String) -> Void = { _ in }
    @State private var load: Load<(HomeView, TransactionsView)> = .loading
    @State private var people: PeopleView?
    @State private var attempt = 0
    @State private var month: String?
    @State private var showAll = false
    @State private var loadingMore = false
    /// The last greeting the server gave, kept on the phone so the title says it while Home loads rather than
    /// "Home" for a moment. Cleared on signing out.
    @AppStorage(SavedGreeting.key) private var lastGreeting = ""
    @Environment(\.accessibilityReduceMotion) private var reduceMotion

    var body: some View {
        Group {
            switch load {
            case .loading: Placeholder().transition(.opacity)
            case .failed(let message): LoadError(message: message) { attempt += 1 }.transition(.opacity)
            case .loaded(let (view, list)): content(view, list).transition(.arrive)
            }
        }
        .animation(reduceMotion ? nil : .easeOut(duration: 0.35), value: load.phase)
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Tokens.bg)
        .navigationTitle(title)
        .navigationBarTitleDisplayMode(.large)
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button { open(.todo) } label: { Image(systemName: "bell") }.accessibilityLabel("To-do")
            }
            ToolbarSpacer(.fixed, placement: .topBarTrailing)
        }
        .task(id: "\(changes)-\(attempt)-\(month ?? "")") {
            // The phone's copies first, so Home opens at once; the server's answers replace them (2026-12-13).
            if let home = await savedCopy({ try await api.home(month: month) }),
               let list = await savedCopy({ try await api.transactions(month: month) }) {
                load = .loaded((home, list))
                if people == nil { people = await savedCopy { try await api.people() } }
            }
            do {
                async let home = api.home(month: month)
                async let list = api.transactions(month: month)
                let loaded = (try await home, try await list)
                load = .loaded(loaded)
                lastGreeting = loaded.0.greeting
                people = try? await api.people()
            } catch {
                if case .loaded = load { return }
                load = .failed(error.localizedDescription)
            }
        }
    }

    private var title: String {
        if case .loaded(let (view, _)) = load { return view.greeting }
        return lastGreeting
    }

    private func content(_ view: HomeView, _ list: TransactionsView) -> some View {
        let rows = list.rows
        let thisMonth = String(books.today.prefix(7))
        return List {
            GlanceCard(view: view, books: books) {
                // Never a month ahead.
                MonthButton(month: view.month, thisMonth: thisMonth, max: thisMonth) {
                    month = $0 == thisMonth ? nil : $0
                    showAll = false
                }
            }
            .pageBlock()
            HomeTiles(view: view, books: books, open: open)
            WaitingToSync(api: api, books: books)
            if let people { PeopleLink(view: people, books: books).pageBlock() }
            if let steps = view.steps {
                SectionHeading(text: "Get started · \(view.stepsDone) of \(view.stepsTotal)").pageBlock()
                ForEach(steps) { step in
                    Button { onStep(step.key) } label: {
                        VStack(alignment: .leading, spacing: 2) {
                            Text((step.done ? "✓  " : "○  ") + step.title).foregroundStyle(step.done ? Tokens.muted : Tokens.text)
                            if !step.done, let hint = step.hint { Text(hint).font(.footnote).foregroundStyle(Tokens.muted).padding(.leading, 24) }
                        }
                    }
                    .buttonStyle(.plain)
                    .disabled(step.done)
                    .pageRow()
                }
            }
            if !rows.isEmpty {
                HStack(alignment: .firstTextBaseline) {
                    SectionHeading(text: "Recent")
                    Spacer()
                    Button("All transactions") { open(.transactions) }.font(.subheadline.weight(.medium))
                }
                .pageBlock()
                // The first 8, then Show more loads the rest of the month in place.
                // Under a heading per day, as on Transactions and the web (2026-12-13).
                let spent = Dictionary((list.days ?? []).map { ($0.date, $0.spent) }, uniquingKeysWith: { a, _ in a })
                ForEach(byDay(showAll ? Array(rows) : Array(rows.prefix(8)), date: \.date), id: \.day) { day in
                    Section {
                        ForEach(Array(day.rows.enumerated()), id: \.element.id) { i, r in
                            NavigationLink(value: Page.entry(r.id)) { EntryRowView(row: r, books: books) }
                                .dayCardRow(first: i == 0, last: i == day.rows.count - 1)
                        }
                    } header: {
                        DayHeader(date: day.day, books: books, spent: spent[day.day])
                    }
                }
                if (!showAll && rows.count > 8) || (showAll && rows.count < list.total) {
                    Button(loadingMore ? "Loading…" : "Show more") { more(view, list) }
                        .disabled(loadingMore)
                        .frame(maxWidth: .infinity)
                        .pageBlock()
                }
            } else {
                ContentUnavailableView("Nothing this month yet", systemImage: "list.bullet",
                                       description: Text("Tap + to add what you spent or earned."))
                    .pageBlock()
            }
        }
        .pageList()
    }

    private func more(_ view: HomeView, _ list: TransactionsView) {
        guard showAll else { showAll = true; return }
        loadingMore = true
        Task {
            if let next = try? await api.transactions(month: view.month, offset: list.rows.count) {
                load = .loaded((view, TransactionsView(month: list.month, isCurrent: list.isCurrent, rows: list.rows + next.rows,
                                                      total: next.total, summary: nil, upcoming: [], upcomingTotal: nil, applied: [],
                                                      days: (list.days ?? []) + (next.days ?? []))))
            }
            loadingMore = false
        }
    }
}

private struct GlanceCard<MonthPill: View>: View {
    let view: HomeView
    let books: Books
    @ViewBuilder let pill: () -> MonthPill

    /// " · ₹2,300 less than by 13 Nov" (this month) or " · ₹2,300 more than in November" (a past one).
    private var versus: String {
        guard let pace = view.pace, !pace.lastMonthName.isEmpty else { return "" }
        let way = sign(of: pace.versusLast)
        if way == .none { return "" }
        let day = Int(books.today.suffix(2)) ?? 1
        let when = view.isCurrent ? "by \(day) \(pace.lastMonthName.prefix(3))" : "in \(pace.lastMonthName)"
        let amount = signedMoney(pace.versusLast, books.grouping, books.currency, .none)
        return " · \(amount) \(way == .outgoing ? "less" : "more") than \(when)"
    }

    var body: some View {
        let g = view.glance
        let over = g.left.hasPrefix("-")
        HeroCard {
            HStack {
                Text(g.hasBudget ? (over ? "Over budget" : "Left to spend") : "Spent").font(.subheadline).foregroundStyle(Tokens.muted)
                Spacer()
                pill()
            }
            if g.hasBudget {
                HeroFigure(text: withCurrency(formatMoney(g.left, books.grouping), books.currency), color: over ? Tokens.negative : Tokens.text)
                if let perDay = view.perDay, let days = view.daysLeft, !over {
                    Text("About \(Text(signedMoney(perDay, books.grouping, books.currency, .none) + " a day").fontWeight(.bold)) for \(days) \(days == 1 ? "day" : "days")")
                        .font(.callout.weight(.medium)).foregroundStyle(Tokens.text)
                }
                if let pace = view.pace {
                    PaceChart(pace: pace, month: view.month, isCurrent: view.isCurrent, showBudget: true)
                } else {
                    BudgetBar(percent: g.percent, pace: view.isCurrent ? g.pace : nil, over: over)
                }
                Text("\(view.isCurrent ? "Spent so far" : "Spent") \(formatMoney(g.spent, books.grouping)) of \(formatMoney(g.of, books.grouping))\(versus)")
                    .font(.footnote).foregroundStyle(Tokens.muted)
            } else {
                HeroFigure(text: withCurrency(formatMoney(view.spent, books.grouping), books.currency))
                if let pace = view.pace {
                    PaceChart(pace: pace, month: view.month, isCurrent: view.isCurrent, showBudget: false)
                }
                Text("Set up your budget in finode to see what is left to spend").font(.footnote).foregroundStyle(Tokens.muted)
            }
        }
    }
}
