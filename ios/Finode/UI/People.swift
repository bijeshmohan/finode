import SwiftUI

// People: who owes whom with each person, what is still open and what was done together. Every figure and line is the
// server's (services/people_view.py); these screens only show it and send what the person chose.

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

private func isZero(_ value: String) -> Bool { !value.contains(where: { ("1"..."9").contains($0) }) }

/// People: what everyone owes and is owed, a filter, then each person; a new person from the toolbar.
struct PeopleScreen: View {
    let api: Api
    let books: Books
    let changes: Int
    let changed: () -> Void
    @State private var show = "all"
    @State private var adding = false
    @State private var invited = false

    var body: some View {
        Loaded(key: "\(changes)-\(show)", load: { try await api.people(show: show) }) { (v: PeopleView) in
            List {
                HeroCard {
                    Text(v.label).font(.subheadline).foregroundStyle(Tokens.muted)
                    HeroFigure(text: withCurrency(formatMoney(v.difference, books.grouping), books.currency))
                    if v.waiting > 0 {
                        Text("\(v.waiting) \(v.waiting == 1 ? "bill" : "bills") from linked people to accept. Open the person to answer.")
                            .font(.footnote).foregroundStyle(Tokens.muted)
                    }
                }
                .pageBlock()
                let shows = v.shows.filter { $0.key != "archived" || v.hasArchived }
                if shows.count > 1 {
                    Picker("Show", selection: $show) {
                        ForEach(shows, id: \.key) { Text($0.name).tag($0.key) }
                    }
                    .pickerStyle(.segmented)
                    .pageBlock()
                }
                if v.rows.isEmpty {
                    Text(!v.everyone && v.show == "all" ? "No one yet. Add the people you share bills with, lend to or borrow from." : "No one here.")
                        .foregroundStyle(Tokens.muted).pageBlock()
                }
                ForEach(Array(v.rows.enumerated()), id: \.element.id) { i, p in
                    NavigationLink(value: Page.person(p.id)) {
                        ListRow(icon: "user", title: p.name,
                                line: [owesLine(p.net), p.sub].filter { !$0.isEmpty }.joined(separator: " · "),
                                figure: unsigned(p.net, books),
                                figureColor: sign(of: p.net) == .incoming ? Tokens.positive : Tokens.text)
                    }
                    .listCardRow(i, of: v.rows.count)
                }
            }
            .pageList()
        }
        .navigationTitle("People")
        .navigationBarTitleDisplayMode(.large)
        .toolbar {
            ToolbarItem(placement: .topBarTrailing) {
                Button { invited = true } label: { Image(systemName: "link") }.accessibilityLabel("Open an invite someone sent you")
            }
            ToolbarItem(placement: .topBarTrailing) {
                Button { adding = true } label: { Image(systemName: "plus") }.accessibilityLabel("Add a person")
            }
        }
        .sheet(isPresented: $adding) { PersonFormSheet(api: api, books: books, person: nil, done: changed) }
        .sheet(isPresented: $invited) { AcceptInviteSheet(api: api, books: books, done: changed) }
    }
}

/// What a person's page has open over it.
private struct PersonSheet: Identifiable {
    /// edit, opening, opening/<entry>, forgive, invite, entry/<id>, or add/<split|lend|borrow>.
    let id: String
}

/// A person: who owes whom as the hero, the short-hands to record with them, bills waiting, what is open, what was
/// done together (each opens its sheet), and the menu.
struct PersonScreen: View {
    let api: Api
    let books: Books
    let id: String
    let changes: Int
    let changed: () -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var settling = false
    @State private var accepting: Proposal?
    @State private var sheet: PersonSheet?
    @State private var asking: String?
    @State private var problem: String?

