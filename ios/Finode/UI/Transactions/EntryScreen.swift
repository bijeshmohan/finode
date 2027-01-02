import SwiftUI

/// One entry: everything about it in cards of related rows (`SlipCard`), Edit and a menu with the rest above it; Delete asks first.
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
        Loaded(key: "\(id)-\(changes)", gone: "transaction", load: { try await api.entrySeen(id) }) { (read: (seen: String?, details: TransactionDetails)) in
            let d = read.details
            // A scroll view, not a list: the card's rows each lead somewhere of their own.
            ScrollView {
                VStack(alignment: .leading, spacing: 12) {
                    SlipCard(details: d, books: books) { splitting = $0 }
                    if let problem { Text(problem).foregroundStyle(Tokens.danger).padding(.horizontal, 4) }
                }
                .padding(.horizontal, 20)
                .padding(.top, titleGap)
                .padding(.bottom, 4)
            }
            .background(Tokens.bg)
            .contentMargins(.bottom, 32, for: .scrollContent)
            .toolbar {
                // What was done with a contact is changed and reversed from their page; only the bill itself is edited here.
                if let p = d.contact, d.loanLike != true {
                    ToolbarItem(placement: .topBarTrailing) {
                        NavigationLink("Open \(p.name)", value: Page.contact(p.id))
                    }
                } else {
                    ToolbarItem(placement: .topBarTrailing) {
                        Button("Edit") { editing = true }
                    }
                    if d.contact == nil {
                        ToolbarSpacer(.fixed, placement: .topBarTrailing)
                        ToolbarItem(placement: .topBarTrailing) {
                            Menu {
                                Button("Repeat", systemImage: "repeat") { starting = Starting(id: "repeat") }
                                Button("Related", systemImage: "link") { starting = Starting(id: "related") }
                                Button("Delete", systemImage: "trash", role: .destructive) { asking = true }
                            } label: {
                                Image(systemName: "ellipsis")
                            }
                            .accessibilityLabel("More")
                        }
                    }
                }
            }
            .alert("Delete this entry?", isPresented: $asking) {
                Button("Delete", role: .destructive) { delete(read.seen) }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text("\(d.row.title), \(signedMoney(d.row.amount, books.grouping, books.currency, sign(ofKind: d.row.kind))) on \(shortDate(d.row.date, today: books.today)), is deleted for good. This can't be undone.")
            }
            .sheet(item: $splitting) { what in
                SplitSheet(api: api, books: books, what: what, details: d, seen: read.seen, done: changed)
            }
        }
        .navigationBarTitleDisplayMode(.inline)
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

    private func delete(_ seen: String?) {
        Task {
            do {
                try await api.deleteEntry(id, seen: seen)
                changed()
                dismiss()
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}
