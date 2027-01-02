import SwiftUI

// Sorting entries (2026-12-20): categories and envelopes are two unrelated things. An entry's expense or income is
// split across zero or more categories (what is left waits behind "Choose"), and money that leaves the budget is
// split across zero or more envelopes (what is left is in no envelope and lowers Unallocated). Both are set from the
// entry's own page; To sort lists the entries that still need either.

private func plain(_ value: String, _ books: Books) -> String {
    withCurrency(formatMoney(value, books.grouping).replacingOccurrences(of: minus, with: ""), books.currency)
}

private func isZero(_ value: String) -> Bool { sign(of: value) == .none }

/// To sort: every entry that still needs an envelope or a category, newest first, with what each still needs. A row
/// opens the entry, where its Categories and Envelopes are split.
struct ToSortScreen: View {
    let api: Api
    let books: Books
    let changes: Int

    var body: some View {
        Loaded(key: "to-sort-\(changes)", load: { try await api.toSort() }) { (v: ToSortView) in
            List {
                ForEach(v.entries) { e in
                    NavigationLink(value: Page.entry(e.id)) {
                        VStack(alignment: .leading, spacing: 4) {
                            EntryRowView(row: e.row, books: books)
                            HStack(spacing: 6) {
                                if !isZero(e.envelopeLeft) { Badge(text: "Envelope · \(plain(e.envelopeLeft, books))") }
                                if !isZero(e.categoryLeft) { Badge(text: "Category · \(plain(e.categoryLeft, books))") }
                            }
                            .padding(.leading, IconGlyph.width + 14)
                        }
                    }
                }
            }
            .pageList()
            .whenEmpty(v.entries.isEmpty) {
                EmptyPage(symbol: "checkmark.circle", title: "Everything is sorted",
                          text: "An entry shows here while part of it has no envelope or no category.")
            }
        }
        .navigationTitle("To sort")
        .bigTitle()
    }
}

private struct Badge: View {
    let text: String
    var body: some View {
        Text(text)
            .font(.caption.weight(.medium))
            .foregroundStyle(Tokens.muted)
            .padding(.horizontal, 8)
            .padding(.vertical, 3)
            .background(Tokens.surface2, in: Capsule())
    }
}

/// What the first envelope is for, made from an entry of `whole`: money that left the budget comes out of it, money that
/// came in goes into it.
func firstEnvelope(_ whole: String, out: Bool, spent: Bool) -> String {
    if !out { return "Make one, and the \(whole) goes into it." }
    return "\(spent ? "Make one for what this was spent on" : "Make one"), and the \(whole) comes out of it."
}

/// What a split's rows can name: what is `open`, and what the entry already has (`used`), which may be closed by now.
func withUsed(_ open: [PickOption], _ used: [PickOption]) -> [PickOption] {
    open + used.filter { one in !open.contains { $0.id == one.id } }
}

/// The Split sheet: a row per category or envelope with its amount; what the rows leave is shown live ("All ₹1,000 is
/// in envelopes", "₹400 with no category yet"). Saving sends the whole split; the server checks it.
struct SplitSheet: View {
    let api: Api
    let books: Books
    let what: SplitWhat
    let details: TransactionDetails
    /// What the entry was when its page read it (`Api.entrySeen`).
    let seen: String?
    let done: () -> Void
    /// The same as the sheet opened on it: the rows start from there, whatever the page reads meanwhile.
    @State private var from: String?
    @State private var lines: [SplitLine] = []
    @State private var groups: [PickGroup] = []
    @State private var problem: String?
    @State private var making = false

    /// No envelope to file it in: the first one is made here, and takes the whole of it.
    private var noEnvelopes: Bool {
        what == .envelopes && lines.isEmpty && !groups.isEmpty && groups.allSatisfy(\.options.isEmpty)
    }

    private var total: String {
        what == .categories ? (details.categories?.total ?? "0") : (details.envelopes?.flow ?? "0")
    }

    var body: some View {
        ActionSheet {
            if noEnvelopes {
                EmptyPage(symbol: "envelope", title: "No envelopes yet",
                          text: firstEnvelope(plain(total, books), out: details.envelopes?.direction != "in", spent: details.categories?.kind == "expense")) {
                    Button("New envelope") { making = true }.buttonStyle(.inkProminent)
                }
                .navigationTitle("Envelopes")
                .navigationBarTitleDisplayMode(.inline)
            } else {
                form
            }
        }
        .task { await start() }
        .sheet(isPresented: $making) {
            EnvelopeFormSheet(api: api) { Task { await takeMade() } }
        }
    }

