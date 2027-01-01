package app.finode.data.books

import app.finode.data.api.EntryForm
import app.finode.data.api.EntryRow as FormLine
import app.finode.data.api.EnvelopePartBody
import app.finode.data.api.Share
import app.finode.money.formatMoney
import app.finode.money.groupingFor
import app.finode.money.withCurrency
import java.math.BigDecimal
import java.time.Instant

/** What the person does with others, as [Changing] does it to entries: who they are, money lent, borrowed, paid back or let
 * go, bills and income shared (services/contacts and services/entries/entry.py). A person is never owed both ways on the
 * same side of the budget's edge: what saves something owed ends by evening it out, and what undoes it first undoes that. */
internal class Dealings(private var rows: Rows, private val now: Instant, private val today: String) {
    private var step = 0L

    /** What is made one after another here is so in its moments too. */
    private fun writing() = Changing(rows, now.plusNanos(step++ * STEP_NANOS), today)

    fun make(action: OnContacts): Rows {
        when (action) {
            is AddContact -> add(action)
            is ChangeContact -> change(contact(action.id), action.change)
            is ArchiveContact -> archive(contact(action.id))
            is RestoreContact -> put(contact(action.id).copy(archivedAt = null))
            is RemoveContact -> remove(contact(action.id))
            is OpenBalance -> open(action)
            is ChangeOpening -> change(action)
            is Settle -> settle(
                action.id,
                active(action.contactId),
                with(action.settlement) { Money(direction == "sent", amount(amount), date, own(accountId), detail(description), outside) },
                excess = null,
            )
            is LetGo -> forgive(action)
        }
        return rows
    }

    // ---- the contacts themselves -------------------------------------------------------------------

    private fun contact(id: String) = rows.contacts.firstOrNull { it.id == id } ?: throw Refused("contact not found!")

    private fun active(id: String): ContactRow {
        val contact = contact(id)
        if (contact.archivedAt != null) throw Refused("'${contact.name}' is archived: restore the contact first!")
        return contact
    }

    private fun put(contact: ContactRow) {
        rows = rows.copy(contacts = rows.contacts.filterNot { it.id == contact.id } + contact)
    }

    private fun accountsOf(contactId: String) = rows.accounts.filter { it.contactId == contactId }

    /** The person's account that holds what they owe ([receivable]) or are owed, inside the budget or outside it. */
    private fun account(contact: ContactRow, receivable: Boolean, outside: Boolean): String {
        val type = if (receivable) (if (outside) "assets.investment" else "assets.cash") else if (outside) "liabilities.loan" else "liabilities.cards"
        return accountsOf(contact.id).first { it.type == type }.id
    }

    private fun checkName(name: String, but: String? = null) {
        val other = rows.contacts.firstOrNull { it.id != but && it.name.lowercase() == name.lowercase() }
        if (other != null) throw Refused("you already have a contact called '${other.name}'!")
    }

    private fun detail(text: String?): String? = text?.trim()?.ifEmpty { null }

    private fun add(action: AddContact) {
        val new = action.contact
        val name = Keeping.cleanName(new.name, MOST_NAME)
        checkName(name)
        put(ContactRow(action.id, name, detail(new.email), detail(new.phone), detail(new.notes)))
        for (type in TYPES) {
            val key = "$type.contacts"
            val parent = rows.accounts.firstOrNull { it.systemKey == key } ?: contactsParent(type, rows.accounts.first { it.systemKey == type }.id)
                .also { rows = rows.copy(accounts = rows.accounts + it) }
            rows = rows.copy(accounts = rows.accounts + AccountRow(newId(), name, parentId = parent.id, type = type, contactId = action.id))
        }
    }

    /** What is null was not changed; an empty detail is cleared. */
    private fun change(before: ContactRow, change: ContactChange) {
        val name = change.name?.let { Keeping.cleanName(it, MOST_NAME) } ?: before.name
        if (name != before.name) {
            checkName(name, before.id)
            rows = rows.copy(accounts = rows.accounts.map { if (it.contactId == before.id) it.copy(name = name) else it })
        }
        put(
            before.copy(
                name = name,
                email = if (change.email == null) before.email else detail(change.email),
                phone = if (change.phone == null) before.phone else detail(change.phone),
                notes = if (change.notes == null) before.notes else detail(change.notes),
            ),
        )
    }

    private fun archive(contact: ContactRow) {
        if (contact.archivedAt != null) return
        for (type in TYPES) {
            val account = accountsOf(contact.id).first { it.type == type }
            val held = rows.lines.filter { it.accountId == account.id }
                .fold(ZERO) { sum, line -> if (line.debit) sum + BigDecimal(line.amount) else sum - BigDecimal(line.amount) }
            if (held.signum() == 0) continue
            val receivable = type.startsWith("assets")
            val currency = rows.profile.currency
            throw Refused(
                (if (receivable) "${contact.name} still owes you " else "You still owe ${contact.name} ") +
                    withCurrency(formatMoney(held.abs().toPlainString(), groupingFor(currency)), currency) +
                    (if (type in BUDGET_TYPES) "" else " outside the budget") + ": settle up first!",
            )
        }
        put(contact.copy(archivedAt = writing().moment(0)))
    }

