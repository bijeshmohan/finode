package app.finode.ui

import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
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
import app.finode.api.TransactionRow
import app.finode.money.monthName
import kotlinx.coroutines.launch
import java.time.YearMonth

/** One month's entries, newest first, under a heading per day; "Show more" reads the next page. */
@Composable
fun TransactionsScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, onBack: () -> Unit, tag: String? = null) {
    val thisMonth = books.today.substring(0, 7)
    var month by rememberSaveable { mutableStateOf(thisMonth) }
    var rows by remember { mutableStateOf<List<TransactionRow>?>(null) }
    var total by remember { mutableIntStateOf(0) }
    var error by remember { mutableStateOf<String?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    var loadingMore by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    val t = LocalTokens.current

    LaunchedEffect(month, changes, attempt) {
        rows = null
        error = null
        try {
            val view = api.transactions(month, tag = tag)
            rows = view.rows
            total = view.total
        } catch (e: ApiError) {
            error = e.message
        }
    }

    LazyColumn(modifier.fillMaxSize()) {
        item {
            val year = if (month.substring(0, 4) != thisMonth.substring(0, 4)) " ${month.substring(0, 4)}" else ""
            PageTitle(
                if (tag != null) "#$tag" else "Transactions",
                sub = monthName(month) + year + if (rows != null) " · $total ${if (total == 1) "entry" else "entries"}" else "",
                onBack = onBack,
            ) {
                ActionButton("back", "Earlier month") { month = YearMonth.parse(month).minusMonths(1).toString() }
                if (month < thisMonth) {
                    ActionButton("chevron-right", "Later month") { month = YearMonth.parse(month).plusMonths(1).toString() }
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
                Text("Nothing recorded in ${monthName(month)}.", color = t.muted, modifier = Modifier.padding(24.dp))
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
                                            val more = api.transactions(month, offset = list.size, tag = tag)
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
}
