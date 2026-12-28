package app.finode.ui.accounts

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.finode.data.api.AccountUpdate
import app.finode.data.api.AccountView
import app.finode.data.api.Api
import app.finode.data.api.ApiError
import app.finode.data.api.CardBill
import app.finode.data.api.SavedFirst
import app.finode.data.books.AccountPages
import app.finode.money.Sign
import app.finode.money.formatMoney
import app.finode.money.monthLabel
import app.finode.money.shortDate
import app.finode.money.signOf
import app.finode.money.signOfKind
import app.finode.money.signedMoney
import app.finode.money.withCurrency
import app.finode.ui.components.ActionButton
import app.finode.ui.components.ActionButtons
import app.finode.ui.components.Books
import app.finode.ui.components.CardBars
import app.finode.ui.components.CycleChip
import app.finode.ui.components.Done
import app.finode.ui.components.EmptyAction
import app.finode.ui.components.EmptyPage
import app.finode.ui.components.FigureFont
import app.finode.ui.components.GroupButton
import app.finode.ui.components.HeroCard
import app.finode.ui.components.HeroFigure
import app.finode.ui.components.ListPiece
import app.finode.ui.components.ListRow
import app.finode.ui.components.Loaded
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.MonthChip
import app.finode.ui.components.Open
import app.finode.ui.components.PageList
import app.finode.ui.components.RegisterRowView
import app.finode.ui.components.SectionHeading
import app.finode.ui.components.billBarsOf
import app.finode.ui.components.byDay
import app.finode.ui.components.cycleLabel
import app.finode.ui.components.cycleOf
import app.finode.ui.components.earlyRow
import app.finode.ui.components.emptyPage
import app.finode.ui.components.emptyPeriod
import app.finode.ui.components.lineText
import app.finode.ui.components.loadsMore
import app.finode.ui.components.monthBarsOf
import app.finode.ui.components.owedSign
import app.finode.ui.components.periodLine
import app.finode.ui.components.quietCycle
import app.finode.ui.components.quietMonth
import app.finode.ui.components.rememberSaving
import kotlinx.coroutines.currentCoroutineContext

/**
 * An account's page, as on the web: a card shows one billing cycle at a time (what was spent, the statement, the bill
 * and Pay bill), any other account one month at a time (balance, money in and out), chosen in the top bar and said under
 * the title as on a tag's list (the owner's choice, 2026-12-25); then what is dated ahead and the entries with the
 * running balance. Edit, Close or Reopen and Delete are in the bar.
 */
