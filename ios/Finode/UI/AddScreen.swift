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
    /// What the entry was when this form opened on it: what is typed is a change of that, whatever arrives meanwhile.
    @State private var seen: String?
    @Environment(\.dismiss) private var dismiss

    /// Whether the bold page shows, which draws its own top bar (Close, the kind).
    private var bold: Bool {
        guard case .loaded(let view) = form else { return false }
        if case .elsewhere = editStart(view) { return editId == nil }
        return true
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
            if let editId, seen == nil { seen = await api.seen(editId) }
            // The form opens at once on what the phone has, and takes the newest choices (accounts, categories) when they
            // come. An entry being changed waits for the server only while the phone has no books.
            form = await openSaved(form, fresh: editId != nil && seen == nil, read)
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
            switch editStart(view) {
            case .ready:
                EntryEditor(api: api, books: books, form: view, editId: editId, seen: seen, onSaved: onSaved, reload: reload)
            case .elsewhere(let why):
                ContentUnavailableView {
                    Label("Edit this entry on the web", systemImage: "globe")
                } description: {
                    Text(why == "person" ? "This entry is done with a person. Change it from their page: undo it there and record it again."
                         : why == "shared" ? "This bill is shared with people. Change it in finode on the web for now."
                         : "This entry has more lines than this screen shows. Change it in finode on the web.")
                }
            }
        } else {
            EntryEditor(api: api, books: books, form: view, sharedWith: ask["mode"] == "split" ? ask["with"] : nil, startKind: startKind,
                        onSaved: onSaved, reload: reload)
        }
    }
}

/// The bold page's small sheets.
private enum Panel: String, Identifiable {
    case note, date, posting, related, income
    var id: String { rawValue }
    var title: String {
        switch self {
        case .note: "Note"
        case .date: "Date"
        case .posting: "Posting day"
        case .related: "Related entry"
        case .income: "Split with people"
        }
    }
}

private struct EntryEditor: View {
    let api: Api
    let books: Books
    let form: EntryFormView
    var editId: String? = nil
    var seen: String? = nil
    let onSaved: () -> Void
    let reload: () -> Void

    init(api: Api, books: Books, form: EntryFormView, editId: String? = nil, seen: String? = nil, sharedWith: String? = nil,
         startKind: Kind? = nil, onSaved: @escaping () -> Void, reload: @escaping () -> Void) {
        self.api = api
        self.books = books
        self.form = form
        self.editId = editId
        self.seen = seen
        self.onSaved = onSaved
        self.reload = reload
        var card = started(form)
        // The kind picked from the + sheet wins over the one a blank form names (the bug Bijesh hit twice, 2026-12-13).
        if let startKind, editId == nil { card.turn(startKind, form.groups) }
        _card = State(initialValue: card)
        _date = State(initialValue: Day(form.date)?.localDate ?? Date())
        _payee = State(initialValue: form.payee ?? "")
        _note = State(initialValue: form.comment ?? "")
        _tags = State(initialValue: form.tags ?? [])
        _outside = State(initialValue: form.outside ?? false)
        _related = State(initialValue: form.related)
        _person = State(initialValue: form.payeePerson)
        // A person's page starts a bill shared with them.
        if let sharedWith { _bill = State(initialValue: BillSplit(people: [sharedWith])) }
    }

    @State private var card: EntryCard
    @State private var typing: TypingRow?
    @State private var date: Date
    @State private var payee: String
    @State private var note: String
    @State private var tags: [String]
    @State private var picking: Picking?
    @State private var making: Making?
    /// What was just made, until the form comes back with it.
    @State private var made: Making?
    @State private var saving = false
    @State private var problem: String?
    // Who shares a bill you paid (2026-12-22), set in its own sheet; it is shared while anyone is ticked.
    @State private var bill = BillSplit()
    @State private var splittingBill = false
    // An income shared with people, set in its own sheet: each one's part, and what they received of it for you.
    @State private var sharesIncome = false
    @State private var people: [String] = []
    @State private var values: [String: String] = [:]
    @State private var othersReceived = false
    @State private var received: [String: String] = [:]
    // What the server makes of a share, and what it was asked: the figures of another amount are never shown.
    @State private var preview: SharePreview?
    @State private var previewOf = ""
    @State private var previewNote: String?
    @State private var related: DetailRow?
    // A person named after "@" on an expense or an income: a gift to or from them, nothing owed.
    @State private var person: PersonRef?
    @State private var pickedName: String?
    @State private var suggestions = PayeeSuggestions()
    // Money lent to or borrowed from a person kept outside the budget (a large loan).
    @State private var outside: Bool
    @State private var panel: Panel?
    /// The payee is being typed, in its place under the amount.
    @State private var naming = false
    /// The tag row shows above the keypad.
    @State private var tagging = false
    @FocusState private var writing: String?
    @Environment(\.colorScheme) private var scheme
    @Environment(\.dismiss) private var dismiss