    var body: some View {
        Loaded(key: "\(id)-\(changes)", load: { try await api.person(id) }) { (v: PersonView) in
            let owesInside = !isZero(v.receivable) || !isZero(v.payable)
            let owesOutside = !isZero(v.receivableOutside ?? "0") || !isZero(v.payableOutside ?? "0")
            let owes = owesInside || owesOutside
            let state = v.link?.state ?? "none"
            List {
                if let notes = v.notes, !notes.isEmpty { Text(notes).font(.subheadline).foregroundStyle(Tokens.muted).pageBlock() }
                let details = [v.archived ? "archived" : nil, state == "linked" ? "on finode" : nil, v.phone, v.email].compactMap { $0 }
                if !details.isEmpty { Text(details.joined(separator: " · ")).font(.footnote).foregroundStyle(Tokens.muted).pageBlock() }
                if let problem { Text(problem).foregroundStyle(Tokens.danger).pageBlock() }
                HeroCard {
                    Text(sign(of: v.net) == .none ? "All settled up" : owesLine(v.net, v.name)).font(.subheadline).foregroundStyle(Tokens.muted)
                    HeroFigure(text: unsigned(v.net, books))
                    if owesOutside {
                        // Who owes whom on each side of the budget's edge.
                        Text([sideSays(v.insideNet ?? "0", "inside the budget"), sideSays(v.outsideNet ?? "0", "outside the budget")]
                            .compactMap { $0 }.joined(separator: " · "))
                            .font(.footnote).foregroundStyle(Tokens.muted)
                    }
                    if state == "linked" {
                        Label("Linked · \(v.name) uses finode", systemImage: "link").font(.footnote).foregroundStyle(Tokens.muted)
                    }
                }
                .pageBlock()
                if !v.archived {
                    // The short-hands: a bill shared with them, money lent or borrowed, and settling up.
                    HStack {
                        Button("Expense") { sheet = PersonSheet(id: "add/split") }
                        Button("Lend") { sheet = PersonSheet(id: "add/lend") }
                        Button("Borrow") { sheet = PersonSheet(id: "add/borrow") }
                        if owesInside {
                            Button("Settle") { settling = true }.buttonStyle(.glassProminent)
                        }
                        if owesOutside {
                            Button(owesInside ? "Settle outside" : "Settle") { sheet = PersonSheet(id: "add/settle-outside") }
                                .buttonStyle(.glassProminent)
                        }
                    }
                    .buttonStyle(.glass)
                    .pageBlock()
                }
                if !v.waiting.isEmpty {
                    SectionHeading(text: "Shared with you").pageBlock()
                    ForEach(Array(v.waiting.enumerated()), id: \.element.id) { i, p in
                        Button { accepting = p } label: {
                            ListRow(icon: "user", title: p.description, line: "Your share · tap to accept",
                                    figure: withCurrency(formatMoney(p.share, books.grouping), books.currency))
                        }
                        .buttonStyle(.plain)
                        .listCardRow(i, of: v.waiting.count)
                    }
                }
                if !v.open.isEmpty {
                    SectionHeading(text: "Open").pageBlock()
                    ForEach(Array(v.open.enumerated()), id: \.element.id) { i, o in
                        Button { sheet = PersonSheet(id: "entry/\(o.transactionId)") } label: {
                            ListRow(icon: nil, title: o.name, line: openLine(o),
                                    figure: withCurrency(formatMoney(o.outstanding, books.grouping), books.currency),
                                    figureColor: o.receivable ? Tokens.positive : Tokens.text)
                        }
                        .buttonStyle(.plain)
                        .listCardRow(i, of: v.open.count, tiled: false)
                    }
                }
                SectionHeading(text: "Activity").pageBlock()
                if v.activity.isEmpty { Text("Nothing yet with \(v.name).").foregroundStyle(Tokens.muted).pageBlock() }
                ForEach(Array(v.activity.enumerated()), id: \.element.id) { i, a in
                    Button { sheet = PersonSheet(id: "entry/\(a.transactionId)") } label: {
                        ListRow(icon: nil, title: a.title,
                                line: [shortDate(a.date, today: books.today), a.sub ?? "", a.outside == true ? "outside the budget" : ""]
                                    .filter { !$0.isEmpty }.joined(separator: " · "),
                                figure: withCurrency(formatMoney(a.amount, books.grouping), books.currency),
                                figureColor: a.income ? Tokens.positive : Tokens.text)
                    }
                    .buttonStyle(.plain)
                    .listCardRow(i, of: v.activity.count, tiled: false)
                }
                if v.moreActivity > 0 {
                    Text("\(v.moreActivity) older \(v.moreActivity == 1 ? "entry" : "entries") not shown.")
                        .font(.footnote).foregroundStyle(Tokens.muted).pageBlock()
                }
            }
            .pageList()
            .navigationTitle(v.name)
            .toolbar {
                ToolbarItem(placement: .topBarTrailing) {
                    menu(v, owes: owes, owesInside: owesInside, owesOutside: owesOutside, state: state)
                }
            }
            .sheet(isPresented: $settling) { SettleUpSheet(api: api, books: books, person: v, done: changed) }
            .sheet(item: $accepting) { p in AcceptBillSheet(api: api, books: books, proposal: p, done: changed) }
            .sheet(item: $sheet) { s in sheetView(s, v) }
            .alert("Remove \(v.name)?", isPresented: Binding(get: { asking == "remove" }, set: { if !$0 { asking = nil } })) {
                Button("Remove", role: .destructive) {
                    act(leave: true) { _ = try await api.removePerson(v.id) }
                }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text("Someone you never dealt with is deleted; otherwise they are archived. What you did together stays.")
            }
            .alert("Unlink and block \(v.name)?", isPresented: Binding(get: { asking == "block" }, set: { if !$0 { asking = nil } })) {
                Button("Unlink and block", role: .destructive) { act { try await api.unlink(v.id, block: true) } }
                Button("Cancel", role: .cancel) {}
            } message: {
                Text("They can't link with you again until you lift it. What you did together stays.")
            }
        }
        .navigationBarTitleDisplayMode(.large)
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

    private func menu(_ v: PersonView, owes: Bool, owesInside: Bool, owesOutside: Bool, state: String) -> some View {
        Menu {
            Button("Edit", systemImage: "pencil") { sheet = PersonSheet(id: "edit") }
            if !v.archived {
                Button("Add an opening balance", systemImage: "plus") { sheet = PersonSheet(id: "opening") }
            }
            if !v.archived && owesInside {
                Button(!isZero(v.receivable) ? "Forgive \(v.name)" : "\(v.name) let you off", systemImage: "checkmark") {
                    sheet = PersonSheet(id: "forgive")
                }
            }
            if !v.archived && owesOutside {
                Button((!isZero(v.receivableOutside ?? "0") ? "Forgive \(v.name)" : "\(v.name) let you off") + " (outside the budget)",
                       systemImage: "checkmark") {
                    sheet = PersonSheet(id: "forgive-outside")
                }
            }
            if !v.archived && (state == "none" || state == "invited") {
                Button(state == "invited" ? "Invite sent" : "Invite to finode", systemImage: "link") { sheet = PersonSheet(id: "invite") }
            }
            if state == "linked" {
                Button("Unlink") { act { try await api.unlink(v.id, block: false) } }
                Button("Unlink and block", role: .destructive) { asking = "block" }
            }
            if state == "blocked" {
                Button("Lift the block") { act { try await api.unblock(v.id) } }
            }
            if v.archived {
                Button("Restore \(v.name)") { act { try await api.personAction(v.id, "restore") } }
            } else if !owes {
                Button("Archive", systemImage: "archivebox") { act(leave: true) { try await api.personAction(v.id, "archive") } }
            }
            Button("Remove", systemImage: "trash", role: .destructive) { asking = "remove" }
        } label: {
            Image(systemName: "ellipsis")
        }
        .accessibilityLabel("More")
    }

    @ViewBuilder private func sheetView(_ s: PersonSheet, _ v: PersonView) -> some View {
        let close = { sheet = nil; changed() }
        switch s.id {
        case "edit": PersonFormSheet(api: api, books: books, person: v, done: changed)
        case "opening": OpeningSheet(api: api, books: books, contactId: v.id, transactionId: nil, done: changed)
        case "forgive": ForgiveSheet(api: api, books: books, contactId: v.id, outside: false, done: changed)
        case "forgive-outside": ForgiveSheet(api: api, books: books, contactId: v.id, outside: true, done: changed)
        case "invite": InviteSheet(api: api, books: books, person: v, done: changed)
        case "add/split": AddScreen(api: api, books: books, ask: ["mode": "split", "with": v.id], onSaved: close)
        case "add/lend": AddScreen(api: api, books: books, ask: ["move": "lend", "with": v.id], onSaved: close)
        case "add/borrow": AddScreen(api: api, books: books, ask: ["move": "borrow", "with": v.id], onSaved: close)
        case "add/settle-outside":
            AddScreen(api: api, books: books, ask: ["move": "settle", "with": v.id, "outside": "1"], onSaved: close)
        default:
            if s.id.hasPrefix("opening/") {
                OpeningSheet(api: api, books: books, contactId: v.id, transactionId: String(s.id.dropFirst("opening/".count)), done: changed)
            } else if s.id.hasPrefix("entry/") {
                PersonEntrySheet(api: api, books: books, contactId: v.id, transactionId: String(s.id.dropFirst("entry/".count)),
                                 done: changed) { opening in
                    sheet = PersonSheet(id: "opening/\(opening)")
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
private struct PersonFormSheet: View {
    let api: Api
    let books: Books
    let person: PersonView?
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
            ActionForm(title: person == nil ? "New person" : "Edit \(person?.name ?? "")", button: person == nil ? "Add person" : "Save changes",
                       check: { name.trimmingCharacters(in: .whitespaces).isEmpty ? "Give them a name" : nil },
                       save: save, done: done) {
                Section {
                    TextField("Name", text: $name)
                    TextField("Phone (optional)", text: $phone).keyboardType(.phonePad)
                    TextField("Email (optional)", text: $email).keyboardType(.emailAddress).textInputAutocapitalization(.never)
                    TextField("Notes (optional)", text: $notes, axis: .vertical)
                }
                if person == nil {
                    Section("Already owed? (optional)") {
                        Picker("Who owes", selection: $direction) {
                            Text("They owe you").tag("receivable")
                            Text("You owe them").tag("payable")
                        }
                        .pickerStyle(.segmented)
                        AmountRow(title: "Amount", amount: $amount)
                        if !amount.isEmpty { DatePicker("Since", selection: $since, displayedComponents: .date) }
                    }
                }
            }
        }
        .onAppear {
            guard !started else { return }
            started = true
            name = person?.name ?? ""
            phone = person?.phone ?? ""
            email = person?.email ?? ""
            notes = person?.notes ?? ""
            if let day = Day(books.today) { since = day.localDate }
        }
    }

    private func save() async throws {
        var body = ContactWrite(name: name.trimmingCharacters(in: .whitespaces), phone: phone.trimmingCharacters(in: .whitespaces),
                                email: email.trimmingCharacters(in: .whitespaces), notes: notes.trimmingCharacters(in: .whitespacesAndNewlines))
        if let person {
            try await api.updatePerson(person.id, body)
        } else {
            if !isZero(amount) { body.opening = OpeningBalance(direction: direction, amount: amount, date: Day(local: since).iso) }
            try await api.addPerson(body)
        }
    }
}

/// What a person already owed before finode: a new opening balance, or one to change (`transactionId`).
private struct OpeningSheet: View {
    let api: Api
    let books: Books
    let contactId: String
    let transactionId: String?
    let done: () -> Void

    var body: some View {
        ActionSheet {
            Loaded(key: "opening-\(contactId)-\(transactionId ?? "")", fresh: true, load: { try await api.openingForm(contactId, transactionId: transactionId) }) {
                (form: OpeningFormView) in
                OpeningFields(api: api, books: books, contactId: contactId, transactionId: transactionId, form: form, done: done)
            }
        }
    }
}

private struct OpeningFields: View {
    let api: Api
    let books: Books
    let contactId: String
    let transactionId: String?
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
            let body = OpeningBalance(direction: direction, amount: amount, date: Day(local: since).iso,
                                      description: note.trimmingCharacters(in: .whitespacesAndNewlines), outside: outside)
            if let transactionId {
                try await api.updateOpening(transactionId, body)
            } else {
                try await api.addOpening(contactId, body)
            }
        }, done: done) {
            Section {
                if paid == nil {
                    Picker("Who owes", selection: $direction) {
                        Text("\(form.personName) owes you").tag("receivable")
                        Text("You owe \(form.personName)").tag("payable")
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
                AmountRow(title: "Amount", amount: $amount)
                DatePicker("Since", selection: $since, displayedComponents: .date)
                TextField("Note (optional)", text: $note, axis: .vertical)
            } footer: {
                if let paid {
                    Text("\(formatMoney(paid, books.grouping)) of it is paid back already, so it can't go below that.")
                } else {
                    Text("What was owed with \(form.personName) before finode. None of your accounts move; "
                         + (outside ? "outside the budget it does not count in Ready to assign (a large loan)." : "it counts in Ready to assign."))
                }
            }
        }
        .onAppear {
            guard !started else { return }
            started = true
            direction = form.direction
            amount = cleanAmount(form.amount ?? "", places: 2)
            note = form.description
            outside = form.outside ?? false
            if let day = Day(form.date) { since = day.localDate }
        }
    }
}

/// Letting a debt go: what they owe you as spending in a category, or what you owed them (they let you off) as earning.
private struct ForgiveSheet: View {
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
                    Text("Nothing is owed either way with \(form.personName).").foregroundStyle(Tokens.muted).padding()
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
        ActionForm(title: theyOwe ? "Forgive \(form.personName)" : "\(form.personName) let you off", button: theyOwe ? "Forgive" : "Let off",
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
                AmountRow(title: "Amount", amount: $amount)
                if !outside {
                    PickRow(title: theyOwe ? "Spent as" : "Earned as", groups: form.categories, books: books, selection: $category)
                }
                DatePicker("Date", selection: $day, displayedComponents: .date)
                TextField("Note (optional)", text: $note, axis: .vertical)
            } footer: {
                if outside {
                    Text((theyOwe ? "\(form.personName) owes you " : "You owe \(form.personName) ") + unsigned(form.owed, books)
                         + (theyOwe ? " outside the budget. Letting it go stays outside it." : " outside the budget. Being let off stays outside it."))
                } else {
                    Text((theyOwe ? "\(form.personName) owes you " : "You owe \(form.personName) ") + unsigned(form.owed, books)
                         + (theyOwe ? ". What you let go is spending in the category you choose." : ". What they let you off is earning in the category you choose."))
                }
            }
        }
        .onAppear {
            guard !started else { return }
            started = true
            amount = cleanAmount(form.owed, places: 2)
            if let d = Day(form.date) { day = d.localDate }
        }
    }
}

/// A one-time link for a person to link with you on finode: made here, sent by you, good once and for a week.
private struct InviteSheet: View {
    let api: Api
    let books: Books
    let person: PersonView
    let done: () -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var address: URL?
    @State private var busy = false
    @State private var problem: String?

