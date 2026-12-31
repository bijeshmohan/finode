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
            switch editStart(view, places: books.places) {
            case .ready:
                EntryEditor(api: api, books: books, form: view, editId: editId, seen: seen, onSaved: onSaved, reload: reload)
            case .elsewhere(let why):
                ContentUnavailableView {
                    Label("Edit this entry on the web", systemImage: "globe")
                } description: {
                    Text(why == "contact" ? "This entry is done with a contact. Change it from their page: undo it there and record it again."
                         : "This entry has more lines than this screen shows. Change it in finode on the web.")
                }
            }
        } else {
            EntryEditor(api: api, books: books, form: view, sharedWith: ask["mode"] == "split" ? ask["with"] : nil, startKind: startKind,
                        onSaved: onSaved, reload: reload)
        }
    }
}

/// The page's small sheets, for what few entries need.
private enum Panel: String, Identifiable {
    case posting, related, income
    var id: String { rawValue }
    var title: String {
        switch self {
        case .posting: "Posting day"
        case .related: "Related entry"
        case .income: "Split with contacts"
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
        var card = started(form, places: books.places)
        // The kind picked from the + sheet wins over the one a blank form names (the bug Bijesh hit twice, 2026-12-13).
        if let startKind, editId == nil { card.turn(startKind, form.groups) }
        _card = State(initialValue: card)
        _date = State(initialValue: Day(form.date)?.localDate ?? Date())
        _payee = State(initialValue: form.payee ?? "")
        _note = State(initialValue: form.comment ?? "")
        _tags = State(initialValue: form.tags ?? [])
        _outside = State(initialValue: form.outside ?? false)
        _related = State(initialValue: form.related)
        _contact = State(initialValue: form.payeeContact)
        // A contact's page starts a bill shared with them.
        _bill = State(initialValue: sharedWith.map { BillSplit(contacts: [$0]) } ?? startBill(form))
        let income = startIncome(form)
        _sharesIncome = State(initialValue: !income.contacts.isEmpty)
        _contacts = State(initialValue: income.contacts)
        _values = State(initialValue: income.parts)
        _received = State(initialValue: income.received)
        _othersReceived = State(initialValue: !income.received.isEmpty)
    }

    @Environment(\.colorScheme) private var scheme
    @State private var card: EntryCard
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
    @State private var bill: BillSplit
    @State private var splittingBill = false
    /// The first person was added to share an income: its own sheet opens once the one they were added from is gone.
    @State private var sharingNext = false
    // An income shared with contacts, set in its own sheet: each one's part, and what they received of it for you.
    @State private var sharesIncome: Bool
    @State private var contacts: [String]
    @State private var values: [String: String]
    @State private var othersReceived: Bool
    @State private var received: [String: String]
    // What the server makes of a share, and what it was asked: the figures of another amount are never shown.
    @State private var preview: SharePreview?
    @State private var previewOf = ""
    @State private var previewNote: String?
    @State private var related: DetailRow?
    // A person named after "@" on an expense or an income: a gift to or from them, nothing owed.
    @State private var contact: ContactRef?
    @State private var pickedName: String?
    @State private var suggestions = PayeeSuggestions()
    // Money lent to or borrowed from a contact kept outside the budget.
    @State private var outside: Bool
    @State private var panel: Panel?
    /// The payee is being typed, in its place under the amount.
    @State private var naming = false
    /// The payee's field has had the keyboard for a moment: until then iOS can take the focus back by itself.
    @State private var settled = false
    /// The Tags row shows what can be chosen.
    @State private var tagging = false
    /// The note is being typed, in its own row.
    @State private var noting = false
    /// The calendar is open under the day.
    @State private var dating = false
    /// The page's width, for the size of the amount.
    @State private var room: CGFloat = 340
    /// What the keyboard types into: "amount", "payee", "note", or a row's own amount by its id.
    @FocusState private var writing: String?

    private var kind: Kind { card.kind }
    private var groups: [PickGroup] { form.groups }
    private var envelopes: [PickOption] { form.envelopes ?? [] }
    private var day: String { Day(local: date).iso }

    private var contactsGroup: PickGroup? { groups.first { $0.title == "Contacts" } }
    private var friends: [PickOption] { contactsGroup?.options ?? [] }
    /// Also before there is anyone to share with: the sheet then offers to add them.
    private var canShare: Bool { kind != .transfer }
    private var sharesBill: Bool { canShare && kind == .expense && !bill.contacts.isEmpty }
    private var isShared: Bool { sharesBill || (canShare && kind == .income && sharesIncome) }
    private var draftShare: ShareDraft {
        kind == .expense ? billShare(card.total, bill)
            : incomeShare(card.total, from: card.from.first?.choice, to: card.to.first?.choice, contacts: contacts, values: values,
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
        let all = layOut(card, groups, bill: share, outside: outside)
        return isShared && kind == .income ? CardLayout(rows: all.rows, whole: all.whole, way: nil, contact: true) : all
    }
    /// Every account, category and envelope the form offers.
    private var known: Set<String> { Set((groups.flatMap(\.options) + envelopes).map(\.id)) }

    var body: some View {
        page
            .sensoryFeedback(.selection, trigger: kind)
            .onChange(of: date) { _, _ in card.dated(day) }
            .onChange(of: writing) { before, now in
                // Leaving the payee's field any way at all closes it.
                if before == "payee", now != "payee", settled || now != nil { naming = false }
                if before == "note", now != "note" { noting = false }
                if now == "amount" || now == "payee" { tagging = false }
            }
            .onChange(of: known) { _, _ in takeMade() }
            .task(id: previewKey) { await askPreview() }
            .task(id: "\(payee)|\(contact?.id ?? "")") { await askSuggestions() }
            .navigationDestination(item: $picking) { picker($0) }
            .onChange(of: friends.map(\.id)) { before, now in
                guard before.isEmpty, !now.isEmpty, splittingBill, kind == .income else { return }
                contacts = now
                sharingNext = true
                splittingBill = false
            }
            .sheet(isPresented: $splittingBill, onDismiss: {
                guard sharingNext else { return }
                sharingNext = false
                shareIncome(true)
            }) {
                WhoSharesSheet(api: api, books: books, contacts: friends, bill: kind == .expense, total: card.total, date: day, split: bill,
                               added: reload) { bill = $0 }
            }
            .sheet(item: $making) { maker($0) }
            .sheet(item: $panel) { panelSheet($0) }
            // Swiped down by accident, what was typed would be gone: Close asks for it.
            .interactiveDismissDisabled(!card.total.isEmpty)
    }

    // MARK: The page

    /// A plain form (2026-12-25, the owner's choice, project files record-page-slip/) in the app's own colours, all of it
    /// Apple's parts: a sheet with Close, the kind (a menu, with its round mark, the page's only colour) and ✓ at the top;
    /// the amount large, with + Payee right under it; then the system's grouped list of labelled rows. What the entry does
    /// not say yet waits in the bar at the bottom, which rides above the keyboard. The number pad shows only while an
    /// amount is typed.
    private var page: some View {
        ScrollViewReader { scroll in
            List {
                Section {
                    hero
                        .listRowBackground(Color.clear)
                        .listRowInsets(EdgeInsets())
                        .listRowSeparator(.hidden)
                        .id("top")
                }
                Section {
                    rows(canOutside ? [.from, .to] : nil)
                }
                // Money with a contact (the owner's choice, 2026-12-30): where it is kept, and outside the budget what paid it.
                if canOutside {
                    Section {
                        Toggle("Inside budget", isOn: Binding(get: { !outside }, set: { outside = !$0 })).switchGreen()
                            .frame(minHeight: 52)
                            .formRow(ends: true)
                        rows([.envelopes])
                    }
                }
                Section { facts }
            }
            .toolbar { if trying == "list" { ToolbarItemGroup(placement: .keyboard) { keys } } }
            .listStyle(.insetGrouped)
            .listSectionSpacing(16)
            .environment(\.defaultMinListRowHeight, 30)
            .contentMargins(.top, 0, for: .scrollContent)
            .scrollContentBackground(.hidden)
            .background(Tokens.bg)
            .scrollDismissesKeyboard(.interactively)
            .onGeometryChange(for: CGFloat.self) { $0.size.width } action: { room = max($0 - 40, 100) }
            .onChange(of: problem) { _, now in if now != nil { withAnimation { scroll.scrollTo("top", anchor: .top) } } }
        }
        .animation(.snappy(duration: 0.25), value: naming)
        .animation(.snappy(duration: 0.25), value: tagging)
        .animation(.snappy(duration: 0.25), value: dating)
        .animation(.snappy(duration: 0.25), value: outside)
        .toolbar { bar }
        // A new entry starts at its amount, with the number pad up.
        .task {
            guard editId == nil, card.total.isEmpty, trying != "default" else { return }
            if trying == "again" {
                writing = "amount"
                try? await Task.sleep(for: .milliseconds(700))
                writing = nil
                try? await Task.sleep(for: .milliseconds(500))
            }
            writing = "amount"
        }
        .modifier(TryDefault(on: trying == "default", writing: $writing))
        .safeAreaBar(edge: .bottom) { if trying == "bar", writing != nil { HStack { keys }.padding(.horizontal, 16).padding(.vertical, 8) } }
    }

    private func rows(_ only: [Part]?) -> some View {
        FormRows(card: card, laid: laid, groups: groups, envelopes: envelopes, books: books, shared: shared, only: only, writing: $writing,
                 amount: rowAmount) { part, row in pick(part, row.choice == nil ? nil : row.id) }
    }

    @ToolbarContentBuilder private var bar: some ToolbarContent {
        ToolbarItem(placement: .principal) { kindMenu }
        ToolbarItem(placement: .confirmationAction) {
            // Filled once there is an amount: a filled one that is off has a white ✓ on pale glass, which can't be seen.
            let ready = !card.total.isEmpty
            Group {
                if ready {
                    Button(action: save) { Image(systemName: "checkmark") }.buttonStyle(.inkProminent).disabled(saving)
                } else {
                    Button(action: save) { Image(systemName: "checkmark").foregroundStyle(Tokens.faint) }.buttonStyle(.automatic).disabled(true)
                }
            }
                .accessibilityLabel(saving ? "Saving" : "Save")
        }
        ToolbarSpacer(.flexible, placement: .bottomBar)
        ToolbarItemGroup(placement: .bottomBar) { tools }
        ToolbarSpacer(.flexible, placement: .bottomBar)
        if trying == "0" || trying == "again" || trying == "default" || (trying == "flag" && writing != nil) {
            ToolbarItemGroup(placement: .keyboard) { keys }
        }
    }

    @ViewBuilder private var keys: some View {
        Group {
            tools
            Spacer()
            // The number pad has no Next or Done of its own.
            if writing == "amount", let open = openAccount {
                Button("Next") { pick(open, nil) }.accessibilityHint("Choose the account")
            } else {
                Button("Done") { writing = nil }
            }
        }
    }

    private var kindMenu: some View {
        Menu {
            ForEach([Kind.income, .transfer, .expense]) { k in
                Button { turn(k) } label: {
                    Label { Text(k.label) } icon: { Image(uiImage: k.menuMark(scheme)).renderingMode(.original) }
                }
            }
        } label: {
            HStack(spacing: 7) {
                KindDot(kind: kind)
                Text(kind.label).font(.headline)
                Image(systemName: "chevron.down").font(.caption.weight(.bold))
            }
            .foregroundStyle(Tokens.text)
            .frame(minHeight: 44)
            .contentShape(Rectangle())
        }
        .accessibilityLabel("Kind: \(kind.label)")
    }

    /// What the entry does not say yet. Once said it is a row, and gone from here; what few entries need is behind "…".
    @ViewBuilder private var tools: some View {
        if !tagging, tags.isEmpty {
            Button("Tags", systemImage: "number") {
                rest()
                tagging = true
            }
        }
        if !noting, note.isEmpty {
            Button("Note", systemImage: "text.alignleft") {
                rest()
                noting = true
            }
        }
        if kind == .transfer || !postings.isEmpty {
            Menu("More", systemImage: "ellipsis") {
                if kind == .transfer {
                    Button("Swap From and To", systemImage: "arrow.up.arrow.down") { card.swap() }
                }
                if !postings.isEmpty {
                    Button("Posting day", systemImage: "calendar") {
                        rest()
                        panel = .posting
                    }
                }
            }
            .menuOrder(.fixed)
        }
    }

    private var canOutside: Bool { laid.contact && !isShared }

    /// The first account still to choose: where Next goes from the amount.
    private var openAccount: Part? { [Part.from, .to].first { $0 != categoryPart(kind) && card[$0].isEmpty } }

    /// The number pad and the keyboard are only for what is being typed: anything else puts them away.
    private func rest() {
        writing = nil
        tagging = false
        dating = false
    }

    private func pick(_ part: Part, _ row: UUID?) {
        rest()
        picking = Picking(part: part, row: row)
    }

    private func shareWith() {
        rest()
        if kind == .expense || friends.isEmpty { splittingBill = true } else if sharesIncome { panel = .income } else { shareIncome(true) }
    }

    private var hero: some View {
        let small = laid.count > 5
        // As large as its digits leave room for; a comma or a point is under half a digit wide.
        let digits = typedFigure(card.total, books.grouping).reduce(0.0) { $0 + ($1.isNumber ? 1 : 0.4) }
        let size = min(small ? 48 : 64, room / (0.64 * max(digits, 1) + 0.6))
        return VStack(spacing: small ? 0 : 4) {
            HStack(alignment: .top, spacing: 2) {
                if books.currency == "INR" {
                    Text("₹").font(.bigFigure(size * 0.42, weight: .semibold)).foregroundStyle(Tokens.muted).padding(.top, size * 0.12)
                        .accessibilityHidden(true)
                }
                AmountField(amount: $card.total, books: books, label: "Amount", placeholder: "0")
                    .font(.bigFigure(size, weight: .bold))
                    .focused($writing, equals: "amount")
                    .toolbar { if trying == "field" { ToolbarItemGroup(placement: .keyboard) { keys } } }
                    .fixedSize()
            }
            .frame(maxWidth: .infinity)
            // A tap beside the figure is one on it.
            .contentShape(Rectangle())
            .onTapGesture { writing = "amount" }
            payeeLine(small)
            if let contact, canName, !naming {
                Button { self.contact = nil } label: {
                    Label("In \(contact.name)'s activity, nothing owed", systemImage: "xmark.circle").font(.subheadline).foregroundStyle(Tokens.muted)
                        .frame(minHeight: 32)
                }
                .buttonStyle(.plain)
                .accessibilityLabel("Take \(contact.name) off")
            }
            if let problem {
                Text(problem).font(.footnote.weight(.semibold)).foregroundStyle(Tokens.danger).multilineTextAlignment(.center).padding(.top, 4)
            }
        }
        .frame(maxWidth: .infinity)
    }

    /// The payee has one place: + Payee, which turns into the field, which turns into the name (a tap changes it).
    @ViewBuilder private func payeeLine(_ small: Bool) -> some View {
        if naming {
            payeeField
        } else if payee.isEmpty {
            Button { naming = true } label: { HStack(spacing: 6) { Image(systemName: "plus"); Text("Payee") } }
                .font(.callout.weight(.semibold))
                .buttonStyle(.bordered)
                .buttonBorderShape(.capsule)
                .controlSize(small ? .small : .regular)
                .foregroundStyle(Tokens.text)
                .accessibilityLabel("Add a payee")
        } else {
            Button { naming = true } label: {
                Text(payee).font(small ? .headline : .title3.weight(.semibold)).foregroundStyle(Tokens.text).lineLimit(1)
                    .padding(.horizontal, 20)
                    .frame(minHeight: small ? 30 : 38)
                    .contentShape(Rectangle())
            }
            .buttonStyle(.plain)
            .accessibilityLabel("Payee: \(payee)")
        }
    }

    /// The form's last card: the day, then the tags, the note and the related entry, once said.
    @ViewBuilder private var facts: some View {
        FormLine(label: "Date") {
            // The system's calendar opens under the row, as in Reminders.
            Button(dateLabel) {
                let open = !dating
                rest()
                dating = open
            }
            .font(.subheadline.weight(.semibold))
            .buttonStyle(.bordered)
            .buttonBorderShape(.capsule)
            .foregroundStyle(Tokens.text)
            .accessibilityLabel("Date: \(dateLabel)")
            Spacer(minLength: 0)
        }
        .formRow(ends: true)
        if dating {
            DatePicker("Date", selection: $date, displayedComponents: .date)
                .datePickerStyle(.graphical)
                .onChange(of: date) { _, _ in dating = false }
                .formRow(ends: true)
        }
        if tagging {
            FormLine(label: "Tags") { TagRow(api: api, tags: $tags, payee: payee) { rest() }.padding(.vertical, 7) }
                .formRow(ends: true)
        } else if !tags.isEmpty {
            said("Tags", tags.joined(separator: ", ")) {
                rest()
                tagging = true
            }
        }
        if noting || !note.isEmpty {
            FormLine(label: "Note") {
                TextField("Note", text: $note, prompt: Text("Note").foregroundStyle(Tokens.faint), axis: .vertical)
                    .font(.body.weight(.semibold))
                    .lineLimit(1...4)
                    .submitLabel(.done)
                    .focused($writing, equals: "note")
                    // A field of several lines takes Return as a new one: here it ends the note.
                    .onChange(of: note) { _, now in
                        guard now.hasSuffix("\n") else { return }
                        note = String(now.dropLast())
                        writing = nil
                    }
                    .onAppear { if noting { writing = "note" } }
            }
            .formRow(ends: true)
        }
        if let related {
            said("Related", related.title) {
                rest()
                panel = .related
            }
        }
    }

    private func said(_ label: String, _ text: String, action: @escaping () -> Void) -> some View {
        Button(action: action) {
            FormLine(label: label) {
                Text(text).font(.body.weight(.semibold)).foregroundStyle(Tokens.text).lineLimit(1)
                Spacer(minLength: 0)
            }
            .contentShape(Rectangle())
        }
        .buttonStyle(.plain)
        .accessibilityLabel("\(label): \(text)")
        .formRow(ends: true)
    }

    /// "Today", or the day.
    private var dateLabel: String { day == books.today ? "Today" : shortDate(day, today: books.today) }

    /// Who shares the entry, and what is still asked for or what an income leaves you.
    private var shared: WithContacts? {
        guard canShare else { return nil }
        guard isShared else { return WithContacts(none: true) { shareWith() } }
        let chosen = friends.filter { (sharesBill ? bill.contacts : contacts).contains($0.id) }
        let shares = worked?.expense?.shares ?? []
        var note: String?
        if chosen.isEmpty {
            note = "Choose who shares it"
        } else if let income = worked?.income {
            note = "Yours \(money(income.yourIncome))"
        } else if worked?.expense == nil {
            if let previewNote { note = previewNote } else if case .missing(let what) = draftShare { note = what }
        }
        return WithContacts(contacts: chosen.map { one in (one.label, shares.first { $0.contactId == one.id }?.shareAmount) }, note: note,
                          mine: worked?.expense?.userShare) { shareWith() }
    }

    /// A row's own amount.
    private func rowAmount(_ part: Part, _ id: UUID) -> Binding<String> {
        // As it is drawn: scaled, where the bill was shared after it was typed.
        Binding(get: { laid.rows[part]?.first { $0.id == id && !$0.rest }?.value ?? "" },
                set: { typed in
                    guard typed != (laid.rows[part]?.first { $0.id == id && !$0.rest }?.value ?? "") else { return }
                    card.takeDrawn(part, laid)
                    if let at = card[part].firstIndex(where: { $0.id == id }) { card[part][at].amount = typed }
                })
    }

    private func money(_ amount: String) -> String { withCurrency(formatMoney(amount, books.grouping), books.currency) }

    // MARK: Choosing

    private func turn(_ next: Kind) {
        guard next != kind else { return }
        sharesIncome = false
        card.turn(next, groups)
    }

    /// An income shared with contacts has one category and one account.
    private func shareIncome(_ on: Bool) {
        sharesIncome = on
        guard on else { return }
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
        return PickerPage(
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
            card.takeDrawn(at.part, laid)
            card.choose(id, at.part, row: at.row)
            picking = nil
        }
    }

    /// The ones ticked become the part's rows; the number pad goes to the first that waits for its amount.
    private func choose(_ ids: [String], _ part: Part) {
        picking = nil
        if ids.count > 1, part != .envelopes, ids.contains(where: { groupOf($0, groups) == "Contacts" }) {
            problem = "A contact goes alone on their side."
            return
        }
        card.takeDrawn(part, laid)
        card.tick(ids, part)
        guard card[part].count > 1, let next = card[part].first(where: { !$0.typed }) else { return }
        Task {
            // Once the list has slid away: a field still off the screen can't take the number pad.
            try? await Task.sleep(for: .milliseconds(500))
            writing = next.id.uuidString
        }
    }

    @ViewBuilder private func maker(_ what: Making) -> some View {
        let done = {
            made = what
            making = nil
            reload()
        }
        switch what.what {
        case "account": NewAccountSheet(api: api, books: books, done: done)
        case "envelope": EnvelopeFormSheet(api: api, startName: what.name, done: done)
        default: NewCategorySheet(api: api, tab: what.what, startName: what.name, done: done)
        }
    }

    /// What was just made goes on the row it was made for.
    private func takeMade() {
        guard let made else { return }
        let options = made.picking.part == .envelopes ? envelopes : offered(side(kind, made.picking.part), groups).flatMap(\.options)
        guard let new = options.first(where: { !made.known.contains($0.id) }) else { return }
        card.takeDrawn(made.picking.part, laid)
        card.choose(new.id, made.picking.part, row: made.picking.row)
        self.made = nil
    }

    // MARK: The small sheets

    /// The small sheets the page opens, for what few entries need.
    private func panelSheet(_ which: Panel) -> some View {
        NavigationStack {
            moreForm(which)
                .navigationTitle(which.title)
                .navigationBarTitleDisplayMode(.inline)
                .toolbar {
                    ToolbarItem(placement: .confirmationAction) { Button("Done") { panel = nil }.buttonStyle(.inkProminent) }
                }
        }
        .presentationDetents(which == .income ? [.large] : [.medium, .large])
    }

    /// The payee being typed, where its name will stand, and under it the names paid before, or after an "@" the contacts.
    private var payeeField: some View {
        VStack(spacing: 12) {
            TextField("Payee", text: $payee, prompt: Text("Payee").foregroundStyle(Tokens.faint))
                .font(.title3.weight(.semibold))
                .foregroundStyle(Tokens.text)
                .multilineTextAlignment(.center)
                .submitLabel(.done)
                .focused($writing, equals: "payee")
                .onSubmit { naming = false }
                .frame(minHeight: 38)
                .padding(.horizontal, 20)
                .task {
                    // The focus a field asks for as it comes is sometimes dropped at once: it is asked for again, and
                    // only leaving the field after that closes it.
                    settled = false
                    writing = "payee"
                    for _ in 0..<5 {
                        try? await Task.sleep(for: .milliseconds(100))
                        if Task.isCancelled { break }
                        writing = writing ?? "payee"
                    }
                    settled = true
                }
            let offeredContacts = canName ? suggestions.contacts : []
            if !suggestions.names.isEmpty || !offeredContacts.isEmpty {
                ScrollView(.horizontal, showsIndicators: false) {
                    HStack(spacing: 8) {
                        ForEach(suggestions.names, id: \.self) { name in payeeChip(name) { take(name, nil) } }
                        ForEach(offeredContacts, id: \.id) { p in payeeChip("@" + p.name) { take(p.name, p) } }
                    }
                    .padding(.horizontal, 16)
                }
                .scrollClipDisabled()
                .defaultScrollAnchor(.center, for: .alignment)
            }
        }
    }

    private func payeeChip(_ name: String, action: @escaping () -> Void) -> some View {
        Button(name, action: action)
            .font(.subheadline.weight(.semibold))
            .buttonStyle(.bordered)
            .buttonBorderShape(.capsule)
            .foregroundStyle(Tokens.text)
    }

    private func take(_ name: String, _ someone: ContactRef?) {
        pickedName = name
        payee = name
        if let someone { contact = someone }
        // The field is left before it goes: a tap on the name opens it again, and a late goodbye would close that one.
        writing = nil
        naming = false
    }

    /// What few entries need: a shared income, the day an account posts, the related entry.
    private func moreForm(_ which: Panel) -> some View {
        Form {
            Group {
                if which == .income, kind == .income, canShare, let contactsGroup {
                    Section {
                        Toggle("Shared with contacts", isOn: Binding(get: { sharesIncome }, set: { shareIncome($0) })).switchGreen()
                        if sharesIncome { incomeRows(contactsGroup.options) }
                    } footer: {
                        Text(sharesIncome ? shareFooter : "").foregroundStyle(Tokens.muted)
                    }
                }
                if which == .posting {
                    Section { ForEach(postings, id: \.id) { postingRow($0) } }
                }
                if which == .related, let r = related {
                    Section {
                        HStack {
                            VStack(alignment: .leading) {
                                Text("Related to").font(.caption).foregroundStyle(Tokens.muted)
                                Text("\(r.title) · \(shortDate(r.date, today: books.today))")
                            }
                            Spacer()
                            Button {
                                related = nil
                                panel = nil
                            } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(Tokens.faint) }
                                .buttonStyle(.borderless)
                                .accessibilityLabel("Not related")
                        }
                    }
                }
            }
        }
    }

    /// The accounts chosen, which may post on a day of their own (a card that posts later).
    private var postings: [RowAt] {
        if isShared && kind == .income { return [] }
        return [Part.from, .to].filter { $0 != categoryPart(kind) }.flatMap { part in
            card[part].filter { groupOf($0.choice, groups) != "Contacts" }.map { RowAt(part: part, id: $0.id) }
        }
    }

    @ViewBuilder private func postingRow(_ at: RowAt) -> some View {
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
                    Button { post(nil) } label: { Image(systemName: "xmark.circle.fill").foregroundStyle(Tokens.faint) }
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
        ContactsRow(options: options, chosen: $contacts)
        ForEach(contacts, id: \.self) { id in
            amountRow(names[id] ?? "", text: Binding(get: { values[id] ?? "" }, set: { values[id] = $0 }))
        }
        if !contacts.isEmpty {
            Toggle("Someone else received some of it for you", isOn: $othersReceived).switchGreen()
            if othersReceived {
                ForEach(contacts, id: \.self) { id in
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
                .keyboardType(amountPad(books.places))
                .font(.figure(.callout))
                .multilineTextAlignment(.trailing)
                .frame(width: 110)
                .onChange(of: text.wrappedValue) { _, typed in
                    let clean = cleanAmount(typed, places: books.places)
                    if clean != typed { text.wrappedValue = clean }
                }
        }
    }

    private var shareFooter: String {
        if worked?.income != nil { return "" }
        if let previewNote { return previewNote }
        if case .missing(let what) = draftShare, !contacts.isEmpty { return what }
        return "Share an income you received with the contacts you choose."
    }

    private func previewLine(_ label: String, _ amount: String, strong: Bool) -> some View {
        HStack {
            Text(label).foregroundStyle(strong ? Tokens.text : Tokens.muted)
            Spacer()
            Text(formatMoney(amount, books.grouping)).font(.figure(.subheadline))
        }
    }

    // MARK: Asking the server

    /// The chips under the payee: names while typing, contacts after an "@" (an edit offers contacts only).
    private func askSuggestions() async {
        let typed = payee.trimmingCharacters(in: .whitespaces)
        if typed.isEmpty || contact != nil || typed == pickedName {
            suggestions = PayeeSuggestions()
            return
        }
        try? await Task.sleep(for: .milliseconds(250))
        if Task.isCancelled { return }
        suggestions = (try? await api.payeeSuggestions(typed, contactsOnly: editId != nil)) ?? PayeeSuggestions()
    }

    /// What sharing the bill or income would do, as finode works it out, once there is enough to ask about.
    private func askPreview() async {
        previewNote = nil
        let key = previewKey
        guard isShared, key != previewOf, case .ready(let share) = draftShare else { return }
        // An entry being changed opens with its figures.
        if editId == nil || !previewOf.isEmpty { try? await Task.sleep(for: .milliseconds(400)) }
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
            entry.payeeContact = canName ? contact?.id : nil
            entry.outside = laid.contact && outside
        }
        // Until your share of a bill is worked out, one category stands for all of it; a split and an
        // envelope need its figures.
        let waiting = share?.mine.isEmpty == true
        if waiting, card.to.count > 1 || card.to.contains(where: \.typed) || !card.envelopes.isEmpty {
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
                Haptics.refused()
                problem = error.localizedDescription
            }
            saving = false
        }
    }

    private func finished() {
        card.total = ""
        Haptics.saved()
        onSaved()
    }
}

/// Who shares an income: the person's own list, each ticked on or off.
private struct ContactsRow: View {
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

/// A row there is.
private struct RowAt {
    let part: Part
    let id: UUID
}

/// A row being chosen: one there is, or the one still open (`row` nil).
private struct Picking: Hashable {
    let part: Part
    let row: UUID?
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

private let trying = ProcessInfo.processInfo.environment["FINODE_TRY"] ?? "0"
private struct TryDefault: ViewModifier {
    let on: Bool
    let writing: FocusState<String?>.Binding
    func body(content: Content) -> some View {
        if on { content.defaultFocus(writing, "amount", priority: .userInitiated) } else { content }
    }
}