@Composable
fun AccountScreen(api: Api, books: Books, id: String, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit, done: Done) {
    var cycle by rememberSaveable(id) { mutableStateOf<String?>(null) }
    var month by rememberSaveable(id) { mutableStateOf<String?>(null) }
    // How many entries scrolling has come to. The whole list is read again with every change to the books, never added
    // to: a part kept from before would list deleted entries, and others twice (2026-12-24).
    var shown by rememberSaveable(id, cycle, month) { mutableIntStateOf(0) }
    // Which months the bars show.
    val bars = rememberLazyListState()
    var moreFailed by remember(id, cycle, month) { mutableStateOf(false) }
    var attempt by remember { mutableIntStateOf(0) }
    var editing by remember { mutableStateOf(false) }
    var asking by remember { mutableStateOf(false) }
    var menu by remember { mutableStateOf(false) }
    val saving = rememberSaving()
    // The page with as many entries as were scrolled to; says when the server could not give the rest.
    suspend fun read(): AccountView = try {
        api.account(id, shown, cycle = cycle, month = month).also { moreFailed = false }
    } catch (e: ApiError) {
        if (currentCoroutineContext()[SavedFirst] == null) moreFailed = shown > 0
        throw e
    }
    Loaded(id, changes, cycle, month, shown, attempt, load = { read() }, modifier = modifier, gone = "account" to onBack) { v: AccountView ->
        val t = LocalTokens.current
        fun money(value: String) = withCurrency(formatMoney(value, books.grouping), books.currency)
        val closed = v.badge == "closed"
        val early = if (v.hasMore) earlyRow(v.entries)?.id else null
        val more = { shown = v.nextOffset + AccountPages.PAGE }
        val thisMonth = books.today.substring(0, 7)
        val said = if (closed) "closed" else null
        // The month or the cycle shown and how much is in it; what kind of account it is where there is neither.
        val period = v.cycle?.let { cycleLabel(it.start, it.end, it.current, books.today) } ?: v.month?.let { monthLabel(it.month, thisMonth) }
        // Never had an entry: no month to choose and no ₹0 card, only what will show here (2026-12-27).
        val unused = period != null && v.entries.isEmpty() && v.nearest == null && v.upcoming.isEmpty()
        val sub = if (unused) {
            said.orEmpty()
        } else if (period != null) {
            periodLine(period, v.total, "transaction", "transactions", said)
        } else {
            listOfNotNull(v.sub.ifEmpty { null }, said).joinToString(" · ")
        }
        PageList(
            modifier,
            v.name,
            sub = sub.ifEmpty { null },
            onBack = onBack,
            actions = {
                if (!unused) v.cycle?.let { c -> CycleChip(c, books.today, ::money) { cycle = it } }
                if (!unused) v.month?.let { m -> MonthChip(m.month, thisMonth, max = thisMonth) { month = it.takeIf { picked -> picked != thisMonth } } }
                // One "…" (the owner's choice, 2026-12-10), as on the web and iOS.
                if (v.canEdit) {
                    Box {
                        ActionButton("more", "More") { menu = true }
                        DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                            DropdownMenuItem(text = { Text("Edit") }, onClick = { menu = false; editing = true })
                            DropdownMenuItem(
                                text = { Text(if (closed) "Reopen" else "Close") },
                                onClick = {
                                    menu = false
                                    saving.run {
                                        api.accountAction(v.id, if (closed) "reopen" else "close")
                                        done(if (closed) "Reopened" else "Closed")
                                    }
                                },
                            )
                            DropdownMenuItem(text = { Text("Delete", color = t.danger) }, onClick = { menu = false; asking = true })
                        }
                    }
                }
            },
        ) {
            saving.problem?.let { item { Text(it, color = t.danger, modifier = Modifier.padding(horizontal = 16.dp)) } }
            if (!unused) item {
                Box(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        val c = v.cycle
                        val m = v.month
                        when {
                            c != null -> {
                                if (c.current) {
                                    Text("Spent", color = t.muted, style = MaterialTheme.typography.bodyLarge)
                                    HeroFigure(money(c.spent))
                                    val owed = v.bill?.owedTotal
                                    Text(
                                        "Statement on ${shortDate(c.end, books.today)}" + (owed?.let { " · ${money(it)} owed in all" } ?: ""),
                                        color = t.muted,
                                        style = MaterialTheme.typography.bodyMedium,
                                    )
                                    v.bill?.let { bill -> if (signOf(bill.bill) != Sign.NONE) LastBill(bill, books, v.billSoon) { open("add/pay=${v.id}&amount=${bill.bill}") } }
                                } else {
                                    Text("Statement", color = t.muted, style = MaterialTheme.typography.bodyLarge)
                                    HeroFigure(money(c.statementBalance ?: "0"))
                                    Text(
                                        "Statement of ${shortDate(c.end, books.today)} · spent ${money(c.spent)}, paid ${money(c.paid)}",
                                        color = t.muted,
                                        style = MaterialTheme.typography.bodyMedium,
                                    )
                                    val bill = v.bill
                                    if (c.latestStatement && bill != null) {
                                        Line("Paid since", money(bill.paidSince))
                                        if (signOf(bill.roundedBy) != Sign.NONE) Line("Rounded", money(bill.roundedBy))
                                        Line("Left to pay", money(bill.bill))
                                        if (signOf(bill.bill) != Sign.NONE) {
                                            Text("Due ${shortDate(bill.dueDate, books.today)}", color = if (bill.daysToDue < 0) t.negative else t.muted, style = MaterialTheme.typography.bodyMedium)
                                            ActionButtons(listOf(GroupButton("Pay bill", primary = true) { open("add/pay=${v.id}&amount=${bill.bill}") }))
                                        }
                                    } else {
                                        c.dueDate?.let { Text("Was due ${shortDate(it, books.today)}", color = t.muted, style = MaterialTheme.typography.bodyMedium) }
                                    }
                                }
                            }
                            m != null -> {
                                Text("Balance", color = t.muted, style = MaterialTheme.typography.bodyLarge)
                                HeroFigure(signedMoney(m.closing, books.grouping, books.currency, owedSign(m.closing, m.owed)))
                                Text(
                                    (if (m.current) "Today" else "At the month's end") + " · started at " +
                                        signedMoney(m.opening, books.grouping, books.currency, owedSign(m.opening, m.owed)),
                                    color = t.muted,
                                    style = MaterialTheme.typography.bodyMedium,
                                )
                                if (m.owed) {
                                    Line("Added", money(m.moneyIn))
                                    Line("Repaid", money(m.moneyOut))
                                } else {
                                    // Green and "+" only for money that came in.
                                    val came = signOf(m.moneyIn) != Sign.NONE
                                    Line("Money in", (if (came) "+" else "") + money(m.moneyIn), if (came) t.positive else t.text)
                                    Line("Money out", money(m.moneyOut))
                                }
                                if (m.current) v.bill?.let { bill -> if (signOf(bill.bill) != Sign.NONE) LastBill(bill, books, v.billSoon) { open("add/pay=${v.id}&amount=${bill.bill}") } }
                            }
                            else -> {
                                Text("Balance today", color = t.muted, style = MaterialTheme.typography.bodyLarge)
                                HeroFigure(signedMoney(v.balance, books.grouping, books.currency, signOf(v.balance)))
                                v.bill?.let { bill -> if (signOf(bill.bill) != Sign.NONE) LastBill(bill, books, v.billSoon) { open("add/pay=${v.id}&amount=${bill.bill}") } }
                            }
                        }
                        if (v.canSetDays) {
                            TextButton(onClick = { editing = true }) { Text("Add the bill days") }
                        }
                        if (c != null) {
                            CardBars(billBarsOf(c.cycles), c.end, books, bars) { end -> cycle = end.takeIf { c.cycles.none { it.current && it.end == end } } }
                        } else if (m != null) {
                            CardBars(monthBarsOf(v.months), m.month, books, bars, owed = m.owed) { month = it.takeIf { picked -> picked != thisMonth } }
                        }
                    }
                }
            }
            // Under the card, so that the card starts right under the title on every page.
            v.details?.let { item { Text(it, color = t.muted, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.padding(start = 16.dp, end = 16.dp, top = 12.dp)) } }
            if (v.upcoming.isNotEmpty()) {
                item {
                    SectionHeading("Coming up", Modifier.padding(horizontal = 16.dp)) {
                        v.upcomingTotal?.let { Text(money(it), color = t.muted, style = MaterialTheme.typography.bodyMedium) }
                    }
                }
                itemsIndexed(v.upcoming, key = { _, x -> "u-" + x.id }) { i, u ->
                    ListPiece(i, v.upcoming.size) {
                        ListRow(
                            icon = u.icon.ifEmpty { null },
                            title = u.title,
                            line = shortDate(u.date, books.today) + " · " + lineText(u.line),
                            figure = signedMoney(u.amount, books.grouping, books.currency, signOfKind(u.kind)),
                            onClick = { open("entry/${u.id}") },
                            tint = u.tint,
                            bare = true,
                        )
                    }
                }
            }
            if (v.entries.isEmpty()) {
                val near = v.nearest
                val c = v.cycle
                val m = v.month
                when {
                    near != null && c != null -> emptyPeriod(quietCycle(c, near, books.today)) { cycle = cycleOf(near, c)?.takeIf { !it.current }?.end }
                    near != null && m != null -> emptyPeriod(quietMonth(m.month, near, books.today)) {
                        month = near.substring(0, 7).takeIf { it != thisMonth }
                    }
                    period != null -> emptyPage(alone = unused && v.details == null) {
                        EmptyPage(
                            v.icon ?: "list",
                            "No transactions yet",
                            "Money in and out of ${v.name} shows here, with the balance after each transaction.",
                            if (v.canEdit && !closed) EmptyAction("Record a transaction") { open("add/account=${v.id}") } else null,
                        )
                    }
                    else -> item { Text("No transactions yet.", color = t.muted, modifier = Modifier.padding(16.dp)) }
                }
            }
            byDay(v.entries, books, date = { it.date }, key = { it.id }) { r ->
                if (r.id == early) LaunchedEffect(early) { more() }
                RegisterRowView(r, books, open, showBalance = true)
            }
            if (v.hasMore) loadsMore(v.entries.size, moreFailed, retry = { attempt++ }, more = more)
        }
        if (asking) {
            AlertDialog(
                onDismissRequest = { asking = false },
                title = { Text("Delete ${v.name}?") },
                text = { Text("It goes for good. An account with entries can't be deleted: close it instead.") },
                confirmButton = {
                    TextButton(onClick = {
                        asking = false
                        saving.run {
                            api.deleteAccount(v.id)
                            onBack()
                            done("Account deleted")
                        }
                    }) { Text("Delete", color = t.danger) }
                },
                dismissButton = { TextButton(onClick = { asking = false }) { Text("Cancel") } },
            )
        }
    }
    if (editing) AccountSheet(api, { editing = false }, done, accountId = id)
}

/** The latest bill while some of it is left to pay: what, when, and Pay bill. */
@Composable
private fun LastBill(bill: CardBill, books: Books, soon: Boolean, pay: () -> Unit) {
    val t = LocalTokens.current
    Column(Modifier.padding(top = 8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        Line("Last bill", withCurrency(formatMoney(bill.bill, books.grouping), books.currency))
        Text(
            if (bill.daysToDue < 0) "Overdue since ${shortDate(bill.dueDate, books.today)}" else "Due ${shortDate(bill.dueDate, books.today)}",
            color = if (bill.daysToDue < 0) t.negative else if (soon) t.danger else t.muted,
            style = MaterialTheme.typography.bodyMedium,
        )
        ActionButtons(listOf(GroupButton("Pay bill", primary = true, onClick = pay)))
    }
}

@Composable
private fun Line(label: String, value: String, color: androidx.compose.ui.graphics.Color = LocalTokens.current.text) {
    val t = LocalTokens.current
    Row(Modifier.fillMaxWidth().padding(top = 2.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(label, color = t.muted, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
        Text(value, color = color, fontFamily = FigureFont, style = MaterialTheme.typography.bodyLarge)
    }
}
