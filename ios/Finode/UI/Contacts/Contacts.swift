import SwiftUI

// Contacts: who owes whom with each person, what is still open and what was done together. Every figure and line is the
// server's (services/pages/contacts_view.py); these screens only show it and send what the person chose.

private func owesLine(_ net: String, _ name: String? = nil) -> String {
    switch sign(of: net) {
    case .incoming: return name.map { "\($0) owes you" } ?? "Owes you"
    case .outgoing: return name.map { "You owe \($0)" } ?? "You owe"
    case .none: return "Settled up"
    }
}

private func unsigned(_ value: String, _ books: Books) -> String {
    withCurrency(formatMoney(value, books.grouping).replacingOccurrences(of: minus, with: ""), books.currency)
}

/// What a filter that leaves no one says.
private let noOne = ["owed": "No one owes you.", "owe": "You owe no one.", "archived": "No one is archived."]

private func isZero(_ value: String) -> Bool { !value.contains(where: { ("1"..."9").contains($0) }) }

/// Contacts: what everyone owes and is owed, a filter, then each person; a new person from the toolbar.
struct ContactsScreen: View {
    let api: Api
    let books: Books
    let changes: Int
    let changed: () -> Void
    @State private var show = "all"
    @State private var adding = false

    var body: some View {
        Loaded(key: "\(changes)-\(show)", load: { try await api.contacts(show: show) }) { (v: ContactsView) in
            // Before the first person there is no ₹0 card and no switch, only what the page is for.
            let none = v.rows.isEmpty && !v.everyone && v.show != "archived"
            List {
                if !none {
                    HeroCard {
                        Text(v.label).font(.subheadline).foregroundStyle(Tokens.muted)
                        HeroFigure(text: withCurrency(formatMoney(v.difference, books.grouping), books.currency))
                    }
                    let shows = v.shows.filter { $0.key != "archived" || v.hasArchived }
                    if shows.count > 1 {
                        Picker("Show", selection: $show) {
                            ForEach(shows, id: \.key) { Text($0.name).tag($0.key) }
                        }
                        .pickerStyle(.segmented)
                        .onPaper()
                    }
                    if v.rows.isEmpty { Text(noOne[v.show] ?? "No one here.").foregroundStyle(Tokens.muted) }
                }
                Section {
                    ForEach(v.rows) { p in
                        NavigationLink(value: Page.contact(p.id)) {
                            ListRow(icon: "user", title: p.name,
                                    line: [owesLine(p.net), p.sub].filter { !$0.isEmpty }.joined(separator: " · "),
                                    figure: unsigned(p.net, books),
                                    figureColor: sign(of: p.net) == .incoming ? Tokens.positive : Tokens.text)
                        }
                    }
                }
            }
            .pageList()
            .whenEmpty(none) {
                // Archived contacts are kept: with nobody else here, the page says so and leads to them.
                if v.hasArchived {
                    EmptyPage(symbol: "archivebox", title: "Everyone is archived",
                              text: "The contacts you archived are kept, with everything you did together.") {
                        Button("Show archived") { show = "archived" }.buttonStyle(.glass)
                    }
                } else {
                    EmptyPage(symbol: "person.2", title: "No contacts yet", text: "Keep track of money you lend, borrow and share with people.") {
                        Button("Add contact") { adding = true }.buttonStyle(.inkProminent)
                    }
                }
            }
        }
        .navigationTitle("Contacts")
        .bigTitle()
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button { adding = true } label: { Image(systemName: "plus") }.accessibilityLabel("Add a contact")
            }
        }
        .sheet(isPresented: $adding) { ContactFormSheet(api: api, books: books, contact: nil, done: changed) }
    }
}

/// What a contact's page has open over it.
private struct ContactSheet: Identifiable {
    /// edit, opening, opening/<entry>, forgive, entry/<id>, or add/<split|lend|borrow>.
    let id: String
}

/// A person: who owes whom as the hero, the short-hands to record with them, what is open, what was done together
/// (each opens its sheet), and the menu.
struct ContactScreen: View {
    let api: Api
    let books: Books
    let id: String
    let changes: Int
    let changed: () -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var settling = false
    @State private var sheet: ContactSheet?
    @State private var asking: String?
    @State private var problem: String?

