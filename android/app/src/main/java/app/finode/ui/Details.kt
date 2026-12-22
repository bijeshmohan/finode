package app.finode.ui

import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.api.AccountView
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.api.CategoryView
import app.finode.api.ComingUpView
import app.finode.api.PeopleView
import app.finode.api.RegisterRow
import app.finode.api.TodoView
import app.finode.api.TransactionDetails
import app.finode.entry.standing
import app.finode.entry.stillOwed
import app.finode.money.Sign
import app.finode.money.formatMoney
import app.finode.money.friendlyDate
import app.finode.money.monthName
import app.finode.money.shortDate
import app.finode.money.signOf
import app.finode.money.signOfKind
import app.finode.money.signedMoney
import app.finode.money.withCurrency
import kotlinx.coroutines.launch

/** Where a row leads: a page pushed over the tab, by its route ("account/<id>", "entry/<id>"…). */
typealias Open = (String) -> Unit

/** An account's or a category's entry: in green with a + when money came in, − when it went out; in a day card, led by
 * the bare icon (2026-12-13). */
@Composable
internal fun RegisterRowView(row: RegisterRow, books: Books, open: Open, showBalance: Boolean) {
    val t = LocalTokens.current
    val sign = when {
        row.inflow -> Sign.IN
        row.outflow -> Sign.OUT
        else -> Sign.NONE
    }
    ListRow(
        icon = row.icon,
        title = row.title,
        line = row.sub.ifEmpty { null },
        figure = signedMoney(row.amount, books.grouping, books.currency, sign),
        figureColor = if (sign == Sign.IN) t.positive else t.text,
        subFigure = if (showBalance) row.balance?.let { formatMoney(it, books.grouping) } else null,
        onClick = { open("entry/${row.id}") },
        tint = row.tint,
        bare = true,
    )
}

// ---------------------------------------------------------------- Entry

