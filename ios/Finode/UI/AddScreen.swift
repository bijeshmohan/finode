import SwiftUI

/// The Add screen: a kind, an amount, where it came from and went, a day, a payee and a note; one Save.
struct AddScreen: View {
    let api: Api
    let books: Books
    /// An entry to change, or none for a new one.
    var editId: String? = nil
    /// A new entry started from somewhere (Pay bill: pay and amount).
    var ask: [String: String] = [:]
    /// The kind picked from the + sheet (2026-12-13).
    var startKind: Kind? = nil
    let onSaved: () -> Void
    @State private var form: Load<EntryFormView> = .loading
    @State private var attempt = 0
    @Environment(\.dismiss) private var dismiss

    /// Whether the bold page shows, which draws its own top bar (Close, the kind).
    private var bold: Bool {
        guard case .loaded(let view) = form else { return false }
        return editId == nil || EntryStart(editStart(view), view) != nil
    }

    var body: some View {
        NavigationStack {
            Group {
                switch form {
                case .loading: ProgressView()
                case .failed(let message): LoadError(message: message) { attempt += 1 }
                case .loaded(let view): editor(view)
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(Tokens.bg)
            .navigationTitle(editId == nil ? "New entry" : "Edit entry")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar(bold ? .hidden : .visible, for: .navigationBar)
            .toolbar {
                ToolbarItem(placement: .topBarLeading) {
                    Button { dismiss() } label: { Image(systemName: "xmark") }.accessibilityLabel("Close")
                }
            }
        }
        .task(id: attempt) {
            let read = { [api, editId, ask] in try await api.entryForm(transactionId: editId, ask: ask) }
            // A new entry opens at once on the phone's copy of its choices (accounts, categories), and takes the
            // server's when they come; an entry being changed waits for the server, so it is never changed from an
            // old copy (2026-12-13).
            form = await openSaved(form, fresh: editId != nil, read)
            do {
                form = .loaded(try await read())
            } catch {
                if case .loaded = form { return }
                form = .failed(error.localizedDescription)
            }
        }
    }
}

extension AddScreen {
    @ViewBuilder fileprivate func editor(_ view: EntryFormView) -> some View {
        let reload = { attempt += 1 }
        if let editId {
            let started = editStart(view)
            if let first = EntryStart(started, view) {
                EntryEditor(api: api, books: books, groups: view.groups, editId: editId, start: first, related: view.related,
                            person: view.payeePerson, onSaved: onSaved, reload: reload)
            } else if case .elsewhere(let why) = started {
                ContentUnavailableView {
                    Label("Edit this entry on the web", systemImage: "globe")
                } description: {
                    Text(why == "person" ? "This entry is done with a person. Change it from their page: undo it there and record it again."
                         : why == "shared" ? "This bill is shared with people. Change it in finode on the web for now."
                         : "This entry has more lines than this screen shows. Change it in finode on the web.")
                }
            }
        } else {
            EntryEditor(api: api, books: books, groups: view.groups, start: newStart(view).flatMap { EntryStart($0, view) },
                        related: view.related, person: view.payeePerson, sharedWith: ask["mode"] == "split" ? ask["with"] : nil,
                        startKind: startKind, onSaved: onSaved, reload: reload)
        }
    }
}

/// The recurring form: a rule's rows as the Add screen shows them, with its schedule; `ruleId` nil makes a new one.
struct RuleEditScreen: View {
    let api: Api
    let books: Books
    let ruleId: String?
    let onSaved: () -> Void
    @State private var form: Load<RecurringFormView> = .loading
    @State private var attempt = 0

    var body: some View {
        NavigationStack {
            Group {
                switch form {
                case .loading: ProgressView()
                case .failed(let message): LoadError(message: message) { attempt += 1 }
                case .loaded(let view): editor(view)
                }
            }
            .frame(maxWidth: .infinity, maxHeight: .infinity)
            .background(Tokens.bg)
            .navigationTitle(ruleId == nil ? "New recurring" : "Edit recurring")
        }
        .task(id: attempt) {
            do {
                form = .loaded(try await api.recurringForm(ruleId))
            } catch {
                form = .failed(error.localizedDescription)
            }
        }
    }

    @ViewBuilder private func editor(_ rule: RecurringFormView) -> some View {
        let view = rule.asEntryForm
        let started: EditStart? = ruleId == nil ? newStart(view) : editStart(view)
        let first = started.flatMap { EntryStart($0, view) }
        if ruleId != nil && first == nil {
            ContentUnavailableView {
                Label("Edit this rule on the web", systemImage: "globe")
            } description: {
                Text("This rule has more lines than this screen shows. Change it in finode on the web.")
            }
        } else {
            EntryEditor(api: api, books: books, groups: rule.groups, start: first, rule: RuleSetup(id: ruleId, view: rule),
                        onSaved: onSaved, reload: { attempt += 1 })
        }
    }
}

/// The recurring form's own part: the rule being changed (none for a new one) and its schedule as the server has it.
struct RuleSetup {
    let id: String?
    let view: RecurringFormView
}

/// What an edited entry starts as.
private struct EntryStart {
    let kind: Kind
    let amount: String
    let from: String?
    let to: String?
    let category: String?
    let lines: [SplitLine]?
    let date: String
    let payee: String
    let note: String
    let tags: String
    var postedOn: String? = nil
    /// Money with a person kept outside the budget (settling what is owed outside it).
    var outside = false

    /// What the form says, for a shape this screen shows.
    init?(_ start: EditStart, _ view: EntryFormView) {
        guard case .ready(let kind, let amount, let from, let to, let category, let lines, let postedOn) = start else { return nil }
        self.kind = kind
        self.amount = amount
        self.from = from
        self.to = to
        self.category = category
        self.lines = lines
        self.postedOn = postedOn
        date = view.date
        payee = view.payee ?? ""
        note = view.comment ?? ""
        tags = (view.tags ?? []).joined(separator: ", ")
        outside = view.outside ?? false
    }
}

/// The bold page's small sheets.
private enum Panel: String, Identifiable {
    case payee, note, tags, date, more
    var id: String { rawValue }
    var title: String {
        switch self {
        case .payee: "Payee"
        case .note: "Note"
        case .tags: "Tags"
        case .date: "Date"
        case .more: "More"
        }
    }
}

private enum Picking: String, Identifiable {
    case from, to, category
    var id: String { rawValue }
}

private struct EntryEditor: View {
    let api: Api
    let books: Books
    let groups: [PickGroup]
    var editId: String? = nil
    let rule: RuleSetup?
    let onSaved: () -> Void
    let reload: () -> Void
    private let startDate: String?

    init(api: Api, books: Books, groups: [PickGroup], editId: String? = nil, start: EntryStart? = nil, related: DetailRow? = nil,
         person: PersonRef? = nil, sharedWith: String? = nil, startKind: Kind? = nil, rule: RuleSetup? = nil,
         onSaved: @escaping () -> Void,
         reload: @escaping () -> Void = {}) {
        self.api = api
        self.books = books
        self.groups = groups
        self.editId = editId
        self.rule = rule
        self.onSaved = onSaved
        self.reload = reload
        startDate = start?.date ?? rule?.view.startDate
        _related = State(initialValue: related)
        // A person's page starts a bill shared with them.
        if let sharedWith {
            _mode = State(initialValue: "people")
            _people = State(initialValue: [sharedWith])
        }
        _person = State(initialValue: person)
        if let rule {
            _frequency = State(initialValue: rule.view.frequency)
            _every = State(initialValue: rule.view.every)
            _endDate = State(initialValue: rule.view.endDate.flatMap { Day($0)?.localDate })
        }
        if let posted = start?.postedOn, posted != start?.date { _postsOn = State(initialValue: Day(posted)?.localDate) }
        if let start {
            _kind = State(initialValue: start.kind)
            _amount = State(initialValue: start.amount)
            _from = State(initialValue: start.from)
            _to = State(initialValue: start.to)
            _category = State(initialValue: start.category)
            _payee = State(initialValue: start.payee)
            _note = State(initialValue: start.note)
            _tags = State(initialValue: start.tags)
            _outside = State(initialValue: start.outside)
            if let lines = start.lines {
                _mode = State(initialValue: "lines")
                _lines = State(initialValue: lines + Array(repeating: SplitLine(), count: max(0, 2 - lines.count)))
            }
        }
        // The kind picked from the + sheet wins. It comes after the start on purpose: a blank form still says a kind
        // (expense), and setting it first let that overwrite the pick (the bug Bijesh hit twice, 2026-12-13).
        if let startKind, editId == nil, rule == nil { _kind = State(initialValue: startKind) }
    }

    @State private var kind = Kind.expense
    @State private var amount = ""
    @State private var from: String?
    @State private var to: String?
    @State private var category: String?
    @State private var date = Date()
    @State private var payee = ""
    @State private var note = ""
    @State private var tags = ""
    @State private var repeatChoice = RepeatChoice.never
    @State private var picking: Picking?
    // Several accounts on one side (2026-12-15): chosen with Select in the picker, on a new entry only. Empty: one
    // account, the plain tile. `typingRow`: the share the keypad types into (none: the amount).
    @State private var several: [AccountShare] = []
    @State private var severalSide: Picking?
    @State private var typingRow: Int?
    @State private var adding = false
    @State private var tuningRow: RowRef?
    @State private var saving = false
    @State private var problem: String?
    // One category, a split across several ("lines"), or a bill shared equally with people ("people").
    @State private var mode = "one"
    @State private var lines = [SplitLine(), SplitLine()]
    @State private var people: [String] = []
    @State private var preview: SharePreview?
    @State private var method = SplitMethod.equal
    @State private var values: [String: String] = [:]
    @State private var mine = ""
    @State private var previewNote: String?
    // The day the account posts it, when not the entry's own (a card that posts a day or two later).
    @State private var postsOn: Date?
    @State private var related: DetailRow?
    // A person named after "@" on an expense or an income: a gift to or from them, nothing owed.
    @State private var person: PersonRef?
    @State private var pickedName: String?
    @State private var suggestions = PayeeSuggestions()
    // Who paid some of a bill (or received some of an income for you), and what you paid of a bill.
    @State private var othersPaid = false
    @State private var paid: [String: String] = [:]
    @State private var selfPaid = ""
    // A rule's schedule.
    @State private var frequency = "monthly"
    @State private var every = 1
    @State private var endDate: Date?
    // A new account or category made from a picker: "account", or the category's tab ("expense", "income").
    @State private var making: String?
    // Money lent to or borrowed from a person kept outside the budget (a large loan): their Outside account.
    @State private var outside = false
    // The bold page (2026-12-13): the small sheet it has open (payee, note, tags, date, More).
    @State private var panel: Panel?
    @State private var typing = true
    @FocusState private var writing: String?
    @Environment(\.colorScheme) private var scheme
    @Environment(\.dismiss) private var dismiss

    /// The kind's colour: every entry's page has one; the recurring form keeps the plain look.
    private var paint: KindPaint? { rule == nil ? kind.paint(dark: scheme == .dark) : nil }
    private var ink: Color { paint?.ink ?? Tokens.text }
    private var muted: Color { paint?.muted ?? Tokens.muted }
    private var faint: Color { paint?.faint ?? Tokens.faint }
    private var danger: Color { paint?.ink ?? Tokens.danger }

    // Sharing a bill is for a new entry; a shared bill is edited on the web.
    private var peopleGroup: PickGroup? { editId == nil && rule == nil ? groups.first { $0.title == "People" } : nil }
    // Splitting across categories is part of saying what it was for, so only where a category is asked (editing).
    private var canSplit: Bool { kind == .expense && !bareTo && asksCategory }
    private var canShare: Bool { peopleGroup != nil && ((kind == .expense && !bareTo) || (kind == .income && !bareFrom)) }
    private var shown: String {
        if mode == "lines" && canSplit { return "lines" }
        if mode == "people" && canShare { return "people" }
        return "one"
    }
    private var draftShare: ShareDraft {
        shareDraft(kind, amount: amount, from: from, to: to, people: people, method: method, values: values, mine: mine,
                   paid: othersPaid ? paid : [:], selfPaid: othersPaid ? selfPaid : "")
    }
    private var canName: Bool { rule == nil && shown == "one" && kind != .transfer }
    private var postingAccount: String? { kind == .income ? to : from }
    private var previewKey: String {
        guard shown == "people", case .ready(let share) = draftShare else { return "none" }
        return "\(amount)|\(share)"
    }

    private var personMove: Bool { rule == nil && withPerson(kind, from: from, to: to, groups) }
    private var outsidePeople: Bool { personMove && outside }
    private var crossing: String? { crossingCategoryGroup(kind, from: from, to: to, groups, outsidePeople: outsidePeople) }
    private var bareTo: Bool { kind == .expense && noCategory(kind, account: from, groups) }
    private var bareFrom: Bool { kind == .income && noCategory(kind, account: to, groups) }
    /// The Add page asks for no category (2026-12-15, the owner's choice): a new entry is filed later from Envelopes.
    /// Editing an entry, or a repeating rule, still shows it.
    private var asksCategory: Bool { editId != nil || rule != nil }
    /// Select (several accounts) is offered on a new entry with one account per side.
    private var canSelect: Bool { editId == nil && rule == nil && shown == "one" }
    private func accountSide(_ which: Picking) -> Bool {
        switch kind {
        case .expense: which == .from
        case .income: which == .to
        case .transfer: which != .category
        }
    }

    var body: some View {
        page
        .sensoryFeedback(.selection, trigger: kind)
        .onChange(of: kind) { _, k in
            mode = "one"
            several = []; severalSide = nil; typingRow = nil
            from = keep(from, fromSide(k))
            to = keep(to, toSide(k))
            category = nil
        }
        .onChange(of: writing) { _, now in if now != nil { typing = false } }
        .onChange(of: picking) { _, now in if now != nil { typing = false } }
        .onAppear { if let day = Day(startDate ?? books.today) { date = day.localDate } }
        .task(id: previewKey) { await askPreview() }
        .task(id: "\(payee)|\(person?.id ?? "")") { await askSuggestions() }
        .sheet(item: $picking) { which in
            PickerSheet(groups: shown(which), books: books, makes: makes(which), onNew: { what in
                picking = nil
                making = what
            }, onMany: canSelect && accountSide(which) && !adding ? { ids in chooseSeveral(ids, which) } : nil) { id in
                if adding {
                    if !several.contains(where: { $0.account == id }) { several.append(AccountShare(account: id)) }
                    adding = false
                    picking = nil
                    return
                }
                switch which {
                case .from: from = id; category = nil
                case .to: to = id; category = nil
                case .category: category = id
                }
                picking = nil
            }
        }
        .sheet(item: $tuningRow) { row in
            rowSheet(row.id)
        }
        .sheet(item: Binding(get: { making.map { Making(id: $0) } }, set: { making = $0?.id })) { what in
            if what.id == "account" {
                NewAccountSheet(api: api) {
                    making = nil
                    reload()
                }
            } else {
                NewCategorySheet(api: api, tab: what.id) {
                    making = nil
                    reload()
                }
            }
        }
    }

    @ViewBuilder private var page: some View {
        if let paint {
            boldPage(paint)
        } else {
            fields.scrollContentBackground(.hidden)
        }
    }

    /// The Add page (2026-12-13, the owner's choice, drawn as mock-up 3): the whole screen in the kind's colour. Close,
    /// the kind (a menu) and the date on glass at the top; the amount large with the payee under it; the accounts and
    /// the category as glass tiles (the category dashed and optional); Split and Note chips; the tag row (2026-12-14); finode's own keypad;
    /// and "Save expense" at the bottom. What the mock-up leaves out (a split, sharing, repeat, posting day, related,
    /// inside or outside the budget) lives behind the More chip.
    private func boldPage(_ paint: KindPaint) -> some View {
        VStack(spacing: 0) {
            HStack {
                Button { dismiss() } label: {
                    Image(systemName: "xmark").font(.body.weight(.semibold)).frame(width: 44, height: 44)
                }
                .buttonStyle(.plain)
                .glassEffect(.regular.tint(paint.field), in: .circle)
                .accessibilityLabel("Close")
                Spacer()
                Button { panel = .date } label: {
                    HStack(spacing: 6) {
                        Image(systemName: "calendar").font(.footnote.weight(.semibold))
                        Text(dateLabel).font(.subheadline.weight(.semibold))
                    }
                    .padding(.horizontal, 12)
                    .frame(height: 36)
                }
                .buttonStyle(.plain)
                .glassEffect(.regular.tint(paint.field), in: .capsule)
                .accessibilityLabel("Date: \(dateLabel)")
            }
            // The kind sits on the page's centre line whatever the widths of Close and the date beside it
            // (Bijesh, 2026-12-13: with Spacers it drifted towards the narrower side).
            .overlay {
                Menu {
                    ForEach([Kind.income, .transfer, .expense]) { k in
                        Button { kind = k } label: { Label(k.label, systemImage: k.symbol) }
                    }
                } label: {
                    HStack(spacing: 6) {
                        Text(kind.label).font(.headline)
                        Image(systemName: "chevron.down").font(.caption.weight(.bold))
                    }
                    .padding(.horizontal, 16)
                    .frame(height: 40)
                }
                .glassEffect(.regular.tint(paint.field), in: .capsule)
                .accessibilityLabel("Kind: \(kind.label)")
            }
            .foregroundStyle(paint.ink)
            .padding(.horizontal, 16)
            .padding(.top, 8)

            Spacer(minLength: 8)
            VStack(spacing: 6) {
                HStack(alignment: .top, spacing: 2) {
                    if books.currency == "INR" {
                        Text("₹").font(.figure(30, weight: .semibold)).foregroundStyle(paint.ink).padding(.top, 8)
                    }
                    Text(typedFigure)
                        .font(.figure(76, weight: .bold))
                        .tracking(-2)
                        .foregroundStyle(amount.isEmpty ? paint.faint : paint.ink)
                        .lineLimit(1)
                        .minimumScaleFactor(0.4)
                        .contentTransition(.numericText())
                        .animation(.snappy(duration: 0.25), value: amount)
                    Capsule().fill(paint.ink.opacity(0.7)).frame(width: 3, height: 66).padding(.top, 10)
                }
                .padding(.horizontal, 20)
                // With several accounts, a tap on the amount gives the keypad back to it.
                .contentShape(Rectangle())
                .onTapGesture { typingRow = nil }
                .accessibilityElement(children: .ignore)
                .accessibilityLabel("Amount")
                .accessibilityValue(amount.isEmpty ? "None" : typedFigure)
                Button { panel = .payee } label: {
                    Text(payee.isEmpty ? "Add a payee or note" : payee)
                        .font(.title3.weight(.semibold))
                        .foregroundStyle(payee.isEmpty ? paint.muted : paint.ink)
                        .lineLimit(1)
                        .padding(.horizontal, 20)
                }
                .buttonStyle(.plain)
                .accessibilityLabel(payee.isEmpty ? "Add a payee" : "Payee: \(payee)")
            }
            Spacer(minLength: 8)

            VStack(spacing: 8) {
                tiles(paint)
                chips(paint)
                TagRow(api: api, tags: tagList, payee: payee, paint: paint)
                Keypad(amount: keypadTarget, paint: paint)
                    .padding(.horizontal, 12)
                if let problem {
                    Text(problem).font(.footnote.weight(.semibold)).foregroundStyle(paint.ink).multilineTextAlignment(.center)
                }
                Button(action: save) {
                    Text(saving ? "Saving…" : editId == nil ? "Save \(kind.rawValue)" : "Save changes")
                        .font(.headline)
                        .foregroundStyle(paint.buttonInk)
                        .frame(maxWidth: .infinity, minHeight: 56)
                        .background(paint.button, in: Capsule())
                }
                .buttonStyle(.plain)
                .disabled(saving)
            }
            .padding(.horizontal, 16)
            .padding(.bottom, 8)
        }
        .background(paint.page.ignoresSafeArea())
        .animation(.snappy(duration: 0.3), value: kind)
        .sheet(item: $panel) { which in
            panelSheet(which, paint)
                .presentationBackground(paint.page)
                .environment(\.colorScheme, paint.scheme)
                .tint(paint.ink)
        }
    }

    /// "Today", or the day.
    private var dateLabel: String {
        let day = Day(local: date).iso
        return day == books.today ? "Today" : shortDate(day, today: books.today)
    }

    /// The accounts and the category as glass tiles: the category dashed while it is left out (it is optional).
    @ViewBuilder private func tiles(_ paint: KindPaint) -> some View {
        let fromTitle = fromSide(kind).title, toTitle = toSide(kind).title
        switch kind {
        case .expense:
            accountTile(fromTitle, .from, from, paint)
            if shown != "one" {
                more(shown == "lines" ? "Split across envelopes" : "Shared with people", paint)
            } else if !bareTo && asksCategory {
                categoryTile(to, paint) { picking = .to }
            }
        case .income:
            accountTile(toTitle, .to, to, paint)
            if shown != "one" {
                more("Shared with people", paint)
            } else if !bareFrom && asksCategory {
                categoryTile(from, paint) { picking = .from }
            }
        case .transfer:
            VStack(spacing: 8) {
                accountTile(fromTitle, .from, from, paint)
                accountTile(toTitle, .to, to, paint)
            }
            .overlay(alignment: .trailing) {
                Button {
                    let was = from
                    from = to
                    to = was
                    category = nil
                } label: {
                    Image(systemName: "arrow.up.arrow.down").font(.footnote.weight(.bold)).foregroundStyle(paint.ink)
                        .frame(width: 34, height: 34)
                }
                .buttonStyle(.plain)
                .glassEffect(.regular.tint(paint.field), in: .circle)
                .padding(.trailing, 44)
                .accessibilityLabel("Swap")
            }
            if let crossing, asksCategory || outsidePeople {
                tile(crossing == spendingGroup ? "Spent on (leaves the budget)" : "Earned as (comes into the budget)", category, paint,
                     category: true) { picking = .category }
            }
        }
    }

    /// A side's account: the plain tile, or, with several, a small card of them.
    @ViewBuilder private func accountTile(_ title: String, _ which: Picking, _ id: String?, _ paint: KindPaint) -> some View {
        if severalSide == which && several.count > 1 {
            severalCard(title, paint)
        } else {
            tile(title, id, paint) { picking = which }
        }
    }

    /// Several accounts on one side (mock-up several-accounts/ios.png): a row each with its share; the keypad types
    /// into the underlined one, the last takes the rest. A row opens its own sheet: the day it posts, or Remove.
    private func severalCard(_ title: String, _ paint: KindPaint) -> some View {
        let amounts = shareAmounts(amount, several)
        return VStack(alignment: .leading, spacing: 0) {
            Text("\(title) · \(several.count) accounts").font(.caption).foregroundStyle(paint.muted)
                .padding(.horizontal, 14).padding(.top, 10).padding(.bottom, 2)
            ForEach(Array(several.enumerated()), id: \.element.id) { index, share in
                let last = index == several.count - 1
                HStack(spacing: 12) {
                    Button { tuningRow = RowRef(id: index) } label: {
                        HStack(spacing: 12) {
                            mark(optionOf(share.account, groups), paint, category: false)
                            VStack(alignment: .leading, spacing: 1) {
                                Text(optionOf(share.account, groups)?.label ?? "Account").font(.body.weight(.semibold))
                                    .foregroundStyle(paint.ink).lineLimit(1)
                                if let day = share.postsOn {
                                    Text("Posts \(shortDate(day, today: books.today))").font(.caption).foregroundStyle(paint.muted)
                                }
                            }
                            Spacer(minLength: 4)
                        }
                        .contentShape(Rectangle())
                    }
                    .buttonStyle(.plain)
                    .accessibilityLabel("\(optionOf(share.account, groups)?.label ?? "Account"): posting day or remove")
                    if last {
                        Text("the rest ·").font(.subheadline).foregroundStyle(paint.muted)
                        Text(formatMoney(amounts[index], books.grouping)).font(.figure(17, weight: .bold)).foregroundStyle(paint.ink)
                    } else {
                        Button { typingRow = index } label: {
                            Text(share.amount.isEmpty ? "Amount" : formatMoney(share.amount, books.grouping))
                                .font(.figure(17, weight: .bold))
                                .foregroundStyle(share.amount.isEmpty ? paint.faint : paint.ink)
                                .padding(.vertical, 4)
                                .overlay(alignment: .bottom) {
                                    if typingRow == index { Capsule().fill(paint.ink).frame(height: 2.5) }
                                }
                        }
                        .buttonStyle(.plain)
                        .accessibilityLabel("Amount for \(optionOf(share.account, groups)?.label ?? "this account")")
                    }
                }
                .padding(.horizontal, 14)
                .frame(minHeight: 50)
                if !last { Divider().overlay(paint.ink.opacity(0.18)).padding(.leading, 58) }
            }
            Button {
                adding = true
                picking = severalSide
            } label: {
                Label("Another account", systemImage: "plus").font(.subheadline.weight(.semibold)).foregroundStyle(paint.muted)
            }
            .buttonStyle(.plain)
            .padding(.horizontal, 14).padding(.top, 4).padding(.bottom, 10)
        }
        .glassEffect(.regular.tint(paint.field), in: RoundedRectangle(cornerRadius: 22, style: .continuous))
    }

    /// What the keypad types into: a share of several accounts, or the amount.
    private var keypadTarget: Binding<String> {
        guard let row = typingRow, several.indices.contains(row), row < several.count - 1 else { return $amount }
        return Binding(get: { several.indices.contains(row) ? several[row].amount : "" },
                       set: { if several.indices.contains(row) { several[row].amount = $0 } })
    }

    /// The accounts ticked in the picker become the side's rows; the keypad moves to the first one's share.
    private func chooseSeveral(_ ids: [String], _ which: Picking) {
        picking = nil
        if ids.contains(where: { groupOf($0, groups) == "People" }) {
            problem = "A person goes alone on their side."
            return
        }
        several = ids.map { AccountShare(account: $0) }
        severalSide = which
        typingRow = 0
        postsOn = nil
        if which == .from { from = ids.first } else { to = ids.first }
    }

    /// A row of several accounts: the day it posts, and Remove (one left folds back into the plain tile).
    @ViewBuilder private func rowSheet(_ index: Int) -> some View {
        if several.indices.contains(index) {
            let share = several[index]
            NavigationStack {
                Form {
                    if let day = share.postsOn, let local = Day(day)?.localDate {
                        HStack {
                            DatePicker("Posts on", selection: Binding(get: { local }, set: { new in
                                if several.indices.contains(index) {
                                    let iso = Day(local: new).iso
                                    several[index].postsOn = iso == Day(local: date).iso ? nil : iso
                                }
                            }), in: date..., displayedComponents: .date)
                            Button { several[index].postsOn = nil } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(Tokens.faint) }
                                .buttonStyle(.borderless)
                                .accessibilityLabel("Same day as the entry")
                        }
                    } else {
                        Button("Posts on another day") { several[index].postsOn = Day(local: date).iso }
                    }
                    Button("Remove", role: .destructive) {
                        tuningRow = nil
                        removeShare(index)
                    }
                }
                .navigationTitle(optionOf(share.account, groups)?.label ?? "Account")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .confirmationAction) { Button("Done") { tuningRow = nil } }
                }
            }
            .presentationDetents([.medium])
        }
    }

    private func removeShare(_ index: Int) {
        guard several.indices.contains(index) else { return }
        several.remove(at: index)
        typingRow = nil
        if several.count <= 1 {
            let left = several.first
            if severalSide == .from { from = left?.account } else { to = left?.account }
            postsOn = left?.postsOn.flatMap { Day($0)?.localDate }
            several = []
            severalSide = nil
        } else if severalSide == .from {
            from = several.first?.account
        } else {
            to = several.first?.account
        }
    }

    /// An account (or a chosen category) on glass: its mark, the side's name small, what was chosen, a chevron.
    private func tile(_ label: String, _ id: String?, _ paint: KindPaint, category: Bool = false,
                      action: @escaping () -> Void) -> some View {
        let option = optionOf(id, groups)
        return Button(action: action) {
            HStack(spacing: 12) {
                mark(option, paint, category: category)
                VStack(alignment: .leading, spacing: 1) {
                    Text(label).font(.caption).foregroundStyle(paint.muted)
                    Text(option?.label ?? "Choose").font(.body.weight(.semibold))
                        .foregroundStyle(option == nil ? paint.faint : paint.ink).lineLimit(1)
                }
                Spacer()
                Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(paint.muted)
            }
            .padding(.horizontal, 14)
            .frame(minHeight: 56)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .glassEffect(.regular.tint(paint.field), in: RoundedRectangle(cornerRadius: 22, style: .continuous))
    }

    /// The category: optional, so while it is left out the tile is dashed and says "Later is fine".
    @ViewBuilder private func categoryTile(_ id: String?, _ paint: KindPaint, action: @escaping () -> Void) -> some View {
        // Spending goes in an envelope (envelopes are the spending categories, 2026-12-17); income keeps a category.
        let word = kind == .income ? "Category" : "Envelope"
        if id == nil {
            Button(action: action) {
                HStack(spacing: 12) {
                    Image(systemName: "plus").font(.body.weight(.semibold)).foregroundStyle(paint.ink)
                        .frame(width: 32, height: 32)
                        .background(paint.field, in: Circle())
                    VStack(alignment: .leading, spacing: 1) {
                        HStack(spacing: 6) {
                            Text(word).font(.caption).foregroundStyle(paint.muted)
                            Text("optional").font(.caption2.weight(.semibold)).foregroundStyle(paint.ink)
                                .padding(.horizontal, 6).padding(.vertical, 1)
                                .background(paint.field, in: Capsule())
                        }
                        Text("Later is fine").font(.body.weight(.semibold)).foregroundStyle(paint.muted)
                    }
                    Spacer()
                    Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(paint.muted)
                }
                .padding(.horizontal, 14)
                .frame(minHeight: 56)
                .overlay {
                    RoundedRectangle(cornerRadius: 22, style: .continuous)
                        .strokeBorder(paint.ink.opacity(0.55), style: StrokeStyle(lineWidth: 1.2, dash: [4, 4]))
                }
                .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("\(word), optional")
        } else {
            tile(word, id, paint, category: true, action: action)
        }
    }

    /// A split or a shared bill: the tile says so and opens More, where it is set.
    private func more(_ text: String, _ paint: KindPaint) -> some View {
        Button { panel = .more } label: {
            HStack(spacing: 12) {
                Image(systemName: "square.split.2x1").foregroundStyle(paint.ink).frame(width: 32, height: 32)
                    .background(paint.field, in: RoundedRectangle(cornerRadius: 9, style: .continuous))
                Text(text).font(.body.weight(.semibold)).foregroundStyle(paint.ink)
                Spacer()
                Image(systemName: "chevron.right").font(.footnote.weight(.semibold)).foregroundStyle(paint.muted)
            }
            .padding(.horizontal, 14)
            .frame(minHeight: 56)
        }
        .buttonStyle(.plain)
        .glassEffect(.regular.tint(paint.field), in: RoundedRectangle(cornerRadius: 22, style: .continuous))
    }

    /// A tile's mark: the category's own tile, or the account type's sign on glass.
    @ViewBuilder private func mark(_ option: PickOption?, _ paint: KindPaint, category: Bool) -> some View {
        if let option, let icon = option.icon {
            IconTile(name: icon, size: 32, tint: option.tint)
        } else {
            let group = groupOf(option?.id, groups) ?? ""
            let symbol = category ? "tag" : group == "Credit" ? "creditcard" : group == "Reserve" ? "chart.line.uptrend.xyaxis"
                : group == "Loan" ? "building.columns" : group == "People" ? "person" : "banknote"
            Image(systemName: symbol).font(.footnote.weight(.semibold)).foregroundStyle(paint.ink)
                .frame(width: 32, height: 32)
                .background(paint.field, in: RoundedRectangle(cornerRadius: 9, style: .continuous))
        }
    }

    /// The tags as the row picks them; kept as the one text the rest of the form reads.
    private var tagList: Binding<[String]> {
        Binding(get: { tagsOf(tags) }, set: { tags = $0.joined(separator: ", ") })
    }

    /// Split and Note (as the mock-up), and More for the rest; the tags have their row above the keypad.
    private func chips(_ paint: KindPaint) -> some View {
        ScrollView(.horizontal, showsIndicators: false) {
            HStack(spacing: 8) {
                if canSplit || canShare {
                    chip("Split", "person.2", on: shown != "one", paint) {
                        if shown == "one" { mode = canSplit ? "lines" : "people" }
                        panel = .more
                    }
                }
                chip("Note", "line.3.horizontal", on: !note.isEmpty, paint) { panel = .note }
                chip("More", "ellipsis", on: repeatChoice != .never || postsOn != nil || related != nil || outside, paint) {
                    panel = .more
                }
            }
            .padding(.horizontal, 2)
        }
    }

    private func chip(_ label: String, _ symbol: String, on: Bool, _ paint: KindPaint, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 6) {
                Image(systemName: symbol).font(.caption.weight(.bold))
                Text(label).font(.subheadline.weight(.semibold))
            }
            .foregroundStyle(paint.ink)
            .padding(.horizontal, 14)
            .frame(height: 36)
            .background(on ? paint.ink.opacity(0.28) : .clear, in: Capsule())
        }
        .buttonStyle(.plain)
        .glassEffect(.regular.tint(paint.field), in: .capsule)
    }

    /// The small sheets the page opens: the payee, the note, the tags, the date, and More.
    @ViewBuilder private func panelSheet(_ which: Panel, _ paint: KindPaint) -> some View {
        NavigationStack {
            Group {
                switch which {
                case .payee:
                    Form {
                        Group {
                            TextField("Payee", text: $payee, prompt: Text("Payee or merchant").foregroundStyle(paint.faint))
                                .focused($writing, equals: "payee")
                            payeeChips
                        }
                        .listRowBackground(paint.field)
                    }
                case .note:
                    Form {
                        TextField("Note", text: $note, prompt: Text("Note").foregroundStyle(paint.faint), axis: .vertical)
                            .focused($writing, equals: "note")
                            .listRowBackground(paint.field)
                    }
                case .tags:
                    Form {
                        TextField("Tags", text: $tags, prompt: Text("Tags, parted by commas").foregroundStyle(paint.faint))
                            .textInputAutocapitalization(.never)
                            .focused($writing, equals: "tags")
                            .listRowBackground(paint.field)
                    }
                case .date:
                    Form {
                        DatePicker("Date", selection: $date, displayedComponents: .date)
                            .datePickerStyle(.graphical)
                            .listRowBackground(paint.field)
                    }
                case .more:
                    moreForm
                }
            }
            .scrollContentBackground(.hidden)
            .foregroundStyle(paint.ink)
            .navigationTitle(which.title)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) { Button("Done") { panel = nil } }
            }
        }
        .presentationDetents(which == .more || which == .date ? [.large] : [.medium])
        .onAppear { if which != .more && which != .date { writing = which.rawValue } }
    }

    /// Names while typing, and people after an "@".
    @ViewBuilder private var payeeChips: some View {
        let chipPeople = canName ? suggestions.people : []
        if !suggestions.names.isEmpty || !chipPeople.isEmpty {
            ScrollView(.horizontal, showsIndicators: false) {
                HStack(spacing: 8) {
                    ForEach(suggestions.names, id: \.self) { name in
                        Button(name) {
                            pickedName = name
                            payee = name
                            panel = nil
                        }
                        .buttonStyle(.glass)
                    }
                    ForEach(chipPeople, id: \.id) { p in
                        Button("@" + p.name) {
                            pickedName = p.name
                            payee = p.name
                            person = p
                            panel = nil
                        }
                        .buttonStyle(.glass)
                    }
                }
            }
        }
        if let chosen = person, canName {
            HStack {
                Text("Saved in \(chosen.name)'s activity. Nothing is owed.").font(.footnote).foregroundStyle(muted)
                Spacer()
                Button { person = nil } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(faint) }
                    .buttonStyle(.borderless)
                    .accessibilityLabel("Take the person off")
            }
        }
    }

    /// What the page leaves out: one category, a split or a share; inside or outside the budget; the account's own
    /// posting day; the related entry; repeat.
    private var moreForm: some View {
        Form {
          Group {
            Section {
                if canSplit || canShare {
                    Picker("How", selection: $mode) {
                        Text("One").tag("one")
                        if canSplit { Text("Split").tag("lines") }
                        if canShare { Text("Share").tag("people") }
                    }
                    .pickerStyle(.segmented)
                }
                if bareTo || bareFrom {
                    Text("Stays outside the budget, so it takes no category.").font(.footnote).foregroundStyle(muted)
                }
                if personMove {
                    Picker("Budget", selection: $outside) {
                        Text("Inside the budget").tag(false)
                        Text("Outside the budget").tag(true)
                    }
                    .pickerStyle(.segmented)
                    .onChange(of: outside) { _, _ in category = nil }
                    Text(outside
                         ? "A large loan kept apart: it does not count in Ready to assign. Money from or into Cash or Credit says what it was for."
                         : "Counts in the budget, like any of your accounts.")
                        .font(.footnote).foregroundStyle(muted)
                }
                if shown != "people" && postingAccount != nil {
                    if let posts = postsOn {
                        HStack {
                            DatePicker("\(optionOf(postingAccount, groups)?.label ?? "The account") posts it on",
                                       selection: Binding(get: { posts }, set: { postsOn = $0 }), displayedComponents: .date)
                            Button { postsOn = nil } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(faint) }
                                .buttonStyle(.borderless)
                                .accessibilityLabel("Same day as the entry")
                        }
                    } else {
                        Button("The account posts it on another day") { postsOn = date }
                    }
                }
            }
            splitSections
            Section {
                if let r = related {
                    HStack {
                        VStack(alignment: .leading) {
                            Text("Related to").font(.caption).foregroundStyle(muted)
                            Text("\(r.title) · \(shortDate(r.date, today: books.today))")
                        }
                        Spacer()
                        Button { related = nil } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(faint) }
                            .buttonStyle(.borderless)
                            .accessibilityLabel("Not related")
                    }
                }
                if editId == nil && shown != "people" {
                    Picker("Repeat", selection: $repeatChoice) {
                        ForEach(RepeatChoice.allCases) { Text($0.label).tag($0) }
                    }
                }
            }
          }
          .modifier(RowFill(color: paint?.field))
        }
    }

    /// The amount as typed, grouped, with what was typed after the point kept as it is.
    private var typedFigure: String {
        if amount.isEmpty { return "0" }
        let parts = amount.split(separator: ".", omittingEmptySubsequences: false)
        let whole = formatMoney(parts[0].isEmpty ? "0" : String(parts[0]), books.grouping)
        return parts.count > 1 ? whole + "." + parts[1] : whole
    }

    private var fields: some View {
        Form {
          Group {
            if let view = rule?.view, let line = ruleLine(view) {
                Text(line).foregroundStyle(view.status == "error" ? danger : muted)
            }
            if paint == nil {
            Section {
                Picker("Kind", selection: $kind) {
                    ForEach(Kind.allCases) { Text($0.label).tag($0) }
                }
                .pickerStyle(.segmented)
                HStack {
                    if books.currency == "INR" { Text("₹").font(.figure(24)).foregroundStyle(muted) }
                    TextField("Amount", text: $amount)
                        .font(.figure(24))
                        .keyboardType(.decimalPad)
                        .onChange(of: amount) { _, typed in
                            let clean = cleanAmount(typed, places: 2)
                            if clean != typed { amount = clean }
                        }
                }
            }
            }
            Section {
                if !bareFrom { choice(fromSide(kind).title, from, .from) }
                if canSplit || canShare {
                    Picker("How", selection: $mode) {
                        Text("One").tag("one")
                        if canSplit { Text("Split").tag("lines") }
                        if canShare { Text("Share").tag("people") }
                    }
                    .pickerStyle(.segmented)
                }
                if !bareTo && shown != "lines" { choice(toSide(kind).title, to, .to) }
                if bareTo || bareFrom {
                    Text("Stays outside the budget, so it takes no category.").font(.footnote).foregroundStyle(muted)
                }
                if personMove {
                    Picker("Budget", selection: $outside) {
                        Text("Inside the budget").tag(false)
                        Text("Outside the budget").tag(true)
                    }
                    .pickerStyle(.segmented)
                    .onChange(of: outside) { _, _ in category = nil }
                    Text(outside
                         ? "A large loan kept apart: it does not count in Ready to assign. Money from or into Cash or Credit says what it was for."
                         : "Counts in the budget, like any of your accounts.")
                        .font(.footnote).foregroundStyle(muted)
                }
                if let crossing {
                    choice(crossing == spendingGroup ? "Spent on (leaves the budget)" : "Earned as (comes into the budget)",
                           category, .category)
                }
                DatePicker(rule == nil ? "Date" : "Starts", selection: $date, displayedComponents: .date)
                if rule == nil && shown != "people" && postingAccount != nil {
                    if let posts = postsOn {
                        HStack {
                            DatePicker("\(optionOf(postingAccount, groups)?.label ?? "The account") posts it on",
                                       selection: Binding(get: { posts }, set: { postsOn = $0 }), displayedComponents: .date)
                            Button { postsOn = nil } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(faint) }
                                .buttonStyle(.borderless)
                                .accessibilityLabel("Same day as the entry")
                        }
                    } else {
                        Button("The account posts it on another day") { postsOn = date }
                    }
                }
            }
            splitSections
            Section {
                TextField("Payee", text: $payee, prompt: Text("Payee").foregroundStyle(faint))
                    .focused($writing, equals: "payee")
                if let chosen = person, canName {
                    HStack {
                        Text("Saved in \(chosen.name)'s activity. Nothing is owed.").font(.footnote).foregroundStyle(muted)
                        Spacer()
                        Button { person = nil } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(faint) }
                            .buttonStyle(.borderless)
                            .accessibilityLabel("Take the person off")
                    }
                }
                let chipPeople = canName ? suggestions.people : []
                if !suggestions.names.isEmpty || !chipPeople.isEmpty {
                    ScrollView(.horizontal, showsIndicators: false) {
                        HStack(spacing: 8) {
                            ForEach(suggestions.names, id: \.self) { name in
                                Button(name) {
                                    pickedName = name
                                    payee = name
                                }
                                .buttonStyle(.glass)
                            }
                            ForEach(chipPeople, id: \.id) { p in
                                Button("@" + p.name) {
                                    pickedName = p.name
                                    payee = p.name
                                    person = p
                                }
                                .buttonStyle(.glass)
                            }
                        }
                    }
                }
                TextField("Note", text: $note, prompt: Text("Note").foregroundStyle(faint), axis: .vertical)
                    .focused($writing, equals: "note")
                TextField("Tags, parted by commas", text: $tags, prompt: Text("Tags, parted by commas").foregroundStyle(faint))
                    .focused($writing, equals: "tags")
                    .textInputAutocapitalization(.never)
                if let r = related {
                    HStack {
                        VStack(alignment: .leading) {
                            Text("Related to").font(.caption).foregroundStyle(muted)
                            Text("\(r.title) · \(shortDate(r.date, today: books.today))")
                        }
                        Spacer()
                        Button { related = nil } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(faint) }
                            .buttonStyle(.borderless)
                            .accessibilityLabel("Not related")
                    }
                }
                // A new entry can repeat: it is saved as a recurring rule from its day, which records this one too.
                if editId == nil && rule == nil && shown != "people" {
                    Picker("Repeat", selection: $repeatChoice) {
                        ForEach(RepeatChoice.allCases) { Text($0.label).tag($0) }
                    }
                }
            }
            if let rule {
                Section("Repeats") {
                    Picker("Every", selection: $frequency) {
                        ForEach(rule.view.frequencies, id: \.value) { f in
                            Text(every > 1 ? "Every \(every) \(f.name)s" : "Every \(f.name)").tag(f.value)
                        }
                    }
                    Stepper("Every \(every)", value: $every, in: 1...366)
                    if let end = endDate {
                        HStack {
                            DatePicker("Ends", selection: Binding(get: { end }, set: { endDate = $0 }), displayedComponents: .date)
                            Button { endDate = nil } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(faint) }
                                .buttonStyle(.borderless)
                                .accessibilityLabel("Never ends")
                        }
                    } else {
                        Button("Set an end date") { endDate = date }
                    }
                }
            }
            if paint == nil {
                if let problem {
                    Text(problem).foregroundStyle(danger)
                }
                Button(action: save) {
                    Text(saving ? "Saving…" : editId == nil ? "Save" : "Save changes").font(.headline).frame(maxWidth: .infinity).padding(.vertical, 4)
                }
                .buttonStyle(.glassProminent)
                .controlSize(.large)
                .disabled(saving)
                .listRowBackground(Color.clear)
                .listRowInsets(EdgeInsets())
            }
          }
          .modifier(RowFill(color: paint?.field))
        }
    }

    /// A choice stays only while the kind still offers it.
    private func keep(_ choice: String?, _ spec: SideSpec) -> String? {
        guard let choice, offered(spec, groups).contains(where: { g in g.options.contains { $0.id == choice } }) else { return nil }
        return choice
    }

    private func shown(_ which: Picking) -> [PickGroup] {
        switch which {
        case .from: return offered(fromSide(kind), groups)
        case .to: return offered(toSide(kind), groups)
        case .category: return groups.filter { $0.title == crossing }
        }
    }

    /// What a picker can make: an account where the side takes accounts, a category ("expense", "income") where it takes
    /// categories.
    private func makes(_ which: Picking) -> [String] {
        let titles: [String]
        switch which {
        case .from: titles = fromSide(kind).groups
        case .to: titles = toSide(kind).groups
        case .category: titles = crossing.map { [$0] } ?? []
        }
        var out: [String] = []
        if titles.contains(where: { budgetGroups.contains($0) || outsideGroups.contains($0) }) { out.append("account") }
        if titles.contains(spendingGroup) { out.append("expense") } else if titles.contains(earningGroup) { out.append("income") }
        return out
    }

    /// Where a rule stands: its schedule and what comes next.
    private func ruleLine(_ view: RecurringFormView) -> String? {
        let whereNow: String?
        switch view.status {
        case "paused": whereNow = "Paused"
        case "ended": whereNow = "Ended"
        case "error": whereNow = view.lastError ?? "Could not record the last one"
        case "active": whereNow = view.nextDate.map { "Next on " + shortDate($0, today: books.today) }
        default: whereNow = nil
        }
        guard let whereNow else { return nil }
        return [view.schedule, whereNow].compactMap { $0 }.joined(separator: " · ")
    }

    /// The chips under the payee: names while typing, people after an "@" (an edit offers people only).
    private func askSuggestions() async {
        let typed = payee.trimmingCharacters(in: .whitespaces)
        if typed.isEmpty || person != nil || typed == pickedName || rule != nil {
            suggestions = PayeeSuggestions()
            return
        }
        try? await Task.sleep(for: .milliseconds(250))
        if Task.isCancelled { return }
        suggestions = (try? await api.payeeSuggestions(typed, peopleOnly: editId != nil)) ?? PayeeSuggestions()
    }

    private func choice(_ title: String, _ id: String?, _ which: Picking) -> some View {
        Button { picking = which } label: {
            HStack {
                Text(title).foregroundStyle(muted)
                Spacer()
                Text(optionOf(id, groups)?.label ?? placeholder(which)).foregroundStyle(id == nil ? faint : ink)
            }
        }
    }

    /// What an empty choice says: the category of an expense or an income is optional (2026-12-13; left out, the entry
    /// waits on Envelopes to be categorised).
    private func placeholder(_ which: Picking) -> String {
        (which == .to && kind == .expense) || (which == .from && kind == .income) ? "Optional" : "Choose"
    }

    /// The split's category lines, or who shares the bill and what each share comes to.
    @ViewBuilder private var splitSections: some View {
        if shown == "lines" {
            Section {
                ForEach($lines) { $line in
                    HStack {
                        PickRow(title: kind == .income ? "Category" : "Envelope", groups: offered(toSide(kind), groups), books: books, selection: $line.category)
                            .buttonStyle(.borderless)
                        TextField("Amount", text: $line.amount)
                            .keyboardType(.decimalPad)
                            .font(.figure(16))
                            .multilineTextAlignment(.trailing)
                            .frame(width: 110)
                            .onChange(of: line.amount) { _, typed in
                                let clean = cleanAmount(typed, places: 2)
                                if clean != typed { line.amount = clean }
                            }
                    }
                }
                .onDelete { offsets in if lines.count > 2 { lines.remove(atOffsets: offsets) } }
                Button("Add a line") { lines.append(SplitLine()) }
            } footer: {
                let left = leftToAllocate(amount, lines)
                Text(left == "0" ? "All allocated" : "Left " + formatMoney(left, books.grouping))
                    .foregroundStyle(left.hasPrefix("-") ? danger : muted)
            }
        }
        if shown == "people", let peopleGroup {
            Section {
                PeopleRow(options: peopleGroup.options, chosen: $people)
                if kind == .expense {
                    Picker("Shared", selection: $method) {
                        ForEach(SplitMethod.allCases) { Text($0.label).tag($0) }
                    }
                    .pickerStyle(.segmented)
                }
                if kind == .income || method != .equal {
                    let names = Dictionary(uniqueKeysWithValues: peopleGroup.options.map { ($0.id, $0.label) })
                    if kind == .expense { valueRow("You", text: $mine) }
                    ForEach(people, id: \.self) { id in
                        valueRow(names[id] ?? "", text: Binding(get: { values[id] ?? "" }, set: { values[id] = $0 }))
                    }
                }
                if !people.isEmpty {
                    let names = Dictionary(uniqueKeysWithValues: peopleGroup.options.map { ($0.id, $0.label) })
                    Toggle(kind == .income ? "Someone else received some of it for you" : "Someone else paid some of it", isOn: $othersPaid)
                    if othersPaid {
                        if kind == .expense { amountRow("You paid", text: $selfPaid) }
                        ForEach(people, id: \.self) { id in
                            amountRow((names[id] ?? "") + (kind == .income ? " received" : " paid"),
                                      text: Binding(get: { paid[id] ?? "" }, set: { paid[id] = $0 }))
                        }
                    }
                }
                if let expense = preview?.expense {
                    ForEach(Array(expense.shares.enumerated()), id: \.offset) { _, line in
                        previewLine(line.isSelf ? "Your share" : line.name, line.shareAmount, strong: line.isSelf)
                    }
                    previewLine("Your share (what your budget sees)", expense.userShare, strong: true)
                    ForEach(Array(expense.owed.enumerated()), id: \.offset) { _, o in
                        previewLine(o.name + (o.direction == "receivable" ? " owes you" : " is owed by you"), o.amount, strong: false)
                    }
                    if let warning = unfundedNote(expense.unfunded) {
                        Text(warning).font(.footnote).foregroundStyle(danger)
                    }
                }
                if let income = preview?.income {
                    previewLine("Your income", income.yourIncome, strong: true)
                    ForEach(Array(income.theirs.enumerated()), id: \.offset) { _, part in
                        previewLine(part.name + " (you hold it for them)", part.amount, strong: false)
                    }
                    ForEach(Array(income.receivedBy.enumerated()), id: \.offset) { _, part in
                        previewLine(part.name + " owes you", part.amount, strong: false)
                    }
                }
            } footer: {
                Text(shareFooter)
            }
        }
    }

    /// What of a bill no one has paid yet, or how much the payments go over it; nil when they match.
    private func unfundedNote(_ unfunded: String) -> String? {
        var trimmed = unfunded
        if trimmed.contains(".") {
            while trimmed.hasSuffix("0") { trimmed.removeLast() }
            if trimmed.hasSuffix(".") { trimmed.removeLast() }
        }
        if trimmed.isEmpty || trimmed == "0" || trimmed == "-0" { return nil }
        if trimmed.hasPrefix("-") {
            return "The payments are \(formatMoney(String(trimmed.dropFirst()), books.grouping)) more than the bill."
        }
        return "\(formatMoney(trimmed, books.grouping)) of the bill has no payer yet. Say who paid the rest."
    }

    private func amountRow(_ name: String, text: Binding<String>) -> some View {
        HStack {
            Text(name)
            Spacer()
            TextField("Amount", text: text)
                .keyboardType(.decimalPad)
                .font(.figure(16))
                .multilineTextAlignment(.trailing)
                .frame(width: 110)
                .onChange(of: text.wrappedValue) { _, typed in
                    let clean = cleanAmount(typed, places: 2)
                    if clean != typed { text.wrappedValue = clean }
                }
        }
    }

    private var shareFooter: String {
        if preview?.expense != nil || preview?.income != nil { return "" }
        if let previewNote { return previewNote }
        if case .missing(let what) = draftShare, !people.isEmpty { return what }
        if kind == .income { return "Share an income you received with the people you choose." }
        return method == .equal ? "Share the bill equally with the people you choose." : method.hint
    }

    private func valueRow(_ name: String, text: Binding<String>) -> some View {
        HStack {
            Text(name)
            Spacer()
            TextField(kind == .income ? "Amount" : method == .percentage ? "%" : method == .shares ? "Shares" : "Amount", text: text)
                .keyboardType(.decimalPad)
                .font(.figure(16))
                .multilineTextAlignment(.trailing)
                .frame(width: 110)
                .onChange(of: text.wrappedValue) { _, typed in
                    let clean = cleanAmount(typed, places: 2)
                    if clean != typed { text.wrappedValue = clean }
                }
        }
    }

    private func previewLine(_ label: String, _ amount: String, strong: Bool) -> some View {
        HStack {
            Text(label).foregroundStyle(strong ? ink : muted)
            Spacer()
            Text(formatMoney(amount, books.grouping)).font(.figure(15))
        }
    }

    /// What sharing the bill or income would do, as the server works it out, once there is enough to ask about.
    private func askPreview() async {
        preview = nil
        previewNote = nil
        guard shown == "people", case .ready(let share) = draftShare else { return }
        try? await Task.sleep(for: .milliseconds(400))
        if Task.isCancelled { return }
        let ask = SharePreviewAsk(total: amount, date: Day(local: date).iso, payee: payee.trimmingCharacters(in: .whitespaces), share: share)
        do {
            preview = try await api.sharePreview(ask)
        } catch {
            if !Task.isCancelled { previewNote = error.localizedDescription }
        }
    }

    private func saveShared() {
        let share: Share
        switch draftShare {
        case .missing(let what): problem = what; return
        case .ready(let ready): share = ready
        }
        problem = nil
        saving = true
        let payeeText = payee.trimmingCharacters(in: .whitespaces)
        let noteText = note.trimmingCharacters(in: .whitespacesAndNewlines)
        let form = EntryForm(kind: kind.rawValue, date: Day(local: date).iso, payee: payeeText.isEmpty ? nil : payeeText,
                             comment: noteText.isEmpty ? nil : noteText, tags: tagsOf(tags), relatedId: related?.id, total: amount,
                             share: share)
        Task {
            do {
                _ = try await api.save(form)
                amount = ""; payee = ""; note = ""; tags = ""; people = []; values = [:]; mine = ""; paid = [:]; selfPaid = ""
                othersPaid = false; related = nil
                Haptics.saved()
                onSaved()
            } catch {
                if keepOffline(form, error) {
                    amount = ""; payee = ""; note = ""; tags = ""; people = []; values = [:]; mine = ""; paid = [:]; selfPaid = ""
                    othersPaid = false; related = nil
                    Haptics.saved()
                    onSaved()
                } else {
                    Haptics.refused()
                    problem = error.localizedDescription
                }
            }
            saving = false
        }
    }

    /// Offline, a new entry waits on the phone and is sent when the network returns (Home and Transactions list it
    /// until then). A change, a recurring rule or a repeat needs the server there and then. False when it was not kept.
    private func keepOffline(_ form: EntryForm, _ error: Error) -> Bool {
        guard (error as? ApiError)?.offline == true, editId == nil, rule == nil, let body = try? api.body(form) else { return false }
        api.outbox.add(body: body, title: form.payee ?? kind.label, amount: amount, kind: kind.rawValue, date: form.date)
        return true
    }

    private func save() {
        if shown == "people" { return saveShared() }
        let names: (String) -> String = { optionOf($0, groups)?.label ?? "each account" }
        let ready: Draft
        if several.count > 1, let side = severalSide {
            // The other side: the other account of a transfer, else the category (none on the Add page: it waits).
            let other = side == .from ? to : from
            let otherSide = kind == .transfer ? other : (asksCategory ? other : nil)
            ready = severalDraft(amount, side: side == .from ? "credit" : "debit", several, other: otherSide, names: names)
        } else if shown == "lines" {
            ready = splitDraft(amount, from: from, lines)
        } else {
            // On the Add page the category side is not drawn, so nothing it may still hold is sent.
            let f = kind == .income && !asksCategory ? nil : from
            let t = kind == .expense && !asksCategory ? nil : to
            ready = draft(kind, amount: amount, from: f, to: t, category: asksCategory || outsidePeople ? category : nil, groups,
                          outsidePeople: outsidePeople, askCrossing: asksCategory)
        }
        switch ready {
        case .missing(let what):
            problem = what
        case .ready(let rows):
            problem = nil
            saving = true
            let day = Day(local: date).iso
            let form = EntryForm(
                kind: kind.rawValue,
                date: day,
                payee: payee.trimmingCharacters(in: .whitespaces).isEmpty ? nil : payee.trimmingCharacters(in: .whitespaces),
                comment: note.trimmingCharacters(in: .whitespacesAndNewlines).isEmpty
                    ? nil : note.trimmingCharacters(in: .whitespacesAndNewlines),
                rows: withPostingDay(rows, account: postingAccount, day: postsOn.map { Day(local: $0).iso }, date: day),
                tags: tagsOf(tags),
                relatedId: related?.id,
                payeeContact: canName ? person?.id : nil,
                outside: outsidePeople)
            let repeating = repeatChoice.frequency
            let schedule = RecurringForm(payee: form.payee ?? "", comment: form.comment ?? "", tags: form.tags, rows: rows,
                                         frequency: frequency, every: every, startDate: day, endDate: endDate.map { Day(local: $0).iso })
            Task {
                do {
                    if let rule {
                        if let id = rule.id { try await api.updateRecurring(id, schedule) } else { try await api.saveRecurring(schedule) }
                    } else if let editId {
                        _ = try await api.update(editId, form)
                    } else if let repeating {
                        try await api.saveRecurring(RecurringForm(
                            payee: form.payee ?? "", comment: form.comment ?? "", tags: form.tags, rows: rows,
                            frequency: repeating, startDate: form.date))
                    } else {
                        _ = try await api.save(form)
                    }
                    amount = ""; payee = ""; note = ""; tags = ""; repeatChoice = .never; category = nil; lines = [SplitLine(), SplitLine()]
                    postsOn = nil; related = nil; person = nil; several = []; severalSide = nil; typingRow = nil
                    Haptics.saved()
                    onSaved()
                } catch {
                    if repeating == nil && keepOffline(form, error) {
                        amount = ""; payee = ""; note = ""; tags = ""; category = nil; lines = [SplitLine(), SplitLine()]
                        postsOn = nil; related = nil; person = nil; several = []; severalSide = nil; typingRow = nil
                        Haptics.saved()
                        onSaved()
                    } else if (error as? ApiError)?.offline == true && repeating != nil && editId == nil && rule == nil {
                        problem = "Repeating needs a connection. Save it once you're back online, or turn Repeat off."
                    } else {
                        Haptics.refused()
                        problem = error.localizedDescription
                    }
                }
                saving = false
            }
        }
    }
}

