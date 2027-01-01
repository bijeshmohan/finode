package app.finode.data.books

import app.finode.data.api.EntryRow as FormLine
import app.finode.data.api.NewAccount
import app.finode.entry.TagRules
import java.math.BigDecimal
import java.time.Instant

/** What the person does to their accounts, categories, envelopes and tags themselves, as [Changing] does it to entries
 * (services/ledger/account.py, services/ledger/category.py, services/budget/envelope.py). */
internal class Keeping(private val rows: Rows, private val now: Instant, private val today: String) {
    private val accounts = rows.accounts.associateBy { it.id }

    fun make(action: OnBooks): Rows = when (action) {
        is AddAccount -> add(action)
        is ChangeAccount -> change(action)
        is CloseAccount -> close(mine(action.id), action.date)
        is ReopenAccount -> put(mine(action.id).copy(closedOn = null))
        is DeleteAccount -> delete(mine(action.id))
        is AddCategory -> {
            val root = if (action.category.kind == "income") "Income" else "Expenses"
            val name = cleanName(action.category.name)
            checkCategory(name, root)
            put(AccountRow(action.id, name, parentId = root(root), icon = action.category.icon, tint = action.category.tint))
        }
        is ChangeCategory -> change(action)
        is RemoveCategory -> category(action.id).let { found ->
            when {
                rows.lines.none { it.accountId == found.id } -> rows.copy(accounts = rows.accounts - found)
                found.closedOn == null -> put(found.copy(closedOn = action.date))
                else -> rows
            }
        }
        is ReopenCategory -> put(category(action.id).copy(closedOn = null))
        is AddEnvelope -> {
            val name = cleanName(action.envelope.name)
            checkEnvelope(name)
            put(EnvelopeRow(action.id, name, details = note(action.envelope.details)))
        }
        is ChangeEnvelope -> {
            val found = envelope(action.id)
            val name = action.change.name?.let(::cleanName) ?: found.name
            if (name != found.name) checkEnvelope(name, found.id)
            put(found.copy(name = name, details = note(action.change.details) ?: found.details))
        }
        is RemoveEnvelope -> remove(envelope(action.id), action)
        is MergeEnvelope -> merge(envelope(action.id), envelope(action.into))
        is RenameTag -> rename(action)
        is DeleteTag -> {
            val tag = tag(action.tag)
            rows.copy(tags = rows.tags - tag, entryTags = rows.entryTags.filterNot { it.tagId == tag.id })
        }
        is ChangeSettings -> rows.copy(profile = rows.profile.with(action.change))
    }

    private fun put(account: AccountRow) = rows.copy(accounts = rows.accounts.filterNot { it.id == account.id } + account)
    private fun put(envelope: EnvelopeRow) = rows.copy(envelopes = rows.envelopes.filterNot { it.id == envelope.id } + envelope)

    /** A note as it is kept; one line of the form, checked for its length only. */
    private fun note(text: String?): String? = text?.also {
        if (it.codePointCount(0, it.length) > MOST_NOTE) throw Refused("a note can have at most $MOST_NOTE letters!")
    }

    // ---- accounts --------------------------------------------------------------------------------

    private fun rootOf(account: AccountRow): AccountRow = generateSequence(account) { it.parentId?.let(accounts::get) }.last()
    private fun root(name: String) = rows.accounts.first { it.parentId == null && it.name == name }.id

    /** An account the person added. finode's own and contacts' are changed nowhere here. */
    private fun mine(id: String): AccountRow {
        val account = accounts[id] ?: throw Refused("account not found!")
        if (account.contactId != null) throw Refused("'${account.name}' belongs to a contact and can't be changed here: change the contact!")
        if (account.type == null || account.systemKey != null) throw Refused("'${account.name}' is finode's own account!")
        return account
    }

    private fun add(action: AddAccount): Rows {
        val new: NewAccount = action.account
        val parent = rows.accounts.firstOrNull { it.systemKey == new.type } ?: throw Refused("choose the account's type!")
        val account = AccountRow(
            action.id, cleanName(new.name), note(new.details), parent.id, new.type, statementDay = new.statementDay, dueDay = new.dueDay,
        )
        checkName(account)
        checkDays(account)
        val held = new.balance.toBigDecimalOrNull() ?: throw Refused("the balance must be an amount!")
        return post(put(account), account, held, Entry(action.entryId, action.date, "Opening balance", "Initial account balance"), action.openingId)
    }

    private fun change(action: ChangeAccount): Rows {
        val before = mine(action.id)
        val change = action.change
        val account = before.copy(
            name = change.name?.let(::cleanName) ?: before.name,
            details = note(change.details) ?: before.details,
            statementDay = change.statementDay ?: before.statementDay,
            dueDay = change.dueDay ?: before.dueDay,
            billRounding = change.billRounding ?: before.billRounding,
        )
        if (change.name != null) checkName(account)
        if (change.statementDay != null || change.dueDay != null) checkDays(account)
        val changed = put(account)
        if (change.balance == null) return changed
        if (account.closedOn != null) throw Refused("'${account.name}' is closed: reopen it to change its balance!")
        val held = change.balance.toBigDecimalOrNull() ?: throw Refused("the balance must be an amount!")
        val entry = Entry(action.entryId, action.date, "Balance adjustment", "Result of direct account balance update")
        return post(changed, account, held - balance(account, action.date), entry, action.openingId)
    }

