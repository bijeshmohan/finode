package app.finode.ui

import app.finode.money.monthLabel
import app.finode.money.longDate
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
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
import androidx.compose.ui.unit.dp
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.api.CategoryView
import app.finode.api.ComingUpView
import app.finode.api.RegisterRow
import app.finode.api.TodoView
import app.finode.api.TransactionDetails
import app.finode.money.Sign
import app.finode.money.formatMoney
import app.finode.money.monthName
import app.finode.money.shortDate
import app.finode.money.signOfKind
import app.finode.money.signedMoney
import app.finode.money.withCurrency
import kotlinx.coroutines.launch
import androidx.compose.material3.MaterialTheme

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

/** One entry: everything about it on one card ([SlipCard]), Edit and a menu with the rest above it; Delete asks first. */
@Composable
fun EntryScreen(api: Api, books: Books, id: String, modifier: Modifier, onBack: () -> Unit, open: Open, onDeleted: () -> Unit) {
    var asking by remember { mutableStateOf(false) }
    var menu by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf<String?>(null) }
    var splitting by remember { mutableStateOf<SplitWhat?>(null) }
    var reread by remember { mutableIntStateOf(0) }
    val scope = rememberCoroutineScope()
    Loaded(id, reread, load = { api.entrySeen(id) }, modifier = modifier, gone = "transaction" to onBack) { (seen, d): Pair<String?, TransactionDetails> ->
        val t = LocalTokens.current
        val row = d.row
        splitting?.let { what -> SplitSheet(api, books, what, d, seen, { splitting = null }) { reread++ } }
        PageList(
            modifier,
            "",
            onBack = onBack,
            actions = {
                // What was done with a person is changed and reversed from their page; only the bill itself is
                // edited here.
                val person = d.person
                if (person != null && !d.loanLike) {
                    TextButton(onClick = { open("person/${person.id}") }) { Text("Open ${person.name}") }
                } else {
                    TextButton(onClick = { open("edit/$id") }) { Text("Edit") }
                    if (person == null) Box {
                        ActionButton("more", "More") { menu = true }
                        DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                            // Repeat starts a new entry from this one; Related one that names it (a refund of a purchase).
                            DropdownMenuItem(text = { Text("Repeat") }, onClick = { menu = false; open("add/repeat=$id") })
                            DropdownMenuItem(text = { Text("Related") }, onClick = { menu = false; open("add/related=$id") })
                            DropdownMenuItem(text = { Text("Delete", color = t.danger) }, onClick = { menu = false; asking = true })
                        }
                    }
                }
            },
        ) {
            item { Box(Modifier.padding(horizontal = 16.dp)) { SlipCard(d, books, open) { splitting = it } } }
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
                                api.deleteEntry(id, seen)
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
    // A category is changed and deleted here and nowhere else (the owner's choice, 2026-12-24).
    var menu by remember { mutableStateOf(false) }
    var editing by rememberSaveable { mutableStateOf(false) }
    var asking by remember { mutableStateOf(false) }
    val saving = rememberSaving()
    Loaded(id, changes, month, load = { api.category(id, month) }, modifier = modifier, gone = "category" to onBack) { v: CategoryView ->
        val t = LocalTokens.current
        if (editing) CategoryFormSheet(api, v.kind, { editing = false }, done, categoryId = v.id)
        if (asking) {
            AlertDialog(
                onDismissRequest = { asking = false },
                title = { Text("Delete ${v.name}?") },
                text = { Text("An unused category goes for good. One with entries is closed instead; Restore brings it back.") },
                confirmButton = {
                    TextButton(onClick = {
                        asking = false
                        saving.run {
                            val answer = api.deleteCategory(v.id)
                            onBack()
                            done(if (answer.outcome == "deleted") "Category deleted" else "Category closed: it has entries")
                        }
                    }) { Text("Delete", color = t.danger) }
                },
                dismissButton = { TextButton(onClick = { asking = false }) { Text("Cancel") } },
            )
        }
        val thisMonth = books.today.substring(0, 7)
        val sub = (if (v.kind == "income") "Income category" else "Expense category") + if (v.closedOn != null) " · closed" else ""
        PageList(
            modifier,
            v.name,
            sub = sub,
            onBack = onBack,
            actions = {
                // The built-in Uncategorised has no menu.
                if (!v.builtIn) Box {
                    ActionButton("more", "More") { menu = true }
                    DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                        DropdownMenuItem(text = { Text("Edit category") }, onClick = { menu = false; editing = true })
                        if (v.canDelete) {
                            DropdownMenuItem(text = { Text("Delete category", color = t.danger) }, onClick = { menu = false; asking = true })
                        }
                    }
                }
            },
        ) {
            saving.problem?.let { item { Text(it, color = t.danger, modifier = Modifier.padding(horizontal = 16.dp)) } }
            if (v.closedOn != null) {
                item {
                    Column(Modifier.padding(horizontal = 16.dp)) {
                        Text("Closed on ${shortDate(v.closedOn, books.today)}: nothing new can be labelled with it.", color = t.muted, style = MaterialTheme.typography.bodyMedium)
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
                Box(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        // Its month leads the card, as on an account's page. A category is what money went on or came in
                        // as: no month ahead (envelopes hold the budget).
                        MonthChip(v.month, thisMonth, max = thisMonth) { month = it }
                        val b = v.budget
                        if (b != null) {
                            Text("Left in ${monthName(v.month)}", color = t.muted, style = MaterialTheme.typography.bodyLarge)
                            val negative = b.available.startsWith("-")
                            HeroFigure(
                                signedMoney(b.available, books.grouping, books.currency, if (negative) Sign.OUT else Sign.NONE),
                                if (negative) t.negative else t.text,
                            )
                            if (b.of != null) BudgetBar(b.percent, over = b.over)
                            Text(
                                formatMoney(b.activity, books.grouping) + (b.of?.let { " spent of " + formatMoney(it, books.grouping) } ?: " spent"),
                                color = t.muted,
                                style = MaterialTheme.typography.bodyMedium,
                            )
                        } else {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                                if (v.icon.isNotEmpty()) IconTile(v.icon, size = 32.dp, tint = v.tint)
                                Text((if (v.kind == "income") "Earned in " else "Spent in ") + monthName(v.month), color = t.muted, style = MaterialTheme.typography.bodyLarge)
                            }
                            HeroFigure(withCurrency(formatMoney(v.total, books.grouping), books.currency))
                        }
                    }
                }
            }
            item { SectionHeading("${v.entries.size} ${if (v.entries.size == 1) "entry" else "entries"}", Modifier.padding(horizontal = 16.dp)) }
            if (v.entries.isEmpty()) {
                item { Text("Nothing in ${monthLabel(v.month, thisMonth)}.", color = t.muted, modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) }
            }
            byDay(v.entries, books, date = { it.date }, key = { it.id }) { r -> RegisterRowView(r, books, open, showBalance = false) }
        }
    }
}

