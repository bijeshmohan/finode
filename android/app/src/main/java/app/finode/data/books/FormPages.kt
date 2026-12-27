package app.finode.data.books

import app.finode.data.api.DetailRow
import app.finode.data.api.EntryForm
import app.finode.data.api.EntryFormView
import app.finode.data.api.EnvelopePartBody
import app.finode.data.api.FormRow
import app.finode.data.api.PayeeSuggestions
import app.finode.data.api.PersonRef
import app.finode.data.api.PickGroup
import app.finode.data.api.PickOption
import app.finode.data.api.Share
import app.finode.data.api.SharePerson
import java.math.BigDecimal
import java.time.LocalDate

/** A change made on this phone in a few words: what was done, and the entry as it would be. */
data class Said(val what: String, val payee: String? = null, val amount: String? = null, val kind: String = "transfer", val date: String? = null)

/** Where the Add screen starts and what its pickers offer (services/entries/entry_form.py, services/pages/pickers.py), and the chips
 * under the payee (services/entries/payee_suggestions.py). */
class FormPages(
    private val ledger: Ledger,
    private val today: LocalDate,
    private val lists: ListPages,
    private val people: PeoplePages,
    private val entries: EntryPages,
) {
    /** An entry to edit, or a new one: blank, or opened from somewhere ([ask], the address of `/api/views/entry-form`).
     * Null when what it asks for is not in the books. */
    fun entry(entryId: String?, ask: Map<String, String> = emptyMap()): EntryFormView? {
        val form = (if (entryId != null) ledger.entriesById[entryId]?.let(::edit) else new(ask)) ?: return null
        val held = spent(entryId ?: ask["repeat"])
        val offered = envelopes(entryId, if (entryId == null) emptySet() else held.mapTo(mutableSetOf()) { it.envelopeId })
        val ids = offered.mapTo(mutableSetOf()) { it.id }
        return form.copy(envelopes = offered, envelopeRows = held.filter { it.envelopeId in ids })
    }

    /** What an entry's envelopes paid (or got back), most first. */
    private fun spent(entryId: String?): List<EnvelopePartBody> = if (entryId == null) emptyList() else ledger.legs
        .filter { it.move.entryId == entryId && ledger.envelopes[it.envelopeId]?.let { e -> e.systemKey == null } == true }
        .sortedWith(compareByDescending<Leg> { it.amount.abs() }.thenBy { ledger.envelopes.getValue(it.envelopeId).name.lowercase() })
        .map { EnvelopePartBody(it.envelopeId, it.amount.abs().toPlainString()) }

    /** The open envelopes (and the closed ones the entry being changed uses), A to Z, each with what it holds today
     * without that entry. */
    private fun envelopes(editing: String?, used: Set<String>): List<PickOption> {
        val day = today.toString()
        val held = ledger.legs.filter { it.move.date <= day && (editing == null || it.move.entryId != editing) }.groupBy { it.envelopeId }
        return ledger.envelopes.values.filter { it.systemKey == null && (it.closedOn == null || it.id in used) }.sortedBy { it.name.lowercase() }
            .map { PickOption(it.id, it.name, balance = held[it.id].orEmpty().fold(ZERO) { sum, leg -> sum + leg.amount }.toPlainString()) }
    }

    private fun sum(lines: List<Line>) = lines.filter { it.debit }.sum().toPlainString()

    /** One side of an entry: a person's account shows as the person. A repeat ([again]) is a new entry: it keeps no
     * posting day, and people are chosen anew. */
    private fun side(lines: List<Line>, debit: Boolean, again: Boolean = false): List<FormRow> =
        lines.filter { it.debit == debit }.map { line ->
            FormRow(
                choice = ledger.accounts[line.accountId]?.contactId?.takeIf { !again } ?: line.accountId,
                amount = line.row.amount,
                postedOn = line.row.postedOn.takeIf { !again },
            )
        }.ifEmpty { BLANK }

    private fun kind(lines: List<Line>): String {
        fun roots(debit: Boolean) = lines.filter { it.debit == debit }.mapNotNullTo(mutableSetOf()) { ledger.root(it.accountId) }
        val from = roots(false)
        val to = roots(true)
        fun own(side: Set<String>) = side.isNotEmpty() && side.all { it in OWN }
        return when {
            to == setOf("Expenses") && own(from) -> "expense"
            from == setOf("Income") && own(to) -> "income"
            own(from) && own(to) -> "transfer"
            else -> "other"
        }
    }

    private fun edit(entry: EntryRow): EntryFormView {
        val lines = ledger.linesOf(entry.id)
        val made = ledger.dealingsOf[entry.id].orEmpty()
        val party = made.filter { it.purpose != "gift" }
        val purposes = party.mapTo(mutableSetOf()) { it.purpose }
        val bill = purposes == setOf("expense")
        val income = purposes == setOf("income")
        val form = EntryFormView(
            date = entry.date,
            groups = groups(lines, party.mapTo(mutableSetOf()) { it.contactId }),
            editing = true,
            kind = "other",
        )
        if (party.isNotEmpty() && ((bill && paidByOthers(entry.id)) || (!bill && !income && !LENT.containsAll(purposes)))) {
            return form.copy(personPage = party.first().contactId)
        }
        val theirs = lines.filter { ledger.accounts[it.accountId]?.contactId != null }
        val named = made.firstOrNull { it.purpose == "gift" }?.let { ledger.contacts[it.contactId] }
        return form.copy(
            kind = if (bill) "expense" else if (income) "income" else kind(lines),
            total = sum(lines),
            payee = entry.payee.orEmpty(),
            comment = entry.comment.orEmpty(),
            tags = ledger.tagsOf(entry.id),
            related = related(entry.relatedId),
            payeePerson = named?.let { PersonRef(it.id, it.name) },
            fromRows = if (income) BLANK else side(lines, debit = false),
            toRows = if (income) BLANK else side(if (bill) lines - theirs.toSet() else lines, debit = true),
            mode = if (bill || income) "split" else "simple",
            outside = party.isNotEmpty() && theirs.any { ledger.accounts[it.accountId]?.type !in BUDGET_TYPES },
        ).let { if (bill) it.copy(expenseShare = billShare(entry.id)) else if (income) it.copy(incomeShare = incomeShare(entry.id, lines)) else it }
    }

    /** How a bill is shared, as it was typed: nothing for an equal split. */
    private fun billShare(entryId: String): Share {
        val shares = ledger.sharesOf(entryId)
        val method = ledger.splitOf(entryId)?.method ?: "equal"
        fun typed(share: ShareRow?) = share?.value.takeIf { method != "equal" }
        return Share(
            "expense", method = method, selfValue = typed(shares.firstOrNull { it.contactId == null }),
            people = shares.mapNotNull { one -> one.contactId?.let { SharePerson(it, value = typed(one)) } },
        )
    }

    /** Whose an income is: each one's part, or what they received of it. */
    private fun incomeShare(entryId: String, lines: List<Line>): Share {
        val owed = ledger.obligations.filter { it.entryId == entryId }.sortedWith(compareBy({ it.created }, { it.id }))
        fun of(direction: String) = owed.filter { it.direction == direction }.associate { it.contactId to it.amount }
        val theirs = of("payable")
        val received = of("receivable")
        return Share(
            "income",
            categoryId = lines.firstOrNull { !it.debit && ledger.accounts[it.accountId]?.let(ledger::isCategory) == true }?.accountId,
            accountId = lines.firstOrNull { it.debit && ledger.accounts[it.accountId]?.contactId == null }?.accountId,
            people = (theirs.keys + received.keys).map { SharePerson(it, theirs = theirs[it], received = received[it]) },
        )
    }

    /** Whether someone else paid towards a bill (one recorded before 2026-12-22): they owe less than their share. */
    private fun paidByOthers(entryId: String): Boolean {
        val owes = ledger.obligations.filter { it.entryId == entryId && it.direction == "receivable" }.associate { it.contactId to BigDecimal(it.amount) }
        return ledger.sharesOf(entryId).any { it.contactId != null && BigDecimal(it.amount).compareTo(owes[it.contactId] ?: ZERO) != 0 }
    }

    private fun related(entryId: String?): DetailRow? = entryId?.let(ledger.entriesById::get)?.let(entries::row)

    private fun new(ask: Map<String, String>): EntryFormView? {
        val blank = EntryFormView(date = today.toString(), groups = groups(), fromRows = BLANK, toRows = BLANK)
        ask["repeat"]?.let { id ->
            val again = ledger.entriesById[id] ?: return null
            val lines = ledger.linesOf(id)
            return blank.copy(
                kind = kind(lines),
                total = sum(lines),
                payee = again.payee.orEmpty(),
                comment = again.comment.orEmpty(),
                tags = ledger.tagsOf(id),
                fromRows = side(lines, debit = false, again = true),
                toRows = side(lines, debit = true, again = true),
            )
        }
        var from = ask["account"]?.takeIf { it in ledger.accounts }
        var to: String? = null
        var kind = when (from?.let(ledger::root)) {
            "Income" -> "income"
            "Equity" -> "other"
            else -> "expense"
        }
        var total: String? = null
        ask["pay"]?.takeIf { ledger.root(it) == "Liabilities" }?.let {
            to = it
            kind = "transfer"
            total = ask["amount"]?.replace(",", "")?.trim()?.toBigDecimalOrNull()?.toPlainString()
        }
        val move = ask["move"].takeIf { it in MOVES && ask["with"] != null }
        val outside = ask["outside"] in setOf("1", "true")
        if (move != null) {
            val person = people.person(ledger.contacts[ask["with"]] ?: return null)
            val receivable = if (outside) person.receivableOutside else person.receivable
            val payable = if (outside) person.payableOutside else person.payable
            // Settling: they pay you what they owe, or you pay what you owe them.
            val paysYou = move == "borrow" || (move == "settle" && receivable.signum() > 0)
            kind = "transfer"
            from = person.contact.id.takeIf { paysYou }
            to = person.contact.id.takeIf { !paysYou }
            if (move == "settle") total = (if (paysYou) receivable else payable).toPlainString()
        }
        ask["category"]?.let(ledger.accounts::get)?.takeIf(ledger::isCategory)?.let {
            if (ledger.root(it.id) == "Expenses") {
                to = it.id
            } else {
                from = it.id
                kind = "income"
            }
        }
        val split = ask["mode"] == "split"
        return blank.copy(
            kind = if (split) "expense" else kind,
            total = total,
            related = ask["related"]?.let { related(it) ?: return null },
            fromRows = listOf(FormRow(from)),
            toRows = listOf(FormRow(to)),
            mode = if (split) "split" else "simple",
            expenseShare = Share("expense", method = "equal", people = listOfNotNull(ask["with"]?.takeIf { split }).map { SharePerson(it) }),
            outside = outside && move != null,
        )
    }

    /** What the pickers offer: the accounts by type in the person's order, Opening Balances, the people, the categories.
     * What is closed or archived is left out, unless the entry being edited is on it. */
    private fun groups(used: List<Line> = emptyList(), keep: Set<String> = emptySet()): List<PickGroup> {
        val on = used.mapTo(mutableSetOf()) { it.accountId }
        val open = ledger.accounts.values.filter { it.contactId == null && (it.closedOn == null || it.id in on) }.sortedBy { it.name.lowercase() }
        fun account(it: AccountRow) = PickOption(
            it.id, it.name, it.type in BUDGET_TYPES, ledger.balance(it.id, today.toString()).toPlainString(), TYPE_ICONS[it.type],
        )
        val typed = ledger.typeOrder.map { type -> PickGroup(TYPE_NAMES.getValue(type), open.filter { it.type == type }.map(::account)) }
        val equity = open.filter { it.parentId != null && ledger.root(it.id) == "Equity" && it.id !in ledger.children }.map(::account)
        val everyone = ledger.contacts.values.filter { it.archivedAt == null || it.id in keep }
            .map { PickOption(it.id, it.name, balance = people.person(it).net.toPlainString()) }.sortedBy { it.label.lowercase() }
        val categories = CATEGORY_KINDS.map { (kind, root) -> PickGroup(root, categories(kind, on)) }
        return (typed + PickGroup("Equity", equity) + PickGroup("People", everyone) + categories).filter { it.options.isNotEmpty() }
    }

    /** The categories of a kind (`expense` or `income`) an entry can go to, A to Z. */
    fun categories(kind: String, keep: Set<String> = emptySet()): List<PickOption> = ledger.accounts.values
        .filter { ledger.isCategory(it) && ledger.root(it.id) == CATEGORY_KINDS[kind] && (it.closedOn == null || it.id in keep) }
        .sortedBy { it.name.lowercase() }
        .map { PickOption(it.id, it.name, icon = it.icon, tint = it.tint) }

    /** The chips under the payee as it is typed: names paid before, most used first, or after an "@" the people. */
    fun suggestions(payee: String, peopleOnly: Boolean): PayeeSuggestions {
        if (payee.startsWith("@")) {
            val wanted = payee.drop(1).trim().lowercase()
            val found = ledger.contacts.values.filter { it.archivedAt == null && wanted in it.name.lowercase() }
                .sortedWith(compareBy({ !it.name.lowercase().startsWith(wanted) }, { it.name.lowercase() }))
            return PayeeSuggestions(people = found.take(MOST_PEOPLE).map { PersonRef(it.id, it.name) })
        }
        val wanted = payee.trim().lowercase()
        if (peopleOnly || wanted.isEmpty()) return PayeeSuggestions()
        val names = lists.payees().filter { wanted in it.lowercase() }
        fun place(name: String) = if (name.lowercase() == wanted) 0 else if (name.lowercase().startsWith(wanted)) 1 else 2
        return PayeeSuggestions(names = names.sortedBy(::place).take(MOST_NAMES))
    }

    /** What a change made on this phone says, for the person to decide on it. */
    fun said(action: Action): Said {
        fun form(what: String, form: EntryForm) = Said(
            what,
            form.payee?.ifEmpty { null },
            form.total ?: form.rows.filter { it.side == "debit" }.fold(ZERO) { sum, row -> sum + (row.amount.toBigDecimalOrNull() ?: ZERO) }.toPlainString(),
            form.kind,
            form.date,
        )
        fun parts(what: String, names: List<String?>) = Said(if (names.isEmpty()) "$what: none" else "$what: ${names.joinToString(", ") { it ?: "?" }}")
        fun envelope(id: String?) = if (id == null) "Unallocated" else ledger.envelopes[id]?.name ?: "?"
        fun account(id: String) = ledger.accounts[id]?.name
        fun person(id: String) = ledger.contacts[id]?.name
        return when (action) {
            is Record -> form("New entry", action.form)
            is ChangeEntry -> form("Changed", action.form)
            is DeleteEntry -> Said("Deleted")
            is SortCategories -> parts("Categories", action.parts.map { ledger.accounts[it.categoryId]?.name })
            is SortEnvelopes -> parts("Envelopes", action.parts.map { ledger.envelopes[it.envelopeId]?.name })
            is MoveMoney -> Said("${envelope(action.move.from)} to ${envelope(action.move.to)}", null, action.move.amount, "transfer", action.move.date)
            is AddAccount -> Said("New account", action.account.name, action.account.balance.takeIf { it.toBigDecimalOrNull()?.signum() != 0 }, date = action.date)
            is ChangeAccount -> Said("Changed account", action.change.name ?: account(action.id), action.change.balance, date = action.date)
            is CloseAccount -> Said("Closed account", account(action.id))
            is ReopenAccount -> Said("Reopened account", account(action.id))
            is DeleteAccount -> Said("Deleted account", account(action.id))
            is AddCategory -> Said("New category", action.category.name)
            is ChangeCategory -> Said("Changed category", action.change.name ?: account(action.id))
            is RemoveCategory -> Said("Deleted category", account(action.id))
            is ReopenCategory -> Said("Reopened category", account(action.id))
            is AddEnvelope -> Said("New envelope", action.envelope.name)
            is ChangeEnvelope -> Said("Changed envelope", action.change.name ?: ledger.envelopes[action.id]?.name)
            is RemoveEnvelope -> Said("Deleted envelope", ledger.envelopes[action.id]?.name)
            is MergeEnvelope -> Said("Merged envelopes", "${envelope(action.id)} into ${envelope(action.into)}")
            is RenameTag -> Said("Renamed tag", "${action.tag} to ${action.name}")
            is DeleteTag -> Said("Deleted tag", action.tag)
            is ChangeSettings -> Said("Changed settings")
            is AddPerson -> Said("New person", action.person.name)
            is ChangePerson -> Said("Changed person", action.change.name ?: person(action.id))
            is ArchivePerson -> Said("Archived person", person(action.id))
            is RestorePerson -> Said("Restored person", person(action.id))
            is RemovePerson -> Said("Removed person", person(action.id))
            is OpenBalance -> with(action.opening) { Said("Owed before finode", person(action.personId), amount, date = date) }
            is ChangeOpening -> Said("Changed what was owed before finode", amount = action.change.amount, date = action.change.date)
            is Settle -> with(action.settlement) { Said("Settled up", person(action.personId), amount, date = date) }
            is LetGo -> with(action.forgive) { Said("Forgiven", person(action.personId), amount, date = date) }
        }
    }

    private companion object {
        const val MOST_NAMES = 6
        const val MOST_PEOPLE = 8
        val BLANK = listOf(FormRow())
        val OWN = setOf("Assets", "Liabilities")
        val LENT = setOf("loan", "borrowing")
        val MOVES = setOf("lend", "borrow", "settle")
        val CATEGORY_KINDS = linkedMapOf("income" to "Income", "expense" to "Expenses")
    }
}
