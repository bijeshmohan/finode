import SwiftUI

// Classic envelopes (docs/developer/envelopes.md, approved 2026-12-17): an envelope is a spending category seen as an
// account outside the ledger. What is in it carries on from month to month; a short envelope stays below zero until
// money is moved in. Every figure is the server's (/api/views/envelopes, /api/views/envelope/{id}); the sheets send
// what was typed and show the server's refusal in its own words.

/// Unallocated's id in the pickers: no envelope.
private let unallocated = "unallocated"

/// What Credit Dues (finode's own envelope) says under its name. It keeps money for what is owed on credit; money
/// moved out of it (living on credit for a while) leaves it short, like any envelope, until covered.
func creditLine(_ row: EnvelopeRowRead, money: (String) -> String) -> String {
    if row.short {
        let held = sign(of: row.balance) == .outgoing ? "0" : row.balance
        return "Holds \(money(held)) of \(money(row.owed ?? "0")) owed"
    }
    switch sign(of: row.balance) {
    case .outgoing: return "You have paid more than you owe"
    case .none: return "Nothing owed on credit"
    default: return "Kept for what you owe on credit"
    }
}

/// The figure an envelope's row shows: what is in it, or for a short Credit Dues what it is short by (below zero).
func rowFigure(_ row: EnvelopeRowRead) -> String {
    row.owed != nil && row.short ? "-\(row.toCover ?? "0")" : row.balance
}

/// A balance with its sign before the currency; no + for money in an envelope (as on the web).
private func balanceText(_ value: String, _ books: Books) -> String {
    signedMoney(value, books.grouping, books.currency, sign(of: value) == .outgoing ? .outgoing : .none)
}

private func plainMoney(_ value: String, _ books: Books) -> String {
    withCurrency(formatMoney(value, books.grouping).replacingOccurrences(of: minus, with: ""), books.currency)
}

/// A quiet heading over the card of envelopes, with what they hold together at the right.
private struct EnvelopeHeading: View {
    let text: String
    let total: String
    /// It starts the page, right under the title.
    var leads = false
    var body: some View {
        HStack {
            Text(text)
            Spacer(minLength: 8)
            Text(total).monospacedDigit()
        }
        .font(.footnote.weight(.semibold))
        .foregroundStyle(Tokens.muted)
        .padding(.top, leads ? 0 : 14)
        .accessibilityElement(children: .combine)
        .accessibilityAddTraits(.isHeader)
    }
}

/// An envelope's row (2026-12-23): its name over a short bar of what is left of the last fill, and what is in it at the
/// right, red only when short. The bar has one length, so the envelopes compare. No icon: those are a category's (the
/// owner's rule, 2026-12-23).
struct EnvelopeRowView: View {
    let row: EnvelopeRowRead
    let books: Books

    var body: some View {
        HStack(spacing: 12) {
            VStack(alignment: .leading, spacing: 6) {
                Text(row.name).foregroundStyle(Tokens.text).lineLimit(1)
                if !row.short, let percent = row.percent {
                    BudgetBar(percent: max(percent, 2)).frame(maxWidth: 132)
                }
            }
            Spacer(minLength: 8)
            EnvelopeFigure(text: balanceText(rowFigure(row), books), short: row.short)
        }
        .frame(minHeight: 40)
        .padding(.vertical, 6)
        .contentShape(Rectangle())
    }
}

/// The figure at the right of a line on the Envelopes page.
private struct EnvelopeFigure: View {
    let text: String
    var short = false
    var body: some View {
        Text(text)
            .font(.figure(15, weight: .semibold))
            .foregroundStyle(short ? Tokens.negative : Tokens.text)
            .lineLimit(1)
            .minimumScaleFactor(0.7)
            .layoutPriority(1)
    }
}