// ---------------------------------------------------------------- To-do and Coming up

/** What comes next when no bill is due. */
private fun nextBill(todo: TodoView, books: Books): String {
    val next = todo.nextBill ?: return "A card’s bill shows here when it is due."
    val amount = withCurrency(formatMoney(next.bill, books.grouping), books.currency)
    return "Next is the ${next.name} bill, $amount on ${longDate(next.dueDate, books.today)}."
}

/** The to-do bell: card bills due and rules that failed, then what is coming up to the end of the month. */
@OptIn(ExperimentalFoundationApi::class)
@Composable
fun TodoScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit) {
    Loaded(changes, load = { api.todo() to api.comingUp() }, modifier = modifier) { (todo: TodoView, coming: ComingUpView) ->
        val t = LocalTokens.current
        PageList(
            modifier,
            "To-do",
            onBack = onBack,
        ) {
            // Nothing at all: the page says so once, in its middle, and what comes next.
            if (todo.cardBills.isEmpty() && coming.days.isEmpty()) {
                emptyPage { EmptyPage("check-circle", "Nothing needs you", nextBill(todo, books)) }
                return@PageList
            }
            item { SectionHeading("Needs you", Modifier.padding(horizontal = 16.dp), first = true) }
            if (todo.cardBills.isEmpty()) {
                item { Text("Nothing needs you. " + nextBill(todo, books), color = t.muted, modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) }
            }
            itemsIndexed(todo.cardBills, key = { _, x -> "bill-${x.accountId}" }) { i, b ->
                ListPiece(i, todo.cardBills.size) {
                    ListRow(
                        icon = "liabilities.cards",
                        title = "Pay the ${b.name} bill",
                        line = if (b.daysToDue < 0) "Overdue" else "Due " + shortDate(b.dueDate, books.today),
                        figure = withCurrency(formatMoney(b.bill, books.grouping), books.currency),
                        figureColor = if (b.daysToDue < 0) t.negative else t.text,
                        onClick = { open("account/${b.accountId}") },
                    )
                }
            }
            item { SectionHeading("Coming up this month", Modifier.padding(horizontal = 16.dp)) }
            if (coming.days.isEmpty()) item { Text("Nothing else this month.", color = t.muted, modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) }
            coming.days.forEach { day ->
                stickyHeader(key = "day-${day.date}") { DayHeading(day.date, books) }
                itemsIndexed(day.rows) { i, r ->
                    ListPiece(i, day.rows.size) {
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
