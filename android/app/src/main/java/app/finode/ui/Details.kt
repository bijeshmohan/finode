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
import androidx.compose.foundation.lazy.items
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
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
import app.finode.api.PersonView
import app.finode.api.RegisterRow
import app.finode.api.TodoView
import app.finode.api.TransactionDetails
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

/** An account's or a category's entry: in green with a + when money came in, − when it went out. */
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
        line = listOf(shortDate(row.date, books.today), row.sub).filter { it.isNotEmpty() }.joinToString(" · "),
        figure = signedMoney(row.amount, books.grouping, books.currency, sign),
        figureColor = if (sign == Sign.IN) t.positive else t.text,
        subFigure = if (showBalance) row.balance?.let { formatMoney(it, books.grouping) } else null,
        onClick = { open("entry/${row.id}") },
    )
}

// ---------------------------------------------------------------- Entry

/** One entry: its figure as the hero, where the money came from and went, the note and tags; Delete asks first. */
@Composable
fun EntryScreen(api: Api, books: Books, id: String, modifier: Modifier, onBack: () -> Unit, open: Open, onDeleted: () -> Unit) {
    var asking by remember { mutableStateOf(false) }
    var problem by remember { mutableStateOf<String?>(null) }
    val scope = rememberCoroutineScope()
    Loaded(id, load = { api.entry(id) }, modifier = modifier) { d: TransactionDetails ->
        val t = LocalTokens.current
        val row = d.row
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
            if (d.withNames.isNotEmpty()) {
                item { Text("With " + d.withNames.joinToString(", "), color = t.muted, modifier = Modifier.padding(horizontal = 16.dp, vertical = 4.dp)) }
            }
            d.person?.let { p ->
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
                items(d.related, key = { "r-" + it.id }) { r ->
                    Box(Modifier.padding(horizontal = 16.dp)) {
                        ListRow(r.icon.ifEmpty { null }, r.title, shortDate(r.date, books.today), signedMoney(r.amount, books.grouping, books.currency, signOfKind(r.kind)), onClick = { open("entry/${r.id}") })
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
                if (row.recurring) "Recorded by a recurring rule" else null,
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
    var sheet by rememberSaveable { mutableStateOf<String?>(null) }
    var month by rememberSaveable(id) { mutableStateOf<String?>(null) }
    val saving = rememberSaving()
    Loaded(id, changes, month, load = { api.category(id, month) }, modifier = modifier) { v: CategoryView ->
        val t = LocalTokens.current
        val thisMonth = books.today.substring(0, 7)
        when (sheet) {
            "assign" -> AssignSheet(api, books, v, { sheet = null }, done)
            "move" -> MoveSheet(api, books, v, { sheet = null }, done)
        }
        PageList(modifier) {
            item { PageTitle(v.name, sub = (if (v.kind == "income") "Earning" else "Spending") + if (v.closedOn != null) " · closed" else "", onBack = onBack) }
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
                // A spending category can look ahead, as Budgets does; an earning one never.
                val year = if (v.month.substring(0, 4) != thisMonth.substring(0, 4)) " ${v.month.substring(0, 4)}" else ""
                Box(Modifier.padding(horizontal = 16.dp)) {
                    StepPill(
                        monthName(v.month) + year,
                        back = { month = java.time.YearMonth.parse(v.month).minusMonths(1).toString() },
                        forward = if (v.kind == "income" && v.month >= thisMonth) null else {
                            { month = java.time.YearMonth.parse(v.month).plusMonths(1).toString() }
                        },
                    )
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
            if (v.budget != null) {
                item {
                    ConnectedButtons(
                        listOf(GroupButton("Assign", primary = true) { sheet = "assign" }, GroupButton("Move money") { sheet = "move" }),
                        Modifier.padding(horizontal = 16.dp, vertical = 12.dp),
                    )
                }
            }
            item { SectionHeading("${v.entries.size} ${if (v.entries.size == 1) "entry" else "entries"}", Modifier.padding(horizontal = 16.dp)) }
            items(v.entries, key = { it.id }) { r -> Box(Modifier.padding(horizontal = 16.dp)) { RegisterRowView(r, books, open, showBalance = false) } }
        }
    }
}

// ---------------------------------------------------------------- People

private fun owesLine(net: String, name: String? = null): String = when (signOf(net)) {
    Sign.IN -> if (name != null) "$name owes you" else "Owes you"
    Sign.OUT -> if (name != null) "You owe $name" else "You owe"
    Sign.NONE -> "Settled up"
}

/** People: what everyone owes and is owed, then each person. */
@Composable
fun PeopleScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit) {
    Loaded(changes, load = { api.people() }, modifier = modifier) { v: PeopleView ->
        val t = LocalTokens.current
        PageList(modifier) {
            item { PageTitle("People", onBack = onBack) }
            item {
                Box(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        Text(v.label, color = t.muted, fontSize = 15.sp)
                        HeroFigure(withCurrency(formatMoney(v.difference, books.grouping), books.currency))
                        if (v.waiting > 0) {
                            Text(
                                "${v.waiting} ${if (v.waiting == 1) "bill" else "bills"} from linked people to accept. Open the person to answer.",
                                color = t.muted,
                                fontSize = 13.sp,
                            )
                        }
                    }
                }
            }
            item { SectionHeading("People", Modifier.padding(horizontal = 16.dp)) }
            if (v.rows.isEmpty()) item { Text("No one yet.", color = t.muted, modifier = Modifier.padding(16.dp)) }
            items(v.rows, key = { it.id }) { p ->
                Box(Modifier.padding(horizontal = 16.dp)) {
                    ListRow(
                        icon = "user",
                        title = p.name,
                        line = listOf(owesLine(p.net), p.sub).filter { it.isNotEmpty() }.distinct().joinToString(" · "),
                        figure = withCurrency(formatMoney(p.net, books.grouping).removePrefix("−"), books.currency),
                        onClick = { open("person/${p.id}") },
                    )
                }
            }
        }
    }
}

/** A person: who owes whom as the hero, bills waiting, then what was done together. */
@Composable
fun PersonScreen(api: Api, books: Books, id: String, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit, done: Done) {
    var settling by rememberSaveable { mutableStateOf(false) }
    var accepting by rememberSaveable { mutableStateOf<String?>(null) }
    Loaded(id, changes, load = { api.person(id) }, modifier = modifier) { v: PersonView ->
        val t = LocalTokens.current
        if (settling) SettleUpSheet(api, books, v, { settling = false }, done)
        v.waiting.firstOrNull { it.id == accepting }?.let { p -> AcceptBillSheet(api, books, p, { accepting = null }, done) }
        PageList(modifier) {
            item { PageTitle(v.name, onBack = onBack) }
            item {
                Box(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        Text(owesLine(v.net, v.name), color = t.muted, fontSize = 15.sp)
                        HeroFigure(withCurrency(formatMoney(v.net, books.grouping).removePrefix("−"), books.currency))
                        if (v.link?.state == "linked") {
                            Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                                FinIcon("link", size = 16.dp, tint = t.muted)
                                Text("Linked · ${v.name} uses finode", color = t.muted, fontSize = 13.sp)
                            }
                        }
                    }
                }
            }
            if (signOf(v.net) != Sign.NONE) {
                item {
                    ConnectedButtons(listOf(GroupButton("Settle up", primary = true) { settling = true }), Modifier.padding(horizontal = 16.dp, vertical = 12.dp))
                }
            }
            if (v.waiting.isNotEmpty()) {
                item { SectionHeading("Bills to accept", Modifier.padding(horizontal = 16.dp)) }
                items(v.waiting, key = { it.id }) { p ->
                    Box(Modifier.padding(horizontal = 16.dp)) {
                        ListRow(
                            "user",
                            p.description,
                            "Your share · tap to accept",
                            withCurrency(formatMoney(p.share, books.grouping), books.currency),
                            onClick = { accepting = p.id },
                        )
                    }
                }
            }
            item { SectionHeading("Together", Modifier.padding(horizontal = 16.dp)) }
            if (v.activity.isEmpty()) item { Text("Nothing yet.", color = t.muted, modifier = Modifier.padding(16.dp)) }
            items(v.activity, key = { it.transactionId }) { a ->
                Box(Modifier.padding(horizontal = 16.dp)) {
                    ListRow(
                        icon = null,
                        title = a.title,
                        line = listOfNotNull(shortDate(a.date, books.today), a.sub).joinToString(" · "),
                        figure = withCurrency(formatMoney(a.amount, books.grouping), books.currency),
                        figureColor = if (a.income) t.positive else t.text,
                        onClick = { open("entry/${a.transactionId}") },
                    )
                }
            }
        }
    }
}

// ---------------------------------------------------------------- To-do and Coming up

/** The to-do bell: card bills due and rules that failed, then what is coming up to the end of the month. */
@Composable
fun TodoScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit) {
    Loaded(changes, load = { api.todo() to api.comingUp() }, modifier = modifier) { (todo: TodoView, coming: ComingUpView) ->
        val t = LocalTokens.current
        PageList(modifier) {
            item { PageTitle("To-do", onBack = onBack) }
            item { SectionHeading("Needs you", Modifier.padding(horizontal = 16.dp)) }
            if (todo.cardBills.isEmpty() && todo.failingRules.isEmpty()) {
                item { Text("Nothing needs you.", color = t.muted, modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) }
            }
            items(todo.cardBills, key = { "bill-${it.accountId}" }) { b ->
                Box(Modifier.padding(horizontal = 16.dp)) {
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
            items(todo.failingRules, key = { "rule-${it.name}" }) { r ->
                Box(Modifier.padding(horizontal = 16.dp)) { ListRow("repeat", r.name, r.error) }
            }
            item { SectionHeading("Coming up this month", Modifier.padding(horizontal = 16.dp)) }
            if (coming.days.isEmpty()) item { Text("Nothing else this month.", color = t.muted, modifier = Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) }
            coming.days.forEach { day ->
                item(key = "day-${day.date}") { Box(Modifier.padding(horizontal = 16.dp)) { DayHeading(day.date, books) } }
                items(day.rows) { r ->
                    Box(Modifier.padding(horizontal = 16.dp)) {
                        ListRow(
                            icon = r.icon.ifEmpty { null },
                            title = r.title,
                            line = lineText(r.line),
                            figure = signedMoney(r.amount, books.grouping, books.currency, signOfKind(r.kind)),
                            figureColor = if (r.kind == "income") t.positive else t.text,
                            onClick = r.transactionId?.let { tid -> { open("entry/$tid") } },
                        )
                    }
                }
            }
            item { Spacer(Modifier.height(8.dp)) }
        }
    }
}

/** Home's way to People: who owes what, and bills waiting. */
@Composable
fun PeopleLink(v: PeopleView, books: Books, onClick: () -> Unit) {
    val t = LocalTokens.current
    val line = buildList {
        if (v.waiting > 0) add("${v.waiting} ${if (v.waiting == 1) "bill" else "bills"} to accept")
        add(v.label + " " + withCurrency(formatMoney(v.difference, books.grouping), books.currency))
    }.joinToString(" · ")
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
        FinIcon("chevron-right", size = 18.dp, tint = t.faint)
    }
}
