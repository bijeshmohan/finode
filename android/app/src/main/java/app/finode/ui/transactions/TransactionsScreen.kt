package app.finode.ui.transactions

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.DropdownMenu
import androidx.compose.material3.DropdownMenuItem
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.SegmentedListItem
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
import app.finode.data.api.Api
import app.finode.data.api.ApiError
import app.finode.data.api.AppliedFilter
import app.finode.data.api.FilterOptions
import app.finode.data.api.ListFilter
import app.finode.data.api.TransactionsView
import app.finode.data.api.savedCopy
import app.finode.data.books.ListPages
import app.finode.money.formatMoney
import app.finode.money.longDate
import app.finode.money.monthLabel
import app.finode.money.monthName
import app.finode.money.shortDate
import app.finode.money.signOfKind
import app.finode.money.signedMoney
import app.finode.money.withCurrency
import app.finode.ui.app.RECORD
import app.finode.ui.components.ActionButton
import app.finode.ui.components.ActionButtons
import app.finode.ui.components.ActionSheet
import app.finode.ui.components.Books
import app.finode.ui.components.Done
import app.finode.ui.components.EmptyAction
import app.finode.ui.components.EmptyPage
import app.finode.ui.components.EntryRowView
import app.finode.ui.components.FinIcon
import app.finode.ui.components.GroupButton
import app.finode.ui.components.HeroCard
import app.finode.ui.components.KindToggle
import app.finode.ui.components.ListRow
import app.finode.ui.components.LoadError
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.Open
import app.finode.ui.components.PageList
import app.finode.ui.components.PeriodBars
import app.finode.ui.components.PieceColumn
import app.finode.ui.components.Placeholder
import app.finode.ui.components.SheetData
import app.finode.ui.components.byDay
import app.finode.ui.components.earlyRow
import app.finode.ui.components.emptyPage
import app.finode.ui.components.figureColorOf
import app.finode.ui.components.lineText
import app.finode.ui.components.loadsMore
import app.finode.ui.components.monthBarsOf
import app.finode.ui.components.pieceColors
import app.finode.ui.components.pieceShapes
import app.finode.ui.components.quietMonth
import app.finode.ui.components.rememberSaving
import app.finode.ui.entry.FilledField
import app.finode.ui.tags.DeleteTagDialog
import app.finode.ui.tags.RenameTagFields

/**
 * One month's entries, newest first, under a heading per day; the rest loads as it scrolls. As on the web: the
 * Filter sheet (account, category, merchant, tag) with what is set shown under the title, the count of what matched
 * and what it came to, and what is dated ahead in one card at the top of the current month. With a [tag] it is that tag's
 * own page: the month, then a menu that filters, renames (or merges) and deletes it (the owner's ask, 2026-12-25); [onTag]
 * hears what it is called.
 */
