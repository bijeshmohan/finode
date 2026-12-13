package app.finode.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.padding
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
import app.finode.widget.WidgetFeed
import androidx.compose.ui.platform.LocalContext
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.key
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.PressInteraction
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import app.finode.entry.Kind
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
        val context = LocalContext.current
        LaunchedEffect(Unit) { WidgetFeed.clear(context) } // signed out: the widgets go back to "Open finode"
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
            val (session, saved) = api.sessionOrSaved()
            val profile = api.profile()
            val currency = profile.currency
            api.outbox?.claim(session.email)
            // Offline, the saved session's day may be days old: the phone's own date stands in until the server answers.
            val today = if (saved) maxOf(session.today, java.time.LocalDate.now().toString()) else session.today
            books = Books(today, currency, groupingFor(currency))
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
    // The + asks which kind first (2026-12-13); the pick opens the Add page, full screen in that kind's colour.
    var askingKind by remember { mutableStateOf(false) }
    var addKind by rememberSaveable { mutableStateOf(Kind.EXPENSE) }
    val startAdd: (Kind) -> Unit = { kind ->
        askingKind = false
        addKind = kind
        stack = ""
        tab = Tab.ADD
    }
    val pageRoute = (page ?: "").substringBefore("/")
    // Holding + goes straight to Expense: the press that outlasts the wait opens it, and its release is not a tap.
    val fabPresses = remember { MutableInteractionSource() }
    var held by remember { mutableStateOf(false) }
    val haptic = LocalHapticFeedback.current
    LaunchedEffect(fabPresses) {
        var holding: Job? = null
        fabPresses.interactions.collect { interaction ->
            when (interaction) {
                is PressInteraction.Press -> {
                    held = false
                    holding = launch {
                        delay(450)
                        held = true
                        haptic.performHapticFeedback(HapticFeedbackType.LongPress)
                        startAdd(Kind.EXPENSE)
                    }
                }
                is PressInteraction.Release, is PressInteraction.Cancel -> holding?.cancel()
            }
        }
    }
    // Add and Edit fill the screen: no navigation bar and no + over them.
    val bare = (page == null && tab == Tab.ADD) || pageRoute == "add" || pageRoute == "edit"

    // The home screen widgets follow the books: read again at the start and after every change.
    val context = LocalContext.current
    LaunchedEffect(changes) { WidgetFeed.refresh(context, api, books.today, books.currency, books.grouping) }

    // A long-press shortcut on the icon: the place it names, over a fresh stack.
    val shortcut by Shortcuts.pending.collectAsState()
    LaunchedEffect(shortcut) {
        when (shortcut) {
            "add" -> startAdd(Kind.EXPENSE) // the long-press shortcut goes straight to Expense, as holding + does
            "budgets" -> { stack = ""; tab = Tab.BUDGETS }
            "transactions" -> { tab = Tab.HOME; stack = "transactions" }
            else -> return@LaunchedEffect
        }
        Shortcuts.taken()
    }

    BackHandler(enabled = page != null || tab != Tab.HOME) {
        if (page != null) back() else tab = Tab.HOME
    }
    val avatar: @Composable () -> Unit = { AvatarButton(who.initial) { open("settings") } }
    val online = rememberOnline()
    var wasOffline by remember { mutableStateOf(false) }
    val waiting = rememberWaiting(api)
    LaunchedEffect(online) {
        if (!online) {
            wasOffline = true
            return@LaunchedEffect
        }
        // Online (at the start, or back): send what was saved offline, then keep a copy of the main screens and the
        // Add screen's choices, so they open the next time there is no network.
        api.outbox?.sync(api)
        if (wasOffline) {
            wasOffline = false
            changes++ // back online: read the books again
        }
        keepForOffline(api)
    }
    // An entry the server now has (sent here or by the background job): the lists read the books again.
    var lastWaiting by remember { mutableIntStateOf(waiting.size) }
    LaunchedEffect(waiting.size) {
        if (waiting.size < lastWaiting) changes++
        lastWaiting = waiting.size
    }

    Scaffold(
        containerColor = t.bg,
        topBar = { if (!online) OfflineBar(waiting.size) },
        snackbarHost = { SnackbarHost(snackbar) },
        floatingActionButton = {
            if (page != "settings" && !bare) {
                MediumFloatingActionButton(
                    onClick = { if (held) held = false else askingKind = true },
                    containerColor = t.text,
                    contentColor = t.onInk,
                    shape = RoundedCornerShape(20.dp),
                    interactionSource = fabPresses,
                ) { FinIcon("plus", size = 28.dp, tint = t.onInk, label = "New transaction") }
            }
        },
        bottomBar = {
            if (!bare) ShortNavigationBar(containerColor = t.container) {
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
        // Every save and delete ends here: a firm tap under the finger (2026-12-12), then the snackbar.
        val haptics = LocalHapticFeedback.current
        val (route, id) = (page ?: "").split("/", limit = 2).let { it[0] to it.getOrElse(1) { "" } }
        val deleted: () -> Unit = {
            changes++
            back()
            haptics.performHapticFeedback(HapticFeedbackType.Confirm)
            scope.launch { snackbar.showSnackbar("Deleted") }
        }
        val done: Done = { message ->
            changes++
            haptics.performHapticFeedback(HapticFeedbackType.Confirm)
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
                haptics.performHapticFeedback(HapticFeedbackType.Confirm)
                scope.launch { snackbar.showSnackbar("Saved") }
            }
            "entry" -> key(changes) { EntryScreen(api, books, id, modifier, back, open, deleted) }
            // A new entry started from somewhere (Pay bill: "add/pay=<card>&amount=<bill>").
            "add" -> AddScreen(api, books, modifier, ask = askOf(id), onBack = back, open = open) { message ->
                changes++
                back()
                haptics.performHapticFeedback(HapticFeedbackType.Confirm)
                scope.launch { snackbar.showSnackbar(message) }
            }
            "edit" -> AddScreen(api, books, modifier, editId = id, onBack = back, open = open) { message ->
                changes++
                back()
                haptics.performHapticFeedback(HapticFeedbackType.Confirm)
                scope.launch { snackbar.showSnackbar(message) }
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
                        else -> askingKind = true
                    }
                }
                Tab.BUDGETS -> BudgetsScreen(api, books, changes, modifier, open, avatar, done)
                Tab.ACCOUNTS -> AccountsScreen(api, books, changes, modifier, open, avatar, done)
                Tab.CATEGORIES -> CategoriesScreen(api, changes, modifier, open, avatar, done)
                // Keyed by the pick, so a page's remembered state can never carry one kind into another.
                Tab.ADD -> key(addKind) {
                    AddScreen(api, books, modifier, onBack = { tab = Tab.HOME }, startKind = addKind) { message ->
                        changes++
                        tab = Tab.HOME
                        haptics.performHapticFeedback(HapticFeedbackType.Confirm)
                        scope.launch { snackbar.showSnackbar(message) }
                    }
                }
            }
        }
    }
    if (askingKind) KindSheet(onDismiss = { askingKind = false }, onPick = startAdd)
}

/** Reads the screens a person opens first, so each has a copy on the phone for when there is no network (the Add
 * screen most of all: its accounts and categories). Failures are left alone: it is only a head start. */
private suspend fun keepForOffline(api: Api) {
    runCatching { api.entryForm() }
    runCatching { api.home() }
    runCatching { api.transactions() }
    runCatching { api.budget() }
    runCatching { api.accounts() }
    runCatching { api.categories("expense") }
}

/** "pay=1&amount=2" as the entry form's query. */
internal fun askOf(query: String): Map<String, String> =
    query.split("&").mapNotNull { part -> part.split("=", limit = 2).takeIf { it.size == 2 }?.let { it[0] to it[1] } }.toMap()
