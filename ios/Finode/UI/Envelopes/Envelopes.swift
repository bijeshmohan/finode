import SwiftUI

// Classic envelopes (docs/developer/reference/budget.md, approved 2026-12-17): an envelope is a part of the budget
// seen as an account outside the ledger. What is in it carries on from month to month; a short envelope stays below zero until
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

/// An envelope's row (2026-12-23): its name over a short bar of what is left of the last fill, and what is in it at the
/// right, red only when short. The bar has one length, so the envelopes compare. No icon: those are a category's (the
/// owner's rule, 2026-12-23).
struct EnvelopeRowView: View {
    let row: EnvelopeRowRead
    let books: Books

    var body: some View {
        RowStack {
            VStack(alignment: .leading, spacing: 6) {
                Text(row.name).foregroundStyle(Tokens.text).lineLimit(1)
                if !row.short, let percent = row.percent {
                    BudgetBar(percent: max(percent, 2)).frame(maxWidth: 132)
                }
            }
            Spacer(minLength: 8)
            EnvelopeFigure(text: balanceText(rowFigure(row), books), short: row.short)
        }
        .contentShape(Rectangle())
    }
}

/// The figure at the right of a line on the Envelopes page.
private struct EnvelopeFigure: View {
    let text: String
    var short = false
    var body: some View {
        Text(text)
            .font(.figure(.callout, weight: .semibold))
            .foregroundStyle(short ? Tokens.negative : Tokens.text)
            .lineLimit(1)
            .minimumScaleFactor(0.7)
            .layoutPriority(1)
    }
}

/// The words on a line's one action, all as wide as the widest short one so the figures beside them line up.
private struct LineActionLabel: View {
    let text: String
    init(_ text: String) { self.text = text }
    var body: some View { Text(text).font(.subheadline.weight(.semibold)).lineLimit(1).fixedSize().frame(minWidth: 44) }
}