    /** Someone money never moved with goes for good; anyone else is archived. */
    private fun remove(contact: ContactRow) {
        val accounts = accountsOf(contact.id).mapTo(mutableSetOf()) { it.id }
        val known = rows.dealings.any { it.contactId == contact.id } || rows.shares.any { it.contactId == contact.id } ||
            rows.lines.any { it.accountId in accounts }
        if (known) return archive(contact)
        rows = rows.copy(contacts = rows.contacts - contact, accounts = rows.accounts.filterNot { it.id in accounts })
    }

    // ---- what is owed ----------------------------------------------------------------------------

    private fun settled(obligation: ObligationRow) =
        rows.settlements.filter { it.obligationId == obligation.id }.fold(ZERO) { sum, s -> sum + BigDecimal(s.amount) }

    private fun owedFrom(entryId: String) = rows.obligations.filter { it.entryId == entryId }

    /** What is still owed one way on one side of the budget's edge, the oldest first, with how much of it. */
    private fun open(contactId: String, direction: String, outside: Boolean): List<Pair<ObligationRow, BigDecimal>> {
        val dates by lazy { rows.entries.associate { it.id to it.date } }
        return rows.obligations.filter { it.contactId == contactId && it.direction == direction && it.outside == outside }
            .map { it to BigDecimal(it.amount) - settled(it) }
            .filter { it.second.signum() > 0 }
            .sortedWith(compareBy({ dates[it.first.entryId] }, { it.first.created }, { it.first.id }))
    }

    private fun List<Pair<ObligationRow, BigDecimal>>.sum() = fold(ZERO) { sum, (_, owed) -> sum + owed }

    /** The oldest first, until [amount] is used up. */
    private fun List<Pair<ObligationRow, BigDecimal>>.take(amount: BigDecimal): List<Pair<ObligationRow, BigDecimal>> {
        var left = amount
        return mapNotNull { (row, owed) ->
            val part = owed.min(left)
            left -= part
            if (part.signum() > 0) row to part else null
        }
    }

    private fun dealt(contactId: String, entryId: String, purpose: String, direction: String) {
        if (rows.dealings.any { it.contactId == contactId && it.entryId == entryId }) throw Refused(SAVED)
        rows = rows.copy(dealings = rows.dealings + DealingRow(newId(), contactId, entryId, purpose, direction, writing().moment(0)))
    }

    private fun owe(contactId: String, entryId: String, source: String, direction: String, amount: BigDecimal, outside: Boolean = false) {
        rows = rows.copy(
            obligations = rows.obligations + ObligationRow(newId(), contactId, entryId, source, direction, outside, amount.money(), writing().moment(0)),
        )
    }

    private fun clear(entryId: String, parts: List<Pair<ObligationRow, BigDecimal>>) {
        rows = rows.copy(settlements = rows.settlements + parts.map { (row, part) -> SettlementRow(newId(), row.id, entryId, part.money()) })
    }

    /** Whoever is owed both ways now: the smaller side is cleared in full and as much of the larger, the oldest first, by
     * one entry between their two accounts. */
    private fun evenOut(contactIds: Collection<String>) {
        for (contact in contactIds.distinct().map(::contact)) for (outside in listOf(false, true)) {
            val owes = open(contact.id, RECEIVABLE, outside)
            val owed = open(contact.id, PAYABLE, outside)
            val amount = owes.sum().min(owed.sum())
            if (amount.signum() <= 0) continue
            val cleared = owes.take(amount) + owed.take(amount)
            val from = cleared.mapTo(mutableSetOf()) { it.first.entryId }
            val entry = EntryRow(
                newId(), rows.entries.filter { it.id in from }.maxOf { it.date }, contact.name, "Evened out", created = "",
            )
            rows = writing().own(
                entry,
                listOf(
                    line(account(contact, receivable = false, outside), "debit", amount),
                    line(account(contact, receivable = true, outside), "credit", amount),
                ),
            )
            dealt(contact.id, entry.id, "netoff", "received")
            clear(entry.id, cleared)
        }
    }

    /** Before something is undone: what evened it out goes, so what that cleared is owed again. */
    private fun release(obligations: List<ObligationRow>) {
        val ids = obligations.mapTo(mutableSetOf()) { it.id }
        val evened = rows.dealings.filter { it.purpose == "netoff" }.mapTo(mutableSetOf()) { it.entryId }
        for (entryId in rows.settlements.filter { it.obligationId in ids && it.entryId in evened }.map { it.entryId }.distinct()) erase(entryId)
    }