    var body: some View {
        ActionSheet {
            Form {
                Section {
                    Text("If \(person.name) uses finode, link your contact with them: later you can send them a shared bill to accept. Their books stay theirs and yours stay yours. You send the link yourself; it works once and only for a week.")
                        .foregroundStyle(Tokens.muted)
                }
                if let address {
                    Section("The link for \(person.name)") {
                        Text(address.absoluteString).textSelection(.enabled)
                        ShareLink("Send the link", item: address, message: Text("Link up with me on finode, \(person.name):"))
                    }
                } else {
                    if person.link?.state == "invited" {
                        let until = person.link?.expiresAt.map { "; it holds until " + shortDate(String($0.prefix(10)), today: books.today) } ?? ""
                        Text("You invited \(person.name) already\(until). A new link replaces that one.").foregroundStyle(Tokens.muted)
                    }
                    if let problem { Text(problem).foregroundStyle(Tokens.danger) }
                    Button(busy ? "Making…" : "Make a link") { make() }
                        .disabled(busy)
                    if person.link?.state == "invited" {
                        Button("Stop the invite", role: .destructive) { stop() }
                    }
                }
            }
            .scrollContentBackground(.hidden)
            .navigationTitle("Invite \(person.name)")
            .navigationBarTitleDisplayMode(.inline)
        }
    }