    private var kind: Kind { card.kind }
    private var groups: [PickGroup] { form.groups }
    private var envelopes: [PickOption] { form.envelopes ?? [] }
    /// The kind's colour: every entry's page has one.
    private var paint: KindPaint { kind.paint(dark: scheme == .dark) }
    private var ink: Color { paint.ink }
    private var muted: Color { paint.muted }
    private var faint: Color { paint.faint }
    private var day: String { Day(local: date).iso }

    // Sharing is for a new entry; a shared bill is edited on the web.
    private var peopleGroup: PickGroup? { editId == nil ? groups.first { $0.title == "People" } : nil }
    private var canShare: Bool { peopleGroup != nil && kind != .transfer }
    private var sharesBill: Bool { canShare && kind == .expense && !bill.people.isEmpty }
    private var isShared: Bool { sharesBill || (canShare && kind == .income && sharesIncome) }
    private var draftShare: ShareDraft {
        kind == .expense ? billShare(card.total, bill)
            : incomeShare(card.total, from: card.from.first?.choice, to: card.to.first?.choice, people: people, values: values,
                          received: othersReceived ? received : [:])
    }
    private var canName: Bool { !isShared && kind != .transfer }
    private var previewKey: String {
        guard isShared, case .ready(let share) = draftShare else { return "none" }
        return "\(card.total)|\(share)"
    }
    /// The server's figures for the share as it stands, once they are there.
    private var worked: SharePreview? { previewOf == previewKey ? preview : nil }
    /// What is yours of a bill; empty until the server has said.
    private var share: BillShare? {
        sharesBill ? BillShare(mine: worked?.expense?.userShare ?? "", owed: worked?.expense?.othersOwe ?? "") : nil
    }
    private var laid: CardLayout {
        let all = layOut(card, groups, bill: share)
        return isShared && kind == .income ? CardLayout(rows: all.rows, whole: all.whole, way: nil, person: true) : all
    }
    /// Every account, category and envelope the form offers.
    private var known: Set<String> { Set((groups.flatMap(\.options) + envelopes).map(\.id)) }

    var body: some View {
        page
            .sensoryFeedback(.selection, trigger: kind)
            .onChange(of: date) { _, _ in card.dated(day) }
            .onChange(of: writing) { before, now in
                // Leaving the payee's field any way at all closes it.
                if before == "payee", now != "payee" { naming = false }
            }
            .onChange(of: known) { _, _ in takeMade() }
            .task(id: previewKey) { await askPreview() }
            .task(id: "\(payee)|\(person?.id ?? "")") { await askSuggestions() }
            .sheet(item: $picking) { picker($0) }
            .sheet(isPresented: $splittingBill) {
                BillSplitSheet(api: api, books: books, people: peopleGroup?.options ?? [], total: card.total, date: day, split: bill) { bill = $0 }
            }
            .sheet(item: $making) { maker($0) }
    }

    // MARK: The page

    /// The whole screen in the kind's colour (2026-12-13), and quiet (2026-12-24, the owner's choice): Close, the kind (a
    /// menu) and the date at the top; the amount large, with + Payee right under it; the rows; finode's own keypad; and at
    /// the bottom "…", a menu with all an entry may also say, beside Save. While the payee is typed the phone's keyboard
    /// takes the place of what is below. Its glass is lit for the ink on it (`paint.scheme`), not for the phone's look: light
    /// glass under white ink is hard to read.
    private var page: some View {
        VStack(spacing: 0) {
            topBar
            Spacer(minLength: 4)
            hero
            Spacer(minLength: 4)
            if !naming { lower }
        }
        .background(paint.page.ignoresSafeArea())
        .animation(.snappy(duration: 0.3), value: kind)
        .animation(.snappy(duration: 0.25), value: naming)
        .animation(.snappy(duration: 0.25), value: tagging)
        .sheet(item: $panel) { which in
            panelSheet(which)
                .presentationBackground(paint.page)
                .environment(\.colorScheme, paint.scheme)
                .tint(ink)
        }
    }

