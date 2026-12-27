import Foundation

/// Contacts: the list, a contact's page and an entry done with them (services/pages/contacts_view.py, services/contacts/contact.py and
/// services/contacts/contact_summary.py). What is owed counts entries dated ahead too.
struct ContactsPages {
    let ledger: Ledger

    private static let lastDay = "2999-12-31"
    private static let activityShown = 30
    private static let shows = [("all", "All"), ("owed", "Owe you"), ("owe", "You owe")]
    private static let sources = ["loan": "Loan", "borrowing": "Borrowed", "advance": "Advance", "opening": "Opening balance"]
    private static let shared: Set<String> = ["expense", "income"]

    /// What a person owes and is owed, inside the budget and outside it.
    struct Contact {
        let contact: KeptContact
        let receivable: Decimal
        let payable: Decimal
        let receivableOutside: Decimal
        let payableOutside: Decimal
        let last: String?
        var owesYou: Decimal { receivable + receivableOutside }
        var youOwe: Decimal { payable + payableOutside }
        var net: Decimal { owesYou - youOwe }
        var archived: Bool { contact.archivedAt != nil }
    }

    func contact(_ contact: KeptContact) -> Contact {
        func held(_ type: String) -> Decimal {
            ledger.accounts.values.first { $0.contactId == contact.id && $0.type == type }.map { ledger.balance($0.id, ContactsPages.lastDay) } ?? 0
        }
        return Contact(
            contact: contact, receivable: held("assets.cash"), payable: held("liabilities.cards"),
            receivableOutside: held("assets.investment"), payableOutside: held("liabilities.loan"),
            last: (ledger.dealingsWith[contact.id] ?? []).compactMap { ledger.entriesById[$0.transactionId]?.date }.max())
    }

    private func sub(_ p: Contact) -> String {
        if p.archived { return "Archived" }
        guard let last = p.last else { return "Nothing yet" }
        if [p.receivable, p.payable, p.receivableOutside, p.payableOutside].allSatisfy({ $0 == 0 }) { return "Settled up" }
        if p.net == 0 { return "Even · \(formatMoney(amountText(p.owesYou), grouping(for: ledger.currency))) each way" }
        return "Last \(Int(last.suffix(2)) ?? 0) \(monthName(last).prefix(3))"
    }

    func contacts(show: String) -> ContactsView {
        let shown = show == "archived" || ContactsPages.shows.contains { $0.0 == show } ? show : "all"
        let everyone = ledger.contacts.values.map(contact).sorted { inOrder($0.contact.name.lowercased(), $1.contact.name.lowercased()) }
        let live = everyone.filter { !$0.archived }
        let chosen: [Contact]
        switch shown {
        case "archived": chosen = everyone.filter(\.archived)
        case "owed": chosen = live.filter { $0.receivable > 0 || $0.receivableOutside > 0 }
        case "owe": chosen = live.filter { $0.payable > 0 || $0.payableOutside > 0 }
        default: chosen = live
        }
        let owed = live.map(\.owesYou).total(), owe = live.map(\.youOwe).total()
        return ContactsView(
            label: owed == 0 && owe == 0 ? "Everything is settled" : owed >= owe ? "Owed to you" : "You owe",
            difference: amountText(abs(owed - owe)),
            rows: chosen.map { ContactRow(id: $0.contact.id, name: $0.contact.name, net: amountText($0.net), sub: sub($0)) },
            show: shown, shows: ContactsPages.shows.map { ShowChoice(key: $0.0, name: $0.1) },
            hasArchived: everyone.contains(where: \.archived), everyone: !live.isEmpty)
    }

    /// An entry done with a contact.
    private struct Done {
        let entry: KeptEntry
        let purpose: String
        let received: Bool
        let amount: Decimal
        let said: String?
        let outside: Bool
    }

    private static func filled(_ text: String?) -> String? { text.flatMap { $0.isEmpty ? nil : $0 } }

    private func done(_ dealing: KeptDealing) -> Done? {
        guard let entry = ledger.entriesById[dealing.transactionId] else { return nil }
        let lines = ledger.lines(of: entry.id)
        let received = dealing.direction == "received"
        let amount: Decimal
        switch dealing.purpose {
        case "expense":
            amount = ledger.shares(of: entry.id).first { $0.contactId == dealing.contactId }.map { amountValue($0.shareAmount) } ?? 0
        case "income": // the part that is theirs, or what they received for the owner
            amount = ledger.obligations.filter { $0.sourceTransactionId == entry.id && $0.contactId == dealing.contactId }
                .map { amountValue($0.originalAmount) }.total()
        default: amount = lines.filter { $0.debit == received }.total()
        }
        let outside = lines.contains { line in
            guard let account = ledger.accounts[line.accountId], account.contactId != nil, let type = account.type else { return false }
            return !AccountTypes.budget.contains(type)
        }
        return Done(entry: entry, purpose: dealing.purpose, received: received, amount: amount,
                    said: ContactsPages.filled(ContactsPages.shared.contains(dealing.purpose) ? entry.payee : entry.comment), outside: outside)
    }