    private func make() {
        busy = true
        Task {
            do {
                address = api.web(try await api.makeInvite(person.id).path)
                done()
            } catch {
                problem = error.localizedDescription
            }
            busy = false
        }
    }

    private func stop() {
        Task {
            do {
                try await api.cancelInvite(person.id)
                done()
                dismiss()
            } catch {
                problem = error.localizedDescription
            }
        }
    }
}

/// One entry with a person: its lines, and what can be done with it (edit an opening balance, send a shared bill to a
/// linked person, reverse it).
private struct PersonEntrySheet: View {
    let api: Api
    let books: Books
    let contactId: String
    let transactionId: String
    let done: () -> Void
    let onEditOpening: (String) -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var asking = false
    @State private var problem: String?

    var body: some View {
        ActionSheet {
            Loaded(key: "person-entry-\(contactId)-\(transactionId)", load: { try await api.personEntry(contactId, transactionId) }) {
                (e: PersonEntryView) in
                Form {
                    Section {
                        Text(e.title).font(.headline)
                        Text(shortDate(e.date, today: books.today) + " · " + withCurrency(formatMoney(e.amount, books.grouping), books.currency))
                            .foregroundStyle(Tokens.muted)
                        ForEach(e.notes, id: \.self) { Text($0) }
                    }
                    Section {
                        if e.canEdit { Button("Edit") { onEditOpening(e.transactionId) } }
                        if e.send == "can_send" {
                            Button("Send the bill") { run { try await api.sendBill(contactId, e.transactionId) } }
                        }
                        if e.send == "sent" { Text("Sent to them on finode.").foregroundStyle(Tokens.muted) }
                        if e.canReverse { Button("Reverse", role: .destructive) { asking = true } }
                    }
                    if let problem { Text(problem).foregroundStyle(Tokens.danger) }
                }
                .scrollContentBackground(.hidden)
                .navigationTitle("Entry")
                .navigationBarTitleDisplayMode(.inline)
                .alert("Reverse this entry?", isPresented: $asking) {
                    Button("Reverse", role: .destructive) { run { try await api.reverseEntry(contactId, e.transactionId) } }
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

/// An invite someone sent you: paste their link, then link them with one of your people or a new one, or say no
/// (quietly: they only see their invite run out). Nothing in either person's books changes.
private struct AcceptInviteSheet: View {
    let api: Api
    let books: Books
    let done: () -> Void
    @Environment(\.dismiss) private var dismiss
    @State private var pasted = ""
    @State private var token: String?
    @State private var invite: InviteView?
    @State private var existing = true
    @State private var contactId: String?
    @State private var name = ""
    @State private var busy = false
    @State private var problem: String?

    var body: some View {
        ActionSheet {
            Form {
                if let invite, let token {
                    let who = invite.inviterName
                    Section {
                        Text("Link \(who) with one of your people on finode, so the two of you can send each other shared bills to accept. Your books stay yours: \(who) sees nothing in them. The invite holds until \(dateChip(String(invite.expiresAt.prefix(10)), today: books.today)).")
                            .foregroundStyle(Tokens.muted)
                    }
                    Section {
                        if !invite.people.isEmpty {
                            Picker("Who", selection: $existing) {
                                Text("In your people").tag(true)
                                Text("A new person").tag(false)
                            }
                            .pickerStyle(.segmented)
                        }
                        if existing && !invite.people.isEmpty {
                            PickRow(title: "Person", groups: [PickGroup(title: "People", options: invite.people.map { PickOption(id: $0.id, label: $0.name, balance: nil) })],
                                    books: books, selection: $contactId)
                        } else {
                            TextField("Name in your people", text: $name)
                        }
                    }
                    if let problem { Text(problem).foregroundStyle(Tokens.danger) }
                    Button(busy ? "Linking…" : "Link") { accept(token, invite) }
                        .disabled(busy)
                    Button("No, thanks", role: .destructive) { run("Invite declined") { try await api.declineInvite(token) } }
                        .disabled(busy)
                } else {
                    Section {
                        TextField("Invite link", text: $pasted)
                            .textInputAutocapitalization(.never)
                            .autocorrectionDisabled()
                    } footer: {
                        Text("Paste the link someone sent you to link up on finode.")
                    }
                    if let problem { Text(problem).foregroundStyle(Tokens.danger) }
                    Button(busy ? "Opening…" : "Open") { open() }.disabled(busy)
                }
            }
            .scrollContentBackground(.hidden)
            .navigationTitle(invite.map { "\($0.inviterName) invited you" } ?? "Open an invite")
            .navigationBarTitleDisplayMode(.inline)
        }
    }

    private func open() {
        guard let found = inviteToken(pasted) else {
            problem = "Paste the whole link"
            return
        }
        busy = true
        problem = nil
        Task {
            do {
                let opened = try await api.openInvite(found)
                token = found
                invite = opened
                existing = !opened.people.isEmpty
                name = String(opened.inviterName.prefix(30))
            } catch {
                problem = error.localizedDescription
            }
            busy = false
        }
    }

    private func accept(_ token: String, _ invite: InviteView) {
        let useExisting = existing && !invite.people.isEmpty
        if useExisting && contactId == nil {
            problem = "Choose who \(invite.inviterName) is in your people"
            return
        }
        let trimmed = name.trimmingCharacters(in: .whitespaces)
        if !useExisting && trimmed.isEmpty {
            problem = "Enter a name"
            return
        }
        let answer = useExisting ? InviteAnswer(token: token, contactId: contactId) : InviteAnswer(token: token, name: trimmed)
        run("Linked with \(invite.inviterName)") { try await api.acceptInvite(answer) }
    }

    private func run(_ said: String, _ work: @escaping () async throws -> Void) {
        busy = true
        problem = nil
        Task {
            do {
                try await work()
                done()
                dismiss()
            } catch {
                problem = error.localizedDescription
            }
            busy = false
        }
    }
}
