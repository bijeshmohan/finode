package app.finode.ui.categories

import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.finode.data.api.Api
import app.finode.data.api.CategoryView
import app.finode.money.formatMoney
import app.finode.money.monthLabel
import app.finode.money.shortDate
import app.finode.money.withCurrency
import app.finode.ui.components.ActionButton
import app.finode.ui.components.Books
import app.finode.ui.components.Done
import app.finode.ui.components.EmptyAction
import app.finode.ui.components.EmptyPage
import app.finode.ui.components.Loaded
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.MonthChip
import app.finode.ui.components.Open
import app.finode.ui.components.PageList
import app.finode.ui.components.PeriodBars
import app.finode.ui.components.RegisterRowView
import app.finode.ui.components.byDay
import app.finode.ui.components.emptyPage
import app.finode.ui.components.emptyPeriod
import app.finode.ui.components.monthBarsOf
import app.finode.ui.components.periodLine
import app.finode.ui.components.quietMonth
import app.finode.ui.components.rememberSaving

/** A category's page, like a tag's list (the owner's choice, 2026-12-25): the month in the top bar, how much is in it and
 * what it came to under the title, then its entries by day; no card. */
@Composable
fun CategoryScreen(api: Api, books: Books, id: String, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit, done: Done) {
    var month by rememberSaveable(id) { mutableStateOf<String?>(null) }
    // Which months the bars show.
    val barsAt = rememberLazyListState()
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
        // Never had an entry: no month to choose and no figure, only what will show here (2026-12-27).
        val unused = v.entries.isEmpty() && v.nearest == null
        val earning = v.kind == "income"
        val bars = monthBarsOf(v.months)
        val sub = if (unused) (if (v.closedOn != null) "closed" else null) else periodLine(
            monthLabel(v.month, thisMonth), v.entries.size, "transaction", "transactions",
            if (v.entries.isEmpty()) null else "${withCurrency(formatMoney(v.total, books.grouping), books.currency)} ${if (earning) "earned" else "spent"}",
            if (v.closedOn != null) "closed" else null,
        )
        PageList(
            modifier,
            v.name,
            sub = sub,
            onBack = onBack,
            actions = {
                // A category is what money went on or came in as: no month ahead (envelopes hold the budget).
                if (!unused) MonthChip(v.month, thisMonth, max = thisMonth) { month = it }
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
            if (bars.isNotEmpty()) {
                item(key = "months") {
                    PeriodBars(bars, v.month, books, barsAt, Modifier.padding(start = 16.dp, end = 16.dp, bottom = 8.dp)) { month = it }
                }
            }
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
            if (v.entries.isEmpty()) {
                val near = v.nearest
                val alone = v.closedOn == null && bars.isEmpty()
                if (near != null) {
                    emptyPeriod(quietMonth(v.month, near, books.today), alone) { month = near.substring(0, 7) }
                } else {
                    emptyPage(alone) {
                        EmptyPage(
                            v.icon,
                            "No transactions yet",
                            if (v.builtIn) "${if (earning) "Income" else "Spending"} with no category shows here, month by month."
                            else "What you ${if (earning) "earn as" else "spend on"} ${v.name} shows here, month by month.",
                            if (v.builtIn || v.closedOn != null) null
                            else EmptyAction(if (earning) "Record an income" else "Record an expense") { open("add/category=${v.id}") },
                        )
                    }
                }
            }
            byDay(v.entries, books, date = { it.date }, key = { it.id }, first = v.closedOn == null && bars.isEmpty()) { r -> RegisterRowView(r, books, open, showBalance = false) }
        }
    }
}