    private func title(_ done: Done) -> String {
        switch done.purpose {
        case "income": return done.said ?? "Shared income"
        case "expense": return done.said ?? "Shared expense"
        case "settlement": return done.received ? "Paid back" : "You paid back"
        case "forgiven": return done.received ? "Let off" : "Forgiven"
        case "gift": return "Gift"
        case "netoff": return "Evened out"
        default: return ContactsPages.sources[done.purpose] ?? done.purpose
        }
    }

    private func detail(_ done: Done) -> String? {
        switch done.purpose {
        case "expense": return "their share"
        case "income": return done.received ? "their part" : "received for you"
        default: return done.said
        }
    }

    private func openRow(_ o: KeptObligation, bothWays: Bool) -> OpenRow? {
        let entry = ledger.entriesById[o.sourceTransactionId]
        let settled = (ledger.settlementsOf[o.id] ?? []).map { amountValue($0.amount) }.total()
        let left = amountValue(o.originalAmount) - settled
        guard left > 0 else { return nil }
        let receivable = o.direction == "receivable"
        let said = ContactsPages.filled(o.sourceType.hasPrefix("shared_") ? entry?.payee : entry?.comment)
        return OpenRow(
            transactionId: o.sourceTransactionId, name: said ?? ContactsPages.sources[o.sourceType] ?? "Shared expense",
            date: entry?.date ?? String(o.created.prefix(10)), who: bothWays ? (receivable ? "they owe you" : "you owe them") : nil,
            settled: settled > 0 ? amountText(settled) : nil, original: o.originalAmount, outstanding: amountText(left),
            receivable: receivable, outside: o.outside)
    }

    func contact(_ contactId: String) -> ContactView? {
        guard let p = ledger.contacts[contactId].map(contact) else { return nil }
        // Owed both ways at once: each open row then says which way.
        let bothWays = p.owesYou != 0 && p.youOwe != 0
        let open = ledger.obligations.filter { $0.contactId == contactId }
            .compactMap { o in openRow(o, bothWays: bothWays).map { (id: o.id, row: $0) } }
            .sorted { inOrder($0.row.date + $0.id, $1.row.date + $1.id) }.map(\.row)
        let activity = (ledger.dealingsWith[contactId] ?? []).compactMap(done)
            .sorted { inOrder($1.entry.date + $1.entry.id, $0.entry.date + $0.entry.id) }
        return ContactView(
            id: p.contact.id, name: p.contact.name, net: amountText(p.net),
            activity: activity.prefix(ContactsPages.activityShown).map {
                ActivityRow(transactionId: $0.entry.id, title: title($0), date: $0.entry.date, sub: detail($0), amount: amountText($0.amount),
                            income: $0.received && ($0.purpose == "settlement" || $0.purpose == "gift"), outside: $0.outside)
            },
            phone: p.contact.phone, email: p.contact.email, notes: p.contact.notes, archived: p.archived,
            receivable: amountText(p.receivable), payable: amountText(p.payable),
            receivableOutside: amountText(p.receivableOutside), payableOutside: amountText(p.payableOutside),
            insideNet: amountText(p.receivable - p.payable), outsideNet: amountText(p.receivableOutside - p.payableOutside),
            open: open, moreActivity: max(0, activity.count - ContactsPages.activityShown))
    }

    /// One entry done with a contact, as its sheet shows it; nil when it is not theirs.
    func entry(_ contactId: String, _ entryId: String) -> ContactEntryView? {
        guard let name = ledger.contacts[contactId]?.name,
              let done = (ledger.dealingsWith[contactId] ?? []).first(where: { $0.transactionId == entryId }).flatMap(done) else { return nil }
        return ContactEntryView(transactionId: entryId, title: title(done), date: done.entry.date, amount: amountText(done.amount),
                               notes: notes(done, name), canEdit: done.purpose == "opening", canReverse: done.purpose != "netoff")
    }

    private func notes(_ done: Done, _ name: String) -> [String] {
        var notes: [String] = []
        if let said = done.said, !ContactsPages.shared.contains(done.purpose) { notes.append(said) }
        switch done.purpose {
        case "expense": notes.append("\(name)'s share of the bill.")
        case "income":
            notes.append(done.received ? "\(name)'s part of what came in: you hold it for them." : "What \(name) received for you.")
        case "forgiven":
            notes.append(done.received
                ? "\(name) let you off what you owed: it counts as earning in its category."
                : "You let go of what \(name) owed you: it counts as spending in its category.")
        default: break
        }
        if done.outside { notes.append("Outside the budget: it does not count in Unallocated.") }
        if done.purpose == "netoff" {
            notes.append("What each owed the other was cleared against each other. It goes by itself if one of them is undone.")
        }
        return notes
    }
}