/// A line's one action, as a pill: ink for the lead (Fill, Take back), quiet for the rest. Its colours are set here, so
/// they hold in dark mode.
private struct PillLabel: View {
    let text: String
    var lead = false
    var body: some View {
        Text(text)
            .font(.subheadline.weight(.semibold))
            .foregroundStyle(lead ? Tokens.bg : Tokens.text)
            .lineLimit(1)
            .fixedSize()
            .padding(.horizontal, 14)
            .frame(minWidth: 74, minHeight: 34)
            .background(lead ? Tokens.text : Tokens.surface2, in: Capsule())
            .contentShape(Capsule())
    }
}

/// What needs the person on the Envelopes page, a line each with its one action, in this order; none when nothing does
/// (the owner's choice, 2026-12-23: no card saying ₹0).
enum EnvelopeNeed: Identifiable, Equatable {
    case unallocated(String)
    case short(EnvelopeRowRead)
    case sort(count: Int, total: String)

    var id: String {
        switch self {
        case .unallocated: "unallocated"
        case let .short(row): "short-\(row.envelopeId)"
        case .sort: "sort"
        }
    }

    static func all(_ v: EnvelopesView) -> [EnvelopeNeed] {
        var needs: [EnvelopeNeed] = []
        if sign(of: v.unallocated) != .none { needs.append(.unallocated(v.unallocated)) }
        // Credit Dues goes short once money was moved out of it: it is covered with the other short envelopes.
        if let credit = v.credit, credit.short { needs.append(.short(credit)) }
        needs += v.short.map { .short($0) }
        if let count = v.toSort, count > 0 { needs.append(.sort(count: count, total: v.toFileTotal ?? "0")) }
        return needs
    }
}

extension EnvelopesView {
    /// The envelope holding most, when one holds anything (the server sends the fullest first): where Take back starts,
    /// and Cover when nothing is unallocated.
    var fullest: EnvelopeRowRead? { rows.first { sign(of: $0.balance) == .incoming } }

    /// Credit Dues on its own line: while it holds anything and is not short.
    var creditLineRow: EnvelopeRowRead? {
        guard let credit, !credit.short, sign(of: credit.balance) != .none else { return nil }
        return credit
    }
}

