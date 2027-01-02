import Foundation

/// A change made on this phone in a few words: what was done, and the entry as it would be.
struct Said: Equatable {
    let what: String
    var payee: String? = nil
    var amount: String? = nil
    var kind = "transfer"
    var date: String? = nil
}

/// Where the Add screen starts and what its pickers offer (services/entries/entry_form.py, services/pages/pickers.py), and the chips
/// under the payee (services/entries/payee_suggestions.py).
struct FormPages {
    let ledger: Ledger
    let today: CalendarDay
    let lists: ListPages
    let contacts: ContactsPages
    let entries: EntryPages

    private static let mostNames = 6
    private static let mostContacts = 8
    private static let usualDays = 90
    private static let mostUsual = 4
    private static let blank = [FormRow()]
    private static let own: Set<String> = ["Assets", "Liabilities"]
    private static let lent: Set<String> = ["loan", "borrowing"]
    private static let moves: Set<String> = ["lend", "borrow", "settle"]
    private static let categoryKinds = [("income", "Income"), ("expense", "Expenses")]

    /// An entry to edit, or a new one: blank, or opened from somewhere (`ask`, the address of `/api/views/entry-form`).
    /// Nil when what it asks for is not in the books.
    func entry(_ entryId: String?, ask: [String: String] = [:]) -> EntryFormView? {
        var form = entryId.map { ledger.entriesById[$0].map(edit) } ?? new(ask)
        let held = spent(entryId ?? ask["repeat"])
        form?.envelopes = envelopes(editing: entryId, used: entryId == nil ? [] : Set(held.map(\.envelopeId)))
        let offered = Set(form?.envelopes?.map(\.id) ?? [])
        form?.envelopeRows = held.filter { offered.contains($0.envelopeId) }
        form?.usualAccounts = usual()
        return form
    }

    /// What each account with a type did in the last three months (services/entries/usual_accounts.py), and the accounts to
    /// offer for it: the ones used most first (of two, the one used last), then the budget's others as the picker lists them.
    private func usual() -> UsualAccounts {
        let since = today.days(-FormPages.usualDays).iso, until = today.iso
        var uses: [String: [String: (count: Int, last: String)]] = [:]
        for entry in ledger.entriesById.values where entry.date >= since && entry.date <= until {
            let lines = ledger.lines(of: entry.id)
            func on(_ root: String, debit: Bool) -> Bool { lines.contains { $0.debit == debit && ledger.root($0.accountId) == root } }
            let typed = lines.filter { ledger.accounts[$0.accountId]?.type != nil }
            let moved = typed.count == lines.count
            for line in typed {
                let did: String
                if moved {
                    did = line.debit ? "to" : "from"
                } else if line.debit ? on("Income", debit: false) : on("Expenses", debit: true) {
                    did = line.debit ? "income" : "expense"
                } else {
                    continue
                }
                let before = uses[did]?[line.accountId]
                uses[did, default: [:]][line.accountId] = ((before?.count ?? 0) + 1, max(before?.last ?? "", entry.date))
            }
        }
        let open = ledger.typeOrder.flatMap { type in
            byName(ledger.accounts.values.filter { $0.type == type && $0.contactId == nil && $0.closedOn == nil }, \.name)
        }
        func ranked(_ did: String) -> [String] {
            let of = uses[did] ?? [:]
            let used = open.enumerated().compactMap { at, account in of[account.id].map { (id: account.id, use: $0, at: at) } }
                .sorted { ($1.use.count, $1.use.last, $0.at) < ($0.use.count, $0.use.last, $1.at) }
            let rest = open.filter { of[$0.id] == nil && AccountTypes.budget.contains($0.type ?? "") }
            return Array((used.map(\.id) + rest.map(\.id)).prefix(FormPages.mostUsual))
        }
        return UsualAccounts(expense: ranked("expense"), income: ranked("income"), transferFrom: ranked("from"), transferTo: ranked("to"))
    }

    /// What an entry's envelopes paid (or got back), most first.
    private func spent(_ entryId: String?) -> [EnvelopePartBody] {
        guard let entryId else { return [] }
        return ledger.legs.filter { $0.move.transactionId == entryId }
            .compactMap { leg in ledger.envelopes[leg.envelopeId].flatMap { $0.systemKey == nil ? ($0.name.lowercased(), abs(leg.amount), $0.id) : nil } }
            .sorted { $0.1 != $1.1 ? $0.1 > $1.1 : inOrder($0.0, $1.0) }
            .map { EnvelopePartBody(envelopeId: $0.2, amount: amountText($0.1)) }
    }

