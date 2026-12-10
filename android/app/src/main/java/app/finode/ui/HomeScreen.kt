package app.finode.ui

import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import kotlinx.coroutines.launch
import androidx.compose.foundation.clickable
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.api.HomeView
import app.finode.api.Pending
import app.finode.api.PeopleView
import app.finode.api.TransactionsView
import app.finode.money.formatMoney
import app.finode.money.monthName
import app.finode.money.withCurrency

/** Home: the month's budget at a glance, a new person's first steps, and the month's latest entries. */
@Composable
fun HomeScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, avatar: @Composable () -> Unit, onStep: (String) -> Unit = {}) {
    var view by remember { mutableStateOf<HomeView?>(null) }
    var recent by remember { mutableStateOf<TransactionsView?>(null) }
    var people by remember { mutableStateOf<PeopleView?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    var month by rememberSaveable { mutableStateOf<String?>(null) }
    var showAll by remember(month) { mutableStateOf(false) }
    var loadingMore by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    LaunchedEffect(changes, attempt, month) {
        error = null
        try {
            view = api.home(month)
            recent = api.transactions(month)
            people = runCatching { api.people() }.getOrNull()
        } catch (e: ApiError) {
            error = e.message
        }
    }
    val v = view
    if (v == null) {
        Box(modifier.fillMaxSize(), contentAlignment = Alignment.Center) {
            val message = error
            if (message != null) LoadError(message) { attempt++ } else CircularProgressIndicator()
        }
        return
    }
    val t = LocalTokens.current
    val waiting = rememberWaiting(api)
    var chosen by remember { mutableStateOf<Pending?>(null) }
    chosen?.let { WaitingDialog(api, it) { chosen = null } }
    PageList(modifier) {
        item {
            PageTitle(v.greeting) {
                ActionButton("bell", "To-do") { open("todo") }
                avatar()
            }
        }
        item {
            Box(Modifier.padding(horizontal = 16.dp)) {
                Glance(v, books) {
                    val thisMonth = books.today.substring(0, 7)
                    val year = if (v.month.substring(0, 4) != thisMonth.substring(0, 4)) " ${v.month.substring(0, 4)}" else ""
                    // Never a month ahead.
                    StepPill(
                        monthName(v.month) + year,
                        back = { month = java.time.YearMonth.parse(v.month).minusMonths(1).toString() },
                        forward = if (v.isCurrent) null else {
                            { month = java.time.YearMonth.parse(v.month).plusMonths(1).toString().takeIf { it != thisMonth } }
                        },
                    )
                }
            }
        }
        waitingToSync(books, waiting) { chosen = it }
        people?.let { p -> item { Box(Modifier.padding(horizontal = 16.dp)) { PeopleLink(p, books) { open("people") } } } }
        v.steps?.let { steps ->
            item { SectionHeading("Get started · ${v.stepsDone} of ${v.stepsTotal}", Modifier.padding(horizontal = 16.dp)) }
            items(steps, key = { it.key }) { step ->
                Column(
                    Modifier.fillMaxWidth().clickable(enabled = !step.done) { onStep(step.key) }.padding(horizontal = 16.dp, vertical = 8.dp),
                ) {
                    Text((if (step.done) "✓  " else "○  ") + step.title, color = if (step.done) t.muted else t.text)
                    step.hint?.let { if (!step.done) Text(it, color = t.muted, fontSize = 13.sp, modifier = Modifier.padding(start = 24.dp)) }
                }
            }
        }
        val rows = recent?.rows.orEmpty()
        if (rows.isNotEmpty()) {
            item {
                SectionHeading("Transactions", Modifier.padding(horizontal = 16.dp)) {
                    TextButton(onClick = { open("transactions") }) { Text("View all", fontWeight = FontWeight.SemiBold) }
                }
            }
            // The first 8, then Show more loads the rest of the month in place.
            items(if (showAll) rows else rows.take(8), key = { it.id }) { r -> Box(Modifier.padding(horizontal = 16.dp)) { EntryRowView(r, books) { open("entry/${r.id}") } } }
            val total = recent?.total ?: 0
            if (!showAll && rows.size > 8 || showAll && rows.size < total) {
                item {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center) {
                        TextButton(enabled = !loadingMore, onClick = {
                            if (!showAll) {
                                showAll = true
                            } else {
                                loadingMore = true
                                scope.launch {
                                    try {
                                        val more = api.transactions(v.month, offset = rows.size)
                                        recent = recent?.copy(rows = rows + more.rows, total = more.total)
                                    } catch (_: ApiError) {
                                    } finally {
                                        loadingMore = false
                                    }
                                }
                            }
                        }) { Text("Show more") }
                    }
                }
            }
        } else if (recent != null) {
            item {
                Column(
                    Modifier.fillMaxWidth().padding(horizontal = 32.dp, vertical = 40.dp),
                    horizontalAlignment = Alignment.CenterHorizontally,
                    verticalArrangement = Arrangement.spacedBy(8.dp),
                ) {
                    IconTile("list", size = 56.dp)
                    Text("Nothing this month yet", color = LocalTokens.current.text, fontSize = 17.sp, fontWeight = FontWeight.Medium)
                    Text("Tap + to add what you spent or earned.", color = LocalTokens.current.muted, fontSize = 14.sp)
                }
            }
        }
    }
}

@Composable
private fun Glance(view: HomeView, books: Books, pill: @Composable () -> Unit) {
    val t = LocalTokens.current
    val g = view.glance
    val over = g.left.startsWith("-")
    HeroCard {
        if (g.hasBudget) {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text(if (over) "Over budget" else "Left to spend", color = t.muted, fontSize = 15.sp, modifier = Modifier.weight(1f))
                pill()
            }
            HeroFigure(withCurrency(formatMoney(g.left, books.grouping), books.currency), if (over) t.negative else t.text)
            BudgetBar(g.percent, if (view.isCurrent) g.pace else null, over)
            Text(
                "${if (view.isCurrent) "Spent so far" else "Spent"} ${formatMoney(g.spent, books.grouping)} of ${formatMoney(g.of, books.grouping)}",
                color = t.muted,
                fontSize = 13.sp,
            )
        } else {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Spent", color = t.muted, fontSize = 15.sp, modifier = Modifier.weight(1f))
                pill()
            }
            HeroFigure(withCurrency(formatMoney(view.spent, books.grouping), books.currency))
            Text("Set up your budget in finode to see what is left to spend", color = t.muted, fontSize = 13.sp)
        }
    }
}
