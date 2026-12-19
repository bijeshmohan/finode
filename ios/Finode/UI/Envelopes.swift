import SwiftUI

// Classic envelopes (docs/developer/envelopes.md, approved 2026-12-17): an envelope is a spending category seen as an
// account outside the ledger. What is in it carries on from month to month; a short envelope stays below zero until
// money is moved in. Every figure is the server's (/api/views/envelopes, /api/views/envelope/{id}); the sheets send
// what was typed and show the server's refusal in its own words.

/// Unallocated's id in the pickers: no envelope.
private let unallocated = "unallocated"

/// "Filled ₹5,000 · 1 Dec" / "Spent ₹412 · today": an envelope's last fill or spend.
func lastLine(_ row: EnvelopeRowRead, _ books: Books) -> String {
    guard let kind = row.lastKind, let amount = row.lastAmount, let day = row.lastDate else { return "Nothing in it yet" }
    let when = day == books.today ? "today" : shortDate(day, today: books.today)
    let what = kind == "fill" ? "Filled" : "Spent"
    return "\(what) \(withCurrency(formatMoney(amount, books.grouping), books.currency)) · \(when)"
}

/// A balance with its sign before the currency; no + for money in an envelope (as on the web).
private func balanceText(_ value: String, _ books: Books) -> String {
    signedMoney(value, books.grouping, books.currency, sign(of: value) == .outgoing ? .outgoing : .none)
}

private func plainMoney(_ value: String, _ books: Books) -> String {
    withCurrency(formatMoney(value, books.grouping).replacingOccurrences(of: minus, with: ""), books.currency)
}

/// A quiet heading over a card of envelopes: "Short · ₹2,403 to cover".
private struct EnvelopeHeading: View {
    let text: String
    var body: some View {
        Text(text)
            .font(.footnote.weight(.semibold))
            .textCase(.uppercase)
            .foregroundStyle(Tokens.muted)
            .padding(.top, 14)
            .accessibilityAddTraits(.isHeader)
    }
}

/// An envelope's row: its icon, name, last fill or spend and the bar of what is left of the last fill; what is in it
/// at the right, red only when short.
struct EnvelopeRowView: View {
    let row: EnvelopeRowRead
    let books: Books

    var body: some View {
        HStack(spacing: 12) {
            IconTile(name: row.icon.isEmpty ? "circle-dashed" : row.icon, tint: row.tint)
            VStack(alignment: .leading, spacing: 4) {
                Text(row.name).foregroundStyle(Tokens.text).lineLimit(1)
                Text(row.short ? "Overspent" : lastLine(row, books)).font(.footnote).foregroundStyle(Tokens.muted).lineLimit(1)
                if !row.short, let percent = row.percent {
                    BudgetBar(percent: max(percent, 2))
                }
            }
            Spacer(minLength: 8)
            Text(balanceText(row.balance, books))
                .font(.figure(15, weight: .semibold))
                .foregroundStyle(row.short ? Tokens.negative : Tokens.text)
                .lineLimit(1)
                .minimumScaleFactor(0.7)
                .layoutPriority(1)
        }
        .padding(.vertical, 6)
        .contentShape(Rectangle())
    }
}

/// What Cover, Fill and Move offer to take money from or put it in: Unallocated, then every envelope with what is in it.
private func pots(unallocatedBalance: String?, _ rows: [EnvelopeRowRead]) -> [PickGroup] {
    [
        PickGroup(title: "", options: [PickOption(id: unallocated, label: "Unallocated", balance: unallocatedBalance)]),
        PickGroup(title: "Envelopes", options: rows.map {
            PickOption(id: $0.categoryId, label: $0.name, balance: $0.balance, icon: $0.icon, tint: $0.tint)
        }),
    ]
}

/// A register line with its place in the register (a day can hold the same line twice).
private struct NumberedLine: Identifiable {
    let id: Int
    let line: EnvelopeLine
}

/// What a move sheet starts with.
private struct Moving: Identifiable {
    let title: String
    let from: String
    let to: String?
    var amount = ""
    var id: String { title }
}

// MARK: - Envelopes page

/// Envelopes: Unallocated as the hero with Fill envelopes, the short envelopes (each with Cover), then every other
/// envelope with what is in it. A row opens the envelope's own page.
struct EnvelopesScreen: View {
    let api: Api
    let books: Books
    let changes: Int
    var changed: () -> Void = {}
    var open: (Page) -> Void = { _ in }
    @State private var reread = 0
    @State private var filling = false
    @State private var moving: Moving?
    @State private var categorising = false
    @State private var adding = false