    private var lower: some View {
        VStack(spacing: 8) {
            // The rows are given their height first, then the keypad; more than the screen holds scroll.
            ViewThatFits(in: .vertical) {
                rows
                ScrollView { rows }.scrollIndicators(.hidden)
            }
            .padding(.horizontal, 4)
            .layoutPriority(2)
            if tagging { TagRow(api: api, tags: $tags, payee: payee, paint: paint).environment(\.colorScheme, paint.scheme) }
            Keypad(amount: keypadTarget, paint: paint)
                .padding(.horizontal, 12)
                .layoutPriority(1)
            if let problem {
                Text(problem).font(.footnote.weight(.semibold)).foregroundStyle(ink).multilineTextAlignment(.center)
            }
            HStack(spacing: 10) {
                more
                Button(action: save) {
                    Text(saving ? "Saving…" : editId == nil ? "Save" : "Save changes")
                        .font(.headline)
                        .foregroundStyle(paint.buttonInk)
                        .frame(maxWidth: .infinity, minHeight: 54)
                        .background(paint.button, in: Capsule())
                }
                .buttonStyle(.plain)
                .disabled(saving)
            }
        }
        .padding(.horizontal, 16)
        .padding(.bottom, 8)
        .layoutPriority(1)
    }

    private var rows: some View {
        EntryCardView(card: card, laid: laid, groups: groups, envelopes: envelopes, books: books, paint: paint, typing: $typing,
                      pick: { part, row in picking = Picking(part: part, row: row.choice == nil ? nil : row.id) })
    }

    /// Everything an entry may also say, a line each. What was said reads as quiet text under the payee.
    private var more: some View {
        Menu {
            Button { tagging.toggle() } label: { Label("Tags", systemImage: "tag") }
            if canShare {
                Button {
                    if kind == .expense { splittingBill = true } else if sharesIncome { panel = .income } else { shareIncome(true) }
                } label: { Label("Split with people", systemImage: "person.2") }
            }
            Button { panel = .note } label: { Label("Note", systemImage: "text.alignleft") }
            if kind == .transfer {
                Button {
                    typing = nil
                    card.swap()
                } label: { Label("Swap From and To", systemImage: "arrow.up.arrow.down") }
            }
            if !postings.isEmpty {
                Button { panel = .posting } label: { Label("Posting day", systemImage: "calendar") }
            }
            if related != nil {
                Button { panel = .related } label: { Label("Related entry", systemImage: "link") }
            }
            if laid.person, !isShared {
                // A large loan kept apart from the budget.
                Toggle(isOn: $outside) { Label("Outside the budget", systemImage: "tray") }
            }
        } label: {
            Image(systemName: "ellipsis").font(.title3.weight(.semibold)).foregroundStyle(ink).frame(width: 54, height: 54).contentShape(Circle())
        }
        .menuOrder(.fixed)
        .glassEffect(.regular.tint(paint.field).interactive(), in: .circle)
        .environment(\.colorScheme, paint.scheme)
        .accessibilityLabel("More")
    }