    /** Everything kept about an entry done with contacts. */
    private fun purge(entryId: String) {
        val owed = owedFrom(entryId).mapTo(mutableSetOf()) { it.id }
        val splits = rows.splits.filter { it.entryId == entryId }.mapTo(mutableSetOf()) { it.id }
        rows = rows.copy(
            settlements = rows.settlements.filterNot { it.entryId == entryId || it.obligationId in owed },
            obligations = rows.obligations.filterNot { it.id in owed },
            dealings = rows.dealings.filterNot { it.entryId == entryId },
            splits = rows.splits.filterNot { it.id in splits },
            shares = rows.shares.filterNot { it.splitId in splits },
        )
    }

    private fun erase(entryId: String) {
        purge(entryId)
        rows = writing().erased(entryId)
    }

    /** What an entry left owed, nothing of it paid back; [refusal] says so when some was. */
    private fun unpaid(entryId: String, refusal: String): List<ObligationRow> {
        val owed = owedFrom(entryId)
        release(owed)
        if (owed.any { settled(it).signum() != 0 }) throw Refused(refusal)
        return owed
    }

    // ---- an entry with contacts on it --------------------------------------------------------------

    /** What contacts made of an entry; a gift only names someone, so that entry is an ordinary one. */
    private fun madeOf(entryId: String) = rows.dealings.filter { it.entryId == entryId && it.purpose != "gift" }

    fun concerns(form: EntryForm) = form.share != null || form.payeeContact != null || named(form).isNotEmpty()
    fun concerns(entryId: String) = rows.dealings.any { it.entryId == entryId }

    private fun named(form: EntryForm): Set<String> {
        val contacts = rows.contacts.mapTo(mutableSetOf()) { it.id }
        return form.rows.mapNotNullTo(mutableSetOf()) { row -> row.choice?.takeIf { it in contacts } }
    }

    fun record(id: String, form: EntryForm): Rows {
        val fresh = EntryRow(id, form.date, created = writing().moment(0))
        if (form.share != null) {
            share(fresh, form, form.share, onto = false)
        } else if (named(form).isNotEmpty()) {
            if (form.tags.isNotEmpty() || form.relatedId != null) throw Refused("tags and related entries are not available for money moved to or from a contact!")
            val (contact, money) = transfer(form)
            move(id, contact, money, form.envelopes)
        } else {
            val (gift, way) = gift(form)
            rows = writing().ordinary(fresh, form)
            if (gift != null) dealt(active(gift).id, id, "gift", way)
        }
        return rows
    }

    fun change(entry: EntryRow, form: EntryForm): Rows {
        val purposes = madeOf(entry.id).mapTo(mutableSetOf()) { it.purpose }
        if (form.share != null) {
            release(entry.id, purposes)
            share(entry, form, form.share, onto = true)
        } else if (named(form).isNotEmpty()) {
            if (!LENT.containsAll(purposes)) release(entry.id, purposes)
            val (contact, money) = transfer(form)
            lend(entry, contact, money, form)
        } else {
            release(entry.id, purposes)
            val (gift, way) = gift(form)
            rows = rows.copy(dealings = rows.dealings.filterNot { it.entryId == entry.id && it.purpose == "gift" })
            if (gift != null) dealt(active(gift).id, entry.id, "gift", way)
            rows = writing().ordinary(entry, form)
        }
        return rows
    }

    /** What was done with contacts is undone, each kind its own way. */
    fun delete(entryId: String): Rows {
        when (madeOf(entryId).firstOrNull()?.purpose) {
            null -> rows = writing().erased(entryId)
            "netoff" -> throw Refused("an evened-out entry goes by itself when one of the two is undone!")
            "settlement", "forgiven" -> undo(entryId, "something was settled against what this left over: reverse that first!")
            "income" -> undo(entryId, PAID_BACK)
            else -> undo(entryId, "something was settled against this: reverse the settlement first!")
        }
        return rows
    }

    private fun undo(entryId: String, refusal: String) {
        val contacts = madeOf(entryId).map { it.contactId }
        unpaid(entryId, refusal)
        erase(entryId)
        evenOut(contacts)
    }

    /** Before an entry is saved as something else, what it was goes. */
    private fun release(entryId: String, purposes: Set<String>) {
        if (purposes.isEmpty()) return
        if (purposes != setOf("expense") && purposes != setOf("income") && !LENT.containsAll(purposes)) {
            throw Refused("only a loan, a borrowing, or a bill or income shared with contacts can be changed here: use the contact's page!")
        }
        val contacts = madeOf(entryId).map { it.contactId }
        unpaid(entryId, PAID_BACK)
        purge(entryId)
        evenOut(contacts)
    }

