package app.finode.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.api.AccountUpdate
import app.finode.api.AccountView
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.api.CardBill
import app.finode.money.Sign
import app.finode.money.formatMoney
import app.finode.money.monthName
import app.finode.money.shortDate
import app.finode.money.signOf
import app.finode.money.signOfKind
import app.finode.money.signedMoney
import app.finode.money.withCurrency
import kotlinx.coroutines.launch

/**
 * An account's page, as on the web: a card shows one billing cycle at a time (what was spent, the statement, the bill
 * and Pay bill), a Cash account one month at a time (balance, money in and out); then what is dated ahead and the
 * entries with the running balance. Pin, Edit, Close or Reopen and Delete are in the bar.
 */
@Composable
fun AccountScreen(api: Api, books: Books, id: String, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit, done: Done) {
    var cycle by rememberSaveable(id) { mutableStateOf<String?>(null) }
    var month by rememberSaveable(id) { mutableStateOf<String?>(null) }
    var editing by remember { mutableStateOf(false) }
    var asking by remember { mutableStateOf(false) }
    var menu by remember { mutableStateOf(false) }
    val saving = rememberSaving()
    Loaded(id, changes, cycle, month, load = { api.account(id, cycle = cycle, month = month) }, modifier = modifier) { v: AccountView ->
        val t = LocalTokens.current
        var rows by remember(v) { mutableStateOf(v.entries) }
        var more by remember(v) { mutableStateOf(v.hasMore) }
        var next by remember(v) { mutableStateOf(v.nextOffset) }
        val scope = rememberCoroutineScope()
        fun money(value: String) = withCurrency(formatMoney(value, books.grouping), books.currency)
        val closed = v.badge == "closed"
        PageList(modifier) {
            item {
                val sub = listOfNotNull(v.sub.ifEmpty { null }, if (closed) "closed" else null, if (v.pinned) "Pinned" else null)
                PageTitle(v.name, sub = sub.joinToString(" · ").ifEmpty { null }, onBack = onBack) {
                    // One "…" (the owner's choice, 2026-12-10): Pin sits inside it, as on the web and iOS.
                    if (v.canEdit || v.canPin) {
                        Box {
                            ActionButton("more", "More") { menu = true }
                            DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                                if (v.canPin) {
                                    DropdownMenuItem(
                                        text = { Text(if (v.pinned) "Unpin" else "Pin to top") },
                                        onClick = {
                                            menu = false
                                            saving.run {
                                                api.updateAccount(v.id, AccountUpdate(pinned = !v.pinned))
                                                done(if (v.pinned) "Unpinned" else "Pinned")
                                            }
                                        },
                                    )
                                }
                                if (v.canEdit) {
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
                    }
                }
            }
            v.details?.let { item { Text(it, color = t.muted, fontSize = 14.sp, modifier = Modifier.padding(horizontal = 16.dp)) } }
            saving.problem?.let { item { Text(it, color = t.danger, modifier = Modifier.padding(horizontal = 16.dp)) } }
            item {
                Box(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        val c = v.cycle
                        val m = v.month
                        when {
                            c != null -> {
                                StepPill(
                                    if (c.current) "${shortDate(c.start, books.today)} – Today" else "${shortDate(c.start, books.today)} – ${shortDate(c.end, books.today)}",
                                    back = c.previous?.let { { cycle = it } },
                                    forward = c.next?.let { nextEnd -> { cycle = if (nextEnd >= books.today) null else nextEnd } },
                                )
                                if (c.current) {
                                    Text("Spent", color = t.muted, fontSize = 15.sp)
                                    HeroFigure(money(c.spent))
                                    val owed = v.bill?.owedTotal
                                    Text(
                                        "Statement on ${shortDate(c.end, books.today)}" + (owed?.let { " · ${money(it)} owed in all" } ?: ""),
                                        color = t.muted,
                                        fontSize = 13.sp,
                                    )
                                    v.bill?.let { bill -> if (signOf(bill.bill) != Sign.NONE) LastBill(bill, books, v.billSoon) { open("add/pay=${v.id}&amount=${bill.bill}") } }
                                } else {
                                    Text("Statement", color = t.muted, fontSize = 15.sp)
                                    HeroFigure(money(c.statementBalance ?: "0"))
                                    Text(
                                        "Statement of ${shortDate(c.end, books.today)} · spent ${money(c.spent)}, paid ${money(c.paid)}",
                                        color = t.muted,
                                        fontSize = 13.sp,
                                    )
                                    val bill = v.bill
                                    if (c.latestStatement && bill != null) {
                                        Line("Paid since", money(bill.paidSince))
                                        if (signOf(bill.roundedBy) != Sign.NONE) Line("Rounded", money(bill.roundedBy))
                                        Line("Left to pay", money(bill.bill))
                                        if (signOf(bill.bill) != Sign.NONE) {
                                            Text("Due ${shortDate(bill.dueDate, books.today)}", color = if (bill.daysToDue < 0) t.negative else t.muted, fontSize = 13.sp)
                                            ConnectedButtons(listOf(GroupButton("Pay bill", primary = true) { open("add/pay=${v.id}&amount=${bill.bill}") }))
                                        }
                                    } else {
                                        c.dueDate?.let { Text("Was due ${shortDate(it, books.today)}", color = t.muted, fontSize = 13.sp) }
                                    }
                                }
                            }
                            m != null -> {
                                val year = if (m.month.substring(0, 4) != books.today.substring(0, 4)) " ${m.month.substring(0, 4)}" else ""
                                StepPill(
                                    monthName(m.month) + year,
                                    back = { month = java.time.YearMonth.parse(m.month).minusMonths(1).toString() },
                                    forward = m.next?.let { n -> { month = if (n >= books.today.substring(0, 7)) null else n } },
                                )
                                Text("Balance", color = t.muted, fontSize = 15.sp)
                                HeroFigure(signedMoney(m.closing, books.grouping, books.currency, signOf(m.closing)))
                                Text(
                                    (if (m.current) "Today" else "At the month's end") + " · started at " +
                                        signedMoney(m.opening, books.grouping, books.currency, signOf(m.opening)),
                                    color = t.muted,
                                    fontSize = 13.sp,
                                )
                                if (signOf(m.moneyIn) != Sign.NONE) Line("Money in", "+" + money(m.moneyIn), t.positive)
                                Line("Money out", money(m.moneyOut))
                            }
                            else -> {
                                Text("Balance today", color = t.muted, fontSize = 15.sp)
                                HeroFigure(signedMoney(v.balance, books.grouping, books.currency, signOf(v.balance)))
                                v.bill?.let { bill -> if (signOf(bill.bill) != Sign.NONE) LastBill(bill, books, v.billSoon) { open("add/pay=${v.id}&amount=${bill.bill}") } }
                            }
                        }
                        if (v.canSetDays) {
                            TextButton(onClick = { editing = true }) { Text("Add the bill days") }
                        }
                    }
                }
            }
            if (v.upcoming.isNotEmpty()) {
                item {
                    SectionHeading("Coming up", Modifier.padding(horizontal = 16.dp)) {
                        v.upcomingTotal?.let { Text(money(it), color = t.muted, fontSize = 13.sp) }
                    }
                }
                items(v.upcoming, key = { "u-" + it.id }) { u ->
                    Box(Modifier.padding(horizontal = 16.dp)) {
                        ListRow(
                            icon = u.icon.ifEmpty { null },
                            title = u.title,
                            line = shortDate(u.date, books.today) + " · " + lineText(u.line),
                            figure = signedMoney(u.amount, books.grouping, books.currency, signOfKind(u.kind)),
                            onClick = { open("entry/${u.id}") },
                        )
                    }
                }
            }
            item { SectionHeading("Entries", Modifier.padding(horizontal = 16.dp)) }
            if (rows.isEmpty()) item { Text("No entries here.", color = t.muted, modifier = Modifier.padding(16.dp)) }
            items(rows, key = { it.id }) { r -> Box(Modifier.padding(horizontal = 16.dp)) { RegisterRowView(r, books, open, showBalance = true) } }
            if (more) {
                item {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center) {
                        TextButton(onClick = {
                            scope.launch {
                                try {
                                    val page = api.account(id, next, cycle = cycle, month = month)
                                    rows = rows + page.entries
                                    more = page.hasMore
                                    next = page.nextOffset
                                } catch (_: ApiError) {
                                    more = false
                                }
                            }
                        }) { Text("Show more") }
                    }
                }
            }
        }
        if (asking) {
            AlertDialog(
                onDismissRequest = { asking = false },
                title = { Text("Delete ${v.name}?") },
                text = { Text("It goes for good. An account with entries or a recurring rule can't be deleted: close it instead.") },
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
            fontSize = 13.sp,
        )
        ConnectedButtons(listOf(GroupButton("Pay bill", primary = true, onClick = pay)))
    }
}

@Composable
private fun Line(label: String, value: String, color: androidx.compose.ui.graphics.Color = LocalTokens.current.text) {
    val t = LocalTokens.current
    Row(Modifier.fillMaxWidth().padding(top = 2.dp), verticalAlignment = Alignment.CenterVertically) {
        Text(label, color = t.muted, fontSize = 14.sp, modifier = Modifier.weight(1f))
        Text(value, color = color, fontFamily = FigureFont, fontSize = 15.sp)
    }
}

/** A pill that steps back and forth (a billing cycle, a month): ‹ label ›, the arrows only where there is a step. */
@Composable
fun StepPill(label: String, back: (() -> Unit)?, forward: (() -> Unit)?) {
    val t = LocalTokens.current
    Row(verticalAlignment = Alignment.CenterVertically) {
        if (back != null) ActionButton("back", "Earlier", back)
        Text(label, color = t.text, fontSize = 14.sp, modifier = Modifier.padding(horizontal = 4.dp))
        if (forward != null) ActionButton("chevron-right", "Later", forward)
    }
}