    private var topBar: some View {
        HStack {
            Button { dismiss() } label: {
                Image(systemName: "xmark").font(.body.weight(.semibold)).frame(width: 44, height: 44)
            }
            .buttonStyle(.plain)
            .glassEffect(.regular.tint(paint.field), in: .circle)
            .environment(\.colorScheme, paint.scheme)
            .accessibilityLabel("Close")
            Spacer()
            Button { panel = .date } label: {
                Text(dateLabel).font(.headline).padding(.horizontal, 4).frame(minHeight: 44).contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Date: \(dateLabel)")
        }
        // The kind sits on the page's centre line whatever the widths of Close and the date beside it
        // (Bijesh, 2026-12-13: with Spacers it drifted towards the narrower side).
        .overlay {
            Menu {
                ForEach([Kind.income, .transfer, .expense]) { k in
                    Button { turn(k) } label: { Label(k.label, systemImage: k.symbol) }
                }
            } label: {
                HStack(spacing: 6) {
                    Text(kind.label).font(.headline)
                    Image(systemName: "chevron.down").font(.caption.weight(.bold))
                }
                .padding(.horizontal, 16)
                .frame(minHeight: 44)
                .contentShape(Rectangle())
            }
            .accessibilityLabel("Kind: \(kind.label)")
        }
        .foregroundStyle(ink)
        .padding(.horizontal, 16)
        .padding(.top, 8)
    }

    private var hero: some View {
        let small = laid.count > 5
        return VStack(spacing: small ? 2 : 6) {
            HStack(alignment: .top, spacing: 2) {
                if books.currency == "INR" {
                    Text("₹").font(.bigFigure(small ? 24 : 32, weight: .semibold)).foregroundStyle(ink).padding(.top, small ? 6 : 10)
                }
                Text(typedFigure)
                    .font(.bigFigure(small ? 56 : 84, weight: .bold))
                    .tracking(-2)
                    .foregroundStyle(card.total.isEmpty ? faint : ink)
                    .lineLimit(1)
                    .minimumScaleFactor(0.4)
                    .contentTransition(.numericText())
                    .animation(.snappy(duration: 0.25), value: card.total)
                Capsule().fill(ink.opacity(typing == nil && !naming ? 0.7 : 0)).frame(width: 3, height: small ? 48 : 72).padding(.top, small ? 8 : 10)
            }
            .padding(.horizontal, 20)
            // While a row is typed into, a tap on the amount gives the keypad back to it.
            .contentShape(Rectangle())
            .onTapGesture {
                typing = nil
                naming = false
            }
            .accessibilityElement(children: .ignore)
            .accessibilityLabel("Amount")
            .accessibilityValue(card.total.isEmpty ? "None" : typedFigure)
            .accessibilityAddTraits(.isButton)
            payeeLine(small)
            if !naming { said }
        }
    }

    /// The payee has one place: + Payee, which turns into the field, which turns into the name (a tap changes it).
    @ViewBuilder private func payeeLine(_ small: Bool) -> some View {
        if naming {
            payeeField
        } else if payee.isEmpty {
            Button { naming = true } label: {
                Label("Payee", systemImage: "plus")
                    .labelStyle(.titleAndIcon)
                    .font(.callout.weight(.semibold))
                    .padding(.horizontal, 16)
                    .frame(minHeight: small ? 32 : 38)
            }
            .buttonStyle(.plain)
            .foregroundStyle(ink)
            .glassEffect(.regular.tint(paint.field).interactive(), in: .capsule)
            .environment(\.colorScheme, paint.scheme)
            .accessibilityLabel("Add a payee")
        } else {
            Button { naming = true } label: {
                Text(payee).font(small ? .headline : .title3.weight(.semibold)).foregroundStyle(ink).lineLimit(1)
                    .padding(.horizontal, 20)
                    .frame(minHeight: small ? 28 : 38)
                    .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Payee: \(payee)")
        }
    }

    /// What else was said, in quiet text under the payee: who shares it, the tags, the note, the entry it belongs with. A
    /// tap changes it.
    private var said: some View {
        VStack(spacing: 2) {
            if isShared { sharedLine }
            if !tags.isEmpty || !note.isEmpty {
                HStack(spacing: 14) {
                    if !tags.isEmpty {
                        quiet(tags.joined(separator: ", "), "tag") { tagging.toggle() }.accessibilityLabel("Tags: \(tags.joined(separator: ", "))")
                    }
                    if !note.isEmpty { quiet(note, "text.alignleft") { panel = .note }.accessibilityLabel("Note: \(note)") }
                }
            }
            if let related { quiet("Related to \(related.title)", "link") { panel = .related } }
            if let person, canName {
                quiet("In \(person.name)'s activity, nothing owed", "xmark.circle") { self.person = nil }.accessibilityLabel("Take \(person.name) off")
            }
            if laid.person, !isShared, outside { quiet("Outside the budget", "tray") { outside = false } }
        }
        .padding(.horizontal, 20)
    }

    private func quiet(_ text: String, _ symbol: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            HStack(spacing: 5) {
                Image(systemName: symbol).font(.footnote)
                Text(text).font(.subheadline).lineLimit(1)
            }
            .foregroundStyle(muted)
            .frame(minHeight: 28)
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
    }

    /// "Today", or the day.
    private var dateLabel: String { day == books.today ? "Today" : shortDate(day, today: books.today) }

    /// The amount as typed, grouped, with what was typed after the point kept as it is.
    private var typedFigure: String {
        if card.total.isEmpty { return "0" }
        let parts = card.total.split(separator: ".", omittingEmptySubsequences: false)
        let whole = formatMoney(parts[0].isEmpty ? "0" : String(parts[0]), books.grouping)
        return parts.count > 1 ? whole + "." + parts[1] : whole
    }

    /// Who shares it, and what they owe: "Asha and Ravi owe ₹2,000", or what the server or the split still asks for.
    private var sharedLine: some View {
        let names = (peopleGroup?.options ?? []).filter { (sharesBill ? bill.people : people).contains($0.id) }.map(\.label)
        var says = names.isEmpty ? "Choose who shares it" : namesOf(names)
        if let e = worked?.expense {
            says += " \(names.count == 1 ? "owes" : "owe") \(money(e.othersOwe))"
        } else if let income = worked?.income {
            says += ", yours \(money(income.yourIncome))"
        } else if let previewNote {
            says = previewNote
        } else if case .missing(let what) = draftShare, !names.isEmpty {
            says += ": \(what)"
        }
        return quiet(says, "person.2") { if sharesBill { splittingBill = true } else { panel = .income } }
    }

    private func money(_ amount: String) -> String { withCurrency(formatMoney(amount, books.grouping), books.currency) }

    /// What the keypad types into: a row of several, or the amount.
    private var keypadTarget: Binding<String> {
        guard let row = typing, card[row.part].count > 1, card[row.part].contains(where: { $0.id == row.id }) else { return $card.total }
        return Binding(get: { card[row.part].first { $0.id == row.id }?.amount ?? "" },
                       set: { typed in if let at = card[row.part].firstIndex(where: { $0.id == row.id }) { card[row.part][at].amount = typed } })
    }

    // MARK: Choosing

    private func turn(_ next: Kind) {
        guard next != kind else { return }
        typing = nil
        sharesIncome = false
        card.turn(next, groups)
    }

    /// An income shared with people has one category and one account.
    private func shareIncome(_ on: Bool) {
        sharesIncome = on
        guard on else { return }
        typing = nil
        for part in [Part.from, .to] {
            card[part] = Array(card[part].prefix(1))
            for i in card[part].indices { card[part][i].amount = "" }
        }
        panel = .income
    }

    private func picker(_ at: Picking) -> some View {
        let filing = at.part == .envelopes
        let category = at.part == categoryPart(kind)
        let rows = card[at.part]
        let makes = filing ? "envelope" : category ? (kind == .income ? "income" : "expense") : "account"
        // One side cannot hold what the other has, nor one row what another row has.
        let taken = Set((filing || category ? [] : card[at.part == .from ? .to : .from].map(\.choice)) + rows.filter { $0.id != at.row }.map(\.choice))
        let shared = isShared && kind == .income
        return PickerSheet(
            title: side(kind, at.part).title,
            groups: filing ? [PickGroup(title: "", options: envelopes)] : offered(side(kind, at.part), groups),
            books: books, holds: filing, makes: makes, taken: taken,
            onNew: { name in
                picking = nil
                making = Making(what: makes, name: name, picking: at, known: known)
            },
            onMany: shared ? nil : { ids in choose(ids, at.part) },
            // A part that has several opens with them ticked: that is how one is added or taken off.
            ticked: rows.count > 1 && at.row != nil ? rows.map(\.choice) : nil
        ) { id in
            card.choose(id, at.part, row: at.row)
            picking = nil
        }
    }

    /// The ones ticked become the part's rows; the keypad moves to the first that waits for its amount.
    private func choose(_ ids: [String], _ part: Part) {
        picking = nil
        if ids.count > 1, part != .envelopes, ids.contains(where: { groupOf($0, groups) == "People" }) {
            problem = "A person goes alone on their side."
            return
        }
        card.tick(ids, part)
        typing = card[part].count > 1 ? card[part].first { !$0.typed }.map { TypingRow(part: part, id: $0.id) } : nil
    }

    @ViewBuilder private func maker(_ what: Making) -> some View {
        let done = {
            made = what
            making = nil
            reload()
        }
        switch what.what {
        case "account": NewAccountSheet(api: api, done: done)
        case "envelope": EnvelopeFormSheet(api: api, startName: what.name, done: done)
        default: NewCategorySheet(api: api, tab: what.what, startName: what.name, done: done)
        }
    }

    /// What was just made goes on the row it was made for.
    private func takeMade() {
        guard let made else { return }
        let options = made.picking.part == .envelopes ? envelopes : offered(side(kind, made.picking.part), groups).flatMap(\.options)
        guard let new = options.first(where: { !made.known.contains($0.id) }) else { return }
        card.choose(new.id, made.picking.part, row: made.picking.row)
        self.made = nil
    }

    // MARK: The small sheets

    /// The small sheets the page opens: the note, the date, and what the menu asks more about.
    @ViewBuilder private func panelSheet(_ which: Panel) -> some View {
        NavigationStack {
            Group {
                switch which {
                case .note:
                    Form {
                        TextField("Note", text: $note, prompt: Text("Note").foregroundStyle(faint), axis: .vertical)
                            .focused($writing, equals: "note")
                            .listRowBackground(paint.field)
                    }
                case .date:
                    Form {
                        DatePicker("Date", selection: $date, displayedComponents: .date)
                            .datePickerStyle(.graphical)
                            .listRowBackground(paint.field)
                    }
                case .posting, .related, .income: moreForm(which)
                }
            }
            .scrollContentBackground(.hidden)
            .foregroundStyle(ink)
            .navigationTitle(which.title)
            .navigationBarTitleDisplayMode(.inline)
            .toolbar {
                ToolbarItem(placement: .confirmationAction) { Button("Done") { panel = nil } }
            }
        }
        .presentationDetents(which == .date || which == .income ? [.large] : [.medium, .large])
        .onAppear { if which == .note { writing = "note" } }
    }

    /// The payee being typed, where its name will stand, and under it the names paid before, or after an "@" the people.
    private var payeeField: some View {
        VStack(spacing: 12) {
            TextField("Payee", text: $payee, prompt: Text("Payee").foregroundStyle(faint))
                .font(.title3.weight(.semibold))
                .foregroundStyle(ink)
                .tint(ink)
                .multilineTextAlignment(.center)
                .submitLabel(.done)
                .focused($writing, equals: "payee")
                .onSubmit { naming = false }
                .frame(minHeight: 38)
                .padding(.horizontal, 20)
                .onAppear { writing = "payee" }
            let offeredPeople = canName ? suggestions.people : []
            if !suggestions.names.isEmpty || !offeredPeople.isEmpty {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 8) {
                        ForEach(suggestions.names, id: \.self) { name in payeeChip(name) { take(name, nil) } }
                        ForEach(offeredPeople, id: \.id) { p in payeeChip("@" + p.name) { take(p.name, p) } }
                    }
                    .padding(.horizontal, 16)
                }
                .scrollClipDisabled()
                .defaultScrollAnchor(.center, for: .alignment)
            }
        }
    }

