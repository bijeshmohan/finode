import Foundation

/// An entry's own page (services/pages/transaction_rows.py transaction_details), and the small lists: Coming up, the to-do bell
/// and Tags.
struct EntryPages {
    let ledger: Ledger
    let today: CalendarDay
    let sorting: SortingPages
    private var rows: EntryRows { EntryRows(ledger: ledger) }

    private static let assistant = "mcp:"
    private static let mostAhead = 200
    private static let sides = ["expense": ("Paid from", "Spent on"), "income": ("Earned from", "Paid into"), "transfer": ("From", "To")]

    func row(_ entry: KeptEntry) -> DetailRow {
        let r = rows.row(entry)
        return DetailRow(id: r.id, title: r.title, amount: r.amount, kind: r.kind, date: r.date, icon: r.icon ?? "", tint: r.tint)
    }

    func entry(_ entryId: String) -> TransactionDetails? {
        guard let entry = ledger.entriesById[entryId] else { return nil }
        let lines = ledger.lines(of: entryId)
        let row = row(entry)
        func side(debit: Bool) -> [DetailLine] {
            lines.filter { $0.debit == debit }.map { line in
                var said = DetailLine(name: ledger.isUnsorted(line) ? uncategorisedName : ledger.name(of: line.accountId),
                                      amount: amountText(line.amount), postedOn: line.posted == entry.date ? nil : line.posted, inBudget: false)
                if ledger.isCategory(line) { return said }
                let account = ledger.accounts[line.accountId]
                said.accountId = line.accountId
                said.contactId = account?.contactId
                said.icon = account?.contactId != nil ? "user"
                    : line.accountId == ledger.openingBalances ? "flag" : account?.type.flatMap { AccountTypes.icons[$0] }
                said.inBudget = account?.type.map(AccountTypes.budget.contains) ?? false
                return said
            }
        }
        let labels = EntryPages.sides[row.kind]!
        // What contacts made of the entry. A gift only names the person: that entry is an ordinary one.
        let dealings = (ledger.dealingsOf[entryId] ?? []).filter { $0.purpose != "gift" }
        let made = entry.createdVia ?? "", changed = entry.updatedVia ?? ""
        let byAssistant = made.hasPrefix(EntryPages.assistant) || changed.hasPrefix(EntryPages.assistant)
        return TransactionDetails(
            row: row, fromLabel: labels.0, fromLines: side(debit: false), toLabel: labels.1, toLines: side(debit: true),
            comment: entry.comment, tags: ledger.tags(of: entryId).sorted(by: inOrder),
            relatedTo: entry.relatedId.flatMap { ledger.entriesById[$0] }.map(self.row),
            related: (ledger.relatedTo[entryId] ?? []).map(self.row),
            contact: dealings.first.flatMap { ledger.contacts[$0.contactId] }.map { ContactRef(id: $0.id, name: $0.name) },
            loanLike: editedHere(entryId, Set(dealings.map(\.purpose))),
            withNames: Set(dealings.compactMap { ledger.contacts[$0.contactId]?.name }).sorted(by: inOrder), source: entry.source,
            addedBy: byAssistant && !made.isEmpty ? who(made) : nil,
            changedBy: byAssistant && !changed.isEmpty && changed != made ? who(changed) : nil,
            categories: sorting.split(entryId), envelopes: sorting.envelopePages.split(entryId),
            sharedWith: !dealings.isEmpty && dealings.allSatisfy { $0.purpose == "expense" } ? sharedWith(entryId) : nil)
    }

    /// Whether an entry made with contacts is changed on its own page: a loan, a borrowing, income shared, or a bill shared
    /// (unless a friend paid part of it, before 2026-12-22: the form cannot say that any more).
    private func editedHere(_ entryId: String, _ purposes: Set<String>) -> Bool {
        if purposes.isEmpty { return false }
        if purposes.isSubset(of: ["loan", "borrowing"]) || purposes == ["income"] { return true }
        let shares = ledger.shares(of: entryId)
        guard purposes == ["expense"], !shares.isEmpty else { return false }
        let owed = ledger.obligations.filter { $0.sourceTransactionId == entryId && $0.direction == "receivable" }
        return shares.allSatisfy { share in
            guard let contact = share.contactId else { return true }
            return amountValue(share.shareAmount) == owed.last { $0.contactId == contact }.map { amountValue($0.originalAmount) } ?? 0
        }
    }