    private fun gift(form: EntryForm): Pair<String?, String> {
        if (form.payeeContact != null && form.kind != "expense" && form.kind != "income") {
            throw Refused("a contact can be named on an expense or an income only: use a transfer to lend or borrow!")
        }
        return form.payeeContact to if (form.kind == "income") "received" else "sent"
    }

    private fun noEnvelopes(form: EntryForm, what: String) {
        if (!form.envelopes.isNullOrEmpty()) throw Refused("envelopes are not chosen here for $what: set them on the entry's page!")
    }

    private fun amount(text: String): BigDecimal {
        val amount = text.toBigDecimalOrNull() ?: throw Refused("amount must be positive!")
        if (amount.signum() <= 0) throw Refused("amount must be positive!")
        return amount
    }

    private fun line(account: String, side: String, amount: BigDecimal, postedOn: String? = null) =
        FormLine(account, side, amount.toPlainString(), postedOn = postedOn)

    /** One of the person's own accounts, where money is kept or paid from. */
    private fun own(id: String): String {
        val account = rows.accounts.firstOrNull { it.id == id } ?: throw Refused("account '$id' not found!")
        if (account.contactId != null) throw Refused("'${account.name}' belongs to a contact: name one of your own accounts!")
        if (account.type == null) throw Refused("'${account.name}' is not an asset or liability account of yours!")
        return id
    }

    // ---- money lent, borrowed and paid back ------------------------------------------------------

    /** Money that goes to someone ([sent]) or comes from them, by one of the person's own accounts. */
    private class Money(
        val sent: Boolean,
        val amount: BigDecimal,
        val date: String,
        val accountId: String,
        val description: String?,
        val outside: Boolean,
    ) {
        val direction get() = if (sent) "sent" else "received"
        val purpose get() = if (sent) "loan" else "borrowing"
    }

    /** The loan or borrowing a form describes: a person on one side, one of the person's accounts on the other. */
    private fun transfer(form: EntryForm): Pair<ContactRow, Money> {
        // Kept outside, it leaves the budget or comes into it: envelopes pay for it or get it back.
        if (!form.outside) noEnvelopes(form, WITH_A_CONTACT)
        val contacts = named(form)
        val (theirs, mine) = form.rows.partition { it.choice in contacts }
        val their = theirs.singleOrNull()
        val account = mine.singleOrNull()
        if (their == null || account?.choice == null || their.side == account.side) {
            throw Refused("a contact goes on one side, one of your accounts on the other, for one amount!")
        }
        val amount = amount(their.amount)
        if (amount.compareTo(amount(account.amount)) != 0) throw Refused("the amount to or from a contact must be the same on both sides!")
        val contact = active(their.choice!!)
        return contact to Money(their.side == "debit", amount, form.date, own(account.choice), detail(form.comment), form.outside)
    }

    /** Money from someone who owes pays that back first, and to someone who is owed likewise; only the rest is new. */
    private fun move(id: String, contact: ContactRow, money: Money, envelopes: List<EnvelopePartBody>?) {
        val owed = open(contact.id, if (money.sent) PAYABLE else RECEIVABLE, money.outside).sum()
        if (owed.signum() > 0) return settle(id, contact, money, excess = money.purpose.takeIf { money.amount > owed }, envelopes)
        write(EntryRow(id, money.date, contact.name, money.description, created = writing().moment(0)), lines(contact, money), envelopes = envelopes)
        dealt(contact.id, id, money.purpose, money.direction)
        owe(contact.id, id, money.purpose, if (money.sent) RECEIVABLE else PAYABLE, money.amount, money.outside)
        evenOut(listOf(contact.id))
    }

    private fun lines(contact: ContactRow, money: Money): List<FormLine> {
        val mine = line(money.accountId, if (money.sent) "credit" else "debit", money.amount)
        val theirs = line(account(contact, receivable = money.sent, money.outside), if (money.sent) "debit" else "credit", money.amount)
        return if (money.sent) listOf(theirs, mine) else listOf(mine, theirs)
    }

    private fun write(entry: EntryRow, lines: List<FormLine>, tags: List<String> = emptyList(), envelopes: List<EnvelopePartBody>? = null) {
        rows = writing().ordinary(
            entry,
            EntryForm("other", entry.date, entry.payee, entry.comment, lines, tags, entry.relatedId, envelopes = envelopes),
        )
    }