    /** Two accounts under one root may not read the same; contacts' stand apart. */
    private fun checkName(account: AccountRow) {
        if (account.name.lowercase() == "contacts") throw Refused("'Contacts' is where finode keeps your contacts' accounts: pick another name!")
        val root = rootOf(account).name
        val other = rows.accounts.firstOrNull {
            it.id != account.id && it.parentId != null && it.systemKey == null && it.contactId == null &&
                it.name.lowercase() == account.name.lowercase() && rootOf(it).name == root
        }
        if (other != null) throw Refused("$root already has an account called '${other.name}'!")
    }

    private fun checkDays(account: AccountRow) {
        if ((account.statementDay == null) != (account.dueDay == null)) throw Refused("give both the statement day and the due day, or neither!")
        if (account.statementDay != null && account.type != "liabilities.cards") throw Refused("statement and due days belong to a Credit account!")
    }

    /** What the account holds, or for a card or a loan what is owed on it, on a day. */
    private fun balance(account: AccountRow, day: String): BigDecimal {
        val dates = rows.entries.associate { it.id to it.date }
        val held = rows.lines.filter { it.accountId == account.id && (dates[it.entryId] ?: LAST_DAY) <= day }
            .fold(ZERO) { sum, line -> if (line.debit) sum + BigDecimal(line.amount) else sum - BigDecimal(line.amount) }
        return if (owes(account.type!!)) ZERO - held else held
    }

    private class Entry(val id: String, val date: String, val payee: String, val comment: String)

    /** Records what an account holds more ([amount] above zero) or less than the books say, against Opening Balances. */
    private fun post(on: Rows, account: AccountRow, amount: BigDecimal, entry: Entry, openingId: String): Rows {
        if (amount.signum() == 0) return on
        val opening = on.accounts.firstOrNull { it.name == OPENING_BALANCES && it.parentId == root("Equity") }
            ?: AccountRow(openingId, OPENING_BALANCES, parentId = root("Equity"))
        val books = if (opening in on.accounts) on else on.copy(accounts = on.accounts + opening)
        val debit = (amount.signum() > 0) != owes(account.type!!)
        fun side(debit: Boolean) = if (debit) "debit" else "credit"
        val lines = listOf(account.id to debit, opening.id to !debit).map { (id, on) -> FormLine(id, side(on), amount.abs().toPlainString()) }
        val row = EntryRow(entry.id, entry.date, entry.payee, entry.comment, created = "")
        return Changing(books, now, today).own(row, lines)
    }

    private fun close(account: AccountRow, day: String): Rows {
        for (until in listOf(day, LAST_DAY)) {
            val held = balance(account, until)
            if (held.signum() != 0) throw Refused("'${account.name}' still holds ${held.plain(2)}: move or spend it first, then close it!")
        }
        return if (account.closedOn == null) put(account.copy(closedOn = day)) else rows
    }

    private fun delete(account: AccountRow): Rows {
        if (rows.lines.any { it.accountId == account.id }) throw Refused("'${account.name}' has entries, so it can't be deleted: close it instead!")
        return rows.copy(accounts = rows.accounts - account)
    }

    // ---- categories ------------------------------------------------------------------------------

    private fun category(id: String): AccountRow {
        val found = accounts[id]?.takeIf { rootOf(it).name in CATEGORY_ROOTS } ?: throw Refused("category not found!")
        if (found.parentId == null) throw Refused("the built-in Uncategorised stays as it is")
        return found
    }

    private fun change(action: ChangeCategory): Rows {
        val before = category(action.id)
        val change = action.change
        val name = change.name?.let(::cleanName) ?: before.name
        if (name != before.name) checkCategory(name, rootOf(before).name, before.id)
        return put(before.copy(name = name, icon = change.icon ?: before.icon, tint = if (action.ownTint) null else change.tint ?: before.tint))
    }

    private fun checkCategory(name: String, root: String, but: String? = null) {
        val parent = root(root)
        val other = rows.accounts.firstOrNull { it.parentId == parent && it.id != but && it.name.lowercase() == name.lowercase() }
        if (other != null) throw Refused("you already have a category called '${other.name}'!")
    }

    // ---- envelopes -------------------------------------------------------------------------------

    private fun envelope(id: String) = rows.envelopes.firstOrNull { it.id == id && it.systemKey == null } ?: throw Refused("envelope not found!")

