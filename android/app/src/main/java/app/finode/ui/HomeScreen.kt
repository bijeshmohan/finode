package app.finode.ui

import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.items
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
import app.finode.api.savedCopy
import app.finode.api.HomeView
import app.finode.api.Pending
import app.finode.api.PeopleView
import app.finode.api.TransactionsView
import androidx.compose.ui.text.SpanStyle
import androidx.compose.ui.text.buildAnnotatedString
import androidx.compose.ui.text.withStyle
import app.finode.money.Sign
import app.finode.money.formatMoney
import app.finode.money.signOf
import app.finode.money.signedMoney
import app.finode.money.withCurrency

/** Home: the month's budget at a glance (what is left, per day, and the pace against last month), Next 7 days, Where it
 * went, net worth, a new person's first steps, and the month's latest entries (the owner's choice, 2026-12-13). */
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
        // The phone's copies first, so Home opens at once; the server's answers replace them (2026-12-13).
        val savedHome = savedCopy { api.home(month) }
        val savedList = savedCopy { api.transactions(month) }
        if (savedHome != null && savedList != null) {
            view = savedHome
            recent = savedList
            if (people == null) people = savedCopy { api.people() }
        }
        try {
            coroutineScope {
                // Side by side: one wait, not three in a row.
                val home = async { api.home(month) }
                val list = async { api.transactions(month) }
                val others = async { runCatching { api.people() }.getOrNull() }
                val h = home.await()
                val l = list.await()
                view = h
                recent = l
                others.await()?.let { people = it }
            }
        } catch (e: ApiError) {
            if (view == null) error = e.message
        }
    }
    val v = view
    if (v == null) {
        Box(modifier.fillMaxSize(), contentAlignment = Alignment.TopCenter) {
            val message = error
            if (message != null) LoadError(message) { attempt++ } else Placeholder()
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
                    // Never a month ahead.
                    MonthChip(v.month, thisMonth, max = thisMonth) { month = it.takeIf { picked -> picked != thisMonth } }
                }
            }
        }
        item { Box(Modifier.padding(start = 16.dp, end = 16.dp, top = 4.dp)) { HomeTiles(v, books, open) } }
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
                SectionHeading("Recent", Modifier.padding(horizontal = 16.dp)) {
                    TextButton(onClick = { open("transactions") }) { Text("All transactions", fontWeight = FontWeight.SemiBold) }
                }
            }
            // The first 8, then Show more loads the rest of the month in place.
            // Under a sticky heading per day, as on Transactions and the web (2026-12-13).
            val daySpent = recent?.days.orEmpty().associate { it.date to it.spent }
            byDay(if (showAll) rows else rows.take(8), books, date = { it.date }, key = { it.id }, spent = daySpent) { r ->
                EntryRowView(r, books) { open("entry/${r.id}") }
            }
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
                                        recent = recent?.copy(rows = rows + more.rows, total = more.total, days = recent?.days.orEmpty() + more.days)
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
            val perDay = view.perDay
            if (perDay != null && !over) {
                Text(
                    buildAnnotatedString {
                        append("About ")
                        withStyle(SpanStyle(fontWeight = FontWeight.Bold)) {
                            append(signedMoney(perDay, books.grouping, books.currency, Sign.NONE) + " a day")
                        }
                        append(" for ${view.daysLeft} ${if (view.daysLeft == 1) "day" else "days"}")
                    },
                    color = t.text,
                    fontSize = 16.sp,
                    fontWeight = FontWeight.Medium,
                )
            }
            val pace = view.pace
            if (pace != null) PaceChart(pace, view.month, view.isCurrent, showBudget = true)
            else BudgetBar(g.percent, if (view.isCurrent) g.pace else null, over)
            Text(
                "${if (view.isCurrent) "Spent so far" else "Spent"} ${formatMoney(g.spent, books.grouping)} of ${formatMoney(g.of, books.grouping)}" +
                    versus(view, books),
                color = t.muted,
                fontSize = 13.sp,
            )
        } else {
            Row(verticalAlignment = Alignment.CenterVertically) {
                Text("Spent", color = t.muted, fontSize = 15.sp, modifier = Modifier.weight(1f))
                pill()
            }
            HeroFigure(withCurrency(formatMoney(view.spent, books.grouping), books.currency))
            view.pace?.let { PaceChart(it, view.month, view.isCurrent, showBudget = false) }
            Text("Set up your budget in finode to see what is left to spend", color = t.muted, fontSize = 13.sp)
        }
    }
}

/** " · ₹2,300 less than by 13 Nov" (this month) or " · ₹2,300 more than in November" (a past one); none when equal. */
private fun versus(view: HomeView, books: Books): String {
    val pace = view.pace ?: return ""
    if (pace.lastMonthName.isEmpty()) return ""
    val way = signOf(pace.versusLast)
    if (way == Sign.NONE) return ""
    val day = books.today.takeLast(2).toInt()
    val whenText = if (view.isCurrent) "by $day ${pace.lastMonthName.take(3)}" else "in ${pace.lastMonthName}"
    val amount = signedMoney(pace.versusLast, books.grouping, books.currency, Sign.NONE)
    return " · $amount ${if (way == Sign.OUT) "less" else "more"} than $whenText"
}