    /// The open envelopes (and the closed ones the entry being changed uses), A to Z, each with what it holds today
    /// without that entry.
    private func envelopes(editing entryId: String?, used: Set<String>) -> [PickOption] {
        let day = today.iso
        let held = Dictionary(grouping: ledger.legs.filter { $0.move.date <= day && (entryId == nil || $0.move.transactionId != entryId) }) { $0.envelopeId }
        return byName(ledger.envelopes.values.filter { $0.systemKey == nil && ($0.closedOn == nil || used.contains($0.id)) }, \.name)
            .map { PickOption(id: $0.id, label: $0.name, balance: amountText((held[$0.id] ?? []).map(\.amount).total())) }
    }

    private func sum(_ lines: [Line]) -> String { amountText(lines.filter(\.debit).total()) }

    /// One side of an entry: a person's account shows as the person. A repeat (`again`) is a new entry: it keeps no
    /// posting day, and contacts are chosen anew.
    private func side(_ lines: [Line], debit: Bool, again: Bool = false) -> [FormRow] {
        let rows = lines.filter { $0.debit == debit }.map { line in
            FormRow(choice: (again ? nil : ledger.accounts[line.accountId]?.contactId) ?? line.accountId,
                    amount: amountText(line.amount), postedOn: again ? nil : line.postedOn)
        }
        return rows.isEmpty ? FormPages.blank : rows
    }

    private func kind(_ lines: [Line]) -> String {
        func roots(_ debit: Bool) -> Set<String> { Set(lines.filter { $0.debit == debit }.map { ledger.root($0.accountId) }) }
        func own(_ side: Set<String>) -> Bool { !side.isEmpty && side.isSubset(of: FormPages.own) }
        let from = roots(false), to = roots(true)
        if to == ["Expenses"], own(from) { return "expense" }
        if from == ["Income"], own(to) { return "income" }
        return own(from) && own(to) ? "transfer" : "other"
    }

    private func edit(_ entry: KeptEntry) -> EntryFormView {
        let lines = ledger.lines(of: entry.id)
        let made = ledger.dealingsOf[entry.id] ?? []
        let party = made.filter { $0.purpose != "gift" }
        let purposes = Set(party.map(\.purpose))
        let bill = purposes == ["expense"], income = purposes == ["income"]
        var form = EntryFormView(date: entry.date, groups: groups(lines, keep: Set(party.map(\.contactId))), kind: "other",
                                 payee: "", comment: "", tags: [], fromRows: [], toRows: [], mode: "simple", outside: false)
        if let first = party.first, (bill && paidByOthers(entry.id)) || (!bill && !income && !purposes.isSubset(of: FormPages.lent)) {
            form.contactPage = first.contactId
            return form
        }
        func theirs(_ line: Line) -> Bool { ledger.accounts[line.accountId]?.contactId != nil }
        form.kind = bill ? "expense" : income ? "income" : kind(lines)
        form.total = sum(lines)
        form.payee = entry.payee ?? ""
        form.comment = entry.comment ?? ""
        form.tags = ledger.tags(of: entry.id).sorted(by: inOrder)
        form.related = related(entry.relatedId)
        form.payeeContact = made.first { $0.purpose == "gift" }.flatMap { ledger.contacts[$0.contactId] }.map { ContactRef(id: $0.id, name: $0.name) }
        form.fromRows = income ? FormPages.blank : side(lines, debit: false)
        form.toRows = income ? FormPages.blank : side(bill ? lines.filter { !theirs($0) } : lines, debit: true)
        form.mode = bill || income ? "split" : "simple"
        form.outside = !party.isEmpty && lines.contains { line in
            theirs(line) && ledger.accounts[line.accountId]?.type.map(AccountTypes.budget.contains) != true
        }
        if bill { form.expenseShare = billShare(entry.id) }
        if income { form.incomeShare = incomeShare(entry.id, lines) }
        return form
    }