/** One entry: its figure as the hero, where the money came from and went, the note and tags; Delete asks first. */
@Composable
fun EntryScreen(api: Api, books: Books, id: String, modifier: Modifier, onBack: () -> Unit, open: Open, onDeleted: () -> Unit) {
    var asking by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf<String?>(null) }
    var splitting by remember { mutableStateOf<SplitWhat?>(null) }
    var reread by remember { mutableIntStateOf(0) }
    val scope = rememberCoroutineScope()
    Loaded(id, reread, load = { api.entry(id) }, modifier = modifier) { d: TransactionDetails ->
        val t = LocalTokens.current
        val row = d.row
        val money = { amount: String -> withCurrency(formatMoney(amount, books.grouping), books.currency) }
        splitting?.let { what -> SplitSheet(api, books, what, d, { splitting = null }) { reread++ } }
        PageList(modifier) {
            item {
                PageTitle("", onBack = onBack) {
                    ActionButton("edit", "Edit") { open("edit/$id") }
                    ActionButton("trash", "Delete") { asking = true }
                }
            }
            item {
                Box(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                            IconTile(row.icon.ifEmpty { "circle-dashed" }, 48.dp)
                            Text(row.title, fontSize = 22.sp, fontWeight = FontWeight.SemiBold, color = t.text)
                        }
                        HeroFigure(
                            signedMoney(row.amount, books.grouping, books.currency, signOfKind(row.kind)),
                            if (row.kind == "income") t.positive else t.text,
                        )
                        Text(friendlyDate(row.date, books.today), color = t.muted, fontSize = 13.sp)
                        d.sharedWith?.let { Text(stillOwed(it, money), color = t.muted, fontSize = 13.sp) }
                    }
                }
            }
            item {
                // Repeat starts a new entry from this one; Related starts one that names it (a refund of a purchase).
                ConnectedButtons(
                    listOf(
                        GroupButton("Repeat") { open("add/repeat=$id") },
                        GroupButton("Related") { open("add/related=$id") },
                    ),
                    Modifier.padding(horizontal = 16.dp, vertical = 8.dp),
                )
            }
            item { SectionHeading(d.fromLabel, Modifier.padding(horizontal = 16.dp)) }
            items(d.fromLines) { line -> Box(Modifier.padding(horizontal = 16.dp)) { ListRow(null, line.name, line.postedOn?.let { "Posts " + shortDate(it, books.today) }, formatMoney(line.amount, books.grouping)) } }
            item { SectionHeading(d.toLabel, Modifier.padding(horizontal = 16.dp)) }
            items(d.toLines) { line -> Box(Modifier.padding(horizontal = 16.dp)) { ListRow(null, line.name, line.postedOn?.let { "Posts " + shortDate(it, books.today) }, formatMoney(line.amount, books.grouping)) } }
            // Who a bill was shared with: each person's share, and whether it has been paid back.
            d.sharedWith?.let { shared ->
                item(key = "split-with") { SectionHeading("Split with", Modifier.padding(horizontal = 20.dp)) }
                itemsIndexed(shared.people, key = { _, p -> "with-" + p.contactId }) { i, p ->
                    Box(Modifier.listCardPiece(i, shared.people.size)) {
                        ListRow("user", p.name, standing(p, books.today, money), money(p.share), onClick = { open("person/${p.contactId}") }, inCard = true)
                    }
                }
            }
            entryParts(d, books) { splitting = it }
            if (d.sharedWith == null && d.withNames.isNotEmpty()) {
                item { Text("With " + d.withNames.joinToString(", "), color = t.muted, modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp)) }
            }
            d.person?.takeIf { d.sharedWith == null }?.let { p ->
                item {
                    TextButton(onClick = { open("person/${p.id}") }, modifier = Modifier.padding(horizontal = 8.dp)) { Text("Open ${p.name}'s page") }
                }
            }
            d.relatedTo?.let { r ->
                item { SectionHeading("Related to", Modifier.padding(horizontal = 16.dp)) }
                item {
                    Box(Modifier.padding(horizontal = 16.dp)) {
                        ListRow(r.icon.ifEmpty { null }, r.title, shortDate(r.date, books.today), signedMoney(r.amount, books.grouping, books.currency, signOfKind(r.kind)), onClick = { open("entry/${r.id}") })
                    }
                }
            }
            if (d.related.isNotEmpty()) {
                item { SectionHeading("Related entries", Modifier.padding(horizontal = 16.dp)) }
                itemsIndexed(d.related, key = { _, x -> "r-" + x.id }) { i, r ->
                    Box(Modifier.listCardPiece(i, d.related.size)) {
                        ListRow(r.icon.ifEmpty { null }, r.title, shortDate(r.date, books.today), signedMoney(r.amount, books.grouping, books.currency, signOfKind(r.kind)), onClick = { open("entry/${r.id}") }, bare = true)
                    }
                }
            }
            d.comment?.takeIf { it.isNotBlank() }?.let { note ->
                item { SectionHeading("Note", Modifier.padding(horizontal = 16.dp)) }
                item { Text(note, color = t.text, modifier = Modifier.padding(horizontal = 16.dp)) }
            }
            if (d.tags.isNotEmpty()) {
                item { SectionHeading("Tags", Modifier.padding(horizontal = 16.dp)) }
                item { Text(d.tags.joinToString(" · "), color = t.text, modifier = Modifier.padding(horizontal = 16.dp)) }
            }
            val more = listOfNotNull(
                d.addedBy?.let { "Added by $it" },
                d.changedBy?.let { "Changed by $it" },
                d.source?.let { "From $it" },
            )
            if (more.isNotEmpty()) {
                item { SectionHeading("More", Modifier.padding(horizontal = 16.dp)) }
                items(more) { Text(it, color = t.muted, fontSize = 14.sp, modifier = Modifier.padding(horizontal = 16.dp, vertical = 2.dp)) }
            }
            problem?.let { item { Text(it, color = t.danger, modifier = Modifier.padding(16.dp)) } }
        }
        if (asking) {
            AlertDialog(
                onDismissRequest = { asking = false },
                title = { Text("Delete this entry?") },
                text = {
                    Text("${row.title}, ${signedMoney(row.amount, books.grouping, books.currency, signOfKind(row.kind))} on ${shortDate(row.date, books.today)}, is deleted for good. This can't be undone.")
                },
                confirmButton = {
                    TextButton(onClick = {
                        asking = false
                        scope.launch {
                            try {
                                api.deleteEntry(id)
                                onDeleted()
                            } catch (e: ApiError) {
                                problem = e.message
                            }
                        }
                    }) { Text("Delete", color = t.danger) }
                },
                dismissButton = { TextButton(onClick = { asking = false }) { Text("Cancel") } },
            )
        }
    }
}

// ---------------------------------------------------------------- Category