/// The groups of a side, in a sheet: accounts by type with their balances, or categories. Where a side may hold
/// several accounts, Select (top right, where Photos and Mail put it) ticks more than one (2026-12-15).
struct PickerSheet: View {
    let groups: [PickGroup]
    let books: Books
    /// What can be made from here: "account", "expense" or "income" (a category), each handed to `onNew`.
    var makes: [String] = []
    var onNew: (String) -> Void = { _ in }
    /// Offer Select: the accounts ticked, in the list's order (two or more; one is an ordinary pick).
    var onMany: (([String]) -> Void)? = nil
    let onPick: (String) -> Void
    /// While choosing several: what is ticked so far.
    @State var ticked: [String]? = nil

    var body: some View {
        NavigationStack {
            List {
                if groups.isEmpty && makes.isEmpty {
                    Text("Nothing to choose yet: add one in finode first.").foregroundStyle(Tokens.muted)
                }
                ForEach(groups, id: \.title) { group in
                    // The server's group stays "Expenses"; people see their envelopes.
                    Section(group.title == "Expenses" ? "Envelopes" : group.title) {
                        ForEach(group.options) { option in
                            Button { tap(option.id) } label: {
                                HStack(spacing: 12) {
                                    if let ticked {
                                        let on = ticked.contains(option.id)
                                        Image(systemName: on ? "checkmark.circle.fill" : "circle")
                                            .font(.title3)
                                            .foregroundStyle(on ? Color.accentColor : Tokens.faint)
                                            .contentTransition(.symbolEffect(.replace))
                                    }
                                    Text(option.label).foregroundStyle(Tokens.text)
                                    Spacer()
                                    if let balance = option.balance {
                                        Text(formatMoney(balance, books.grouping)).font(.figure(14)).foregroundStyle(Tokens.muted)
                                    }
                                }
                            }
                            .accessibilityAddTraits(ticked?.contains(option.id) == true ? .isSelected : [])
                        }
                    }
                }
            }
            .safeAreaInset(edge: .bottom) {
                if !makes.isEmpty && ticked == nil {
                    HStack {
                        ForEach(makes, id: \.self) { what in
                            Button(what == "account" ? "New account" : what == "expense" ? "New envelope" : "New category", systemImage: "plus") { onNew(what) }
                                .buttonStyle(.glass)
                        }
                    }
                    .padding()
                }
            }
            .navigationTitle(ticked.map { "\($0.count) selected" } ?? "Choose")
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                if onMany != nil {
                    ToolbarItem(placement: .topBarTrailing) {
                        if let ticked {
                            Button("Done") { done(ticked) }
                                .buttonStyle(.glassProminent)
                                .disabled(ticked.isEmpty)
                        } else {
                            Button("Select") { withAnimation(.snappy) { ticked = [] } }
                        }
                    }
                }
            }
        }
        .presentationDetents([.medium, .large])
    }

    private func tap(_ id: String) {
        guard var now = ticked else { return onPick(id) }
        if let at = now.firstIndex(of: id) { now.remove(at: at) } else { now.append(id) }
        withAnimation(.snappy(duration: 0.2)) { ticked = now }
    }

    private func done(_ chosen: [String]) {
        let order = groups.flatMap { $0.options.map(\.id) }.filter { chosen.contains($0) }
        if order.count == 1, let one = order.first { onPick(one) } else if order.count > 1 { onMany?(order) }
    }
}