    private var form: some View {
        ActionForm(title: what == .categories ? "Categories" : "Envelopes", button: "Save", check: {
            if lines.contains(where: { $0.category == nil && !$0.amount.isEmpty }) {
                return what == .categories ? "Choose a category for each row" : "Choose an envelope for each row"
            }
            let ids = lines.compactMap(\.category)
            if Set(ids).count != ids.count { return "Each one only once" }
            if sign(of: leftToAllocate(total, lines)) == .outgoing { return "The rows add up to more than \(plain(total, books))" }
            return problem
        }, save: save, done: done) {
            Section {
                ForEach($lines) { $line in
                    PickRow(title: what == .categories ? "Category" : "Envelope", groups: groups, books: books,
                            selection: $line.category)
                    AmountRow(title: "Amount", amount: $line.amount, books: books)
                }
                .onDelete { lines.remove(atOffsets: $0) }
                Button(what == .categories ? "Add a category" : "Add an envelope", systemImage: "plus") {
                    lines.append(SplitLine(amount: lines.isEmpty ? total : startLeft()))
                }
            } footer: {
                Text(status).foregroundStyle(sign(of: leftToAllocate(total, lines)) == .outgoing ? Tokens.negative : Tokens.muted)
            }
        }
    }

    /// What the rows leave, as the sheet's last line.
    private var status: String {
        let left = leftToAllocate(total, lines)
        switch sign(of: left) {
        case .none: return what == .categories ? "All \(plain(total, books)) has a category" : "All \(plain(total, books)) is in envelopes"
        case .outgoing: return "\(plain(left, books)) more than the entry"
        default:
            return what == .categories ? "\(plain(left, books)) with no category yet" : "\(plain(left, books)) in no envelope"
        }
    }

    private func startLeft() -> String {
        let left = leftToAllocate(total, lines)
        return sign(of: left) == .incoming ? cleanAmount(left, places: books.places) : ""
    }

    private func start() async {
        from = seen
        if what == .categories, let c = details.categories {
            lines = c.parts.map { SplitLine(category: $0.categoryId, amount: cleanAmount($0.amount, places: books.places)) }
            do {
                let choices = try await api.categoryChoices(c.kind)
                groups = [PickGroup(title: c.kind == "income" ? "Income categories" : "Expense categories",
                                    options: withUsed(choices, c.parts.map { PickOption(id: $0.categoryId, label: $0.name, balance: nil, icon: $0.icon, tint: $0.tint) }))]
            } catch {
                problem = error.localizedDescription
            }
        } else if let e = details.envelopes {
            lines = e.parts.map { SplitLine(category: $0.envelopeId, amount: cleanAmount($0.amount, places: books.places)) }
            await readEnvelopes()
        }
    }

    private func readEnvelopes() async {
        do {
            let v = try await api.envelopes()
            let open = (v.short + v.rows).map { PickOption(id: $0.envelopeId, label: $0.name, balance: $0.balance) }
            let used = (details.envelopes?.parts ?? []).map { PickOption(id: $0.envelopeId, label: $0.name, balance: $0.balance) }
            groups = [PickGroup(title: "Envelopes", options: withUsed(open, used))]
        } catch {
            problem = error.localizedDescription
        }
    }

    /// The envelope just made is chosen for the whole of the entry.
    private func takeMade() async {
        await readEnvelopes()
        guard lines.isEmpty, let made = groups.first?.options.first else { return }
        lines = [SplitLine(category: made.id, amount: cleanAmount(total, places: books.places))]
    }

    private func save() async throws {
        let parts = lines.compactMap { line -> SplitPart? in
            guard let id = line.category, !line.amount.isEmpty, !isZero(line.amount) else { return nil }
            return SplitPart(id: id, amount: line.amount)
        }
        if what == .categories {
            try await api.setEntryCategories(details.row.id, parts, seen: from)
        } else {
            try await api.setEntryEnvelopes(details.row.id, parts, seen: from)
        }
        Haptics.saved()
    }
}