    /// Who shares a recorded bill and what each still owes on it, with the day it was paid back.
    private func sharedWith(_ entryId: String) -> SharedWith? {
        let shares = ledger.shares(of: entryId)
        guard !shares.isEmpty else { return nil }
        let owed = ledger.obligations.filter { $0.sourceTransactionId == entryId }
        let contacts = shares.compactMap { share -> SharedContact? in
            guard let contact = share.contactId.flatMap({ ledger.contacts[$0] }) else { return nil }
            let obligation = owed.last { $0.contactId == contact.id }
            let settled = obligation.flatMap { ledger.settlementsOf[$0.id] } ?? []
            let left = obligation.map { amountValue($0.originalAmount) - settled.map { amountValue($0.amount) }.total() } ?? 0
            return SharedContact(
                contactId: contact.id, name: contact.name, share: share.shareAmount,
                direction: obligation?.direction == "payable" ? "payable" : "receivable", outstanding: amountText(left),
                settledOn: left <= 0 ? settled.compactMap { ledger.entriesById[$0.settlementTransactionId]?.date }.max() : nil)
        }
        return SharedWith(
            yourShare: shares.first(where: \.isSelf)?.shareAmount ?? "0.00",
            stillOwed: amountText(contacts.filter { $0.direction == "receivable" }.map { amountValue($0.outstanding) }.total()), contacts: contacts)
    }

    /// Who entered or changed an entry, for people.
    private func who(_ origin: String) -> String {
        switch origin {
        case "web": return "the app"
        case "api": return "the API"
        case "import": return "an import"
        case "recurring": return "a recurring transaction"
        default: return origin.hasPrefix(EntryPages.assistant) ? String(origin.dropFirst(EntryPages.assistant.count)) : origin
        }
    }

    /// What is coming up for the budget after today, to the end of this month, by day.
    func comingUp() -> ComingUpView {
        let last = today.lastOfMonth.iso
        let ahead = ledger.entries.reversed().filter { $0.date > today.iso && $0.date <= last }.prefix(EntryPages.mostAhead)
            .filter { entry in ledger.lines(of: entry.id).contains { ledger.accounts[$0.accountId]?.type.map(AccountTypes.budget.contains) ?? false } }
        let sorted = ahead.enumerated().sorted { a, b in
            let (x, y) = (a.element.date + (a.element.payee ?? "").lowercased(), b.element.date + (b.element.payee ?? "").lowercased())
            return x == y ? a.offset < b.offset : inOrder(x, y)
        }.map(\.element)
        return ComingUpView(days: grouped(sorted) { $0.date }.map { ComingDay(date: $0.key, rows: $0.items.map(comingRow)) })
    }

    private func comingRow(_ entry: KeptEntry) -> ComingRow {
        let lines = ledger.lines(of: entry.id)
        let payee = entry.payee ?? ""
        let (unnamed, line) = rows.words(lines, payee: !payee.isEmpty, note: nil)
        return ComingRow(title: payee.isEmpty ? unnamed : payee, amount: amountText(lines.filter(\.debit).total()), kind: rows.kind(lines),
                         icon: rows.icon(lines), tint: rows.tint(lines), line: line, transactionId: entry.id)
    }

    /// Card bills due soon or overdue, the most overdue first, and the one that comes after them.
    func todo() -> TodoView {
        let bills = ledger.accounts.values
            .filter { ledger.root($0.id) == "Liabilities" && $0.closedOn == nil }
            .compactMap { account in Cards.bill(account, ledger.lines(on: account.id), today: today).map { (account: account, bill: $0) } }
            .filter { amountValue($0.bill.bill) > 0 }
            .sorted {
                $0.bill.daysToDue != $1.bill.daysToDue ? $0.bill.daysToDue < $1.bill.daysToDue
                    : inOrder(ledger.path($0.account), ledger.path($1.account))
            }
            .map { TodoBill(accountId: $0.account.id, name: $0.account.name, bill: $0.bill.bill, dueDate: $0.bill.dueDate, daysToDue: $0.bill.daysToDue) }
        return TodoView(cardBills: bills.filter { $0.daysToDue <= Cards.dueSoonDays }, nextBill: bills.first { $0.daysToDue > Cards.dueSoonDays })
    }

    /// The person's tags, the most used first.
    func tags() -> [TagRead] {
        ledger.tagUses.map { tag, on in TagRead(tag: tag, uses: on.count, lastUsed: on.map(\.date).max() ?? "") }
            .sorted { $0.uses != $1.uses ? $0.uses > $1.uses : inOrder($0.tag, $1.tag) }
    }
}