    private fun checkEnvelope(name: String, but: String? = null) {
        val same = rows.envelopes.filter { it.id != but && it.name.lowercase() == name.lowercase() }
        // Inflow and Outflow are never shown, so their names are free.
        same.firstOrNull { it.systemKey in setOf("unallocated", "credit") }?.let { throw Refused("'${it.name}' is finode's own envelope: choose another name!") }
        same.firstOrNull { it.systemKey == null }?.let { throw Refused("you already have an envelope called '${it.name}'!") }
    }

    private fun remove(envelope: EnvelopeRow, action: RemoveEnvelope): Rows {
        val legs = rows.legs.filter { it.envelopeId == envelope.id }
        if (legs.isEmpty()) return rows.copy(envelopes = rows.envelopes - envelope)
        if (envelope.closedOn != null) return rows
        val days = rows.moves.associate { it.id to it.date }
        val held = legs.filter { (days[it.moveId] ?: LAST_DAY) <= action.date }.fold(ZERO) { sum, leg -> sum + BigDecimal(leg.amount) }
        val closed = put(envelope.copy(closedOn = action.date))
        if (held.signum() <= 0) return closed
        val move = MoveRow(action.moveId, null, action.date, "Closed", Changing(rows, now, today).moment(0))
        val back = rows.envelopes.first { it.systemKey == "unallocated" }.id
        val moved = listOf(envelope.id to held.negate(), back to held).map { (id, sum) -> LegRow(newId(), move.id, id, sum.money()) }
        return closed.copy(moves = rows.moves + move, legs = rows.legs + moved)
    }

    /** Every leg of one envelope becomes the other's; where a move has both they are added up, and a move between the two
     * says nothing any more and goes. */
    private fun merge(from: EnvelopeRow, into: EnvelopeRow): Rows {
        if (from.id == into.id) throw Refused("an envelope cannot be merged into itself!")
        if (into.closedOn != null) throw Refused("'${into.name}' is closed: reopen it first!")
        val touched = rows.legs.filter { it.envelopeId == from.id }.mapTo(mutableSetOf()) { it.moveId }
        val (here, others) = rows.legs.partition { it.moveId in touched && (it.envelopeId == from.id || it.envelopeId == into.id) }
        val joined = here.groupBy { it.moveId }.values.mapNotNull { legs ->
            val sum = legs.fold(ZERO) { sum, leg -> sum + BigDecimal(leg.amount) }
            val kept = legs.firstOrNull { it.envelopeId == into.id } ?: legs.first()
            if (sum.signum() == 0) null else kept.copy(envelopeId = into.id, amount = sum.money())
        }
        val legs = others + joined
        val left = legs.mapTo(mutableSetOf()) { it.moveId }
        return rows.copy(
            envelopes = rows.envelopes - from,
            moves = rows.moves.filterNot { it.id in touched && it.id !in left },
            legs = legs,
        )
    }

    // ---- tags ------------------------------------------------------------------------------------

    private fun tag(name: String) = TagRules.clean(name).let { wanted -> rows.tags.firstOrNull { it.name == wanted } ?: throw Refused("no tag is called '$wanted'!") }

    private fun rename(action: RenameTag): Rows {
        if (!TagRules.isTag(action.name)) {
            throw Refused(
                "'${action.name.trim()}' cannot be a tag: a tag starts with a letter, has only letters, digits and single hyphens, " +
                    "does not end with a hyphen and is up to ${TagRules.MAX_LENGTH} long!",
            )
        }
        val name = TagRules.clean(action.name)
        if (name == TagRules.clean(action.tag)) throw Refused("that is already the tag's name!")
        val tag = tag(action.tag)
        val other = rows.tags.firstOrNull { it.name == name } ?: return rows.copy(tags = rows.tags - tag + tag.copy(name = name))
        // The name of another tag: the two become one, once on an entry that had both.
        val on = rows.entryTags.map { if (it.tagId == tag.id) it.copy(tagId = other.id) else it }.distinct()
        return rows.copy(tags = rows.tags - tag, entryTags = on)
    }

    companion object {
        private const val MOST_NAME = 40
        private const val MOST_NOTE = 200
        private const val LAST_DAY = "2999-12-31"
        private val UNSEEN = setOf(
            Character.FORMAT, Character.SPACE_SEPARATOR, Character.LINE_SEPARATOR, Character.PARAGRAPH_SEPARATOR,
        ).map { it.toInt() }

        /** A name as it is kept (schemas/account.py clean_name). */
        fun cleanName(typed: String, most: Int = MOST_NAME): String {
            val name = typed.trim()
            val kinds = name.codePoints().toArray().map(Character::getType)
            if (kinds.all { it in UNSEEN }) throw Refused("name must not be empty!")
            if (Character.CONTROL.toInt() in kinds) throw Refused("name must be on one line, without control characters!")
            if (':' in name) throw Refused("name must not contain ':'!")
            if (kinds.size > most) throw Refused("a name can have at most $most letters!")
            return name
        }
    }
}
