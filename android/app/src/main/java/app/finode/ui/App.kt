package app.finode.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.MediumFloatingActionButton
import androidx.compose.material3.Scaffold
import androidx.compose.material3.ShortNavigationBar
import androidx.compose.material3.ShortNavigationBarItem
import androidx.compose.material3.ShortNavigationBarItemDefaults
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.lock.AppLock
import app.finode.money.groupingFor
import kotlinx.coroutines.launch

private enum class Tab(val label: String, val icon: String) {
    HOME("Home", "home"),
    BUDGETS("Budgets", "budget"),
    ACCOUNTS("Accounts", "accounts"),
    CATEGORIES("Categories", "tag"),
    ADD("Add", "plus"),
}


/** Sign-in until there is a session; then the tabs, with the Add button on every screen. */
@Composable
fun App(api: Api) {
    val signedIn by api.signedIn.collectAsState()
    if (!signedIn) {
        SignInScreen(api)
        return
    }
    val locked by AppLock.locked.collectAsState()
    if (locked) {
        LockScreen()
        return
    }
    var books by remember { mutableStateOf<Books?>(null) }
    var who by remember { mutableStateOf(Who(null, "·")) }
    var error by remember { mutableStateOf<String?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    LaunchedEffect(attempt) {
        error = null
        try {
            val session = api.session()
            val profile = api.profile()
            val currency = profile.currency
            books = Books(session.today, currency, groupingFor(currency))
            who = Who(session.email, (profile.firstName ?: session.email)?.firstOrNull()?.uppercase() ?: "·")
        } catch (e: ApiError) {
            error = e.message
        }
    }
    val ready = books
    if (ready == null) {
        Centered {
            val message = error
            if (message != null) LoadError(message) { attempt++ } else CircularProgressIndicator()
        }
        return
    }
    Tabs(api, ready, who) { attempt++ }
}

private data class Who(val email: String?, val initial: String)

// The navigation of the Android design (Material 3 Expressive): a short navigation bar with the four places, and the
// Add button floating above it on every screen (the owner's choice, 2026-12-07: next to the bar, not in it).
@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
private fun Tabs(api: Api, books: Books, who: Who, onProfileChanged: () -> Unit) {
    var tab by rememberSaveable { mutableStateOf(Tab.HOME) }
    // Pages opened over the tab, newest last ("transactions", "account/<id>"…), joined by "|" so they survive a rotation.
    var stack by rememberSaveable { mutableStateOf("") }
    val pages = stack.split("|").filter { it.isNotEmpty() }
    val page = pages.lastOrNull()
    val open: Open = { route -> stack = (pages + route).joinToString("|") }
    val back: () -> Unit = { stack = pages.dropLast(1).joinToString("|") }
    // Bumped after a save, so the lists read the books again.
    var changes by rememberSaveable { mutableIntStateOf(0) }
    val snackbar = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()
    val t = LocalTokens.current

    BackHandler(enabled = page != null || tab != Tab.HOME) {
        if (page != null) back() else tab = Tab.HOME
    }
    val avatar: @Composable () -> Unit = { AvatarButton(who.initial) { open("settings") } }
    val online = rememberOnline()
    var wasOffline by remember { mutableStateOf(false) }
    LaunchedEffect(online) {
        if (!online) wasOffline = true
        else if (wasOffline) {
            wasOffline = false
            changes++ // back online: read the books again
        }
    }

    Scaffold(
        containerColor = t.bg,
        topBar = { if (!online) OfflineBar() },
        snackbarHost = { SnackbarHost(snackbar) },
        floatingActionButton = {
            if (page != "settings") {
                MediumFloatingActionButton(
                    onClick = {
                        stack = ""
                        tab = Tab.ADD
                    },
                    containerColor = t.text,
                    contentColor = t.onInk,
                    shape = if (tab == Tab.ADD && page == null) CircleShape else RoundedCornerShape(20.dp),
                ) { FinIcon("plus", size = 28.dp, tint = t.onInk, label = "New transaction") }
            }
        },
        bottomBar = {
            ShortNavigationBar(containerColor = t.container) {
                Tab.entries.filter { it != Tab.ADD }.forEach { item ->
                    val on = tab == item && page == null
                    ShortNavigationBarItem(
                        selected = on,
                        onClick = {
                            stack = ""
                            tab = item
                        },
                        icon = { FinIcon(item.icon, tint = if (on) t.onInk else t.muted) },
                        label = { Text(item.label) },
                        colors = ShortNavigationBarItemDefaults.colors().copy(selectedIndicatorColor = t.text),
                    )
                }
            }
        },
    ) { padding ->
        val modifier = Modifier.padding(padding)
        val (route, id) = (page ?: "").split("/", limit = 2).let { it[0] to it.getOrElse(1) { "" } }
        val deleted: () -> Unit = {
            changes++
            back()
            scope.launch { snackbar.showSnackbar("Deleted") }
        }
        val done: Done = { message ->
            changes++
            scope.launch { snackbar.showSnackbar(message) }
        }
        when (route) {
            "transactions" -> TransactionsScreen(api, books, changes, modifier, open, back)
            "settings" -> SettingsScreen(api, books, who.email, modifier, open, back, onProfileChanged, done, onSignOut = { api.signOut() })
            "tags" -> TagsScreen(api, books, changes, modifier, open, back, done)
            "tag" -> TransactionsScreen(api, books, changes, modifier, open, back, tag = id)
            "recurring" -> RecurringScreen(api, books, changes, modifier, open, back, done)
            // The recurring form: "rule/new" makes one, "rule/<id>" changes one.
            "rule" -> RuleEditScreen(api, books, id.takeIf { it != "new" }, modifier, onBack = back) {
                changes++
                back()
                scope.launch { snackbar.showSnackbar("Saved") }
            }
            "entry" -> key(changes) { EntryScreen(api, books, id, modifier, back, open, deleted) }
            // A new entry started from somewhere (Pay bill: "add/pay=<card>&amount=<bill>").
            "add" -> AddScreen(api, books, modifier, ask = askOf(id), onBack = back, open = open) {
                changes++
                back()
                scope.launch { snackbar.showSnackbar("Saved") }
            }
            "edit" -> AddScreen(api, books, modifier, editId = id, onBack = back, open = open) {
                changes++
                back()
                scope.launch { snackbar.showSnackbar("Saved") }
            }
            "account" -> AccountScreen(api, books, id, changes, modifier, open, back, done)
            "category" -> CategoryScreen(api, books, id, changes, modifier, open, back, done)
            "people" -> PeopleScreen(api, books, changes, modifier, open, back, done)
            "person" -> PersonScreen(api, books, id, changes, modifier, open, back, done)
            "todo" -> TodoScreen(api, books, changes, modifier, open, back)
            else -> when (tab) {
                Tab.HOME -> HomeScreen(api, books, changes, modifier, open, avatar) { step ->
                    when (step) {
                        "account" -> tab = Tab.ACCOUNTS
                        "budget" -> tab = Tab.BUDGETS
                        else -> tab = Tab.ADD
                    }
                }
                Tab.BUDGETS -> BudgetsScreen(api, books, changes, modifier, open, avatar, done)
                Tab.ACCOUNTS -> AccountsScreen(api, books, changes, modifier, open, avatar, done)
                Tab.CATEGORIES -> CategoriesScreen(api, changes, modifier, open, avatar, done)
                Tab.ADD -> AddScreen(api, books, modifier) {
                    changes++
                    tab = Tab.HOME
                    scope.launch { snackbar.showSnackbar("Saved") }
                }
            }
        }
    }
}

/** "pay=1&amount=2" as the entry form's query. */
internal fun askOf(query: String): Map<String, String> =
    query.split("&").mapNotNull { part -> part.split("=", limit = 2).takeIf { it.size == 2 }?.let { it[0] to it[1] } }.toMap()