    /** An entry that was there becomes a loan or a borrowing, or another one; it keeps what else it says. */
    private fun lend(entry: EntryRow, contact: ContactRow, money: Money, form: EntryForm) {
        val made = rows.dealings.filter { it.entryId == entry.id }
        if (made.isNotEmpty() && made.first().purpose !in LENT) {
            throw Refused("only a loan or a borrowing can be changed here: change the rest on the contact's page!")
        }
        unpaid(entry.id, PAID_BACK)
        write(
            entry.copy(date = money.date, payee = contact.name, comment = money.description, relatedId = form.relatedId),
            lines(contact, money),
            form.tags,
            form.envelopes,
        )
        val direction = if (money.sent) RECEIVABLE else PAYABLE
        if (made.isEmpty()) {
            dealt(contact.id, entry.id, money.purpose, money.direction)
            owe(contact.id, entry.id, money.purpose, direction, money.amount, money.outside)
        } else {
            rows = rows.copy(
                dealings = rows.dealings.map { if (it.entryId != entry.id) it else it.copy(contactId = contact.id, purpose = money.purpose, direction = money.direction) },
                obligations = rows.obligations.map {
                    if (it.entryId != entry.id) {
                        it
                    } else {
                        it.copy(contactId = contact.id, sourceType = money.purpose, direction = direction, outside = money.outside, amount = money.amount.money())
                    }
                },
            )
        }
        evenOut(listOf(contact.id))
    }

    /** Clears what is owed, the oldest first. [excess]: what more than that is (a new loan or borrowing). */
    private fun settle(id: String, contact: ContactRow, money: Money, excess: String?, envelopes: List<EnvelopePartBody>? = null) {
        val owed = open(contact.id, if (money.sent) PAYABLE else RECEIVABLE, money.outside)
        val cleared = owed.take(money.amount)
        val held = cleared.sum()
        val rest = money.amount - held
        if (rest.signum() > 0 && excess == null) {
            val uses = if (money.sent) "loan, advance, gift" else "borrowing, advance, gift"
            throw Refused("${rest.money()} more than is owed: say what the rest is (excess_as: $uses) or settle less!")
        }
        val lines = buildList {
            add(line(money.accountId, if (money.sent) "credit" else "debit", money.amount))
            if (held.signum() > 0) add(line(account(contact, receivable = !money.sent, money.outside), if (money.sent) "debit" else "credit", held))
            if (rest.signum() > 0) add(line(account(contact, receivable = money.sent, money.outside), if (money.sent) "debit" else "credit", rest))
        }
        write(EntryRow(id, money.date, contact.name, money.description, created = writing().moment(0)), lines, envelopes = envelopes)
        dealt(contact.id, id, "settlement", money.direction)
        clear(id, cleared)
        if (rest.signum() > 0) owe(contact.id, id, excess!!, if (money.sent) RECEIVABLE else PAYABLE, rest, money.outside)
        evenOut(listOf(contact.id))
    }

    /** Lets go of what is owed, or is let off it: spending or income, though no money moves. */
    private fun forgive(action: LetGo) {
        val contact = active(action.contactId)
        val form = action.forgive
        val receivable = form.direction == RECEIVABLE
        val amount = amount(form.amount)
        val cleared = open(contact.id, form.direction, form.outside).take(amount)
        val held = cleared.sum()
        if (held < amount) {
            val whom = if (receivable) "to you" else "by you"
            throw Refused(
                if (held.signum() > 0) "only ${held.money()} is owed $whom: forgive at most that!" else "nothing is owed $whom: there is nothing to forgive!",
            )
        }
        val root = rows.accounts.first { it.parentId == null && it.name == if (receivable) "Expenses" else "Income" }
        val category = form.categoryId?.let { id -> rows.accounts.firstOrNull { it.id == id } ?: throw Refused("category not found!") }
        if (category != null && category.parentId != root.id) {
            throw Refused("'${category.name}' is an ${if (receivable) "income" else "expense"} category: it cannot go on a line to ${root.name}!")
        }
        val into = line((category ?: root).id, if (receivable) "debit" else "credit", amount)
        val theirs = line(account(contact, receivable, form.outside), if (receivable) "credit" else "debit", amount)
        write(
            EntryRow(action.id, form.date, contact.name, detail(form.description), created = writing().moment(0)),
            if (receivable) listOf(into, theirs) else listOf(theirs, into),
        )
        dealt(contact.id, action.id, "forgiven", if (receivable) "sent" else "received")
        clear(action.id, cleared)
        evenOut(listOf(contact.id))
    }

    // ---- what was owed before finode -------------------------------------------------------------

    private fun openingLines(contact: ContactRow, receivable: Boolean, outside: Boolean, amount: BigDecimal, openingId: String): List<FormLine> {
        val equity = rows.accounts.first { it.parentId == null && it.name == "Equity" }.id
        val opening = rows.accounts.firstOrNull { it.parentId == equity && it.name == OPENING_BALANCES }
            ?: AccountRow(openingId, OPENING_BALANCES, parentId = equity).also { rows = rows.copy(accounts = rows.accounts + it) }
        val theirs = account(contact, receivable, outside)
        return listOf(
            line(if (receivable) theirs else opening.id, "debit", amount),
            line(if (receivable) opening.id else theirs, "credit", amount),
        )
    }

