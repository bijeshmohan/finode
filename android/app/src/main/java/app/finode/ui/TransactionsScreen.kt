package app.finode.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.api.Pending
import app.finode.api.AppliedFilter
import app.finode.api.FilterOptions
import app.finode.api.ListFilter
import app.finode.api.TransactionRow
import app.finode.api.TransactionsView
import app.finode.money.formatMoney
import app.finode.money.monthName
import app.finode.money.shortDate
import app.finode.money.signOfKind
import app.finode.money.signedMoney
import app.finode.money.withCurrency
import kotlinx.coroutines.launch
import java.time.YearMonth

/**
 * One month's entries, newest first, under a heading per day; "Show more" reads the next page. As on the web: the
 * Filter sheet (account, category, merchant, tag) with what is set shown under the title, the count of what matched
 * and what it came to, and what is dated ahead in one card at the top of the current month.
 */
@Composable
fun TransactionsScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit, tag: String? = null) {
    val thisMonth = books.today.substring(0, 7)
    var month by rememberSaveable { mutableStateOf(thisMonth) }
    var filter by remember { mutableStateOf(ListFilter(tag = tag)) }
    var view by remember { mutableStateOf<TransactionsView?>(null) }
    var rows by remember { mutableStateOf<List<TransactionRow>?>(null) }
    var total by remember { mutableIntStateOf(0) }
    var error by remember { mutableStateOf<String?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    var loadingMore by remember { mutableStateOf(false) }
    var filtering by remember { mutableStateOf(false) }
    var upcomingOpen by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val t = LocalTokens.current
    // Entries saved offline show at the top of the whole list (not a tag's or a filter's) until finode has them.
    val waiting = rememberWaiting(api).takeIf { tag == null && filter.count == 0 }.orEmpty()
    var chosen by remember { mutableStateOf<Pending?>(null) }
    chosen?.let { WaitingDialog(api, it) { chosen = null } }

    LaunchedEffect(month, changes, attempt, filter) {
        rows = null
        error = null
        try {
            val v = api.transactions(month, filter = filter)
            view = v
            rows = v.rows
            total = v.total
        } catch (e: ApiError) {
            error = e.message
        }
    }

    LazyColumn(modifier.fillMaxSize()) {
        item {
            val year = if (month.substring(0, 4) != thisMonth.substring(0, 4)) " ${month.substring(0, 4)}" else ""
            val found = view?.summary
            val count = found?.count ?: total
            val spent = found?.total?.let { " · " + withCurrency(formatMoney(it, books.grouping), books.currency) + " " + found.word } ?: ""
            PageTitle(
                if (tag != null) "#$tag" else "Transactions",
                sub = monthName(month) + year + if (rows != null) " · $count ${if (count == 1) "transaction" else "transactions"}$spent" else "",
                onBack = onBack,
            ) {
                ActionButton("filter", if (filter.count > 0) "Filter · ${filter.count}" else "Filter") { filtering = true }
                ActionButton("back", "Earlier month") { month = YearMonth.parse(month).minusMonths(1).toString() }
                if (month < thisMonth) {
                    ActionButton("chevron-right", "Later month") { month = YearMonth.parse(month).plusMonths(1).toString() }
                }
            }
        }
        view?.applied?.takeIf { it.isNotEmpty() }?.let { applied ->
            item {
                Column(Modifier.padding(horizontal = 16.dp)) {
                    applied.forEach { a -> AppliedLine(a) { filter = without(filter, a.key) } }
                }
            }
        }
        waitingToSync(books, waiting) { chosen = it }
        val upcoming = view?.upcoming.orEmpty()
        if (upcoming.isNotEmpty()) {
            item {
                Box(Modifier.padding(horizontal = 16.dp, vertical = 8.dp)) {
                    HeroCard {
                        Row(Modifier.fillMaxWidth().clickable { upcomingOpen = !upcomingOpen }, verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                "${upcoming.size} upcoming" + (view?.upcomingTotal?.let { " · " + withCurrency(formatMoney(it, books.grouping), books.currency) + " in all" } ?: ""),
                                color = t.text,
                                fontSize = 15.sp,
                                modifier = Modifier.weight(1f),
                            )
                            Text(if (upcomingOpen) "Hide" else "Show", color = t.muted, fontSize = 14.sp)
                        }
                        if (upcomingOpen) {
                            upcoming.forEach { u ->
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
                }
            }
        }
        val list = rows
        when {
            list == null -> item {
                Box(Modifier.fillMaxWidth().padding(32.dp), contentAlignment = Alignment.Center) {
                    val message = error
                    if (message != null) LoadError(message) { attempt++ } else CircularProgressIndicator()
                }
            }
            list.isEmpty() -> item {
                Text(
                    if (filter.count > 0) "Nothing matches in ${monthName(month)}." else "Nothing recorded in ${monthName(month)}.",
                    color = t.muted,
                    modifier = Modifier.padding(24.dp),
                )
            }
            else -> {
                list.groupBy { it.date }.forEach { (date, dayRows) ->
                    item(key = "day-$date") { Box(Modifier.padding(horizontal = 16.dp)) { DayHeading(date, books) } }
                    dayRows.forEach { row -> item(key = row.id) { Box(Modifier.padding(horizontal = 16.dp)) { EntryRowView(row, books) { open("entry/${row.id}") } } } }
                }
                if (list.size < total) {
                    item {
                        Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center) {
                            TextButton(
                                enabled = !loadingMore,
                                onClick = {
                                    loadingMore = true
                                    scope.launch {
                                        try {
                                            val more = api.transactions(month, offset = list.size, filter = filter)
                                            rows = list + more.rows
                                            total = more.total
                                        } catch (e: ApiError) {
                                            error = e.message
                                        } finally {
                                            loadingMore = false
                                        }
                                    }
                                },
                            ) { Text("Show more (${total - list.size})") }
                        }
                    }
                }
            }
        }
        item { Spacer(Modifier.height(96.dp)) }
    }
    if (filtering) FilterSheet(api, filter, { filtering = false }) { filter = it; filtering = false }
}

private fun without(filter: ListFilter, key: String): ListFilter = when (key) {
    "account" -> filter.copy(account = null)
    "category" -> filter.copy(category = null)
    "merchant" -> filter.copy(merchant = null)
    else -> filter.copy(tag = null)
}

@Composable
private fun AppliedLine(a: AppliedFilter, onClear: () -> Unit) {
    val t = LocalTokens.current
    Row(Modifier.fillMaxWidth().padding(vertical = 2.dp), verticalAlignment = Alignment.CenterVertically) {
        Text("${a.label}: ${a.name}", color = t.text, fontSize = 14.sp, modifier = Modifier.weight(1f))
        ActionButton("close", "Clear ${a.label}", onClear)
    }
}

/** The Filter sheet: Account, Category, Merchant and Tag, each a list you can search; one choice each. */
@Composable
private fun FilterSheet(api: Api, current: ListFilter, onDismiss: () -> Unit, apply: (ListFilter) -> Unit) {
    val t = LocalTokens.current
    var draft by remember { mutableStateOf(current) }
    var tab by remember { mutableStateOf("account") }
    var search by remember { mutableStateOf("") }
    ActionSheet("Filter", onDismiss) {
        KindToggle(listOf("account" to "Account", "category" to "Category", "merchant" to "Merchant", "tag" to "Tag"), tab) {
            tab = it
            search = ""
        }
        FilledField(search, { search = it }, label = { Text("Search") }, singleLine = true, modifier = Modifier.fillMaxWidth())
        SheetData("filters", load = { Pair(api.transactionFilters(), api.tags()) }) { (options: FilterOptions, tags) ->
            val q = search.trim().lowercase()
            val choices: List<Triple<String, String, String>> = when (tab) {
                "account" -> options.accounts.map { Triple(it.id, it.name, it.sub) }
                "category" -> options.categories.map { Triple(it.id, it.name, it.sub) }
                "merchant" -> options.merchants.map { Triple(it, it, "") }
                else -> tags.map { Triple(it.tag, "#${it.tag}", "${it.uses} entries") }
            }.filter { q.isEmpty() || it.second.lowercase().contains(q) }
            val chosen = when (tab) {
                "account" -> draft.account
                "category" -> draft.category
                "merchant" -> draft.merchant
                else -> draft.tag
            }
            Column {
                choices.take(60).forEach { (id, name, sub) ->
                    Row(
                        Modifier.fillMaxWidth().clickable {
                            val pick = if (chosen == id) null else id
                            draft = when (tab) {
                                "account" -> draft.copy(account = pick)
                                "category" -> draft.copy(category = pick)
                                "merchant" -> draft.copy(merchant = pick)
                                else -> draft.copy(tag = pick)
                            }
                        }.padding(vertical = 10.dp),
                        verticalAlignment = Alignment.CenterVertically,
                    ) {
                        Column(Modifier.weight(1f)) {
                            Text(name, color = t.text, fontSize = 16.sp)
                            if (sub.isNotEmpty()) Text(sub, color = t.muted, fontSize = 13.sp)
                        }
                        if (chosen == id) Text("✓", color = t.text, fontSize = 18.sp)
                    }
                }
                if (choices.isEmpty()) Text("Nothing here.", color = t.muted)
            }
        }
        ConnectedButtons(
            listOf(
                GroupButton("Show results", primary = true) { apply(draft) },
                GroupButton("Clear all") { apply(ListFilter()) },
            ),
        )
    }
}
