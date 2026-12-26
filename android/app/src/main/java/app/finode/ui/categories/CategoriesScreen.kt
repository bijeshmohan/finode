package app.finode.ui.categories

import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.PrimaryTabRow
import androidx.compose.material3.Tab as MaterialTab
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.finode.data.api.Api
import app.finode.data.api.CategoriesView
import app.finode.ui.components.ActionButton
import app.finode.ui.components.Done
import app.finode.ui.components.EmptyAction
import app.finode.ui.components.EmptyPage
import app.finode.ui.components.ListPiece
import app.finode.ui.components.ListRow
import app.finode.ui.components.Loaded
import app.finode.ui.components.Open
import app.finode.ui.components.Page
import app.finode.ui.components.emptyPage
import kotlinx.coroutines.launch

/** Categories: what money comes in as and goes on, each kind's list under its own tab, right under the top bar, as
 * Google lays out two lists of one level (the owner's choice, 2026-12-25); a swipe goes to the other. Envelopes are
 * apart. Only the + by the title adds a category, with no line for it after the list. A category opens its own page, the
 * only place it is changed or deleted (the owner's choices, 2026-12-24). */
@OptIn(ExperimentalMaterial3Api::class)
@Composable
fun CategoriesScreen(api: Api, changes: Int, modifier: Modifier, open: Open, avatar: @Composable () -> Unit, done: Done) {
    val kinds = listOf("income" to "Income", "expense" to "Expense")
    val pager = rememberPagerState { kinds.size }
    val scope = rememberCoroutineScope()
    var adding by rememberSaveable { mutableStateOf(false) }
    if (adding) NewCategorySheet(api, kinds[pager.currentPage].first, { adding = false }, done)
    Page(
        modifier,
        "Categories",
        actions = {
            ActionButton("plus", "New category") { adding = true }
            avatar()
        },
        tabs = { ground ->
            PrimaryTabRow(selectedTabIndex = pager.currentPage, containerColor = ground) {
                kinds.forEachIndexed { i, (_, label) ->
                    MaterialTab(
                        selected = pager.currentPage == i,
                        onClick = { scope.launch { pager.animateScrollToPage(i) } },
                        text = { Text(label) },
                        unselectedContentColor = MaterialTheme.colorScheme.onSurfaceVariant,
                    )
                }
            }
        },
    ) {
        // Both lists are kept, so that a swipe never waits for one and each keeps its place.
        HorizontalPager(pager, Modifier.fillMaxSize().consumeWindowInsets(WindowInsets.statusBars), beyondViewportPageCount = 1) { page ->
            val kind = kinds[page].first
            Loaded(changes, load = { api.categories(kind) }) { v: CategoriesView -> CategoryList(kind, v, open) { adding = true } }
        }
    }
}

/** One kind's categories by name, with room at the bottom for the Add button. */
@Composable
private fun CategoryList(kind: String, v: CategoriesView, open: Open, add: () -> Unit) {
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(top = 16.dp, bottom = 96.dp)) {
        if (v.rows.isEmpty()) {
            emptyPage {
                EmptyPage(
                    "tag",
                    "No $kind categories",
                    if (kind == "income") "Say where money comes from, such as Salary." else "Say what money went on, such as Food.",
                    EmptyAction("Add category", onClick = add),
                )
            }
        }
        itemsIndexed(v.rows, key = { _, x -> x.id }) { i, c ->
            ListPiece(i, v.rows.size) {
                ListRow(icon = c.icon.ifEmpty { null }, title = c.name, line = null, onClick = { open("category/${c.id}") }, tint = c.tint)
            }
        }
    }
}