    var body: some View {
        Loaded(key: "\(changes)-\(reread)", load: { try await api.envelopes() }) { (v: EnvelopesView) in
            List {
                HeroCard {
                    Text("Unallocated").font(.subheadline).foregroundStyle(Tokens.muted)
                    let over = sign(of: v.unallocated) == .outgoing
                    HeroFigure(text: balanceText(v.unallocated, books), color: over ? Tokens.negative : Tokens.text)
                    Text(over ? "Over-allocated by \(plainMoney(v.unallocated, books)) · take some back from an envelope"
                              : "In your accounts and not in any envelope yet.")
                        .font(.footnote).foregroundStyle(over ? Tokens.negative : Tokens.muted)
                    if v.hasBudgetAccounts {
                        Button { filling = true } label: {
                            Label("Fill envelopes", systemImage: "envelope").font(.headline).frame(maxWidth: .infinity)
                        }
                        .buttonStyle(.glassProminent)
                        .controlSize(.large)
                        .padding(.top, 6)
                    } else {
                        Text("No Cash or Credit account yet: envelopes hold the money in them.")
                            .font(.footnote).foregroundStyle(Tokens.muted)
                    }
                }
                .pageBlock()
                .sheet(isPresented: $filling) {
                    FillEnvelopesSheet(api: api, books: books, unallocated: v.unallocated, envelopes: v.short + v.rows,
                                       done: { reread += 1; changed() })
                }
                if v.toCategorise.count > 0 {
                    CategoriseCard(waiting: v.toCategorise, books: books) { categorising = true }.pageBlock()
                }
                if v.showIntro && v.hasBudgetAccounts {
                    Text("Put money in an envelope for each thing you spend on. Spending comes out of it.")
                        .font(.footnote).foregroundStyle(Tokens.muted).pageBlock()
                }
                if !v.short.isEmpty {
                    EnvelopeHeading(text: "Short · \(plainMoney(v.shortTotal, books)) to cover").pageBlock()
                    ForEach(Array(v.short.enumerated()), id: \.element.id) { index, row in
                        HStack(spacing: 10) {
                            NavigationLink(value: Page.envelope(row.categoryId)) { EnvelopeRowView(row: row, books: books) }
                            Button("Cover") {
                                moving = Moving(title: "Cover \(row.name)", from: unallocated, to: row.categoryId,
                                                amount: startAmount(row.balance))
                            }
                            .buttonStyle(.glassProminent)
                            .accessibilityLabel("Cover \(row.name)")
                        }
                        .listCardRow(index, of: v.short.count)
                    }
                }
                if !v.rows.isEmpty {
                    EnvelopeHeading(text: "In envelopes · \(plainMoney(v.inEnvelopes, books))").pageBlock()
                    ForEach(Array(v.rows.enumerated()), id: \.element.id) { index, row in
                        NavigationLink(value: Page.envelope(row.categoryId)) { EnvelopeRowView(row: row, books: books) }
                            .listCardRow(index, of: v.rows.count)
                    }
                } else if v.short.isEmpty && v.hasBudgetAccounts {
                    Text("There are no envelopes yet. Add one with +.")
                        .font(.footnote).foregroundStyle(Tokens.muted).pageBlock()
                }
            }
            .pageList()
            .sheet(item: $moving) { m in
                EnvelopeMoveSheet(api: api, books: books, title: m.title, groups: pots(unallocatedBalance: v.unallocated, v.short + v.rows),
                                  from: m.from, to: m.to, amount: m.amount, done: { reread += 1; changed() })
            }
        }
        .navigationTitle("Envelopes")
        .navigationBarTitleDisplayMode(.large)
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button { adding = true } label: { Image(systemName: "plus") }.accessibilityLabel("New envelope")
            }
            ToolbarSpacer(.fixed, placement: .topBarTrailing)
            ToolbarItem(placement: .topBarTrailing) {
                Button { open(.todo) } label: { Image(systemName: "bell") }.accessibilityLabel("Coming up")
            }
        }
        .sheet(isPresented: $adding) { NewCategorySheet(api: api, tab: "expense", done: { reread += 1; changed() }) }
        .sheet(isPresented: $categorising, onDismiss: { reread += 1 }) {
            CategoriseSheet(api: api, books: books, changed: changed)
        }
    }
}

/// An amount as a sheet starts it: the figure without its sign, or empty for nothing.
private func startAmount(_ value: String) -> String {
    let clean = cleanAmount(value.replacingOccurrences(of: "-", with: "").replacingOccurrences(of: minus, with: ""), places: 2)
    return clean.contains(where: { ("1"..."9").contains($0) }) ? clean : ""
}

// MARK: - One envelope