/// Who shares a bill: the person's own list, each ticked on or off.
private struct PeopleRow: View {
    let options: [PickOption]
    @Binding var chosen: [String]
    @State private var open = false

    var body: some View {
        let names = options.filter { chosen.contains($0.id) }.map(\.label).joined(separator: ", ")
        Button { open = true } label: {
            HStack {
                Text("Shared with").foregroundStyle(Tokens.muted)
                Spacer()
                Text(names.isEmpty ? "Choose" : names).foregroundStyle(names.isEmpty ? Tokens.faint : Tokens.text).lineLimit(1)
            }
        }
        .sheet(isPresented: $open) {
            NavigationStack {
                List(options) { option in
                    let on = chosen.contains(option.id)
                    Button {
                        if on { chosen.removeAll { $0 == option.id } } else { chosen.append(option.id) }
                    } label: {
                        HStack {
                            Image(systemName: on ? "checkmark.circle.fill" : "circle").foregroundStyle(on ? Tokens.text : Tokens.faint)
                            Text(option.label).foregroundStyle(Tokens.text)
                        }
                    }
                }
                .navigationTitle("Shared with")
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .confirmationAction) {
                        Button { open = false } label: { Image(systemName: "checkmark") }
                            .buttonStyle(.glassProminent)
                            .accessibilityLabel("Done")
                    }
                }
            }
            .presentationDetents([.medium, .large])
        }
    }
}

/// A new account or category being made from a picker.
private struct Making: Identifiable { let id: String }

/// A row of several accounts, opened in its own sheet.
private struct RowRef: Identifiable { let id: Int }

/// The rows' fill on the bold page; the plain form keeps the system's own.
private struct RowFill: ViewModifier {
    let color: Color?
    @ViewBuilder func body(content: Content) -> some View {
        if let color { content.listRowBackground(color) } else { content }
    }
}