@Composable
fun TransactionsScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, onBack: (() -> Unit)?, tag: String? = null, done: Done = {}, onTag: (String) -> Unit = {}) {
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
    // The tag's name: another once it is renamed here.
    var called by rememberSaveable { mutableStateOf(tag) }
    LaunchedEffect(called) { called?.let(onTag) }
    var menu by remember { mutableStateOf(false) }
    var renaming by rememberSaveable { mutableStateOf(false) }
    var deleting by remember { mutableStateOf(false) }
    val saving = rememberSaving()
    var upcomingOpen by rememberSaveable { mutableStateOf(false) }
    val t = LocalTokens.current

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
    // The bars stay while another month's rows are read; which of them are seen is the page's.
    val bars = monthBarsOf(view?.months.orEmpty())
    val barsAt = rememberLazyListState()
    val upcoming = view?.upcoming.orEmpty()
    val applied = view?.applied.orEmpty()
    // Nothing stands between the title and the days.
    val daysFirst = bars.isEmpty() && applied.isEmpty() && upcoming.isEmpty() && !rows.isNullOrEmpty()
    val year = if (month.substring(0, 4) != thisMonth.substring(0, 4)) " ${month.substring(0, 4)}" else ""
    val found = view?.summary
    val count = found?.count ?: total
    val spent = found?.total?.let { " · " + withCurrency(formatMoney(it, books.grouping), books.currency) + " " + found.word } ?: ""
    PageList(
        modifier,
        called ?: "Transactions",
        sub = monthName(month) + year + if (rows != null) " · $count ${if (count == 1) "transaction" else "transactions"}$spent" else "",
        onBack = onBack,
        actions = {
            if (called == null) ActionButton("filter", if (filter.count > 0) "Filter · ${filter.count}" else "Filter") { filtering = true }
            // A tag's bar is an account's, a category's and an envelope's: what can be done.
            if (called != null) Box {
                ActionButton("more", "More") { menu = true }
                DropdownMenu(expanded = menu, onDismissRequest = { menu = false }) {
                    DropdownMenuItem(text = { Text("Filter") }, onClick = { menu = false; filtering = true })
                    DropdownMenuItem(text = { Text("Rename or merge") }, onClick = { menu = false; saving.problem = null; renaming = true })
                    DropdownMenuItem(text = { Text("Delete tag", color = t.danger) }, onClick = { menu = false; deleting = true })
                }
            }
        },
        state = if (rows == null) start else place,
    ) {
        // A rename says what went wrong in its sheet.
        if (!renaming) saving.problem?.let { item { Text(it, color = t.danger, modifier = Modifier.padding(horizontal = 16.dp)) } }
        if (bars.isNotEmpty()) {
            item(key = "months") {
                PeriodBars(bars, month, books, barsAt, Modifier.padding(start = 16.dp, end = 16.dp, bottom = 8.dp)) { month = it }
            }
        }
        if (applied.isNotEmpty()) {
            item {
                Column(Modifier.padding(horizontal = 16.dp)) {
                    applied.forEach { a -> AppliedLine(a) { filter = without(filter, a.key) } }
                }
            }
        }
        if (upcoming.isNotEmpty()) {
            item {
                Box(Modifier.padding(start = 16.dp, end = 16.dp, bottom = 8.dp)) {
                    HeroCard {
                        Row(Modifier.fillMaxWidth().clickable { upcomingOpen = !upcomingOpen }, verticalAlignment = Alignment.CenterVertically) {
                            Text(
                                "${upcoming.size} upcoming" + (view?.upcomingTotal?.let { " · " + withCurrency(formatMoney(it, books.grouping), books.currency) + " in all" } ?: ""),
                                color = t.text,
                                style = MaterialTheme.typography.bodyLarge,
                                modifier = Modifier.weight(1f),
                            )
                            Text(if (upcomingOpen) "Hide" else "Show", color = t.muted, style = MaterialTheme.typography.bodyMedium)
                        }
                        if (upcomingOpen) {
                            PieceColumn(upcoming) { u ->
                                ListRow(
                                    icon = u.icon.ifEmpty { null },
                                    title = u.title,
                                    line = shortDate(u.date, books.today) + " · " + lineText(u.line),
                                    figure = signedMoney(u.amount, books.grouping, books.currency, signOfKind(u.kind)),
                                    figureColor = figureColorOf(u.kind),
                                    onClick = { open("entry/${u.id}") },
                                    tint = u.tint,
                                    bare = true,
                                )
                            }
                        }
                    }
                }
            }
        }
        val list = rows
        when {
            list == null -> {
                val message = error
                if (message != null) emptyPage { LoadError(message) { attempt++ } } else item { Placeholder(hero = false, rows = 8) }
            }
            list.isEmpty() -> emptyPage(alone = bars.isEmpty() && applied.isEmpty() && upcoming.isEmpty()) {
                val empty = emptyMonth(view!!, books.today, called)
                EmptyPage(
                    empty.icon,
                    empty.title,
                    empty.text,
                    when (val way = empty.way) {
                        EmptyWay.Record -> EmptyAction("Record a transaction") { open(RECORD) }
                        is EmptyWay.Clear -> EmptyAction(if (way.many) "Clear filters" else "Clear filter", quiet = true) { filter = ListFilter() }
                        is EmptyWay.Month -> EmptyAction("Go to ${monthLabel(way.month, thisMonth)}", quiet = true) { month = way.month }
                        null -> null
                    },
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
    }
    if (filtering) FilterSheet(api, filter, { filtering = false }) { filter = it; filtering = false }
    val name = called ?: return
    if (renaming) {
        ActionSheet("Rename tag", { renaming = false }) {
            RenameTagFields(name, saving) { to ->
                saving.run {
                    val now = api.renameTag(name, to)
                    if (filter.tag == name) filter = filter.copy(tag = now)
                    called = now
                    renaming = false
                    done("Tag renamed")
                }
            }
        }
    }
    if (deleting) {
        DeleteTagDialog(name, { deleting = false }) {
            deleting = false
            saving.run {
                api.deleteTag(name)
                onBack?.invoke()
                done("Tag deleted")
            }
        }
    }
}

/** The one way on from a month's list that has nothing. */
sealed interface EmptyWay {
    data object Record : EmptyWay
    data class Clear(val many: Boolean) : EmptyWay
    data class Month(val month: String) : EmptyWay
}

class EmptyMonth(val icon: String, val title: String, val text: String, val way: EmptyWay?)

/** What a month's list says when it has nothing: a filter that finds nothing is named, a month without entries leads to
 * the nearest that has some, and with nothing recorded at all the page says what it is for. [tag]: the list is a tag's
 * own page, which stays on its tag. */
fun emptyMonth(view: TransactionsView, today: String, tag: String?): EmptyMonth {
    val thisMonth = today.substring(0, 7)
    val name = monthLabel(view.month, thisMonth)
    val only = view.applied.firstOrNull()
    if (only != null) {
        val many = view.applied.size > 1
        val used = view.nearest
        if (!many && only.key == "tag" && used != null) {
            // A tag's list is a page of its own: its quiet month says where the tag was used, as a category's does.
            val says = quietMonth(view.month, used, today, "${only.name} transaction")
            return EmptyMonth("calendar", says.title, says.text, EmptyWay.Month(used.substring(0, 7)))
        }
        val title = if (many) "Nothing matches in $name" else "No ${only.name} in $name"
        if (!many && only.key == "tag" && only.name == tag) return EmptyMonth("search", title, "Nothing up to today has it.", null)
        val off = "take the ${if (many) "filters" else "filter"} off"
        // With no months at all, nothing matches in any of them.
        val says = if (view.months.isNotEmpty()) "Choose another month, or $off." else "Nothing matches in any month: $off to see the rest."
        return EmptyMonth("search", title, says, EmptyWay.Clear(many))
    }
    val nearest = view.nearest
        ?: return EmptyMonth("list", "No transactions yet", "What you spend, earn and move between accounts shows here.", EmptyWay.Record)
    val there = nearest.substring(0, 7)
    val day = longDate(nearest, today)
    val text = when {
        there > view.month -> "Your first transaction was on $day."
        view.month == thisMonth -> "Your last transaction was on $day."
        else -> "The last one before it was on $day."
    }
    return EmptyMonth("calendar", "Nothing in $name", text, EmptyWay.Month(there))
}

/** What each of the Filter sheet's lists says while there is nothing in it to choose. */
private val NO_CHOICES = mapOf(
    "account" to "No accounts yet.",
    "category" to "No categories yet.",
    "merchant" to "No merchants yet. A payee you record shows here.",
    "tag" to "No tags yet. A tag you add to a transaction shows here.",
)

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
        Text("${a.label}: ${a.name}", color = t.text, style = MaterialTheme.typography.bodyMedium, modifier = Modifier.weight(1f))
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
                PieceColumn(choices.take(60)) { (id, name, sub) ->
                    SegmentedListItem(
                        selected = chosen == id,
                        onClick = {
                            val pick = if (chosen == id) null else id
                            draft = when (tab) {
                                "account" -> draft.copy(account = pick)
                                "category" -> draft.copy(category = pick)
                                "merchant" -> draft.copy(merchant = pick)
                                else -> draft.copy(tag = pick)
                            }
                        },
                        shapes = pieceShapes(),
                        colors = pieceColors(),
                        supportingContent = if (sub.isEmpty()) null else ({ Text(sub) }),
                        trailingContent = if (chosen == id) ({ FinIcon("check", label = "Chosen") }) else null,
                    ) { Text(name) }
                }
                if (choices.isEmpty()) Text(if (q.isEmpty()) NO_CHOICES.getValue(tab) else "No match for “${search.trim()}”.", color = t.muted)
            }
        }
        ActionButtons(
            listOf(
                GroupButton("Show results", primary = true) { apply(draft) },
                GroupButton("Clear all") { apply(ListFilter()) },
            ),
        )
    }
}
