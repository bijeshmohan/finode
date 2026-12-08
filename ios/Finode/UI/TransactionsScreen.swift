import SwiftUI

/// One month's entries, newest first, under a heading per day; "Show more" reads the next page.
struct TransactionsScreen: View {
    let api: Api
    let books: Books
    let changes: Int
    /// Only the entries carrying this tag (from the Tags page).
    var tag: String? = nil
    @State private var month = ""
    @State private var load: Load<(rows: [TransactionRow], total: Int)> = .loading
    @State private var attempt = 0
    @State private var loadingMore = false

    private var thisMonth: String { String(books.today.prefix(7)) }

    var body: some View {
        Group {
            switch load {
            case .loading: ProgressView()
            case .failed(let message): LoadError(message: message) { attempt += 1 }
            case .loaded(let page): list(page.rows, total: page.total)
            }
        }
        .frame(maxWidth: .infinity, maxHeight: .infinity)
        .background(Tokens.bg)
        .navigationTitle(tag.map { "#\($0)" } ?? "Transactions")
        .navigationSubtitle(subtitle)
        .navigationBarTitleDisplayMode(.large)
        .toolbar {
            // One glass capsule holds both month buttons.
            ToolbarItemGroup(placement: .topBarTrailing) {
                Button { month = shiftMonth(current, by: -1) } label: { Image(systemName: "chevron.left") }
                    .accessibilityLabel("Previous month")
                Button { month = shiftMonth(current, by: 1) } label: { Image(systemName: "chevron.right") }
                    .disabled(current >= thisMonth)
                    .accessibilityLabel("Next month")
            }
        }
        .task(id: "\(current)-\(changes)-\(attempt)") {
            load = .loading
            do {
                let view = try await api.transactions(month: current, tag: tag)
                load = .loaded((view.rows, view.total))
            } catch {
                load = .failed(error.localizedDescription)
            }
        }
    }

    private var current: String { month.isEmpty ? thisMonth : month }

    private var subtitle: String {
        let name = monthName(current) + (current.prefix(4) == thisMonth.prefix(4) ? "" : " \(current.prefix(4))")
        if case .loaded(let page) = load { return "\(name) · \(page.total) \(page.total == 1 ? "entry" : "entries")" }
        return name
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
    private func list(_ rows: [TransactionRow], total: Int) -> some View {
        if rows.isEmpty {
            ContentUnavailableView("Nothing here yet", systemImage: "tag", description: Text("Nothing recorded in \(monthName(current))."))
        } else {
            List {
                ForEach(days(rows), id: \.0) { entry in
                    Section {
                        ForEach(entry.1) { r in
                            NavigationLink(value: Page.entry(r.id)) { EntryRowView(row: r, books: books) }.pageRow()
                        }
                    } header: {
                        Text(friendlyDate(entry.0, today: books.today)).font(.footnote.weight(.semibold)).foregroundStyle(Tokens.muted)
                    }
                }
                if rows.count < total {
                    Button(loadingMore ? "Loading…" : "Show more (\(total - rows.count))") { more(rows) }
                        .disabled(loadingMore)
                        .frame(maxWidth: .infinity)
                        .pageBlock()
                }
            }
            .pageList()
        }
    }

    private func more(_ rows: [TransactionRow]) {
        loadingMore = true
        Task {
            do {
                let next = try await api.transactions(month: current, offset: rows.count, tag: tag)
                load = .loaded((rows + next.rows, next.total))
            } catch {
                load = .failed(error.localizedDescription)
            }
            loadingMore = false
        }
    }
}