private extension View {
    /// iOS's small capsule button, in ink for the lead (Fill, Take back) and quiet for the rest. The label's colour on
    /// ink is set here, so it holds in dark mode.
    @ViewBuilder func lineAction(lead: Bool = false) -> some View {
        if lead {
            foregroundStyle(Tokens.bg).buttonStyle(.borderedProminent).tint(Tokens.text).buttonBorderShape(.capsule).controlSize(.small)
        } else {
            foregroundStyle(Tokens.text).buttonStyle(.bordered).buttonBorderShape(.capsule).controlSize(.small)
        }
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

/// The name a new envelope's form starts with; empty: none yet.
private struct NewEnvelopeOf: Identifiable {
    let name: String
    var id: String { name }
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
    @State private var adding: NewEnvelopeOf?
    /// Add account, before there is any account to budget with.
    @State private var addingAccount = false
    /// Nothing was put in the books yet: someone who has them in an account may sign in instead.
    @State private var fresh = false

    var body: some View {
        Loaded(key: "\(changes)-\(reread)", load: { try await api.envelopes() }) { (v: EnvelopesView) in
            let needs = EnvelopeNeed.all(v)
            let empty = !v.hasBudgetAccounts || v.rows.isEmpty && v.short.isEmpty
            // In the middle of the page when it is all there is, else under what is there.
            let alone = needs.isEmpty && v.rows.isEmpty && v.creditLineRow == nil
            List {
                // Each line has its button, so none has a › as well.
                if !needs.isEmpty { Section { ForEach(needs) { line($0, v) } }.navigationLinkIndicatorVisibility(.hidden) }
                if empty && !alone { nothing(v).padding(.vertical, 40).onPaper() }
                if v.showIntro && !v.rows.isEmpty {
                    Text("Put money in an envelope for each thing you spend on. Spending comes out of it.")
                        .foregroundStyle(Tokens.muted)
                }
                if !v.rows.isEmpty {
                    Section {
                        ForEach(v.rows) { row in
                            NavigationLink(value: Page.envelope(row.envelopeId)) { EnvelopeRowView(row: row, books: books) }
                        }
                    } header: {
                        TotalHeader(text: "In envelopes", total: plainMoney(v.inEnvelopes, books))
                    }
                }
                // finode's own: entries fill and empty it; its page moves money in and out.
                if let credit = v.creditLineRow {
                    Section {
                        NavigationLink(value: Page.envelope(credit.envelopeId)) { EnvelopeRowView(row: credit, books: books) }
                    }
                }
            }
            .pageList()
            .whenEmpty(empty && alone) { nothing(v) }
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
                Button { adding = NewEnvelopeOf(name: "") } label: { Image(systemName: "plus") }.accessibilityLabel("New envelope")
            }
            ToolbarSpacer(.fixed, placement: .topBarTrailing)
            ToolbarItem(placement: .topBarTrailing) {
                Button { open(.todo) } label: { Image(systemName: "bell") }.accessibilityLabel("Coming up")
            }
        }
        .sheet(item: $adding) { new in EnvelopeFormSheet(api: api, startName: new.name, done: { reread += 1; changed() }) }
        .sheet(isPresented: $addingAccount) { NewAccountSheet(api: api, done: { reread += 1; changed() }) }
    }

    /// The first step: an account to share out the money of, then an envelope, with a few names to start from (only
    /// names: an idea fills in nothing else; the owner's choice, 2026-12-25).
    @ViewBuilder private func nothing(_ v: EnvelopesView) -> some View {
        if v.hasBudgetAccounts {
            EmptyPage(symbol: "envelope", title: "Make your first envelope",
                      text: "An envelope holds money for one thing. What you spend on it comes out of it.") {
                VStack(spacing: 20) {
                    let column = GridItem(.adaptive(minimum: 124), spacing: 10)
                    LazyVGrid(columns: [column], spacing: 10) {
                        ForEach(["Groceries", "Rent", "Eating out", "Travel"], id: \.self) { name in
                            Button { adding = NewEnvelopeOf(name: name) } label: {
                                Label(name, systemImage: "plus").font(.subheadline.weight(.medium)).lineLimit(1).frame(maxWidth: .infinity)
                            }
                            .buttonStyle(.bordered).buttonBorderShape(.capsule).controlSize(.regular)
                        }
                    }
                    .frame(maxWidth: 290)
                    Button("New envelope") { adding = NewEnvelopeOf(name: "") }.buttonStyle(.inkProminent)
                }
            }
        } else {
            EmptyPage(symbol: "envelope", title: "Add your first account",
                      text: "Envelopes share out the money in your accounts. Start with your bank account or the cash you have.") {
                VStack(spacing: 14) {
                    Button("Add account") { addingAccount = true }.buttonStyle(.inkProminent)
                    if fresh { Button("I already use finode") { open(.signIn(new: false)) }.buttonStyle(.plain).fontWeight(.semibold) }
                }
                .task(id: changes) { fresh = await !api.begun() }
            }
        }
    }

    @ViewBuilder private func line(_ need: EnvelopeNeed, _ v: EnvelopesView) -> some View {
        switch need {
        case let .unallocated(amount):
            let over = sign(of: amount) == .outgoing
            RowStack {
                Text("Unallocated").foregroundStyle(Tokens.text).lineLimit(1)
                Spacer(minLength: 8)
                EnvelopeFigure(text: balanceText(amount, books), short: over)
                if over, let fullest = v.fullest {
                    Button {
                        moving = Moving(title: "Take back", from: fullest.envelopeId, to: unallocated, amount: startAmount(amount))
                    } label: { LineActionLabel("Take back") }
                        .lineAction(lead: true)
                } else if !over, v.hasBudgetAccounts, !(v.short + v.rows).isEmpty {
                    Button { filling = true } label: { LineActionLabel("Fill") }
                        .lineAction(lead: true)
                        .accessibilityLabel("Fill envelopes")
                }
            }
        case let .short(row):
            RowStack {
                NavigationLink(value: Page.envelope(row.envelopeId)) { EnvelopeRowView(row: row, books: books) }
                Button {
                    // With nothing in Unallocated the money has to come out of an envelope: the fullest, to begin with.
                    let from = sign(of: v.unallocated) == .incoming ? unallocated : v.fullest?.envelopeId ?? unallocated
                    moving = Moving(title: "Cover \(row.name)", from: from, to: row.envelopeId,
                                    amount: startAmount(row.toCover ?? row.balance))
                } label: { LineActionLabel("Cover") }
                    .lineAction()
                    .accessibilityLabel("Cover \(row.name)")
            }
        case let .sort(count, total):
            NavigationLink(value: Page.toSort) {
                RowStack {
                    Text(count == 1 ? "1 entry to sort" : "\(count) entries to sort").foregroundStyle(Tokens.text).lineLimit(1)
                    Spacer(minLength: 8)
                    if sign(of: total) != .none { EnvelopeFigure(text: plainMoney(total, books)) }
                    Button { open(.toSort) } label: { LineActionLabel("Sort") }
                        .lineAction()
                        .accessibilityHidden(true)
                }
                .contentShape(Rectangle())
            }
        }
    }
}

// MARK: - One envelope

/// One envelope's page, one month at a time (the owner's choice, 2026-12-25), chosen in the top bar and said under the
/// title as on a tag's list: what was in it at the month's end (today for this month), what the month started with, its
/// fills, spending and moves out, Fill and Move (this month only: they move money now), then that month's register by
/// day, each line with what was left in the envelope after it. The money carries over: a month only chooses what is
/// looked at. A spend opens its entry.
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
    /// The month chosen; nil: this one.
    @State private var month: String?
    @State private var choosingMonth = false
    /// Which months the bars show.
    @State private var barsFrom: Double?
    @Environment(\.dismiss) private var dismiss

