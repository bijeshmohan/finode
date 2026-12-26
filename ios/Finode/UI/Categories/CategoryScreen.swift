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
    @State private var choosingMonth = false
    @State private var problem: String?
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        Loaded(key: "\(id)-\(changes)-\(reread)-\(month ?? "")", gone: "category", load: { try await api.category(id, month: month) }) { (v: CategoryView) in
            let thisMonth = String(books.today.prefix(7))
            List {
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
                if v.entries.isEmpty { Text("Nothing in \(monthLabel(v.month, thisMonth: thisMonth)).").foregroundStyle(Tokens.muted) }
                ForEach(byDay(v.entries, date: \.date), id: \.day) { day in
                    Section {
                        ForEach(day.rows) { RegisterRowView(row: $0, books: books) }
                    } header: {
                        DayHeader(date: day.day, books: books)
                    }
                }
            }
            .pageList()
            // Another month starts at its top, not as far down as the last one was read.
            .id(v.month)
            .navigationTitle(v.name)
            .navigationSubtitle(periodLine(
                monthLabel(v.month, thisMonth: thisMonth), v.entries.count, "transaction", "transactions",
                "\(withCurrency(formatMoney(v.total, books.grouping), books.currency)) \(v.kind == "income" ? "earned" : "spent")",
                v.closedOn != nil ? "closed" : ""))
            .monthSheet($choosingMonth, month: v.month, thisMonth: thisMonth) { month = $0 }
            // A category is changed and deleted here and nowhere else (the owner's choice, 2026-12-24). The built-in
            // Uncategorised has no menu.
            .toolbar {
                // A category is what money went on or came in as: no month ahead (envelopes hold the budget).
                ToolbarItem(placement: .topBarTrailing) {
                    MonthButton(month: v.month, thisMonth: thisMonth, choosing: $choosingMonth)
                }
                if !v.builtIn {
                    ToolbarSpacer(.fixed, placement: .topBarTrailing)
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
}