/// One envelope's page: what is in it, this month's fills, spending and moves out, Fill and Move, then its register
/// by day, each line with what was left in the envelope after it (like an account's page). A spend opens its entry.
struct EnvelopeScreen: View {
    let api: Api
    let books: Books
    let id: String
    let changes: Int
    let changed: () -> Void
    @State private var reread = 0
    @State private var moving: Moving?
    @State private var editing = false
    @State private var asking = false
    @State private var months = false
    @State private var problem: String?
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        Loaded(key: "\(id)-\(changes)-\(reread)", load: { try await api.envelope(id) }) { (v: EnvelopeView) in
            let me = v.envelope
            List {
                HeroCard {
                    HStack(spacing: 12) {
                        IconTile(name: me.icon.isEmpty ? "circle-dashed" : me.icon, tint: me.tint)
                        Text(me.name).font(.title3.weight(.semibold)).foregroundStyle(Tokens.text).lineLimit(2)
                    }
                    Text("In this envelope").font(.subheadline).foregroundStyle(Tokens.muted).padding(.top, 4)
                    HeroFigure(text: balanceText(me.balance, books), color: me.short ? Tokens.negative : Tokens.text)
                    Text(facts(v)).font(.footnote).foregroundStyle(Tokens.muted)
                    if !v.closed {
                        HStack(spacing: 10) {
                            Button {
                                moving = Moving(title: "Fill \(me.name)", from: unallocated, to: me.categoryId)
                            } label: { Label("Fill", systemImage: "plus").frame(maxWidth: .infinity) }
                                .buttonStyle(.glassProminent)
                            Button {
                                moving = Moving(title: "Move from \(me.name)", from: me.categoryId, to: v.others.first?.categoryId)
                            } label: { Label("Move", systemImage: "arrow.right").frame(maxWidth: .infinity) }
                                .buttonStyle(.glass)
                        }
                        .controlSize(.large)
                        .padding(.top, 6)
                    }
                }
                .pageBlock()
                if v.lines.isEmpty {
                    Text("Nothing has gone in or out of this envelope yet.").font(.footnote).foregroundStyle(Tokens.muted).pageBlock()
                }
                let numbered = v.lines.enumerated().map { NumberedLine(id: $0.offset, line: $0.element) }
                ForEach(byDay(numbered, date: { $0.line.date }), id: \.day) { day in
                    Section {
                        ForEach(day.rows) { item in
                            line(item.line)
                                .cardRow(first: item.id == day.rows.first?.id, last: item.id == day.rows.last?.id, textInset: 0)
                        }
                    } header: {
                        DayHeader(date: day.day, books: books)
                    }
                }
            }
            .pageList()
            .sheet(item: $moving) { m in
                EnvelopeMoveSheet(api: api, books: books, title: m.title,
                                  groups: pots(unallocatedBalance: nil, [me] + v.others),
                                  from: m.from, to: m.to, amount: m.amount, done: { reread += 1; changed() })
            }
        }
        .navigationTitle("")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            // The envelope's name, icon and note are edited here, and it is deleted here: envelopes are the spending
            // categories (2026-12-17), so the Categories tab keeps only income.
            ToolbarItem(placement: .topBarTrailing) {
                Menu {
                    Button("Edit envelope", systemImage: "pencil") { editing = true }
                    Button("Spending by month", systemImage: "calendar") { months = true }
                    Button("Delete envelope", systemImage: "trash", role: .destructive) { asking = true }
                } label: {
                    Image(systemName: "ellipsis")
                }
                .accessibilityLabel("More")
            }
        }
        .navigationDestination(isPresented: $months) {
            CategoryScreen(api: api, books: books, id: id, changes: changes, changed: changed)
        }
        .sheet(isPresented: $editing) {
            CategoryFormSheet(api: api, tab: "expense", categoryId: id, done: { reread += 1; changed() })
        }
        .alert("Delete this envelope?", isPresented: $asking) {
            Button("Delete", role: .destructive) {
                Task {
                    do {
                        _ = try await api.deleteCategory(id)
                        changed()
                        dismiss()
                    } catch {
                        problem = error.localizedDescription
                    }
                }
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("An unused envelope goes for good. One with entries or a recurring rule is closed instead.")
        }
        .alert("Couldn't delete", isPresented: Binding(get: { problem != nil }, set: { if !$0 { problem = nil } })) {
            Button("OK", role: .cancel) {}
        } message: {
            Text(problem ?? "")
        }
    }

    private func facts(_ v: EnvelopeView) -> String {
        var parts = ["Filled \(plainMoney(v.filledThisMonth, books)) this month", "spent \(plainMoney(v.spentThisMonth, books))"]
        if sign(of: v.movedOutThisMonth) != .none { parts.append("moved out \(plainMoney(v.movedOutThisMonth, books))") }
        return parts.joined(separator: " · ")
    }

    /// A register line: what happened and what was left after it; spending stays plain ink, as in every list.
    @ViewBuilder private func line(_ l: EnvelopeLine) -> some View {
        let row = ListRow(icon: nil, title: l.title, line: "\(balanceText(l.balance, books)) left",
                          figure: balanceText(l.amount, books))
        if let entry = l.transactionId {
            NavigationLink(value: Page.entry(entry)) { row }
        } else {
            row
        }
    }
}

