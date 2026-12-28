package app.finode.data.books

import app.finode.data.api.AccountCard
import app.finode.data.api.AccountMonth
import app.finode.data.api.AccountView
import app.finode.data.api.AccountsView
import app.finode.data.api.CardBill
import app.finode.data.api.CardCycle
import app.finode.data.api.KindRow
import app.finode.data.api.LinePart
import app.finode.data.api.NetWorthLine
import app.finode.data.api.RegisterRow
import app.finode.data.api.UpcomingRow
import java.math.BigDecimal
import java.time.LocalDate
import java.time.YearMonth
import java.time.format.DateTimeParseException

/** The Accounts page and an account's own page (services/pages/accounts_view.py, AccountService.register_page). */
class AccountPages(private val ledger: Ledger, private val today: LocalDate) {
    private val rows = EntryRows(ledger)
    private val day = today.toString()

    private fun balance(accountId: String) = ledger.balance(accountId, day)

    private fun card(account: AccountRow) = AccountCard(
        id = account.id,
        name = account.name,
        icon = TYPE_ICONS[account.type],
        balance = balance(account.id).toPlainString(),
        owed = account.type?.let(::owes) ?: false,
        closed = account.closedOn != null,
        inBudget = account.type in BUDGET_TYPES,
    )

    fun accounts(): AccountsView {
        val parents = ledger.accounts.values.filter { it.systemKey in TYPE_NAMES }.associateBy { it.systemKey!! }
        val totals = TYPE_NAMES.keys.associateWith { type -> parents[type]?.let { balance(it.id) } ?: ZERO }
        val own = ledger.accounts.values
            .filter { it.type in TYPE_NAMES && it.contactId == null }
            .sortedBy { it.name.lowercase() }
            .groupBy { it.type!! }
        val kinds = ledger.typeOrder.map { type ->
            val accounts = own[type].orEmpty()
            val total = totals.getValue(type)
            val contacts = accounts.fold(total) { left, account -> left - balance(account.id) }
            KindRow(
                type = type,
                name = TYPE_NAMES.getValue(type),
                icon = TYPE_ICONS.getValue(type),
                inBudget = type in BUDGET_TYPES,
                total = total.toPlainString(),
                owed = owes(type),
                contacts = contacts.toPlainString(),
                allClosed = accounts.isNotEmpty() && accounts.all { it.closedOn != null } && contacts.signum() == 0,
                cards = accounts.map(::card),
            )
        }
        val cash = totals.getValue("assets.cash")
        val credit = totals.getValue("liabilities.cards")
        val outside = totals.getValue("assets.investment") - totals.getValue("liabilities.loan")
        return AccountsView(
            netWorth = (cash - credit + outside).toPlainString(),
            netWorthLines = WORTH_ORDER.map {
                NetWorthLine(it, TYPE_NAMES.getValue(it), totals.getValue(it).toPlainString(), owes(it))
            },
            inAccounts = cash.toPlainString(),
            owedOnCards = credit.toPlainString(),
            inBudget = (cash - credit).toPlainString(),
            outsideBudget = outside.toPlainString(),
            kinds = kinds,
            hasClosed = kinds.any { kind -> kind.cards.any { it.closed } },
        )
    }

    /** One entry on an account's page: what it changed there and the balance it left. */
    private class Change(val entry: EntryRow, val amount: BigDecimal, val balance: BigDecimal, val posted: String)

    /** Every entry on the account, oldest first. */
    private fun changes(inside: Set<String>, byDebit: Boolean): List<Change> {
        val byEntry = inside.flatMap(ledger::linesOn).groupBy { it.entry }
        var running = ZERO
        return byEntry.entries
            .sortedWith(compareBy({ it.key.date }, { it.key.created }, { it.key.id }))
            .map { (entry, lines) ->
                val change = lines.fold(ZERO) { sum, l -> if (l.debit == byDebit) sum + l.amount else sum - l.amount }
                running += change
                Change(entry, change, running, lines.maxOf { it.posted }.coerceAtLeast(entry.date))
            }
    }

    /** The names on the other side of an entry, each once. */
    private fun counters(entry: EntryRow, inside: Set<String>): List<String> = ledger.linesOf(entry.id)
        .filter { it.accountId !in inside }
        .map { line ->
            val account = ledger.accounts[line.accountId]
            if (ledger.isCategoryLine(line) && account?.parentId == null) UNCATEGORISED_NAME else account?.name ?: "?"
        }
        .distinct()

