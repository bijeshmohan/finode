import SwiftUI

/// Home: the month's budget at a glance, a new person's first steps, and the month's latest entries.
struct HomeScreen: View {
    let api: Api
    let books: Books
    let changes: Int
    let open: (Page) -> Void
    @State private var load: Load<(HomeView, [TransactionRow])> = .loading
    @State private var people: PeopleView?
    @State private var attempt = 0

    var body: some View {
        Group {
            switch load {
            case .loading: ProgressView()
            case .failed(let message): LoadError(message: message) { attempt += 1 }
            case .loaded(let (view, rows)): content(view, rows)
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
        .task(id: "\(changes)-\(attempt)") {
            do {
                async let home = api.home()
                async let list = api.transactions()
                load = .loaded((try await home, try await list.rows))
                people = try? await api.people()
            } catch {
                load = .failed(error.localizedDescription)
            }
        }
    }

    private var title: String {
        if case .loaded(let (view, _)) = load { return view.greeting }
        return "Home"
    }

    private func content(_ view: HomeView, _ rows: [TransactionRow]) -> some View {
        List {
            GlanceCard(view: view, books: books).pageBlock()
            if let people { PeopleLink(view: people, books: books).pageBlock() }
            if let steps = view.steps {
                SectionHeading(text: "Get started · \(view.stepsDone) of \(view.stepsTotal)").pageBlock()
                ForEach(steps) { step in
                    Text((step.done ? "✓  " : "○  ") + step.title)
                        .foregroundStyle(step.done ? Tokens.muted : Tokens.text)
                        .pageRow()
                }
            }
            if !rows.isEmpty {
                HStack(alignment: .firstTextBaseline) {
                    SectionHeading(text: "Latest")
                    Spacer()
                    Button("See all") { open(.transactions) }.font(.subheadline.weight(.medium))
                }
                .pageBlock()
                ForEach(rows.prefix(8)) { r in
                    NavigationLink(value: Page.entry(r.id)) { EntryRowView(row: r, books: books) }.pageRow()
                }
            } else {
                ContentUnavailableView("Nothing this month yet", systemImage: "list.bullet",
                                       description: Text("Tap + to add what you spent or earned."))
                    .pageBlock()
            }
        }
        .pageList()
    }
}

private struct GlanceCard: View {
    let view: HomeView
    let books: Books

    var body: some View {
        let g = view.glance
        let over = g.left.hasPrefix("-")
        HeroCard {
            HStack {
                Text(g.hasBudget ? (over ? "Over budget" : "Left to spend") : "Spent").font(.subheadline).foregroundStyle(Tokens.muted)
                Spacer()
                Pill(text: monthName(view.month))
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