    private func payeeChip(_ name: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            Text(name).font(.subheadline.weight(.semibold)).foregroundStyle(ink).padding(.horizontal, 14).frame(height: 36)
        }
        .buttonStyle(.plain)
        .glassEffect(.regular.tint(paint.field), in: .capsule)
        .environment(\.colorScheme, paint.scheme)
    }

    private func take(_ name: String, _ someone: PersonRef?) {
        pickedName = name
        payee = name
        if let someone { person = someone }
        naming = false
    }

    /// What few entries need: a shared income, the day an account posts, the related entry.
    private func moreForm(_ which: Panel) -> some View {
        Form {
            Group {
                if which == .income, kind == .income, canShare, let peopleGroup {
                    Section {
                        Toggle("Shared with people", isOn: Binding(get: { sharesIncome }, set: { shareIncome($0) }))
                        if sharesIncome { incomeRows(peopleGroup.options) }
                    } footer: {
                        Text(sharesIncome ? shareFooter : "").foregroundStyle(muted)
                    }
                }
                if which == .posting {
                    Section { ForEach(postings, id: \.id) { postingRow($0) } }
                }
                if which == .related, let r = related {
                    Section {
                        HStack {
                            VStack(alignment: .leading) {
                                Text("Related to").font(.caption).foregroundStyle(muted)
                                Text("\(r.title) · \(shortDate(r.date, today: books.today))")
                            }
                            Spacer()
                            Button {
                                related = nil
                                panel = nil
                            } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(faint) }
                                .buttonStyle(.borderless)
                                .accessibilityLabel("Not related")
                        }
                    }
                }
            }
            .listRowBackground(paint.field)
        }
    }

    /// The accounts chosen, which may post on a day of their own (a card that posts later).
    private var postings: [TypingRow] {
        if isShared && kind == .income { return [] }
        return [Part.from, .to].filter { $0 != categoryPart(kind) }.flatMap { part in
            card[part].filter { groupOf($0.choice, groups) != "People" }.map { TypingRow(part: part, id: $0.id) }
        }
    }

    @ViewBuilder private func postingRow(_ at: TypingRow) -> some View {
        if let index = card[at.part].firstIndex(where: { $0.id == at.id }) {
            let row = card[at.part][index]
            let name = optionOf(row.choice, groups)?.label ?? "The account"
            let post = { (day: String?) in
                if let now = card[at.part].firstIndex(where: { $0.id == at.id }) { card[at.part][now].postsOn = day }
            }
            if let posts = row.postsOn, let local = Day(posts)?.localDate {
                HStack {
                    DatePicker("\(name) posts it on", selection: Binding(get: { local }, set: { post(Day(local: $0).iso) }),
                               in: date..., displayedComponents: .date)
                    Button { post(nil) } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(faint) }
                        .buttonStyle(.borderless)
                        .accessibilityLabel("Same day as the entry")
                }
            } else {
                Button("\(name) posts it on another day") { post(day) }
            }
        }
    }

    @ViewBuilder private func incomeRows(_ options: [PickOption]) -> some View {
        let names = Dictionary(uniqueKeysWithValues: options.map { ($0.id, $0.label) })
        PeopleRow(options: options, chosen: $people)
        ForEach(people, id: \.self) { id in
            amountRow(names[id] ?? "", text: Binding(get: { values[id] ?? "" }, set: { values[id] = $0 }))
        }
        if !people.isEmpty {
            Toggle("Someone else received some of it for you", isOn: $othersReceived)
            if othersReceived {
                ForEach(people, id: \.self) { id in
                    amountRow((names[id] ?? "") + " received", text: Binding(get: { received[id] ?? "" }, set: { received[id] = $0 }))
                }
            }
        }
        if let income = worked?.income {
            previewLine("Your income", income.yourIncome, strong: true)
            ForEach(Array(income.theirs.enumerated()), id: \.offset) { _, part in
                previewLine(part.name + " (you hold it for them)", part.amount, strong: false)
            }
            ForEach(Array(income.receivedBy.enumerated()), id: \.offset) { _, part in
                previewLine(part.name + " owes you", part.amount, strong: false)
            }
        }
    }

    private func amountRow(_ name: String, text: Binding<String>) -> some View {
        HStack {
            Text(name)
            Spacer()
            TextField("Amount", text: text)
                .keyboardType(.decimalPad)
                .font(.figure(.callout))
                .multilineTextAlignment(.trailing)
                .frame(width: 110)
                .onChange(of: text.wrappedValue) { _, typed in
                    let clean = cleanAmount(typed, places: 2)
                    if clean != typed { text.wrappedValue = clean }
                }
        }
    }

    private var shareFooter: String {
        if worked?.income != nil { return "" }
        if let previewNote { return previewNote }
        if case .missing(let what) = draftShare, !people.isEmpty { return what }
        return "Share an income you received with the people you choose."
    }

    private func previewLine(_ label: String, _ amount: String, strong: Bool) -> some View {
        HStack {
            Text(label).foregroundStyle(strong ? ink : muted)
            Spacer()
            Text(formatMoney(amount, books.grouping)).font(.figure(.subheadline))
        }
    }

    // MARK: Asking the server

    /// The chips under the payee: names while typing, people after an "@" (an edit offers people only).
    private func askSuggestions() async {
        let typed = payee.trimmingCharacters(in: .whitespaces)
        if typed.isEmpty || person != nil || typed == pickedName {
            suggestions = PayeeSuggestions()
            return
        }
        try? await Task.sleep(for: .milliseconds(250))
        if Task.isCancelled { return }
        suggestions = (try? await api.payeeSuggestions(typed, peopleOnly: editId != nil)) ?? PayeeSuggestions()
    }

    /// What sharing the bill or income would do, as the server works it out, once there is enough to ask about.
    private func askPreview() async {
        previewNote = nil
        let key = previewKey
        guard isShared, key != previewOf, case .ready(let share) = draftShare else { return }
        try? await Task.sleep(for: .milliseconds(400))
        if Task.isCancelled { return }
        let ask = SharePreviewAsk(total: card.total, date: day, payee: payee.trimmingCharacters(in: .whitespaces), share: share)
        do {
            let answer = try await api.sharePreview(ask)
            if Task.isCancelled { return }
            preview = answer
            previewOf = key
        } catch {
            if !Task.isCancelled { previewNote = error.localizedDescription }
        }
    }

    // MARK: Saving

    /// The entry as it is sent, or nil with the problem said.
    private func ready() -> EntryForm? {
        let text = payee.trimmingCharacters(in: .whitespaces), words = note.trimmingCharacters(in: .whitespacesAndNewlines)
        var entry = EntryForm(kind: kind.rawValue, date: day, payee: text.isEmpty ? nil : text, comment: words.isEmpty ? nil : words,
                              tags: tags, relatedId: related?.id)
        if isShared {
            switch draftShare {
            case .missing(let what): problem = what; return nil
            case .ready(let share): entry.share = share
            }
            entry.total = card.total
            if kind == .income { return entry }
        } else {
            entry.payeeContact = canName ? person?.id : nil
            entry.outside = laid.person && outside
        }
        // Until the server has worked out your share of a bill, one category stands for all of it; a split and an
        // envelope need its figures.
        let waiting = share?.mine.isEmpty == true
        if waiting, card.to.count > 1 || !card.envelopes.isEmpty {
            problem = previewNote ?? "Working out your share: try again in a moment"
            return nil
        }
        let known = waiting ? layOut(card, groups, bill: BillShare(mine: card.total)) : laid
        switch draft(card, known, groups, envelopes: envelopes) {
        case .missing(let what):
            problem = what
            return nil
        case .ready(let rows, let parts):
            entry.rows = rows
            entry.envelopes = parts
            return entry
        }
    }

    private func save() {
        problem = nil
        guard let entry = ready() else { return }
        saving = true
        Task {
            do {
                if let editId { try await api.update(editId, entry, seen: seen) } else { try await api.save(entry) }
                finished()
            } catch {
                if keepOffline(entry, error) {
                    finished()
                } else {
                    Haptics.refused()
                    problem = error.localizedDescription
                }
            }
            saving = false
        }
    }

    private func finished() {
        card.total = ""
        Haptics.saved()
        onSaved()
    }

    /// An entry with a person on it is the server's to save. Offline, a new one waits on the phone and is sent when the
    /// network returns (Transactions lists it until then). A change needs the server there and then. False when it was not
    /// kept.
    private func keepOffline(_ entry: EntryForm, _ error: Error) -> Bool {
        guard (error as? ApiError)?.offline == true, editId == nil, let body = try? api.body(entry) else { return false }
        api.outbox.add(body: body, title: entry.payee ?? kind.label, amount: card.total, kind: kind.rawValue, date: entry.date)
        return true
    }
}

/// Who shares an income: the person's own list, each ticked on or off.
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
                            .buttonStyle(.inkProminent)
                            .accessibilityLabel("Done")
                    }
                }
            }
            .presentationDetents([.medium, .large])
        }
    }
}

/// A row being chosen: one there is, or the one still open (`row` nil).
private struct Picking: Identifiable, Equatable {
    let part: Part
    let row: UUID?
    var id: String { part.rawValue }
}

/// A new account, category or envelope being made from a picker, for the row that was being chosen: when the form comes
/// back with it, it is that row's.
private struct Making: Identifiable, Equatable {
    /// "account", "expense", "income" (a category) or "envelope".
    let what: String
    let name: String
    let picking: Picking
    let known: Set<String>
    var id: String { what }
}