    /** Money coming in, as the page marks it: what raises an asset, or lowers what is owed. */
    private fun inflow(root: String, change: BigDecimal) =
        (root == "Assets" && change.signum() > 0) || (root == "Liabilities" && change.signum() < 0)

    private fun registerRow(change: Change, inside: Set<String>, root: String): RegisterRow {
        val entry = change.entry
        val lines = ledger.linesOf(entry.id)
        val counter = counters(entry, inside).joinToString(", ")
        val own = if (inside.size > 1) {
            lines.filter { it.accountId in inside }.mapNotNull { ledger.accounts[it.accountId]?.name }.distinct()
        } else {
            emptyList()
        }
        val into = inflow(root, change.amount)
        val moved = !entry.payee.isNullOrEmpty() && counter.isNotEmpty() && counter != OPENING_BALANCES &&
            lines.none(ledger::isCategoryLine)
        val route = if (moved) listOf((if (into) "From " else "To ") + counter) else emptyList()
        val note = listOfNotNull(entry.comment?.ifEmpty { null })
        return RegisterRow(
            id = entry.id,
            date = entry.date,
            title = entry.payee?.ifEmpty { null } ?: counter.ifEmpty { own.joinToString(", ") },
            sub = (own + route + note).joinToString(" · "),
            amount = change.amount.abs().toPlainString(),
            balance = change.balance.toPlainString(),
            inflow = into,
            outflow = !into,
            icon = rows.icon(lines),
            tint = rows.tint(lines),
        )
    }

    private fun upcomingRow(change: Change, inside: Set<String>): UpcomingRow {
        val entry = change.entry
        val lines = ledger.linesOf(entry.id)
        val counter = counters(entry, inside).joinToString(", ")
        val named = !entry.payee.isNullOrEmpty()
        val sub = listOfNotNull(counter.takeIf { named }, entry.comment).filter { it.isNotEmpty() }.joinToString(" · ")
        return UpcomingRow(
            id = entry.id,
            date = entry.date,
            title = if (named) entry.payee!! else counter,
            line = if (sub.isEmpty()) emptyList() else listOf(LinePart(text = sub)),
            amount = change.amount.abs().toPlainString(),
            kind = "transfer",
            icon = rows.icon(lines),
            tint = rows.tint(lines),
        )
    }

    /** An account's page, or null when there is no such account. A card with its bill days shows the billing cycle the
     * day `cycle` falls in (the open one by default); any other account the month `month` (this one by default). At
     * least [atLeast] of its entries, once more of them were asked for. */
    fun account(accountId: String, offset: Int = 0, cycle: String? = null, month: String? = null, atLeast: Int = 0): AccountView? {
        val account = ledger.accounts[accountId] ?: return null
        val root = ledger.root(accountId)!!
        val opening = accountId == ledger.openingBalances
        val shelf = account.parentId == null || account.systemKey != null || accountId in ledger.children
        // An account a person made, or one of a person's: not a root, a type's parent, a shelf or Opening Balances.
        val ordinary = !shelf && !opening
        val open = account.closedOn == null
        val contact = account.contactId != null
        val inside = ledger.subtree(accountId)
        val changes = changes(inside, ledger.growsByDebit(accountId))

        val onCard = root == "Liabilities" && ordinary && open
        var bill: CardBill? = null
        var shown: CardCycle? = null
        if (onCard) {
            val lines = ledger.linesOn(accountId)
            bill = Cards.bill(account, lines, today)
            shown = Cards.cycle(account, lines, today, cycle?.let(::dayOrNull))
        }
        val byMonth = ordinary && shown == null
        val picked = monthOf(month)
        val span = when {
            shown != null -> shown.start to shown.end
            byMonth -> picked.atDay(1).toString() to picked.atEndOfMonth().toString()
            else -> null
        }

        val (before, ahead) = changes.partition { it.entry.date <= day }
        val dayOf: (Change) -> String = if (byMonth) { c -> c.entry.date } else { c -> c.posted }
        val history = before.asReversed().filter { span == null || dayOf(it) in span.first..span.second }
        val upcoming = if (span == null || span.second >= day) ahead else emptyList()
        val page = wholeDays(history, offset, maxOf(PAGE, atLeast)) { it.entry.date }

        return AccountView(
            id = account.id,
            name = account.name,
            icon = TYPE_ICONS[account.type],
            details = account.details,
            badge = if (opening) "system" else if (!open) "closed" else null,
            closedOn = account.closedOn,
            balance = balance(accountId).toPlainString(),
            balanceAfter = upcoming.lastOrNull()?.balance?.toPlainString(),
            sub = sub(account, root, shelf),
            bill = bill,
            cycle = shown,
            month = if (byMonth) monthView(picked, before, owed = root == "Liabilities") else null,
            total = history.size,
            billSoon = bill != null && BigDecimal(bill.bill).signum() > 0 && bill.daysToDue in 0..Cards.DUE_SOON_DAYS,
            canSetDays = onCard && account.statementDay == null && !contact,
            canEdit = ordinary && !contact,
            postable = !shelf,
            upcoming = upcoming.map { upcomingRow(it, inside) },
            upcomingTotal = upcoming.takeIf { it.isNotEmpty() && it.map { c -> c.amount.signum() > 0 }.distinct().size == 1 }
                ?.fold(ZERO) { sum, c -> sum + c.amount.abs() }?.toPlainString(),
            entries = page.map { registerRow(it, inside, root) },
            hasMore = offset + page.size < history.size,
            nextOffset = offset + page.size,
            nearest = span?.let { (first, last) -> nearestDay(before.map(dayOf), first, last) },
            months = if (byMonth && offset == 0) monthBars(before.map { it.entry.date to it.amount }, today, running = true) else emptyList(),
        )
    }