    private fun open(action: OpenBalance) {
        val contact = active(action.contactId)
        val form = action.opening
        val receivable = form.direction == RECEIVABLE
        val amount = amount(form.amount)
        val lines = openingLines(contact, receivable, form.outside, amount, action.openingId)
        write(EntryRow(action.id, form.date, "Opening balance", detail(form.description), created = writing().moment(0)), lines)
        dealt(contact.id, action.id, "opening", if (receivable) "sent" else "received")
        owe(contact.id, action.id, "opening", form.direction, amount, form.outside)
        evenOut(listOf(contact.id))
    }

    private fun change(action: ChangeOpening) {
        val dealing = rows.dealings.firstOrNull { it.entryId == action.id && it.purpose == "opening" } ?: throw Refused("transfer not found!")
        val entry = rows.entries.first { it.id == action.id }
        val contact = active(dealing.contactId)
        val change = action.change
        val obligation = owedFrom(entry.id).first()
        release(listOf(obligation))
        val paid = settled(obligation)
        val direction = change.direction ?: obligation.direction
        val amount = change.amount?.let(::amount) ?: BigDecimal(obligation.amount)
        if (paid.signum() > 0 && direction != obligation.direction) throw Refused("part of this has been paid back: who owes whom can't change!")
        if (amount < paid) throw Refused("${paid.money()} of this has been paid back: the amount can't go below that!")
        val receivable = direction == RECEIVABLE
        write(
            entry.copy(date = change.date ?: entry.date, comment = if (change.description == null) entry.comment else detail(change.description)),
            openingLines(contact, receivable, obligation.outside, amount, newId()),
        )
        rows = rows.copy(
            obligations = rows.obligations.map { if (it.id == obligation.id) it.copy(direction = direction, amount = amount.money()) else it },
            dealings = rows.dealings.map { if (it.id == dealing.id) it.copy(direction = if (receivable) "sent" else "received") else it },
        )
        evenOut(listOf(contact.id))
    }

    // ---- shared bills and income -----------------------------------------------------------------

    private val places get() = decimalsOf(rows.profile.currency)

    private fun share(entry: EntryRow, form: EntryForm, share: Share, onto: Boolean) {
        val total = amount(form.total ?: throw Refused("amount is required!"))
        if (share.kind == "income") income(entry, form, share, total) else bill(entry, form, share, total, onto)
    }

    private fun checkContacts(share: Share) {
        val known = rows.contacts.mapTo(mutableSetOf()) { it.id }
        if (share.contacts.any { it.contactId !in known }) throw Refused("contact not found!")
    }

    private fun titled(entry: EntryRow, form: EntryForm, otherwise: String) = entry.copy(
        date = form.date, payee = form.payee?.trim()?.ifEmpty { null } ?: otherwise, comment = detail(form.comment), relatedId = form.relatedId,
    )

    /** A bill the person paid: their own share is spent, each of the others owes theirs. */
    private fun bill(entry: EntryRow, form: EntryForm, share: Share, total: BigDecimal, onto: Boolean) {
        val split = split(share, total)
        val paid = form.rows.filter { it.side == "credit" }
        if (paid.isEmpty() || paid.any { it.choice == null }) throw Refused("choose the account you paid from!")
        val mine = split.first().amount
        val spent = form.rows.filter { it.side == "debit" && amount(it.amount).signum() > 0 }
        val expenses = rows.accounts.first { it.parentId == null && it.name == "Expenses" }
        for (id in spent.mapNotNull { it.choice }) {
            val category = rows.accounts.firstOrNull { it.id == id && it.parentId == expenses.id } ?: throw Refused("the category must be one of your expense categories!")
            if (category.closedOn != null) throw Refused("category '${category.name}' is closed: reopen it to use it!")
        }
        val out = paid.map { line(own(it.choice!!), "credit", amount(it.amount), it.postedOn) }
        if (out.distinctBy { it.choice }.size != out.size) throw Refused("an account is listed twice among your payments!")
        val left = paid.fold(ZERO) { sum, row -> sum + BigDecimal(row.amount) }
        if (left.compareTo(total) != 0) {
            throw Refused("the accounts add up to ${left.plain()}, not the bill's ${total.plain()}: say what each one paid!")
        }
        val before = rows.lines.filter { it.entryId == entry.id && it.debit && (it.accountId == expenses.id || rows.accounts.any { a -> a.id == it.accountId && a.parentId == expenses.id }) }
        val parts = when {
            spent.isNotEmpty() -> spent.map { (it.choice ?: expenses.id) to BigDecimal(it.amount) }
            onto && before.isNotEmpty() -> before.map { it.accountId to BigDecimal(it.amount) }
            else -> listOf(expenses.id to BigDecimal.ONE)
        }
        val spending = if (mine.signum() == 0) {
            emptyList()
        } else {
            parts.zip(shared(mine, parts.map { it.second }, places)).filter { it.second.signum() > 0 }.map { (part, amount) -> line(part.first, "debit", amount) }
        }
        val others = split.drop(1)
        val owing = others.filter { it.amount.signum() > 0 }.map { line(account(contact(it.contactId!!), receivable = true, outside = false), "debit", it.amount) }
        val lines = spending + out + owing
        val named = titled(entry, form, "Shared bill")
        write(named, lines, form.tags, form.envelopes ?: if (onto) writing().shrunk(entry.id, lines) else null)
        val splitId = newId()
        rows = rows.copy(
            splits = rows.splits + SplitRow(splitId, entry.id, rows.entries.first { it.id == entry.id }.payee.orEmpty(), form.date, total.money(), share.method ?: "equal"),
            shares = rows.shares + split.mapIndexed { i, one ->
                ShareRow(newId(), splitId, one.contactId, one.contactId == null, one.amount.money(), one.value?.money(), writing().moment(i))
            },
        )
        for (one in others) {
            dealt(one.contactId!!, entry.id, "expense", "sent")
            if (one.amount.signum() > 0) owe(one.contactId, entry.id, "shared_expense", RECEIVABLE, one.amount)
        }
        evenOut(others.map { it.contactId!! })
    }

