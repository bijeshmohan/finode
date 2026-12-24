package app.finode.ui

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.listSaver
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.api.savedCopy
import app.finode.api.Pending
import app.finode.api.AppliedFilter
import app.finode.api.FilterOptions
import app.finode.api.ListFilter
import app.finode.api.TransactionsView
import app.finode.books.ListPages
import app.finode.money.formatMoney
import app.finode.money.monthName
import app.finode.money.shortDate
import app.finode.money.signOfKind
import app.finode.money.signedMoney
import app.finode.money.withCurrency

/**
 * One month's entries, newest first, under a heading per day; the rest loads as it scrolls. As on the web: the
 * Filter sheet (account, category, merchant, tag) with what is set shown under the title, the count of what matched
 * and what it came to, and what is dated ahead in one card at the top of the current month.
 */
@Composable
fun TransactionsScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit, tag: String? = null) {
    val thisMonth = books.today.substring(0, 7)
    var month by rememberSaveable { mutableStateOf(thisMonth) }
    var filter by rememberSaveable(stateSaver = FilterSaver) { mutableStateOf(ListFilter(tag = tag)) }
    // How many entries scrolling has come to. The whole list is read again with every change to the books, never added
    // to, as on an account's page.
    var shown by rememberSaveable(month, filter) { mutableIntStateOf(0) }
    var moreFailed by remember(month, filter) { mutableStateOf(false) }
    var view by remember { mutableStateOf<TransactionsView?>(null) }
    // The month and filter `view` is of.
    var viewOf by remember { mutableStateOf<Pair<String, ListFilter>?>(null) }
    var error by remember { mutableStateOf<String?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    var filtering by remember { mutableStateOf(false) }
    var upcomingOpen by rememberSaveable { mutableStateOf(false) }
    val t = LocalTokens.current
    // Entries saved offline show at the top of the whole list (not a tag's or a filter's) until finode has them.
    val waiting = rememberWaiting(api).takeIf { tag == null && filter.count == 0 }.orEmpty()
    var chosen by remember { mutableStateOf<Pending?>(null) }
    chosen?.let { WaitingDialog(api, it) { chosen = null } }

    LaunchedEffect(month, changes, attempt, filter, shown) {
        error = null
        // The phone's copy of this month at once; the placeholder only when it has none (2026-12-13).
        val copy = savedCopy { api.transactions(month, shown, filter) }
        if (copy != null) {
            view = copy
            viewOf = month to filter
        } else if (viewOf != month to filter) {
            viewOf = null
        }
        try {
            view = api.transactions(month, shown, filter)
            viewOf = month to filter
            moreFailed = false
        } catch (e: ApiError) {
            val listed = view.takeIf { viewOf != null }
            if (listed == null) error = e.message else moreFailed = listed.rows.size < minOf(shown, listed.total)
        }
    }

    val rows = view?.rows.takeIf { viewOf != null }
    val total = view?.total ?: 0
    // Where the list was when it was left (the page behind another keeps it). While its rows are still being read, a list
    // of its own stands in: one with nothing in it would lose the place.
    val place = rememberLazyListState()
    val start = remember { LazyListState() }
    val upcoming = view?.upcoming.orEmpty()
    val applied = view?.applied.orEmpty()
    // Nothing stands between the title and the days.
    val daysFirst = applied.isEmpty() && waiting.isEmpty() && upcoming.isEmpty() && !rows.isNullOrEmpty()
    LazyColumn(modifier.fillMaxSize(), state = if (rows == null) start else place) {
        item {
            val year = if (month.substring(0, 4) != thisMonth.substring(0, 4)) " ${month.substring(0, 4)}" else ""
            val found = view?.summary
            val count = found?.count ?: total
            val spent = found?.total?.let { " · " + withCurrency(formatMoney(it, books.grouping), books.currency) + " " + found.word } ?: ""
            PageTitle(
                tag ?: "Transactions",
                sub = monthName(month) + year + if (rows != null) " · $count ${if (count == 1) "transaction" else "transactions"}$spent" else "",
                onBack = onBack,
                pinned = daysFirst,
            ) {
                ActionButton("filter", if (filter.count > 0) "Filter · ${filter.count}" else "Filter") { filtering = true }
                MonthChip(month, thisMonth, max = thisMonth) { month = it }
            }
        }
        if (applied.isNotEmpty()) {
            item {
                Column(Modifier.padding(horizontal = 16.dp)) {
                    applied.forEach { a -> AppliedLine(a) { filter = without(filter, a.key) } }
                }
            }
        }
        waitingToSync(books, waiting, first = applied.isEmpty()) { chosen = it }
        if (upcoming.isNotEmpty()) {
            item {
                Box(Modifier.padding(start = 16.dp, end = 16.dp, bottom = 8.dp)) {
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
                                    tint = u.tint,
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
                val message = error
                if (message != null) LoadError(message) { attempt++ } else Placeholder(hero = false, rows = 8)
            }
            list.isEmpty() -> item {
                Text(
                    if (filter.count > 0) "Nothing matches in ${monthName(month)}." else "Nothing recorded in ${monthName(month)}.",
                    color = t.muted,
                    modifier = Modifier.padding(24.dp),
                )
            }
            else -> {
                val daySpent = view?.days.orEmpty().associate { it.date to it.spent }
                val early = if (list.size < total) earlyRow(list)?.id else null
                val more = { shown = list.size + ListPages.PAGE }
                byDay(list, books, date = { it.date }, key = { it.id }, spent = daySpent, first = daysFirst) { row ->
                    if (row.id == early) LaunchedEffect(early) { more() }
                    EntryRowView(row, books) { open("entry/${row.id}") }
                }
                if (list.size < total) loadsMore(list.size, moreFailed, retry = { attempt++ }, more = more)
            }
        }
        item { Spacer(Modifier.height(96.dp)) }
    }
    if (filtering) FilterSheet(api, filter, { filtering = false }) { filter = it; filtering = false }
}

/** What the list is narrowed to, kept while a page is open over it. */
private val FilterSaver = listSaver<ListFilter, String?>(
    save = { listOf(it.account, it.category, it.merchant, it.tag) },
    restore = { (account, category, merchant, tag) -> ListFilter(account, category, merchant, tag) },
)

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
                else -> tags.map { Triple(it.tag, it.tag, "${it.uses} entries") }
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
