import SwiftUI

// Sorting entries (2026-12-20): categories and envelopes are two unrelated things. An entry's expense or income is
// split across zero or more categories (what is left waits on "No category yet"), and money that leaves the budget is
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
                if v.entries.isEmpty {
                    ContentUnavailableView("Everything is sorted", systemImage: "checkmark.circle").pageBlock()
                }
                ForEach(Array(v.entries.enumerated()), id: \.element.id) { i, e in
                    NavigationLink(value: Page.entry(e.id)) {
                        VStack(alignment: .leading, spacing: 4) {
                            EntryRowView(row: e.row, books: books)
                            HStack(spacing: 6) {
                                if !isZero(e.envelopeLeft) { Badge(text: "Envelope · \(plain(e.envelopeLeft, books))") }
                                if !isZero(e.categoryLeft) { Badge(text: "Category · \(plain(e.categoryLeft, books))") }
                            }
                            .padding(.leading, IconGlyph.width + 14)
                            .padding(.bottom, 4)
                        }
                    }
                    .listCardRow(i, of: v.entries.count, tiled: false)
                }
            }
            .pageList()
        }
        .navigationTitle("To sort")
        .navigationBarTitleDisplayMode(.inline)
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

/// Which split a sheet edits.
enum SplitWhat: String, Identifiable {
    case categories, envelopes
    var id: String { rawValue }
}

/// An entry's two parts on its page: Categories (what the money was for) and Envelopes (which part of the budget
/// paid), each with its rows, what is left, and Split.
struct EntryParts: View {
    let details: TransactionDetails
    let books: Books
    let split: (SplitWhat) -> Void

    /// A bill shared with people splits only your share of it: "Categories · your ₹1,000".
    private var yours: String { details.sharedWith.map { " · your " + plain($0.yourShare, books) } ?? "" }

    var body: some View {
        if let c = details.categories, c.kind != "none" {
            Section {
                ForEach(Array(c.parts.enumerated()), id: \.element.id) { i, p in
                    ListRow(icon: p.icon.isEmpty ? nil : p.icon, title: p.name, figure: plain(p.amount, books), tint: p.tint)
                        .listCardRow(i, of: c.parts.count + (isZero(c.left) ? 0 : 1))
                }
                if !isZero(c.left) {
                    ListRow(icon: "circle-dashed", title: "No category yet", figure: plain(c.left, books))
                        .listCardRow(c.parts.count, of: c.parts.count + 1)
                }
                if let reason = c.reason, !c.editable {
                    Text(reason).font(.footnote).foregroundStyle(Tokens.muted).pageBlock()
                }
            } header: {
                PartHeading(title: "Categories" + yours, action: c.editable ? { split(.categories) } : nil)
            }
        }
        if let e = details.envelopes, e.direction != "none" {
            Section {
                ForEach(Array(e.parts.enumerated()), id: \.element.id) { i, p in
                    ListRow(icon: nil, title: p.name, figure: plain(p.amount, books))
                        .listCardRow(i, of: e.parts.count + (isZero(e.left) ? 0 : 1), tiled: false)
                }
                if !isZero(e.left) {
                    ListRow(icon: nil, title: e.direction == "out" ? "Not in an envelope" : "Unallocated",
                            figure: plain(e.left, books))
                        .listCardRow(e.parts.count, of: e.parts.count + 1, tiled: false)
                }
            } header: {
                PartHeading(title: "Envelopes" + yours, action: { split(.envelopes) })
            }
        }
    }
}

private struct PartHeading: View {
    let title: String
    let action: (() -> Void)?
    var body: some View {
        HStack {
            SectionHeading(text: title)
            Spacer()
            if let action {
                Button("Split", action: action).font(.subheadline.weight(.semibold)).foregroundStyle(Tokens.text)
            }
        }
    }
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

    private var total: String {
        what == .categories ? (details.categories?.total ?? "0") : (details.envelopes?.flow ?? "0")
    }

    var body: some View {
        ActionSheet {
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
                        AmountRow(title: "Amount", amount: $line.amount)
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
        .task { await start() }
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
        return sign(of: left) == .incoming ? cleanAmount(left, places: 2) : ""
    }

    private func start() async {
        from = seen
        if what == .categories, let c = details.categories {
            lines = c.parts.map { SplitLine(category: $0.categoryId, amount: cleanAmount($0.amount, places: 2)) }
            do {
                let choices = try await api.categoryChoices(c.kind)
                groups = [PickGroup(title: c.kind == "income" ? "Income categories" : "Expense categories",
                                    options: choices)]
            } catch {
                problem = error.localizedDescription
            }
        } else if let e = details.envelopes {
            lines = e.parts.map { SplitLine(category: $0.envelopeId, amount: cleanAmount($0.amount, places: 2)) }
            do {
                let v = try await api.envelopes()
                groups = [PickGroup(title: "Envelopes", options: (v.short + v.rows).map {
                    PickOption(id: $0.envelopeId, label: $0.name, balance: $0.balance)
                })]
            } catch {
                problem = error.localizedDescription
            }
        }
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