    var body: some View {
        Loaded(key: "\(id)-\(changes)", gone: "contact", load: { try await api.contact(id) }) { (v: ContactView) in
            let owesInside = !isZero(v.receivable) || !isZero(v.payable)
            let owesOutside = !isZero(v.receivableOutside ?? "0") || !isZero(v.payableOutside ?? "0")
            let owes = owesInside || owesOutside
            // Nothing was ever recorded with them: no ₹0 card, only what the page is for and its three ways to begin
            // (2026-12-27).
            let unused = v.activity.isEmpty && v.open.isEmpty && !owes
            List {
                if let problem { Text(problem).foregroundStyle(Tokens.danger) }
                // The note and how to reach them stand under the card, so that the card starts right under the title.
                let reach = [v.archived ? "archived" : nil, v.phone, v.email].compactMap { $0 }.joined(separator: " · ")
                if !unused {
                    HeroCard(notes: [v.notes ?? "", reach].filter { !$0.isEmpty }) {
                        Text(sign(of: v.net) == .none ? "All settled up" : owesLine(v.net, v.name)).font(.subheadline).foregroundStyle(Tokens.muted)
                        HeroFigure(text: unsigned(v.net, books))
                        if owesOutside {
                            // Who owes whom on each side of the budget's edge.
                            Text([sideSays(v.insideNet ?? "0", "inside the budget"), sideSays(v.outsideNet ?? "0", "outside the budget")]
                                .compactMap { $0 }.joined(separator: " · "))
                                .font(.footnote).foregroundStyle(Tokens.muted)
                        }
                    }
                } else {
                    ForEach([v.notes ?? "", reach].filter { !$0.isEmpty }, id: \.self) {
                        Text($0).font(.footnote).foregroundStyle(Tokens.muted).onPaper()
                    }
                }
                if !v.archived && !unused {
                    // The short-hands: settling up, a bill shared with them, and money lent or borrowed. Five have no room
                    // in one row, so with two ways to settle the last two wait in a menu.
                    let both = owesInside && owesOutside
                    HStack {
                        if owesInside {
                            Button("Settle") { settling = true }.buttonStyle(.inkProminent)
                        }
                        if owesOutside {
                            Button(owesInside ? "Settle outside" : "Settle") { sheet = ContactSheet(id: "add/settle-outside") }
                                .buttonStyle(.inkProminent)
                        }
                        Button("Expense") { sheet = ContactSheet(id: "add/split") }
                        if both {
                            Menu {
                                Button("Lend") { sheet = ContactSheet(id: "add/lend") }
                                Button("Borrow") { sheet = ContactSheet(id: "add/borrow") }
                            } label: {
                                Image(systemName: "ellipsis").frame(minHeight: 20)
                            }
                            .accessibilityLabel("Lend or borrow") // the menu at the top of the page is More
                        } else {
                            Button("Lend") { sheet = ContactSheet(id: "add/lend") }
                            Button("Borrow") { sheet = ContactSheet(id: "add/borrow") }
                        }
                    }
                    .lineLimit(1)
                    .minimumScaleFactor(0.7)
                    .buttonStyle(.glass)
                    .onPaper()
                }
                if !v.open.isEmpty {
                    Section("Open") {
                        ForEach(v.open) { o in
                            Button { sheet = ContactSheet(id: "entry/\(o.transactionId)") } label: {
                                ListRow(icon: nil, title: o.name, line: openLine(o),
                                        figure: withCurrency(formatMoney(o.outstanding, books.grouping), books.currency),
                                        figureColor: o.receivable ? Tokens.positive : Tokens.text)
                            }
                        }
                    }
                    .headerProminence(.increased)
                }
                if !unused {
                    Section {
                        if v.activity.isEmpty { Text("Nothing yet with \(v.name).").foregroundStyle(Tokens.muted) }
                        ForEach(v.activity) { a in
                            Button { sheet = ContactSheet(id: "entry/\(a.transactionId)") } label: {
                                ListRow(icon: nil, title: a.title,
                                        line: [shortDate(a.date, today: books.today), a.sub ?? "", a.outside == true ? "outside the budget" : ""]
                                            .filter { !$0.isEmpty }.joined(separator: " · "),
                                        figure: withCurrency(formatMoney(a.amount, books.grouping), books.currency),
                                        figureColor: a.income ? Tokens.positive : Tokens.text)
                            }
                        }
                    } header: {
                        Text("Activity")
                    } footer: {
                        if v.moreActivity > 0 { Text("\(v.moreActivity) older \(v.moreActivity == 1 ? "entry" : "entries") not shown.") }
                    }
                    .headerProminence(.increased)
                }
            }
            .pageList()
            .whenEmpty(unused) {
                EmptyPage(symbol: "person", title: "Nothing with \(v.name) yet",
                          text: v.archived ? "They were archived before anything was recorded."
                              : "Share an expense, or note what you lend or borrow, to see who owes whom.") {
                    if !v.archived {
                        HStack {
                            Button("Expense") { sheet = ContactSheet(id: "add/split") }.buttonStyle(.inkProminent)
                            Button("Lend") { sheet = ContactSheet(id: "add/lend") }.buttonStyle(.glass)
                            Button("Borrow") { sheet = ContactSheet(id: "add/borrow") }.buttonStyle(.glass)
                        }
                        .lineLimit(1)
                        .minimumScaleFactor(0.7)
                    }
                }
            }
            .navigationTitle(v.name)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    menu(v, owes: owes, owesInside: owesInside, owesOutside: owesOutside)
                }
            }
            .sheet(isPresented: $settling) { SettleUpSheet(api: api, books: books, contact: v, done: changed) }
            .sheet(item: $sheet) { s in sheetView(s, v) }
            .alert("Remove \(v.name)?", isPresented: Binding(get: { asking == "remove" }, set: { if !$0 { asking = nil } })) {
                Button("Remove", role: .destructive) {
                    act(leave: true) { _ = try await api.removeContact(v.id) }
                }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text("Someone you never dealt with is deleted; otherwise they are archived. What you did together stays.")
            }
        }
        .bigTitle()
    }

    private func openLine(_ o: OpenRow) -> String {
        var parts = [shortDate(o.date, today: books.today)]
        if let who = o.who { parts.append(who) }
        if let settled = o.settled {
            parts.append("\(formatMoney(settled, books.grouping)) of \(formatMoney(o.original, books.grouping)) paid")
        }
        if o.outside == true { parts.append("outside the budget") }
        return parts.joined(separator: " · ")
    }

    /// Who owes whom on one side of the budget's edge, or nothing when it is settled there.
    private func sideSays(_ net: String, _ place: String) -> String? {
        switch sign(of: net) {
        case .none: return nil
        case .incoming: return "Owes you \(unsigned(net, books)) \(place)"
        default: return "You owe \(unsigned(net, books)) \(place)"
        }
    }

    private func menu(_ v: ContactView, owes: Bool, owesInside: Bool, owesOutside: Bool) -> some View {
        Menu {
            Button("Edit", systemImage: "pencil") { sheet = ContactSheet(id: "edit") }
            if !v.archived {
                Button("Add an opening balance", systemImage: "plus") { sheet = ContactSheet(id: "opening") }
            }
            if !v.archived && owesInside {
                Button(!isZero(v.receivable) ? "Forgive \(v.name)" : "\(v.name) let you off", systemImage: "checkmark") {
                    sheet = ContactSheet(id: "forgive")
                }
            }
            if !v.archived && owesOutside {
                Button((!isZero(v.receivableOutside ?? "0") ? "Forgive \(v.name)" : "\(v.name) let you off") + " (outside the budget)",
                       systemImage: "checkmark") {
                    sheet = ContactSheet(id: "forgive-outside")
                }
            }
            if v.archived {
                Button("Restore \(v.name)") { act { try await api.contactAction(v.id, "restore") } }
            } else if !owes {
                Button("Archive", systemImage: "archivebox") { act(leave: true) { try await api.contactAction(v.id, "archive") } }
            }
            Button("Remove", systemImage: "trash", role: .destructive) { asking = "remove" }
        } label: {
            Image(systemName: "ellipsis")
        }
        .accessibilityLabel("More")
    }

    @ViewBuilder private func sheetView(_ s: ContactSheet, _ v: ContactView) -> some View {
        let close = { sheet = nil; changed() }
        switch s.id {
        case "edit": ContactFormSheet(api: api, books: books, contact: v, done: changed)
        case "opening": OpeningSheet(api: api, books: books, contactId: v.id, transactionId: nil, done: changed)
        case "forgive": ForgiveSheet(api: api, books: books, contactId: v.id, outside: false, done: changed)
        case "forgive-outside": ForgiveSheet(api: api, books: books, contactId: v.id, outside: true, done: changed)
        case "add/split": AddScreen(api: api, books: books, ask: ["mode": "split", "with": v.id], onSaved: close)
        // Outside the budget to start with (the owner's rule, 2026-12-30); the form's Inside budget switch changes it.
        case "add/lend": AddScreen(api: api, books: books, ask: ["move": "lend", "with": v.id, "outside": "1"], onSaved: close)
        case "add/borrow": AddScreen(api: api, books: books, ask: ["move": "borrow", "with": v.id, "outside": "1"], onSaved: close)
        case "add/settle-outside":
            AddScreen(api: api, books: books, ask: ["move": "settle", "with": v.id, "outside": "1"], onSaved: close)
        default:
            if s.id.hasPrefix("opening/") {
                OpeningSheet(api: api, books: books, contactId: v.id, transactionId: String(s.id.dropFirst("opening/".count)), done: changed)
            } else if s.id.hasPrefix("entry/") {
                ContactEntrySheet(api: api, books: books, contactId: v.id, transactionId: String(s.id.dropFirst("entry/".count)),
                                 done: changed) { opening in
                    sheet = ContactSheet(id: "opening/\(opening)")
                }
            }
        }
    }

    /// Runs a change, then reads the books again; `leave` goes back to the list (an archived or removed person).
    private func act(leave: Bool = false, _ work: @escaping () async throws -> Void) {
        Task {
            do {
                try await work()
                problem = nil
                changed()
                if leave { dismiss() }
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}

/// A person's details, and on a new person what they already owed (both or neither).
struct ContactFormSheet: View {
    let api: Api
    let books: Books
    let contact: ContactView?
    let done: () -> Void
    @State private var name = ""
    @State private var phone = ""
    @State private var email = ""
    @State private var notes = ""
    @State private var direction = "receivable"
    @State private var amount = ""
    @State private var since = Date()
    @State private var started = false

    var body: some View {
        ActionSheet {
            ActionForm(title: contact == nil ? "New contact" : "Edit \(contact?.name ?? "")", button: contact == nil ? "Add contact" : "Save changes",
                       check: { name.trimmingCharacters(in: .whitespaces).isEmpty ? "Give them a name" : nil },
                       save: save, done: done) {
                Section {
                    TextField("Name", text: $name)
                    TextField("Phone (optional)", text: $phone).keyboardType(.phonePad)
                    TextField("Email (optional)", text: $email).keyboardType(.emailAddress).textInputAutocapitalization(.never)
                    TextField("Notes (optional)", text: $notes, axis: .vertical)
                }
                if contact == nil {
                    Section("Already owed? (optional)") {
                        Picker("Who owes", selection: $direction) {
                            Text("They owe you").tag("receivable")
                            Text("You owe them").tag("payable")
                        }
                        .pickerStyle(.segmented)
                        AmountRow(title: "Amount", amount: $amount, books: books)
                        if !amount.isEmpty { DatePicker("Since", selection: $since, displayedComponents: .date) }
                    }
                }
            }
        }
        .onAppear {
            guard !started else { return }
            started = true
            name = contact?.name ?? ""
            phone = contact?.phone ?? ""
            email = contact?.email ?? ""
            notes = contact?.notes ?? ""
            if let day = Day(books.today) { since = day.localDate }
        }
    }

    private func save() async throws {
        var body = ContactWrite(name: name.trimmingCharacters(in: .whitespaces), phone: phone.trimmingCharacters(in: .whitespaces),
                                email: email.trimmingCharacters(in: .whitespaces), notes: notes.trimmingCharacters(in: .whitespacesAndNewlines))
        if let contact {
            try await api.updateContact(contact.id, changed(contact, body))
        } else {
            if !isZero(amount) { body.opening = OpeningBalance(direction: direction, amount: amount, date: Day(local: since).iso) }
            try await api.addContact(body)
        }
    }

    /// What the form says that the person did not: an empty detail clears it.
    private func changed(_ contact: ContactView, _ form: ContactWrite) -> ContactChange {
        func new(_ now: String?, _ before: String?) -> String? { now == before ?? "" ? nil : now }
        return ContactChange(name: new(form.name, contact.name), email: new(form.email, contact.email), phone: new(form.phone, contact.phone),
                            notes: new(form.notes, contact.notes))
    }
}

/// What a person already owed before finode: a new opening balance, or one to change (`transactionId`).
struct OpeningSheet: View {
    let api: Api
    let books: Books
    let contactId: String
    let transactionId: String?
    let done: () -> Void
    /// What the phone had of it as the form was read.
    @State private var seen: String?

    var body: some View {
        ActionSheet {
            Loaded(key: "opening-\(contactId)-\(transactionId ?? "")", fresh: true, load: {
                if let transactionId { seen = await api.seen(transactionId) }
                return try await api.openingForm(contactId, transactionId: transactionId)
            }) {
                (form: OpeningFormView) in
                OpeningFields(api: api, books: books, contactId: contactId, transactionId: transactionId, seen: seen, form: form, done: done)
            }
        }
    }
}

private struct OpeningFields: View {
    let api: Api
    let books: Books
    let contactId: String
    let transactionId: String?
    let seen: String?
    let form: OpeningFormView
    let done: () -> Void
    @State private var direction = "receivable"
    @State private var amount = ""
    @State private var since = Date()
    @State private var note = ""
    @State private var outside = false
    @State private var started = false

    private var paid: String? { form.paid.flatMap { isZero($0) ? nil : $0 } }

    var body: some View {
        ActionForm(title: transactionId == nil ? "Opening balance" : "Edit opening balance", button: "Save",
                   check: { isZero(amount) ? "Enter an amount" : nil }, save: {
            let date = Day(local: since).iso, text = note.trimmingCharacters(in: .whitespacesAndNewlines)
            if let transactionId {
                let change = OpeningChange(direction: direction == form.direction ? nil : direction,
                                           amount: amount == cleanAmount(form.amount ?? "", places: books.places) ? nil : amount,
                                           date: date == form.date ? nil : date, description: text == form.description ? nil : text)
                try await api.updateOpening(transactionId, change, seen: seen)
            } else {
                let opening = OpeningBalance(direction: direction, amount: amount, date: date, description: text, outside: outside)
                try await api.addOpening(contactId, opening)
            }
        }, done: done) {
            Section {
                if paid == nil {
                    Picker("Who owes", selection: $direction) {
                        Text("\(form.contactName) owes you").tag("receivable")
                        Text("You owe \(form.contactName)").tag("payable")
                    }
                    .pickerStyle(.segmented)
                }
                if transactionId == nil {
                    Picker("Budget", selection: $outside) {
                        Text("Inside the budget").tag(false)
                        Text("Outside the budget").tag(true)
                    }
                    .pickerStyle(.segmented)
                } else if outside {
                    Text("Outside the budget.").foregroundStyle(Tokens.muted)
                }
                AmountRow(title: "Amount", amount: $amount, books: books)
                DatePicker("Since", selection: $since, displayedComponents: .date)
                TextField("Note (optional)", text: $note, axis: .vertical)
            } footer: {
                if let paid {
                    Text("\(formatMoney(paid, books.grouping)) of it is paid back already, so it can't go below that.")
                } else {
                    Text("What was owed with \(form.contactName) before finode. None of your accounts move; "
                         + (outside ? "outside the budget it does not count in Unallocated (a large loan)." : "it counts in Unallocated."))
                }
            }
        }
        .onAppear {
            guard !started else { return }
            started = true
            direction = form.direction
            amount = cleanAmount(form.amount ?? "", places: books.places)
            note = form.description
            outside = form.outside ?? false
            if let day = Day(form.date) { since = day.localDate }
        }
    }
}

/// Letting a debt go: what they owe you as spending in a category, or what you owed them (they let you off) as earning.
struct ForgiveSheet: View {
    let api: Api
    let books: Books
    let contactId: String
    /// Letting go what is owed outside the budget: it stays outside, with no category.
    let outside: Bool
    let done: () -> Void

    var body: some View {
        ActionSheet {
            Loaded(key: "forgive-\(contactId)-\(outside)", fresh: true, load: { try await api.forgiveForm(contactId, outside: outside) }) {
                (form: ForgiveFormView) in
                if let direction = form.direction {
                    ForgiveFields(api: api, books: books, contactId: contactId, form: form, direction: direction, done: done)
                } else {
                    Text("Nothing is owed either way with \(form.contactName).").foregroundStyle(Tokens.muted).padding()
                }
            }
        }
    }
}

private struct ForgiveFields: View {
    let api: Api
    let books: Books
    let contactId: String
    let form: ForgiveFormView
    let direction: String
    let done: () -> Void
    @State private var amount = ""
    @State private var category: String?
    @State private var day = Date()
    @State private var note = ""
    @State private var started = false

    private var theyOwe: Bool { direction == "receivable" }
    private var outside: Bool { form.outside ?? false }

    var body: some View {
        ActionForm(title: theyOwe ? "Forgive \(form.contactName)" : "\(form.contactName) let you off", button: theyOwe ? "Forgive" : "Let off",
                   check: {
                       if isZero(amount) { return "Enter an amount" }
                       if category == nil && !outside { return "Choose a category" }
                       return nil
                   }, save: {
                       let text = note.trimmingCharacters(in: .whitespacesAndNewlines)
                       try await api.forgive(contactId, Forgive(direction: direction, amount: amount, categoryId: outside ? nil : category,
                                                                date: Day(local: day).iso, description: text.isEmpty ? nil : text,
                                                                outside: outside))
                   }, done: done) {
            Section {
                AmountRow(title: "Amount", amount: $amount, books: books)
                if !outside {
                    PickRow(title: theyOwe ? "Spent as" : "Earned as", groups: form.categories, books: books, selection: $category)
                }
                DatePicker("Date", selection: $day, displayedComponents: .date)
                TextField("Note (optional)", text: $note, axis: .vertical)
            } footer: {
                if outside {
                    Text((theyOwe ? "\(form.contactName) owes you " : "You owe \(form.contactName) ") + unsigned(form.owed, books)
                         + (theyOwe ? " outside the budget. Letting it go stays outside it." : " outside the budget. Being let off stays outside it."))
                } else {
                    Text((theyOwe ? "\(form.contactName) owes you " : "You owe \(form.contactName) ") + unsigned(form.owed, books)
                         + (theyOwe ? ". What you let go is spending in the category you choose." : ". What they let you off is earning in the category you choose."))
                }
            }
        }
        .onAppear {
            guard !started else { return }
            started = true
            amount = cleanAmount(form.owed, places: books.places)
            if let d = Day(form.date) { day = d.localDate }
        }
    }
}

/// One entry with a contact: its lines, and what can be done with it (edit an opening balance, reverse it).
private struct ContactEntrySheet: View {
    let api: Api
    let books: Books
    let contactId: String
    let transactionId: String
    let done: () -> Void
    let onEditOpening: (String) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var asking = false
    @State private var problem: String?
    /// What the phone had of it as the page was read.
    @State private var seen: String?

    var body: some View {
        ActionSheet {
            Loaded(key: "contact-entry-\(contactId)-\(transactionId)", load: {
                seen = await api.seen(transactionId)
                return try await api.contactEntry(contactId, transactionId)
            }) {
                (e: ContactEntryView) in
                Form {
                    Section {
                        Text(e.title).font(.headline)
                        Text(shortDate(e.date, today: books.today) + " · " + withCurrency(formatMoney(e.amount, books.grouping), books.currency))
                            .foregroundStyle(Tokens.muted)
                        ForEach(e.notes, id: \.self) { Text($0) }
                    }
                    Section {
                        if e.canEdit { Button("Edit") { onEditOpening(e.transactionId) } }
                        if e.canReverse { Button("Reverse", role: .destructive) { asking = true } }
                    }
                    if let problem { Text(problem).foregroundStyle(Tokens.danger) }
                }
                .scrollContentBackground(.hidden)
                .navigationTitle("Entry")
                .navigationBarTitleDisplayMode(.inline)
                .alert("Reverse this entry?", isPresented: $asking) {
                    Button("Reverse", role: .destructive) { run { try await api.reverseEntry(contactId, e.transactionId, seen: seen) } }
                    Button("Cancel", role: .cancel) {}
                } message: {
                    Text("\(e.title) is undone: what it moved goes back. This can't be undone.")
                }
            }
        }
    }

    private func run(_ work: @escaping () async throws -> Void) {
        Task {
            do {
                try await work()
                done()
                dismiss()
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}
