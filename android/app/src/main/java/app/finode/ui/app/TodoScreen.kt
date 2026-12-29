package app.finode.ui.app

import androidx.compose.foundation.ExperimentalFoundationApi
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.finode.data.api.Api
import app.finode.data.api.ComingUpView
import app.finode.data.api.TodoView
import app.finode.money.formatMoney
import app.finode.money.longDate
import app.finode.money.shortDate
import app.finode.money.signOfKind
import app.finode.money.signedMoney
import app.finode.money.withCurrency
import app.finode.ui.components.Books
import app.finode.ui.components.DayHeading
import app.finode.ui.components.EmptyPage
import app.finode.ui.components.ListPiece
import app.finode.ui.components.ListRow
import app.finode.ui.components.Loaded
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.Open
import app.finode.ui.components.PageList
import app.finode.ui.components.SectionHeading
import app.finode.ui.components.emptyPage
import app.finode.ui.components.figureColorOf
import app.finode.ui.components.lineText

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
                            figureColor = figureColorOf(r.kind),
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