    var body: some View {
        Loaded(key: "\(id)-\(changes)-\(reread)-\(month ?? "")", gone: "envelope", load: { try await api.envelope(id, month: month) }) { (v: EnvelopeView) in
            let me = v.envelope
            let m = v.month
            let thisMonth = String(books.today.prefix(7))
            // A short Credit Dues is not below zero: it holds less than is owed.
            let below = sign(of: m.closing) == .outgoing || (m.current && me.short)
            let own = v.system ?? false
            // Nothing ever went in or out: no month to choose and no ₹0 card, only the first step (2026-12-27).
            let unused = v.lines.isEmpty && v.nearest == nil && sign(of: me.balance) == .none
            List {
                if !unused {
                    HeroCard {
                        Text(own && m.current ? creditLine(me, money: { plainMoney($0, books) }) : "In this envelope")
                            .font(.subheadline).foregroundStyle(Tokens.muted)
                        HeroFigure(text: balanceText(m.closing, books), color: below ? Tokens.negative : Tokens.text)
                        Text((m.current ? "Today" : "At the month's end") + " · started at " + balanceText(m.opening, books))
                            .font(.footnote).foregroundStyle(Tokens.muted)
                        fact(own ? "Kept" : "Filled", m.filled)
                        fact(own ? "Repaid" : "Spent", m.spent)
                        if sign(of: m.movedOut) != .none { fact("Moved out", m.movedOut) }
                        // Credit Dues has Fill and Move too (2026-12-23); a short one is covered by its shortfall.
                        if !v.closed && m.current {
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
                        CardBars(bars: PeriodBar.months(v.months), selected: m.month, books: books, start: $barsFrom) {
                            month = $0 == thisMonth ? nil : $0
                        }
                    }
                }
                if v.lines.isEmpty && !unused {
                    if let near = v.nearest {
                        EmptyPeriodPage(says: EmptyPeriod(month: m.month, nearest: near, today: books.today, noun: "entry")) {
                            month = String(near.prefix(7))
                        }
                        .underCard()
                    } else {
                        // Only something dated in a month to come.
                        Text("Nothing in \(monthLabel(m.month, thisMonth: thisMonth)).").foregroundStyle(Tokens.muted)
                    }
                }
                let numbered = v.lines.enumerated().map { NumberedLine(id: $0.offset, line: $0.element) }
                ForEach(byDay(numbered, date: { $0.line.date }), id: \.day) { day in
                    Section {
                        ForEach(day.rows) { line($0.line) }
                    } header: {
                        DayHeader(date: day.day, books: books)
                    }
                }
            }
            .pageList()
            .whenEmpty(unused) {
                if own {
                    EmptyPage(symbol: "envelope", title: "Nothing owed on credit",
                              text: "When you spend on a credit card, the money for its bill is kept here until you pay it.")
                } else {
                    EmptyPage(symbol: "envelope", title: "This envelope is empty",
                              text: v.closed ? "It was closed before anything went in or out."
                                  : "Fill it to set money aside for \(me.name). What you spend from it shows here.") {
                        if !v.closed {
                            Button("Fill envelope") {
                                moving = Moving(title: "Fill \(me.name)", from: unallocated, to: me.envelopeId, amount: "")
                            }
                            .buttonStyle(.inkProminent)
                        }
                    }
                }
            }
            // Another month starts at its top, not as far down as the last one was read.
            .id(m.month)
            .navigationTitle(me.name)
            .navigationSubtitle(unused ? (v.closed ? "closed" : "")
                : periodLine(monthLabel(m.month, thisMonth: thisMonth), v.lines.count, "entry", "entries", v.closed ? "closed" : ""))
            .toolbar {
                if !unused {
                    ToolbarItem(placement: .topBarTrailing) {
                        MonthButton(month: m.month, thisMonth: thisMonth, choosing: $choosingMonth)
                    }
                }
                // The envelope's name and note are edited here, and it is deleted here: envelopes are apart from
                // categories (2026-12-19). finode's own has no menu.
                if !own {
                    if !unused { ToolbarSpacer(.fixed, placement: .topBarTrailing) }
                    ToolbarItem(placement: .topBarTrailing) {
                        Menu {
                            Button("Edit envelope", systemImage: "pencil") { editing = true }
                            if !v.others.isEmpty {
                                Button("Merge into…", systemImage: "arrow.triangle.merge") { merging = true }
                            }
                            Button("Delete envelope", systemImage: "trash", role: .destructive) { asking = true }
                        } label: {
                            Image(systemName: "ellipsis")
                        }
                        .accessibilityLabel("More")
                    }
                }
            }
            .monthSheet($choosingMonth, month: m.month, thisMonth: thisMonth) { month = $0 }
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
        .bigTitle()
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

    /// What went in or out of it in the month.
    private func fact(_ label: String, _ value: String) -> some View {
        HStack {
            Text(label).font(.subheadline).foregroundStyle(Tokens.muted)
            Spacer()
            Text(plainMoney(value, books)).font(.figure(.callout)).foregroundStyle(Tokens.text)
        }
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
                let found = try await api.envelopeMerge(envelope.envelopeId, into: into)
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
                                Text(balanceText(e.balance, books)).font(.figure(.footnote))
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