    /** One person's share of a bill; the owner's comes first and names no one. */
    class Part(val contactId: String?, val amount: BigDecimal, val value: BigDecimal?)

    /** Who bears how much of a bill. */
    fun split(share: Share, total: BigDecimal): List<Part> {
        checkContacts(share)
        if (share.contacts.isEmpty()) throw Refused("choose who shares it!")
        if (tooFine(total, rows.profile.currency)) throw Refused("amounts can have at most $places decimal places!")
        val ids = share.contacts.map { it.contactId }
        if (ids.distinct().size != ids.size) throw Refused("a contact is listed twice!")
        ids.forEach(::active)
        val method = share.method ?: "equal"
        val typed = (listOf(share.selfValue) + share.contacts.map { it.value }).map { it?.toBigDecimalOrNull() }
        val amounts = if (method == "equal") shared(total, typed.map { BigDecimal.ONE }, places) else byValues(method, typed, total)
        return (listOf(null) + ids).mapIndexed { i, id -> Part(id, amounts[i], typed[i].takeIf { method != "equal" }) }
    }

    private fun byValues(method: String, typed: List<BigDecimal?>, total: BigDecimal): List<BigDecimal> {
        val values = typed.map { it ?: throw Refused("every participant needs a value for a split by $method!") }
        if (values.any { it.signum() < 0 }) throw Refused("a share cannot be negative!")
        val sum = values.fold(BigDecimal.ZERO, BigDecimal::add)
        return when (method) {
            "shares" -> if (sum.signum() == 0) throw Refused("at least one participant needs a share above zero!") else shared(total, values, places)
            "percentage" -> if (sum.compareTo(HUNDRED) != 0) throw Refused("the percentages add up to ${sum.toPlainString()}, not 100!") else shared(total, values, places)
            else -> {
                if (values.any { tooFine(it, rows.profile.currency) }) throw Refused("amounts can have at most $places decimal places!")
                if (sum.compareTo(total) != 0) throw Refused("the amounts add up to ${sum.toPlainString()}, not the total ${total.toPlainString()}!")
                values
            }
        }
    }

    /** Income shared with contacts: what is theirs is held for them, what they received is owed by them. */
    private fun income(entry: EntryRow, form: EntryForm, share: Share, total: BigDecimal) {
        noEnvelopes(form, "income shared with contacts")
        val parts = incomeParts(share, total)
        val income = rows.accounts.first { it.parentId == null && it.name == "Income" }
        val lines = buildList {
            if (parts.mine.signum() > 0) add(line(share.categoryId ?: income.id, "credit", parts.mine))
            for ((id, amount) in parts.theirs) add(line(account(contact(id), receivable = false, outside = false), "credit", amount))
            if (parts.landed.signum() > 0) add(line(own(share.accountId!!), "debit", parts.landed))
            for ((id, amount) in parts.received) add(line(account(contact(id), receivable = true, outside = false), "debit", amount))
        }
        write(titled(entry, form, "Shared income"), lines, form.tags)
        for ((id, amount) in parts.theirs) {
            dealt(id, entry.id, "income", "received")
            owe(id, entry.id, "shared_income", PAYABLE, amount)
        }
        for ((id, amount) in parts.received) {
            dealt(id, entry.id, "income", "sent")
            owe(id, entry.id, "shared_income", RECEIVABLE, amount)
        }
        evenOut((parts.theirs + parts.received).map { it.first })
    }

    /** Whose an income is: the owner's part, what belongs to others, what others received of it, and what landed. */
    class IncomeParts(val mine: BigDecimal, val theirs: List<Pair<String, BigDecimal>>, val received: List<Pair<String, BigDecimal>>, val landed: BigDecimal)