/// What Cover, Fill and Move offer to take money from or put it in: Unallocated, then every envelope with what is in it.
private func pots(unallocatedBalance: String?, _ rows: [EnvelopeRowRead]) -> [PickGroup] {
    [
        PickGroup(title: "", options: [PickOption(id: unallocated, label: "Unallocated", balance: unallocatedBalance)]),
        PickGroup(title: "Envelopes", options: rows.map {
            PickOption(id: $0.envelopeId, label: $0.name, balance: $0.balance)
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

/// Envelopes ("Just the envelopes", the owner's choice, 2026-12-23): no hero. One card at the top holds only what needs
/// the person and is not there when nothing does; then every other envelope with what is in it, then Credit Dues while
/// it holds anything. A row opens the envelope's own page.
struct EnvelopesScreen: View {
    let api: Api
    let books: Books
    let changes: Int
    var changed: () -> Void = {}
    var open: (Page) -> Void = { _ in }
    @State private var reread = 0
    @State private var filling = false
    @State private var moving: Moving?
    @State private var adding = false

    var body: some View {
        Loaded(key: "\(changes)-\(reread)", load: { try await api.envelopes() }) { (v: EnvelopesView) in
            List {
                let needs = EnvelopeNeed.all(v)
                ForEach(Array(needs.enumerated()), id: \.element.id) { index, need in
                    line(need, v).listCardRow(index, of: needs.count, tiled: false, leads: true)
                }
                if !v.hasBudgetAccounts {
                    Text("No Cash or Credit account yet: envelopes hold the money in them. Add one on Accounts.")
                        .font(.footnote).foregroundStyle(Tokens.muted).pageBlock()
                }
                if v.showIntro && v.hasBudgetAccounts {
                    Text("Put money in an envelope for each thing you spend on. Spending comes out of it.")
                        .font(.footnote).foregroundStyle(Tokens.muted).pageBlock()
                }
                if !v.rows.isEmpty {
                    let leads = needs.isEmpty && !v.showIntro
                    EnvelopeHeading(text: "In envelopes", total: plainMoney(v.inEnvelopes, books), leads: leads).pageBlock(leads: leads)
                    ForEach(Array(v.rows.enumerated()), id: \.element.id) { index, row in
                        NavigationLink(value: Page.envelope(row.envelopeId)) { EnvelopeRowView(row: row, books: books) }
                            .listCardRow(index, of: v.rows.count, tiled: false)
                    }
                } else if v.short.isEmpty && v.hasBudgetAccounts {
                    Text("There are no envelopes yet. Add one with +.")
                        .font(.footnote).foregroundStyle(Tokens.muted).pageBlock()
                }
                // finode's own: entries fill and empty it; its page moves money in and out.
                if let credit = v.creditLineRow {
                    Color.clear.frame(height: 6).pageBlock().accessibilityHidden(true)
                    NavigationLink(value: Page.envelope(credit.envelopeId)) { EnvelopeRowView(row: credit, books: books) }
                        .listCardRow(0, of: 1, tiled: false)
                }
            }
            .pageList()
            // A heading's row as tall as its words: at a row's usual height it would sit lower under the title.
            .environment(\.defaultMinListRowHeight, 1)
            .sheet(isPresented: $filling) {
                FillEnvelopesSheet(api: api, books: books, unallocated: v.unallocated, envelopes: v.short + v.rows,
                                   done: { reread += 1; changed() })
            }
            .sheet(item: $moving) { m in
                EnvelopeMoveSheet(api: api, books: books, title: m.title, groups: pots(unallocatedBalance: v.unallocated, v.short + v.rows + (v.credit.map { [$0] } ?? [])),
                                  from: m.from, to: m.to, amount: m.amount, done: { reread += 1; changed() })
            }
        }
        .navigationTitle("Envelopes")
        .bigTitle()
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button { adding = true } label: { Image(systemName: "plus") }.accessibilityLabel("New envelope")
            }
            ToolbarSpacer(.fixed, placement: .topBarTrailing)
            ToolbarItem(placement: .topBarTrailing) {
                Button { open(.todo) } label: { Image(systemName: "bell") }.accessibilityLabel("Coming up")
            }
        }
        .sheet(isPresented: $adding) { EnvelopeFormSheet(api: api, done: { reread += 1; changed() }) }
    }

    @ViewBuilder private func line(_ need: EnvelopeNeed, _ v: EnvelopesView) -> some View {
        switch need {
        case let .unallocated(amount):
            let over = sign(of: amount) == .outgoing
            HStack(spacing: 12) {
                Text("Unallocated").foregroundStyle(Tokens.text).lineLimit(1)
                Spacer(minLength: 8)
                EnvelopeFigure(text: balanceText(amount, books), short: over)
                if over, let fullest = v.fullest {
                    Button {
                        moving = Moving(title: "Take back", from: fullest.envelopeId, to: unallocated, amount: startAmount(amount))
                    } label: { PillLabel(text: "Take back", lead: true) }
                        .buttonStyle(.plain)
                } else if !over, v.hasBudgetAccounts, !(v.short + v.rows).isEmpty {
                    Button { filling = true } label: { PillLabel(text: "Fill", lead: true) }
                        .buttonStyle(.plain)
                        .accessibilityLabel("Fill envelopes")
                }
            }
            .frame(minHeight: 40)
            .padding(.vertical, 6)
        case let .short(row):
            HStack(spacing: 12) {
                NavigationLink(value: Page.envelope(row.envelopeId)) { EnvelopeRowView(row: row, books: books) }
                Button {
                    // With nothing in Unallocated the money has to come out of an envelope: the fullest, to begin with.
                    let from = sign(of: v.unallocated) == .incoming ? unallocated : v.fullest?.envelopeId ?? unallocated
                    moving = Moving(title: "Cover \(row.name)", from: from, to: row.envelopeId,
                                    amount: startAmount(row.toCover ?? row.balance))
                } label: { PillLabel(text: "Cover") }
                    .buttonStyle(.plain)
                    .accessibilityLabel("Cover \(row.name)")
            }
        case let .sort(count, total):
            NavigationLink(value: Page.toSort) {
                HStack(spacing: 12) {
                    Text(count == 1 ? "1 entry to sort" : "\(count) entries to sort").foregroundStyle(Tokens.text).lineLimit(1)
                    Spacer(minLength: 8)
                    if sign(of: total) != .none { EnvelopeFigure(text: plainMoney(total, books)) }
                    PillLabel(text: "Sort").accessibilityHidden(true)
                }
                .frame(minHeight: 40)
                .padding(.vertical, 6)
                .contentShape(Rectangle())
            }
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
    @State private var merging = false
    @State private var merged = false
    @State private var problem: String?
    @State private var system = true
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        Loaded(key: "\(id)-\(changes)-\(reread)", load: { try await api.envelope(id) }) { (v: EnvelopeView) in
            let me = v.envelope
            let own = v.system ?? false
            List {
                HeroCard {
                    Text(me.name).font(.title3.weight(.semibold)).foregroundStyle(Tokens.text).lineLimit(2)
                    Text(own ? creditLine(me, money: { plainMoney($0, books) }) : "In this envelope").font(.subheadline).foregroundStyle(Tokens.muted).padding(.top, 4)
                    HeroFigure(text: balanceText(me.balance, books), color: me.short ? Tokens.negative : Tokens.text)
                    Text(facts(v)).font(.footnote).foregroundStyle(Tokens.muted)
                    // Credit Dues has Fill and Move too (2026-12-23); a short one is covered by its shortfall.
                    if !v.closed {
                        let fill = own && me.short ? "Cover" : "Fill"
                        HStack(spacing: 10) {
                            Button {
                                moving = Moving(title: "\(fill) \(me.name)", from: unallocated, to: me.envelopeId,
                                                amount: me.short ? startAmount(me.toCover ?? me.balance) : "")
                            } label: { Label(fill, systemImage: "plus").frame(maxWidth: .infinity) }
                                .buttonStyle(.inkProminent)
                            Button {
                                moving = Moving(title: "Move from \(me.name)", from: me.envelopeId, to: v.others.first?.envelopeId)
                            } label: { Label("Move", systemImage: "arrow.right").frame(maxWidth: .infinity) }
                                .buttonStyle(.glass)
                        }
                        .controlSize(.large)
                        .padding(.top, 6)
                    }
                }
                .pageBlock(leads: true)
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
            .onChange(of: own, initial: true) { _, now in system = now }
            .sheet(item: $moving) { m in
                EnvelopeMoveSheet(api: api, books: books, title: m.title,
                                  groups: pots(unallocatedBalance: nil, [me] + v.others + (v.credit.map { [$0] } ?? [])),
                                  from: m.from, to: m.to, amount: m.amount, done: { reread += 1; changed() })
            }
            // Once merged this envelope is gone: the page closes after the sheet has.
            .sheet(isPresented: $merging, onDismiss: {
                guard merged else { return }
                changed()
                dismiss()
            }) {
                EnvelopeMergeSheet(api: api, books: books, envelope: me, others: v.others, done: { merged = true })
            }
        }
        .navigationTitle("")
        .navigationBarTitleDisplayMode(.inline)
        .toolbar {
            // The envelope's name and note are edited here, and it is deleted here: envelopes are apart from
            // categories (2026-12-19).
            // finode's own has no menu.
            if !system {
                ToolbarItem(placement: .topBarTrailing) {
                    Menu {
                        Button("Edit envelope", systemImage: "pencil") { editing = true }
                        Button("Merge into…", systemImage: "arrow.triangle.merge") { merging = true }
                        Button("Delete envelope", systemImage: "trash", role: .destructive) { asking = true }
                    } label: {
                        Image(systemName: "ellipsis")
                    }
                    .accessibilityLabel("More")
                }
            }
        }
        .sheet(isPresented: $editing) {
            EnvelopeFormSheet(api: api, envelopeId: id, done: { reread += 1; changed() })
        }
        .alert("Delete this envelope?", isPresented: $asking) {
            Button("Delete", role: .destructive) {
                Task {
                    do {
                        _ = try await api.deleteEnvelope(id)
                        changed()
                        dismiss()
                    } catch {
                        problem = error.localizedDescription
                    }
                }
            }
            Button("Cancel", role: .cancel) {}
        } message: {
            Text("An unused envelope goes for good. One with entries is closed instead.")
        }
        .alert("Couldn't delete", isPresented: Binding(get: { problem != nil }, set: { if !$0 { problem = nil } })) {
            Button("OK", role: .cancel) {}
        } message: {
            Text(problem ?? "")
        }
    }

    private func facts(_ v: EnvelopeView) -> String {
        if v.system ?? false {
            return "Kept \(plainMoney(v.filledThisMonth, books)) this month · repaid \(plainMoney(v.spentThisMonth, books))"
        }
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
        let body = EnvelopeMoveBody(fromEnvelopeId: from == unallocated ? nil : from,
                                    toEnvelopeId: to == unallocated ? nil : to,
                                    amount: amount, allowShort: short)
        do {
            try await api.moveEnvelopeMoney(body)
        } catch let refused as ApiError where !short && refused.message.contains("would leave it short") {
            short = true
            throw ApiError(message: "Tap Move anyway to take it all the same.")
        }
    }
}

/// Merging an envelope into another: the one that stays is picked, the server says what it will hold (a dry run), then
/// it is done.
struct EnvelopeMergeSheet: View {
    let api: Api
    let books: Books
    let envelope: EnvelopeRowRead
    let others: [EnvelopeRowRead]
    let done: () -> Void
    @State private var into: String?
    @State private var preview: EnvelopeMerge?
    @State private var problem: String?

    private var groups: [PickGroup] {
        [PickGroup(title: "Envelopes", options: others.map {
            PickOption(id: $0.envelopeId, label: $0.name, balance: $0.balance)
        })]
    }

    var body: some View {
        ActionSheet {
            ActionForm(title: "Merge \(envelope.name)", button: preview.map { "Merge into \($0.into)" } ?? "Merge", check: {
                if others.isEmpty { return "There is no other envelope to merge into" }
                if into == nil { return "Choose the envelope to keep" }
                return preview == nil ? "Wait for what will move" : nil
            }, save: save, done: done) {
                Section {
                    PickRow(title: "Into", groups: groups, books: books, selection: $into)
                } footer: {
                    if let problem { Text(problem).foregroundStyle(Tokens.danger) }
                }
                if let preview {
                    Section {
                        LabeledContent(preview.source, value: balanceText(preview.balanceMoved, books))
                        LabeledContent(preview.into, value: balanceText(preview.intoBalance, books))
                        LabeledContent("\(preview.into) after merging", value: balanceText(preview.balanceAfter, books))
                    } footer: {
                        Text(preview.says)
                    }
                }
            }
        }
        .task(id: into) {
            preview = nil
            problem = nil
            guard let into else { return }
            do {
                let found = try await api.mergeEnvelope(envelope.envelopeId, into: into, dryRun: true)
                if !Task.isCancelled { preview = found }
            } catch {
                if !Task.isCancelled { problem = error.localizedDescription }
            }
        }
    }

    private func save() async throws {
        guard let into else { return }
        try await api.mergeEnvelope(envelope.envelopeId, into: into)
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
                            for e in withLast { amounts[e.envelopeId] = lastFill(e) ?? "" }
                        }
                    }
                }
                Section {
                    ForEach(envelopes) { e in
                        VStack(alignment: .leading, spacing: 6) {
                            HStack(spacing: 10) {
                                Text(e.name).foregroundStyle(Tokens.text).lineLimit(1)
                                Spacer(minLength: 8)
                                Text(balanceText(e.balance, books)).font(.figure(13))
                                    .foregroundStyle(e.short ? Tokens.negative : Tokens.muted)
                            }
                            AmountRow(title: "Fill \(e.name)", amount: Binding(
                                get: { amounts[e.envelopeId] ?? "" },
                                set: { amounts[e.envelopeId] = $0 }))
                            if let last = lastFill(e) {
                                Button("Same as last fill · \(plainMoney(last, books))") { amounts[e.envelopeId] = last }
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