// MARK: - Sheets

/// Cover, Fill and Move: money from one pot to another (Unallocated or an envelope). Taking more than an envelope holds
/// asks first ("it will be short"), then sends it anyway.
struct EnvelopeMoveSheet: View {
    let api: Api
    let books: Books
    let title: String
    let groups: [PickGroup]
    let done: () -> Void
    @State private var from: String?
    @State private var to: String?
    @State private var amount: String
    @State private var short = false

    init(api: Api, books: Books, title: String, groups: [PickGroup], from: String?, to: String?, amount: String = "",
         done: @escaping () -> Void) {
        self.api = api
        self.books = books
        self.title = title
        self.groups = groups
        self.done = done
        _from = State(initialValue: from)
        _to = State(initialValue: to)
        _amount = State(initialValue: amount)
    }

    var body: some View {
        ActionSheet {
            ActionForm(title: title, button: short ? "Move anyway" : "Move money", check: {
                if from == nil || to == nil { return "Choose where the money comes from and goes" }
                if from == to { return "Choose two different places" }
                if amount.isEmpty { return "Enter an amount" }
                return nil
            }, save: save, done: done) {
                Section {
                    PickRow(title: "From", groups: groups, books: books, selection: $from)
                    PickRow(title: "To", groups: groups, books: books, selection: $to)
                    AmountRow(title: "Amount", amount: $amount)
                } footer: {
                    if short {
                        Text("That is more than \(name(from)) holds: it will be short. Move it anyway?")
                            .foregroundStyle(Tokens.negative)
                    }
                }
            }
        }
        .onChange(of: amount) { _, _ in short = false }
        .onChange(of: from) { _, _ in short = false }
    }

    private func name(_ id: String?) -> String {
        groups.flatMap(\.options).first { $0.id == id }?.label ?? "the envelope"
    }

    private func save() async throws {
        let body = EnvelopeMoveBody(fromCategoryId: from == unallocated ? nil : from,
                                    toCategoryId: to == unallocated ? nil : to,
                                    amount: amount, allowShort: short)
        do {
            try await api.moveEnvelopeMoney(body)
        } catch let refused as ApiError where !short && refused.message.contains("would leave it short") {
            short = true
            throw ApiError(message: "Tap Move anyway to take it all the same.")
        }
    }
}

/// Fill envelopes: every envelope with an amount to put in from Unallocated, and "Same as last fill" per envelope and
/// for all of them at once.
struct FillEnvelopesSheet: View {
    let api: Api
    let books: Books
    let unallocated: String
    let envelopes: [EnvelopeRowRead]
    let done: () -> Void
    @State private var amounts: [String: String] = [:]

    private func lastFill(_ e: EnvelopeRowRead) -> String? {
        e.lastKind == "fill" ? e.lastAmount.map(startAmount) : nil
    }

    var body: some View {
        ActionSheet {
            ActionForm(title: "Fill envelopes", button: "Fill envelopes", check: {
                amounts.values.contains { !$0.isEmpty } ? nil : "Enter an amount for at least one envelope"
            }, save: {
                try await api.fillEnvelopes(amounts.filter { !$0.value.isEmpty })
            }, done: done) {
                Section {
                    LabeledContent("Unallocated", value: balanceText(unallocated, books))
                    let withLast = envelopes.filter { lastFill($0) != nil }
                    if !withLast.isEmpty {
                        Button("Same as last fill for all") {
                            for e in withLast { amounts[e.categoryId] = lastFill(e) ?? "" }
                        }
                    }
                }
                Section {
                    ForEach(envelopes) { e in
                        VStack(alignment: .leading, spacing: 6) {
                            HStack(spacing: 10) {
                                IconTile(name: e.icon.isEmpty ? "circle-dashed" : e.icon, size: 32, tint: e.tint)
                                Text(e.name).foregroundStyle(Tokens.text).lineLimit(1)
                                Spacer(minLength: 8)
                                Text(balanceText(e.balance, books)).font(.figure(13))
                                    .foregroundStyle(e.short ? Tokens.negative : Tokens.muted)
                            }
                            AmountRow(title: "Fill \(e.name)", amount: Binding(
                                get: { amounts[e.categoryId] ?? "" },
                                set: { amounts[e.categoryId] = $0 }))
                            if let last = lastFill(e) {
                                Button("Same as last fill · \(plainMoney(last, books))") { amounts[e.categoryId] = last }
                                    .font(.footnote)
                                    .buttonStyle(.borderless)
                            }
                        }
                        .padding(.vertical, 4)
                    }
                }
            }
        }
    }
}