/** A category this month: what is left of its budget as the hero (or what it took in, for earning), then its entries. */
@Composable
fun CategoryScreen(api: Api, books: Books, id: String, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit, done: Done) {
    var month by rememberSaveable(id) { mutableStateOf<String?>(null) }
    val saving = rememberSaving()
    Loaded(id, changes, month, load = { api.category(id, month) }, modifier = modifier) { v: CategoryView ->
        val t = LocalTokens.current
        val thisMonth = books.today.substring(0, 7)
        PageList(modifier) {
            item { PageTitle(v.name, sub = (if (v.kind == "income") "Income category" else "Expense category") + if (v.closedOn != null) " · closed" else "", onBack = onBack) }
            if (v.closedOn != null) {
                item {
                    Column(Modifier.padding(horizontal = 16.dp)) {
                        Text("Closed on ${shortDate(v.closedOn, books.today)}: nothing new can be labelled with it.", color = t.muted, fontSize = 14.sp)
                        saving.problem?.let { Text(it, color = t.danger) }
                        TextButton(onClick = {
                            saving.run {
                                api.reopenCategory(v.id)
                                done("Category restored")
                            }
                        }) { Text("Restore category") }
                    }
                }
            }
            item {
                // A category is what money went on or came in as: no month ahead (envelopes hold the budget).
                Box(Modifier.fillMaxWidth().padding(horizontal = 16.dp), contentAlignment = Alignment.CenterEnd) {
                    MonthChip(v.month, thisMonth, max = thisMonth) { month = it }
                }
            }
            item {
                Box(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        val b = v.budget
                        if (b != null) {
                            Text("Left in ${monthName(v.month)}", color = t.muted, fontSize = 15.sp)
                            val negative = b.available.startsWith("-")
                            HeroFigure(
                                signedMoney(b.available, books.grouping, books.currency, if (negative) Sign.OUT else Sign.NONE),
                                if (negative) t.negative else t.text,
                            )
                            if (b.of != null) BudgetBar(b.percent, over = b.over)
                            Text(
                                formatMoney(b.activity, books.grouping) + (b.of?.let { " spent of " + formatMoney(it, books.grouping) } ?: " spent"),
                                color = t.muted,
                                fontSize = 13.sp,
                            )
                        } else {
                            Text((if (v.kind == "income") "Earned in " else "Spent in ") + monthName(v.month), color = t.muted, fontSize = 15.sp)
                            HeroFigure(withCurrency(formatMoney(v.total, books.grouping), books.currency))
                        }
                    }
                }
            }
            item { SectionHeading("${v.entries.size} ${if (v.entries.size == 1) "entry" else "entries"}", Modifier.padding(horizontal = 16.dp)) }
            byDay(v.entries, books, date = { it.date }, key = { it.id }) { r -> RegisterRowView(r, books, open, showBalance = false) }
        }
    }
}

// ---------------------------------------------------------------- To-do and Coming up

/** The to-do bell: card bills due and rules that failed, then what is coming up to the end of the month. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun TodoScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit) {
    Loaded(changes, load = { api.todo() to api.comingUp() }, modifier = modifier) { (todo: TodoView, coming: ComingUpView) ->
        val t = LocalTokens.current
        PageList(modifier) {
            item { PageTitle("To-do", onBack = onBack) }
            item { SectionHeading("Needs you", Modifier.padding(horizontal = 16.dp)) }
            if (todo.cardBills.isEmpty()) {
                item { Text("Nothing needs you.", color = t.muted, modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) }
            }
            itemsIndexed(todo.cardBills, key = { _, x -> "bill-${x.accountId}" }) { i, b ->
                Box(Modifier.listCardPiece(i, todo.cardBills.size)) {
                    ListRow(
                        icon = "liabilities.cards",
                        title = "Pay the ${b.name} bill",
                        line = if (b.daysToDue < 0) "Overdue" else "Due " + shortDate(b.dueDate, books.today),
                        figure = withCurrency(formatMoney(b.bill, books.grouping), books.currency),
                        figureColor = if (b.daysToDue < 0) t.negative else t.text,
                        onClick = { open("account/${b.accountId}") },
                        inCard = true,
                    )
                }
            }
            item { SectionHeading("Coming up this month", Modifier.padding(horizontal = 16.dp)) }
            if (coming.days.isEmpty()) item { Text("Nothing else this month.", color = t.muted, modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) }
            coming.days.forEach { day ->
                stickyHeader(key = "day-${day.date}") { DayHeading(day.date, books) }
                itemsIndexed(day.rows) { i, r ->
                    Box(Modifier.dayCardPiece(first = i == 0, last = i == day.rows.lastIndex, surface = t.surface)) {
                        ListRow(
                            icon = r.icon.ifEmpty { null },
                            title = r.title,
                            line = lineText(r.line),
                            figure = signedMoney(r.amount, books.grouping, books.currency, signOfKind(r.kind)),
                            figureColor = if (r.kind == "income") t.positive else t.text,
                            onClick = r.transactionId?.let { tid -> { open("entry/$tid") } },
                            tint = r.tint,
                            bare = true,
                        )
                    }
                }
            }
            item { Spacer(Modifier.height(8.dp)) }
        }
    }
}

/** Home's way to People: who owes what. */
@Composable
fun PeopleLink(v: PeopleView, books: Books, onClick: () -> Unit) {
    val t = LocalTokens.current
    val line = v.label + " " + withCurrency(formatMoney(v.difference, books.grouping), books.currency)
    Row(
        Modifier
            .fillMaxWidth()
            .padding(top = 10.dp)
            .clip(RoundedCornerShape(20.dp))
            .background(t.containerLow)
            .clickable(onClick = onClick)
            .padding(horizontal = 16.dp, vertical = 12.dp),
        verticalAlignment = Alignment.CenterVertically,
        horizontalArrangement = Arrangement.spacedBy(14.dp),
    ) {
        IconTile("user")
        Column(Modifier.weight(1f)) {
            Text("People", color = t.text, fontSize = 16.sp, fontWeight = FontWeight.Medium)
            Text(line, color = t.muted, fontSize = 13.sp, maxLines = 1)
        }
    }
}