    private fun monthView(month: YearMonth, before: List<Change>, owed: Boolean): AccountMonth {
        val first = month.atDay(1).toString()
        val last = month.atEndOfMonth().toString()
        val start = before.lastOrNull { it.entry.date < first }?.balance ?: ZERO
        val within = before.filter { it.entry.date in first..last }.map { it.amount }
        val into = within.filter { it.signum() > 0 }.fold(ZERO, BigDecimal::add)
        val out = within.filter { it.signum() < 0 }.fold(ZERO, BigDecimal::subtract)
        val current = month == YearMonth.from(today)
        return AccountMonth(
            month = month.toString(),
            current = current,
            owed = owed,
            opening = start.toPlainString(),
            closing = (start + into - out).toPlainString(),
            moneyIn = into.toPlainString(),
            moneyOut = out.toPlainString(),
            next = if (current) null else month.plusMonths(1).toString(),
        )
    }

    private fun sub(account: AccountRow, root: String, shelf: Boolean): String {
        val owed = root == "Liabilities"
        return TYPE_NAMES[account.type] ?: when {
            !shelf || (account.parentId == null && (root in CATEGORY_ROOTS || account.id !in ledger.children)) -> if (owed) "Other you owe" else "Other"
            else -> if (owed) "money I owe" else "money I own"
        }
    }

    private fun monthOf(month: String?): YearMonth = pickedMonth(month, today)

    companion object {
        const val PAGE = 30
        private val WORTH_ORDER = listOf("assets.cash", "assets.investment", "liabilities.cards", "liabilities.loan")
    }
}

/** The month asked for ("YYYY-MM"), never one still to come; this month for none. */
internal fun pickedMonth(month: String?, today: LocalDate): YearMonth {
    val now = YearMonth.from(today)
    return minOf(monthOrNull(month) ?: now, now)
}

internal fun monthOrNull(month: String?): YearMonth? = try {
    month?.takeIf { it.isNotEmpty() }?.let(YearMonth::parse)
} catch (_: DateTimeParseException) {
    null
}

internal fun dayOrNull(day: String): LocalDate? = try {
    LocalDate.parse(day)
} catch (_: DateTimeParseException) {
    null
}

/** `size` items from `offset`, then on to the end of the last one's day: a day is never split between two pages. */
internal fun <T> wholeDays(items: List<T>, offset: Int, size: Int, dayOf: (T) -> String): List<T> {
    var end = minOf(offset + size, items.size)
    if (offset >= end) return emptyList()
    while (end < items.size && dayOf(items[end]) == dayOf(items[end - 1])) end++
    return items.subList(offset, end)
}