    /// How a bill is shared, as it was typed: nothing for an equal split.
    private func billShare(_ entryId: String) -> Share {
        let shares = ledger.shares(of: entryId), method = ledger.split(of: entryId)?.splitMethod ?? "equal"
        func typed(_ share: KeptShare?) -> String? { method == "equal" ? nil : share?.shareValue }
        return Share(kind: "expense", method: method, selfValue: typed(shares.first { $0.contactId == nil }),
                     contacts: shares.compactMap { one in one.contactId.map { ShareContact(contactId: $0, value: typed(one)) } })
    }

    /// Whose an income is: each one's part, or what they received of it.
    private func incomeShare(_ entryId: String, _ lines: [Line]) -> Share {
        let owed = ledger.obligations.filter { $0.sourceTransactionId == entryId }.sorted { ($0.created, $0.id) < ($1.created, $1.id) }
        var contacts: [ShareContact] = []
        for one in owed.filter({ $0.direction == "payable" }) + owed.filter({ $0.direction == "receivable" }) {
            let at = contacts.firstIndex { $0.contactId == one.contactId } ?? contacts.endIndex
            if at == contacts.endIndex { contacts.append(ShareContact(contactId: one.contactId)) }
            if one.direction == "payable" { contacts[at].theirs = one.originalAmount } else { contacts[at].received = one.originalAmount }
        }
        return Share(kind: "income", categoryId: lines.first { !$0.debit && ledger.isCategory($0) && ledger.accounts[$0.accountId]?.parentId != nil }?.accountId,
                     accountId: lines.first { $0.debit && ledger.accounts[$0.accountId]?.contactId == nil }?.accountId, contacts: contacts)
    }

    /// Whether someone else paid towards a bill (one recorded before 2026-12-22): they owe less than their share.
    private func paidByOthers(_ entryId: String) -> Bool {
        let owed = ledger.obligations.filter { $0.sourceTransactionId == entryId && $0.direction == "receivable" }
        let owes = Dictionary(owed.map { ($0.contactId, amountValue($0.originalAmount)) }) { _, last in last }
        return ledger.shares(of: entryId).contains { share in share.contactId.map { amountValue(share.shareAmount) != owes[$0] ?? 0 } ?? false }
    }

    private func related(_ entryId: String?) -> DetailRow? { entryId.flatMap { ledger.entriesById[$0] }.map(entries.row) }

    private func new(_ ask: [String: String]) -> EntryFormView? {
        var form = EntryFormView(date: today.iso, groups: groups(), kind: "expense", payee: "", comment: "", tags: [],
                                 fromRows: FormPages.blank, toRows: FormPages.blank, mode: "simple", outside: false)
        if let id = ask["repeat"] {
            guard let again = ledger.entriesById[id] else { return nil }
            let lines = ledger.lines(of: id)
            form.kind = kind(lines)
            form.total = sum(lines)
            form.payee = again.payee ?? ""
            form.comment = again.comment ?? ""
            form.tags = ledger.tags(of: id).sorted(by: inOrder)
            form.fromRows = side(lines, debit: false, again: true)
            form.toRows = side(lines, debit: true, again: true)
            return form
        }
        var from = ask["account"].flatMap { ledger.accounts[$0]?.id }
        var to: String?
        form.kind = ["Income": "income", "Equity": "other"][from.map(ledger.root) ?? ""] ?? "expense"
        if let card = ask["pay"], ledger.root(card) == "Liabilities" {
            to = card
            form.kind = "transfer"
            form.total = ask["amount"].flatMap {
                Decimal(string: $0.replacingOccurrences(of: ",", with: "").trimmingCharacters(in: .whitespaces), locale: Locale(identifier: "en_US_POSIX"))
            }.map(amountText)
        }
        if let move = ask["move"], FormPages.moves.contains(move), let who = ask["with"] {
            guard let kept = ledger.contacts[who] else { return nil }
            let outside = ["1", "true"].contains(ask["outside"])
            let contact = contacts.contact(kept)
            let receivable = outside ? contact.receivableOutside : contact.receivable
            let payable = outside ? contact.payableOutside : contact.payable
            // Settling: they pay you what they owe, or you pay what you owe them.
            let paysYou = move == "borrow" || (move == "settle" && receivable > 0)
            form.kind = "transfer"
            form.outside = outside
            from = paysYou ? kept.id : nil
            to = paysYou ? nil : kept.id
            if move == "settle" { form.total = amountText(paysYou ? receivable : payable) }
        }
        if let category = ask["category"].flatMap({ ledger.accounts[$0] }), isCategory(category) {
            if ledger.root(category.id) == "Expenses" {
                to = category.id
            } else {
                from = category.id
                form.kind = "income"
            }
        }
        if ask["mode"] == "split" {
            form.mode = "split"
            form.kind = "expense"
            form.expenseShare = Share(kind: "expense", method: "equal", contacts: ask["with"].map { [ShareContact(contactId: $0)] } ?? [])
        }
        if let id = ask["related"] {
            guard let entry = related(id) else { return nil }
            form.related = entry
        }
        form.fromRows = [FormRow(choice: from)]
        form.toRows = [FormRow(choice: to)]
        return form
    }

