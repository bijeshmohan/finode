package app.finode.ui.accounts

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Button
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
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.semantics.contentDescription
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.unit.dp
import app.finode.data.api.AccountMonth
import app.finode.data.api.AccountUpdate
import app.finode.data.api.AccountView
import app.finode.data.api.Api
import app.finode.data.api.ApiError
import app.finode.data.api.CardBill
import app.finode.data.api.SavedFirst
import app.finode.data.books.AccountPages
import app.finode.money.Sign
import app.finode.money.balanceSign
import app.finode.money.formatMoney
import app.finode.money.monthLabel
import app.finode.money.shortDate
import app.finode.money.signOf
import app.finode.money.signOfKind
import app.finode.money.signedMoney
import app.finode.money.withCurrency
import app.finode.ui.components.ActionButton
import app.finode.ui.components.Books
import app.finode.ui.components.Done
import app.finode.ui.components.EmptyAction
import app.finode.ui.components.EmptyPage
import app.finode.ui.components.Fact
import app.finode.ui.components.FactLine
import app.finode.ui.components.HeroBars
import app.finode.ui.components.ListPiece
import app.finode.ui.components.ListRow
import app.finode.ui.components.Loaded
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.Open
import app.finode.ui.components.PageHero
import app.finode.ui.components.PageList
import app.finode.ui.components.RegisterRowView
import app.finode.ui.components.SectionHeading
import app.finode.ui.components.asOf
import app.finode.ui.components.billBarsOf
import app.finode.ui.components.byDay
import app.finode.ui.components.cycleLabel
import app.finode.ui.components.cycleOf
import app.finode.ui.components.earlyRow
import app.finode.ui.components.emptyPage
import app.finode.ui.components.emptyPeriod
import app.finode.ui.components.figureColorOf
import app.finode.ui.components.lineText
import app.finode.ui.components.loadsMore
import app.finode.ui.components.monthBarsOf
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
                val c = v.cycle
                val m = v.month
                val pay = { amount: String -> open("add/pay=${v.id}&amount=$amount") }
                val (figure, says) = when {
                    c != null -> if (c.current) money(c.spent) to "Spent so far" else money(c.statementBalance ?: "0") to "Statement"
                    m != null -> signedMoney(m.closing, books.grouping, books.currency, balanceSign(m.closing, m.owed)) to "Balance"
                    else -> signedMoney(v.balance, books.grouping, books.currency, balanceSign(v.balance)) to "Balance today"
                }
                PageHero(figure, says) {
                    val bill = v.bill
                    val unpaid = bill?.takeIf { signOf(it.bill) != Sign.NONE }
                    if (c != null && !c.current) {
                        FactLine(listOf(Fact(null, "Statement"), Fact(money(c.spent), "spent"), Fact(money(c.paid), "paid")))
                        if (c.latestStatement && bill != null) {
                            FactLine(
                                listOfNotNull(
                                    Fact(money(bill.paidSince), "paid since"),
                                    if (signOf(bill.roundedBy) != Sign.NONE) Fact(money(bill.roundedBy), "rounded") else null,
                                    if (unpaid == null) Fact(null, "nothing left to pay") else null,
                                ),
                            )
                            unpaid?.let { PayLine(it, books, "left to pay,", if (it.daysToDue < 0) t.negative else t.muted, pay) }
                        } else {
                            c.dueDate?.let { FactLine(listOf(Fact(null, "Was due ${shortDate(it, books.today)}"))) }
                        }
                    } else {
                        FactLine(
                            when {
                                c != null -> listOfNotNull(Fact(null, "Spent so far"), bill?.let { Fact(money(it.owedTotal), "in all") })
                                m != null -> monthFacts(m, books, t.positive)
                                else -> listOf(Fact(null, "Balance today"))
                            },
                        )
                        if (m == null || m.current) {
                            unpaid?.let { PayLine(it, books, "bill", if (it.daysToDue < 0) t.negative else if (v.billSoon) t.danger else t.muted, pay) }
                        }
                    }
                    if (v.canSetDays) {
                        TextButton(onClick = { editing = true }) { Text("Add the bill days") }
                    }
                    if (c != null) {
                        HeroBars(billBarsOf(c.cycles), c.end, books, bars) { end -> cycle = end.takeIf { c.cycles.none { it.current && it.end == end } } }
                    } else if (m != null) {
                        HeroBars(monthBarsOf(v.months, m.month), m.month, books, bars, owed = m.owed) { month = it.takeIf { picked -> picked != thisMonth } }
                    }
                }
            }
            // Under the bars, so that the balance starts right under the title on every page.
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
                            figureColor = figureColorOf(u.kind),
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

/** What went in and out of it in the month. */
private fun monthFacts(m: AccountMonth, books: Books, green: Color): List<Fact> {
    fun money(value: String) = withCurrency(formatMoney(value, books.grouping), books.currency)
    // Green only for money that came in; the word beside it says so, with no "+".
    val came = !m.owed && signOf(m.moneyIn) != Sign.NONE
    return asOf(m.month, m.current, books.today) + listOf(
        Fact(money(m.moneyIn), if (m.owed) "added" else "in", ink = if (came) green else null),
        Fact(money(m.moneyOut), if (m.owed) "repaid" else "out"),
    )
}

/** What is left of a bill and when it is due, with Pay beside it. */
@Composable
private fun PayLine(bill: CardBill, books: Books, words: String, quiet: Color, pay: (String) -> Unit) {
    val due = (if (bill.daysToDue < 0) "overdue since " else "due ") + shortDate(bill.dueDate, books.today)
    Row(
        Modifier.fillMaxWidth().padding(top = 4.dp),
        horizontalArrangement = Arrangement.spacedBy(8.dp),
        verticalAlignment = Alignment.CenterVertically,
    ) {
        FactLine(
            listOf(Fact(withCurrency(formatMoney(bill.bill, books.grouping), books.currency), "$words $due", quiet = quiet)),
            Modifier.weight(1f),
        )
        Button(onClick = { pay(bill.bill) }, modifier = Modifier.semantics { contentDescription = "Pay bill" }) { Text("Pay", maxLines = 1) }
    }
}
