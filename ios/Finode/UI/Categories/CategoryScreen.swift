import SwiftUI

/// A category's page, like a tag's list (the owner's choice, 2026-12-25): the month in the top bar, how much is in it and
/// what it came to under the title, then its entries by day; no card.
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
    @State private var recording = false
    @State private var choosingMonth = false
    /// Which months the bars show.
    @State private var barsFrom: Double?
    @State private var problem: String?
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        Loaded(key: "\(id)-\(changes)-\(reread)-\(month ?? "")", gone: "category", load: { try await api.category(id, month: month) }) { (v: CategoryView) in
            let thisMonth = String(books.today.prefix(7))
            // Never had an entry: no month to choose and no figure, only what will show here (2026-12-27).
            let unused = v.entries.isEmpty && v.nearest == nil
            let earning = v.kind == "income"
            let bars = PeriodBar.months(v.months)
            List {
                if !bars.isEmpty {
                    PeriodBars(bars: bars, selected: v.month, books: books, start: $barsFrom) { month = $0 == thisMonth ? nil : $0 }
                        .onPaper()
                }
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
                ForEach(byDay(v.entries, date: \.date), id: \.day) { day in
                    Section {
                        ForEach(day.rows) { RegisterRowView(row: $0, books: books) }
                    } header: {
                        DayHeader(date: day.day, books: books)
                    }
                }
            }
            .pageList()
            .whenEmpty(v.entries.isEmpty, under: bars.isEmpty ? 0 : barsRoom) {
                if let near = v.nearest {
                    EmptyPeriodPage(says: EmptyPeriod(month: v.month, nearest: near, today: books.today)) { month = String(near.prefix(7)) }
                } else {
                    EmptyPage(symbol: "tag", title: "No transactions yet", text: CategoryScreen.willShow(v), icon: v.icon) {
                        if !v.builtIn && v.closedOn == nil {
                            Button("Record an \(earning ? "income" : "expense")") { recording = true }.buttonStyle(.inkProminent)
                        }
                    }
                }
            }
            // Another month starts at its top, not as far down as the last one was read.
            .id(v.month)
            .navigationTitle(v.name)
            .navigationSubtitle(unused ? (v.closedOn != nil ? "closed" : "") : periodLine(
                monthLabel(v.month, thisMonth: thisMonth), v.entries.count, "transaction", "transactions",
                v.entries.isEmpty ? "" : "\(withCurrency(formatMoney(v.total, books.grouping), books.currency)) \(earning ? "earned" : "spent")",
                v.closedOn != nil ? "closed" : ""))
            .monthSheet($choosingMonth, month: v.month, thisMonth: thisMonth) { month = $0 }
            // A category is changed and deleted here and nowhere else (the owner's choice, 2026-12-24). The built-in
            // Uncategorised has no menu.
            .toolbar {
                // A category is what money went on or came in as: no month ahead (envelopes hold the budget).
                if !unused {
                    ToolbarItem(placement: .topBarTrailing) {
                        MonthButton(month: v.month, thisMonth: thisMonth, choosing: $choosingMonth)
                    }
                }
                if !v.builtIn {
                    if !unused { ToolbarSpacer(.fixed, placement: .topBarTrailing) }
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
            .sheet(isPresented: $recording) {
                AddScreen(api: api, books: books, ask: ["category": v.id]) {
                    recording = false
                    reread += 1
                    changed()
                }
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

    /// What a category never used will show; the built-in Uncategorised holds what was given none.
    static func willShow(_ v: CategoryView) -> String {
        let earning = v.kind == "income"
        if v.builtIn { return "\(earning ? "Income" : "Spending") with no category shows here, month by month." }
        return "What you \(earning ? "earn as" : "spend on") \(v.name) shows here, month by month."
    }
}