    private func isCategory(_ account: KeptAccount) -> Bool { account.parentId != nil && Ledger.isCategoryRoot(ledger.root(account.id)) }

    private func byName<Item>(_ items: [Item], _ name: (Item) -> String) -> [Item] {
        items.map { ($0, name($0).lowercased()) }.sorted { inOrder($0.1, $1.1) }.map(\.0)
    }

    /// What the pickers offer: the accounts by type in the person's order, Opening Balances, the contacts, the categories.
    /// What is closed or archived is left out, unless the entry being edited is on it.
    private func groups(_ used: [Line] = [], keep: Set<String> = []) -> [PickGroup] {
        let on = Set(used.map(\.accountId))
        let open = byName(ledger.accounts.values.filter { $0.contactId == nil && ($0.closedOn == nil || on.contains($0.id)) }, \.name)
        func option(_ account: KeptAccount) -> PickOption {
            PickOption(id: account.id, label: account.name, balance: amountText(ledger.balance(account.id, today.iso)),
                       icon: account.type.flatMap { AccountTypes.icons[$0] })
        }
        let typed = ledger.typeOrder.map { type in PickGroup(title: AccountTypes.names[type]!, options: open.filter { $0.type == type }.map(option)) }
        let equity = open.filter { $0.parentId != nil && ledger.root($0.id) == "Equity" && ledger.children[$0.id] == nil }.map(option)
        let everyone = byName(ledger.contacts.values.filter { $0.archivedAt == nil || keep.contains($0.id) }, \.name)
            .map { PickOption(id: $0.id, label: $0.name, balance: amountText(contacts.contact($0).net)) }
        let sorts = FormPages.categoryKinds.map { kind, root in PickGroup(title: root, options: categories(kind, keep: on)) }
        return (typed + [PickGroup(title: "Equity", options: equity), PickGroup(title: "Contacts", options: everyone)] + sorts).filter { !$0.options.isEmpty }
    }

    /// The categories of a kind (`expense` or `income`) an entry can go to, A to Z.
    func categories(_ kind: String, keep: Set<String> = []) -> [PickOption] {
        let root = kind == "income" ? "Income" : "Expenses"
        let found = ledger.accounts.values.filter { isCategory($0) && ledger.root($0.id) == root && ($0.closedOn == nil || keep.contains($0.id)) }
        return byName(found, \.name).map { PickOption(id: $0.id, label: $0.name, balance: nil, icon: $0.icon, tint: $0.tint) }
    }

    /// The chips under the payee as it is typed: names paid before, most used first, or after an "@" the contacts.
    func suggestions(_ payee: String, contactsOnly: Bool) -> PayeeSuggestions {
        func place(_ name: String, _ wanted: String) -> Int { name.lowercased() == wanted ? 0 : name.lowercased().hasPrefix(wanted) ? 1 : 2 }
        if payee.hasPrefix("@") {
            let wanted = payee.dropFirst().trimmingCharacters(in: .whitespaces).lowercased()
            let found = byName(ledger.contacts.values.filter { $0.archivedAt == nil && (wanted.isEmpty || $0.name.lowercased().contains(wanted)) }, \.name)
            let first = found.filter { wanted.isEmpty || $0.name.lowercased().hasPrefix(wanted) }
            let rest = found.filter { one in !first.contains { $0.id == one.id } }
            return PayeeSuggestions(contacts: (first + rest).prefix(FormPages.mostContacts).map { ContactRef(id: $0.id, name: $0.name) })
        }
        let wanted = payee.trimmingCharacters(in: .whitespaces).lowercased()
        if contactsOnly || wanted.isEmpty { return PayeeSuggestions() }
        let names = lists.payees().filter { $0.lowercased().contains(wanted) }
        return PayeeSuggestions(names: Array((0...2).flatMap { at in names.filter { place($0, wanted) == at } }.prefix(FormPages.mostNames)))
    }

