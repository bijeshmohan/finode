import SwiftUI

/// Home: the month's budget at a glance, a new person's first steps, and the month's latest entries.
struct HomeScreen: View {
    let api: Api
    let books: Books
    let changes: Int
    @State private var load: Load<(HomeView, [TransactionRow])> = .loading
    @State private var attempt = 0

    var body: some View {
        NavigationStack {
            Group {
                switch load {
                case .loading: ProgressView()
                case .failed(let message): LoadError(message: message) { attempt += 1 }
                case .loaded(let (view, rows)): content(view, rows)
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(Tokens.bg)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    Button("Sign out") { Task { await api.signOut() } }.foregroundStyle(Tokens.muted)
                }
            }
        }
        .task(id: "\(changes)-\(attempt)") {
            do {
                async let home = api.home()
                async let list = api.transactions()
                load = .loaded((try await home, try await list.rows))
            } catch {
                load = .failed(error.localizedDescription)
            }
        }
    }

    private func content(_ view: HomeView, _ rows: [TransactionRow]) -> some View {
        List {
            Section {
                GlanceCard(view: view, books: books)
                    .listRowInsets(EdgeInsets())
                    .listRowBackground(Color.clear)
            } header: {
                Text(view.greeting).font(.title2.weight(.semibold)).foregroundStyle(Tokens.text).textCase(nil)
            }
            if let steps = view.steps {
                Section("Get started · \(view.stepsDone) of \(view.stepsTotal)") {
                    ForEach(steps) { step in
                        Text((step.done ? "✓  " : "○  ") + step.title)
                            .foregroundStyle(step.done ? Tokens.muted : Tokens.text)
                    }
                }
            }
            if !rows.isEmpty {
                Section("Latest") {
                    ForEach(rows.prefix(8)) { EntryRowView(row: $0, books: books) }
                }
            }
        }
        .listStyle(.plain)
        .scrollContentBackground(.hidden)
    }
}

private struct GlanceCard: View {
    let view: HomeView
    let books: Books

    var body: some View {
        let g = view.glance
        let over = g.left.hasPrefix("-")
        HeroCard {
            if g.hasBudget {
                Text(over ? "Over budget" : "Left to spend").font(.subheadline).foregroundStyle(Tokens.muted)
                Text(withCurrency(formatMoney(g.left, books.grouping), books.currency))
                    .font(.figure(32))
                    .foregroundStyle(over ? Tokens.negative : Tokens.text)
                GeometryReader { geo in
                    ZStack(alignment: .leading) {
                        Rectangle().fill(Tokens.surface2)
                        Rectangle().fill(Tokens.text).frame(width: geo.size.width * CGFloat(min(max(g.percent, 0), 100)) / 100)
                        if let pace = g.pace {
                            Rectangle().fill(Tokens.muted).frame(width: 2)
                                .offset(x: geo.size.width * CGFloat(min(max(pace, 0), 100)) / 100)
                        }
                    }
                }
                .frame(height: 3)
                Text("\(view.isCurrent ? "Spent so far" : "Spent") \(formatMoney(g.spent, books.grouping)) of \(formatMoney(g.of, books.grouping))")
                    .font(.footnote).foregroundStyle(Tokens.muted)
            } else {
                Text("Spent").font(.subheadline).foregroundStyle(Tokens.muted)
                Text(withCurrency(formatMoney(view.spent, books.grouping), books.currency)).font(.figure(32))
                Text("Set up your budget in finode to see what is left to spend").font(.footnote).foregroundStyle(Tokens.muted)
            }
        }
    }
}