    fun incomeParts(share: Share, total: BigDecimal): IncomeParts {
        checkContacts(share)
        fun typed(value: String?) = value?.toBigDecimalOrNull()?.takeIf { it.signum() > 0 }
        val theirs = share.contacts.mapNotNull { one -> typed(one.theirs)?.let { one.contactId to it } }
        val received = share.contacts.mapNotNull { one -> typed(one.received)?.let { one.contactId to it } }
        val landed = total - received.fold(ZERO) { sum, (_, amount) -> sum + amount }
        if (landed.signum() > 0 && share.accountId == null) throw Refused("choose the account it was paid into!")
        if ((listOf(total) + (theirs + received).map { it.second }).any { tooFine(it, rows.profile.currency) }) {
            throw Refused("amounts can have at most $places decimal places!")
        }
        share.categoryId?.let { id ->
            val income = rows.accounts.first { it.parentId == null && it.name == "Income" }
            val category = rows.accounts.firstOrNull { it.id == id && it.parentId == income.id } ?: throw Refused("the category must be one of your income categories!")
            if (category.closedOn != null) throw Refused("category '${category.name}' is closed: reopen it to use it!")
        }
        if (theirs.isEmpty() && received.isEmpty()) throw Refused("name a contact: a part that is theirs, or money they received for you!")
        val held = theirs.map { it.first }
        val got = received.map { it.first }
        if (held.distinct().size != held.size || got.distinct().size != got.size) throw Refused("a contact is listed twice!")
        if (held.any(got::contains)) throw Refused("a contact can't have both a part of this and have received it for you!")
        (held + got).forEach(::active)
        if (landed.signum() > 0) own(share.accountId!!)
        val mine = total - theirs.fold(ZERO) { sum, (_, amount) -> sum + amount }
        if (mine.signum() < 0) throw Refused("their parts add up to more than the total!")
        if (landed.signum() < 0) {
            val sum = total - landed
            throw Refused("the money received adds up to ${sum.plain()}, not the total ${total.plain()}: say where the rest went!")
        }
        return IncomeParts(mine, theirs, received, landed)
    }

    companion object {
        /** What holds the contacts' accounts of a type, made with the first person. */
        fun contactsParent(type: String, typeId: String) = AccountRow(
            newId(),
            "Contacts",
            details = if (type.startsWith("assets")) "What your contacts owe you" else "What you owe your contacts",
            parentId = typeId,
            systemKey = "$type.contacts",
        )

        const val RECEIVABLE = "receivable"
        const val PAYABLE = "payable"
        private const val MOST_NAME = 30
        private const val STEP_NANOS = 50_000L
        private const val SAVED = "this was already saved: check it before saving it again!"
        private const val PAID_BACK = "something was paid back against this: reverse that first!"
        private const val WITH_A_CONTACT = "money moved to or from a contact inside the budget"
        private val HUNDRED = BigDecimal(100)
        private val LENT = setOf("loan", "borrowing")
        private val TYPES = listOf("assets.cash", "liabilities.cards", "assets.investment", "liabilities.loan")
    }
}

/** How many decimals a currency has (backend/finode/currencies.py). */
internal fun decimalsOf(currency: String?): Int = when (currency) {
    in NO_DECIMALS -> 0
    in THREE_DECIMALS -> 3
    else -> 2
}

/** Whether an amount has more decimals than its currency. */
internal fun tooFine(amount: BigDecimal, currency: String?): Boolean = amount.stripTrailingZeros().scale() > decimalsOf(currency)

private val NO_DECIMALS = setOf("BIF", "CLP", "DJF", "GNF", "ISK", "JPY", "KMF", "KRW", "PYG", "RWF", "UGX", "VND", "VUV", "XAF", "XOF", "XPF")
private val THREE_DECIMALS = setOf("BHD", "IQD", "JOD", "KWD", "LYD", "OMR", "TND")

/** [total] in proportion to [weights], adding up to it exactly: what is left over goes a unit at a time to the largest
 * fractions, the earlier first (services/ledger/splits.py). */
internal fun shared(total: BigDecimal, weights: List<BigDecimal>, places: Int): List<BigDecimal> {
    val sum = weights.fold(BigDecimal.ZERO, BigDecimal::add)
    val unit = BigDecimal.ONE.movePointLeft(places)
    val whole = weights.map { (total * it).divideToIntegralValue(sum * unit) * unit }
    val spare = ((total - whole.fold(BigDecimal.ZERO, BigDecimal::add)) / unit).toInt()
    val first = weights.indices.sortedWith(compareByDescending<Int> { total * weights[it] - whole[it] * sum }.thenBy { it }).take(spare).toSet()
    return whole.mapIndexed { i, amount -> (if (i in first) amount + unit else amount).setScale(places) }
}