    /// What a change made on this phone says, for the person to decide on it.
    func said(_ action: Action) -> Said {
        func form(_ what: String, _ form: EntryForm) -> Said {
            Said(what: what, payee: form.payee?.isEmpty == true ? nil : form.payee,
                 amount: form.total ?? amountText(form.rows.filter { $0.side == "debit" }.map { amountValue($0.amount) }.total()), kind: form.kind, date: form.date)
        }
        func parts(_ what: String, _ names: [String?]) -> Said {
            Said(what: "\(what): " + (names.isEmpty ? "none" : names.map { $0 ?? "?" }.joined(separator: ", ")))
        }
        func envelope(_ id: String?) -> String { id.map { ledger.envelopes[$0]?.name ?? "?" } ?? "Unallocated" }
        func account(_ id: String) -> String? { ledger.accounts[id]?.name }
        func contact(_ id: String) -> String? { ledger.contacts[id]?.name }
        switch action {
        case .record(_, let made): return form("New entry", made)
        case .change(_, _, let made): return form("Changed", made)
        case .delete: return Said(what: "Deleted")
        case .categories(_, _, let split): return parts("Categories", split.map { ledger.accounts[$0.categoryId]?.name })
        case .envelopes(_, _, let split): return parts("Envelopes", split.map { ledger.envelopes[$0.envelopeId]?.name })
        case .move(_, let move):
            return Said(what: "\(envelope(move.fromEnvelopeId)) to \(envelope(move.toEnvelopeId))", amount: move.amount, date: move.date)
        case .books(let action):
            switch action {
            case .addAccount(_, let date, _, _, let new):
                return Said(what: "New account", payee: new.name, amount: amountValue(new.balance) == 0 ? nil : new.balance, date: date)
            case .changeAccount(let id, let date, _, _, let change):
                return Said(what: "Changed account", payee: change.name ?? account(id), amount: change.balance, date: date)
            case .closeAccount(let id, _): return Said(what: "Closed account", payee: account(id))
            case .reopenAccount(let id): return Said(what: "Reopened account", payee: account(id))
            case .deleteAccount(let id): return Said(what: "Deleted account", payee: account(id))
            case .addCategory(_, let new): return Said(what: "New category", payee: new.name)
            case .changeCategory(let id, let change): return Said(what: "Changed category", payee: change.name ?? account(id))
            case .removeCategory(let id, _): return Said(what: "Deleted category", payee: account(id))
            case .reopenCategory(let id): return Said(what: "Reopened category", payee: account(id))
            case .addEnvelope(_, let new): return Said(what: "New envelope", payee: new.name)
            case .changeEnvelope(let id, let change): return Said(what: "Changed envelope", payee: change.name ?? ledger.envelopes[id]?.name)
            case .removeEnvelope(let id, _, _): return Said(what: "Deleted envelope", payee: ledger.envelopes[id]?.name)
            case .mergeEnvelope(let id, let into): return Said(what: "Merged envelopes", payee: "\(envelope(id)) into \(envelope(into))")
            case .renameTag(let tag, let name): return Said(what: "Renamed tag", payee: "\(tag) to \(name)")
            case .deleteTag(let tag): return Said(what: "Deleted tag", payee: tag)
            case .settings: return Said(what: "Changed settings")
            }
        case .contacts(let action):
            switch action {
            case .add(_, let new): return Said(what: "New contact", payee: new.name)
            case .change(let id, let change): return Said(what: "Changed contact", payee: change.name ?? contact(id))
            case .archive(let id): return Said(what: "Archived contact", payee: contact(id))
            case .restore(let id): return Said(what: "Restored contact", payee: contact(id))
            case .remove(let id): return Said(what: "Removed contact", payee: contact(id))
            case .open(_, let who, _, let opening): return Said(what: "Owed before finode", payee: contact(who), amount: opening.amount, date: opening.date)
            case .changeOpening(_, _, let change): return Said(what: "Changed what was owed before finode", amount: change.amount, date: change.date)
            case .settle(_, let who, let made): return Said(what: "Settled up", payee: contact(who), amount: made.amount, date: made.date)
            case .forgive(_, let who, let made): return Said(what: "Forgiven", payee: contact(who), amount: made.amount, date: made.date)
            }
        }
    }
}
