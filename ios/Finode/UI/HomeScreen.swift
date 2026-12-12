import SwiftUI

/// Where the phone keeps Home's last greeting.
enum SavedGreeting {
    static let key = "homeGreeting"
}

/// Home: the month's budget at a glance, a new person's first steps, and the month's latest entries.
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

    var body: some View {
        Group {
            switch load {
            case .loading: ProgressView()
            case .failed(let message): LoadError(message: message) { attempt += 1 }
            case .loaded(let (view, list)): content(view, list)
            }
        }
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
            do {
                async let home = api.home(month: month)
                async let list = api.transactions(month: month)
                let loaded = (try await home, try await list)
                load = .loaded(loaded)
                lastGreeting = loaded.0.greeting
                people = try? await api.people()
            } catch {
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
                StepPill(label: monthName(view.month) + (view.month.prefix(4) != thisMonth.prefix(4) ? " \(view.month.prefix(4))" : ""),
                         back: { month = shiftMonth(view.month, by: -1); showAll = false },
                         forward: view.isCurrent ? nil : {
                             let next = shiftMonth(view.month, by: 1)
                             month = next == thisMonth ? nil : next
                             showAll = false
                         })
            }
            .pageBlock()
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
                    SectionHeading(text: "Transactions")
                    Spacer()
                    Button("View all") { open(.transactions) }.font(.subheadline.weight(.medium))
                }
                .pageBlock()
                // The first 8, then Show more loads the rest of the month in place.
                ForEach(showAll ? Array(rows) : Array(rows.prefix(8))) { r in
                    NavigationLink(value: Page.entry(r.id)) { EntryRowView(row: r, books: books) }.pageRow()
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
                                                      total: next.total, summary: nil, upcoming: [], upcomingTotal: nil, applied: [])))
            }
            loadingMore = false
        }
    }
}

private struct GlanceCard<MonthPill: View>: View {
    let view: HomeView
    let books: Books
    @ViewBuilder let pill: () -> MonthPill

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
                BudgetBar(percent: g.percent, pace: view.isCurrent ? g.pace : nil, over: over)
                Text("\(view.isCurrent ? "Spent so far" : "Spent") \(formatMoney(g.spent, books.grouping)) of \(formatMoney(g.of, books.grouping))")
                    .font(.footnote).foregroundStyle(Tokens.muted)
            } else {
                HeroFigure(text: withCurrency(formatMoney(view.spent, books.grouping), books.currency))
                Text("Set up your budget in finode to see what is left to spend").font(.footnote).foregroundStyle(Tokens.muted)
            }
        }
    }
}
