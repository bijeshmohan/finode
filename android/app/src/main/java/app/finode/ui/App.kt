package app.finode.ui

import androidx.activity.compose.BackHandler
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.AlertDialog
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.TextButton
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.Icon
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
import androidx.compose.runtime.saveable.rememberSaveableStateHolder
import androidx.compose.runtime.setValue
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.res.painterResource
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.interaction.PressInteraction
import kotlinx.coroutines.Job
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import app.finode.entry.Kind
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import app.finode.R
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.api.Prefetch
import app.finode.api.ProfileRead
import app.finode.api.SessionRead
import app.finode.books.unsent
import app.finode.api.savedCopy
import app.finode.lock.AppLock
import app.finode.money.groupingFor
import kotlinx.coroutines.launch

/** The tabs in the owner's order (2026-12-23); Home is put off for the first release. */
private enum class Tab(val label: String, val icon: String?) {
    // Envelopes (2026-12-17, classic envelopes) in Budgets' place; the name stays for the "budgets" shortcut.
    BUDGETS("Envelopes", "budget"),
    ACCOUNTS("Accounts", "accounts"),
    CATEGORIES("Categories", "tag"),
    TAGS("Tags", null),
    ADD("Add", "plus"),
}


/** A tab's icon: finode's own, but Tags takes Material Symbols' own # ("tag"). */
@Composable
private fun TabIcon(tab: Tab, tint: Color) {
    if (tab.icon == null) {
        Icon(painterResource(R.drawable.ic_tab_tags), contentDescription = null, tint = tint, modifier = Modifier.size(24.dp))
    } else {
        FinIcon(tab.icon, tint = tint)
    }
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
        // Who is signed in and how they write money. A saved session's day may be days old: the phone's own date
        // stands in until the server answers.
        fun take(session: SessionRead, profile: ProfileRead, saved: Boolean) {
            val currency = profile.currency
            val today = if (saved) maxOf(session.today, java.time.LocalDate.now().toString()) else session.today
            books = Books(today, currency, groupingFor(currency))
            who = Who(session.email, (profile.firstName ?: session.email)?.firstOrNull()?.uppercase() ?: "·")
        }
        // The tabs open at once on what the phone kept from the last run, and take the server's answer when it comes
        // (2026-12-13); the two are read side by side.
        if (books == null) {
            val session = savedCopy { api.session() }
            val profile = savedCopy { api.profile() }
            if (session != null && profile != null) take(session, profile, saved = true)
        }
        try {
            coroutineScope {
                val session = async { api.sessionOrSaved() }
                val profile = async { api.profile() }
                val (s, saved) = session.await()
                val p = profile.await()
                api.outbox?.claim(s.email)
                take(s, p, saved)
            }
        } catch (e: ApiError) {
            if (books == null) error = e.message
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
    var tab by rememberSaveable { mutableStateOf(Tab.BUDGETS) }
    // The tab the Add page was opened from: closing or saving comes back to it.
    var addedFrom by rememberSaveable { mutableStateOf(Tab.BUDGETS) }
    // Pages opened over the tab, newest last ("transactions", "account/<id>"…), joined by "|" so they survive a rotation.
    var stack by rememberSaveable { mutableStateOf("") }
    val pages = stack.split("|").filter { it.isNotEmpty() }
    val page = pages.lastOrNull()
    val open: Open = { route -> stack = (pages + route).joinToString("|") }
    val back: () -> Unit = { stack = pages.dropLast(1).joinToString("|") }
    // What each page under the one on screen was left like; one that was closed is forgotten, and opens at its top again.
    val kept = rememberSaveableStateHolder()
    var stackBefore by rememberSaveable { mutableStateOf(stack) }
    LaunchedEffect(stack) {
        closedPages(stackBefore, stack).forEach(kept::removeState)
        stackBefore = stack
    }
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
        if (tab != Tab.ADD) addedFrom = tab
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
    LaunchedEffect(changes) {
        // The books changed: the phone's copy comes up to date, so a page opened next shows the change at once (the
        // pages on screen read it themselves).
        if (changes > 0) Prefetch.run(api)
        WidgetFeed.refresh(context, api, books.today, books.currency, books.grouping)
    }

    // A long-press shortcut on the icon: the place it names, over a fresh stack.
    val shortcut by Shortcuts.pending.collectAsState()
    LaunchedEffect(shortcut) {
        when (shortcut) {
            "add" -> startAdd(Kind.EXPENSE) // the long-press shortcut goes straight to Expense, as holding + does
            "budgets" -> { stack = ""; tab = Tab.BUDGETS }
            "transactions" -> { tab = Tab.ACCOUNTS; stack = "transactions" }
            else -> return@LaunchedEffect
        }
        Shortcuts.taken()
    }

    BackHandler(enabled = page != null || tab != Tab.BUDGETS) {
        if (page != null) back() else tab = if (tab == Tab.ADD) addedFrom else Tab.BUDGETS
    }
    val avatar: @Composable () -> Unit = { AvatarButton(who.initial) { open("settings") } }
    val online = rememberOnline()
    var wasOffline by remember { mutableStateOf(false) }
    val waiting = rememberWaiting(api)
    val made = rememberChanges(api)
    val unsent = made.unsent()
    val stuck = made.filter { it.stuck != null }
    var deciding by remember { mutableStateOf(false) }
    var leaving by remember { mutableStateOf(false) }
    // What is done on the phone goes to the server right away; the background job stands by for when it can't. In its own
    // scope, so that doing the next thing does not cut off the sending of this one.
    LaunchedEffect(online, unsent.size) {
        if (online && unsent.isNotEmpty()) scope.launch { runCatching { api.sendWaiting() } }
    }
    // Stuck, decided on, or all sent: the pages (and the widgets) read the books again.
    var before by remember { mutableStateOf(stuck.size to unsent.isEmpty()) }
    LaunchedEffect(stuck.size, unsent.isEmpty()) {
        val now = stuck.size to unsent.isEmpty()
        if (stuck.size != before.first || (now.second && !before.second)) changes++
        before = now
    }
    if (deciding) stuck.firstOrNull()?.let { StuckDialog(api, books, it) { deciding = false } }
    if (leaving) {
        AlertDialog(
            onDismissRequest = { leaving = false },
            title = { Text("Sign out without saving?") },
            text = {
                val count = unsent.size + stuck.size + waiting.size
                Text(if (count == 1) "1 change on this phone hasn't reached finode yet. Signing out loses it." else "$count changes on this phone haven't reached finode yet. Signing out loses them.")
            },
            confirmButton = { TextButton(onClick = { api.signOut() }) { Text("Sign out", color = t.danger) } },
            dismissButton = { TextButton(onClick = { leaving = false }) { Text("Stay") } },
        )
    }
    LaunchedEffect(online) {
        if (!online) {
            wasOffline = true
            return@LaunchedEffect
        }
        // Online (at the start, or back): send what was saved offline, then bring the books on the phone up to
        // date.
        api.outbox?.sync(api)
        if (wasOffline) {
            wasOffline = false
            changes++ // back online: read the books again
        }
        Prefetch.run(api)
        api.forgetOldCopies()
    }
    // Back on screen: what was recorded elsewhere meanwhile (the web, an assistant) comes in.
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(lifecycle) {
        lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            // Signed out or refused: the page on screen says so when it reads the server itself.
            val changed = try {
                api.hasBooks && api.refreshBooks()
            } catch (_: ApiError) {
                false
            }
            if (changed) changes++
        }
    }
    // An entry the server now has (sent here or by the background job): the lists read the books again.
    var lastWaiting by remember { mutableIntStateOf(waiting.size) }
    LaunchedEffect(waiting.size) {
        if (waiting.size < lastWaiting) changes++
        lastWaiting = waiting.size
    }

    Scaffold(
        containerColor = t.bg,
        topBar = { if (!online) OfflineBar(waiting.size + unsent.size) else if (stuck.isNotEmpty()) StuckBar(stuck.size) { deciding = true } },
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
                        icon = { TabIcon(item, if (on) t.onInk else t.muted) },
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
        val screen: @Composable () -> Unit = {
            when (route) {
                "transactions" -> TransactionsScreen(api, books, changes, modifier, open, back)
                "settings" -> SettingsScreen(api, books, who.email, modifier, open, back, onProfileChanged, done, onSignOut = { if (unsent.isEmpty() && stuck.isEmpty() && waiting.isEmpty()) api.signOut() else leaving = true })
                "tag" -> TransactionsScreen(api, books, changes, modifier, open, back, tag = id)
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
                "envelope" -> EnvelopeScreen(api, books, id, changes, modifier, open, back, done)
                "people" -> PeopleScreen(api, books, changes, modifier, open, back, done)
                "person" -> PersonScreen(api, books, id, changes, modifier, open, back, done)
                "todo" -> TodoScreen(api, books, changes, modifier, open, back)
                "to-sort" -> ToSortScreen(api, books, changes, modifier, open, back)
                else -> when (tab) {
                    Tab.BUDGETS -> EnvelopesScreen(api, books, changes, modifier, open, avatar, done)
                    Tab.ACCOUNTS -> AccountsScreen(api, books, changes, modifier, open, avatar, done)
                    Tab.CATEGORIES -> CategoriesScreen(api, changes, modifier, open, avatar, done)
                    Tab.TAGS -> TagsScreen(api, books, changes, modifier, open, avatar, done)
                    // Keyed by the pick, so a page's remembered state can never carry one kind into another.
                    Tab.ADD -> key(addKind) {
                        AddScreen(api, books, modifier, onBack = { tab = addedFrom }, startKind = addKind) { message ->
                            changes++
                            tab = addedFrom
                            haptics.performHapticFeedback(HapticFeedbackType.Confirm)
                            scope.launch { snackbar.showSnackbar(message) }
                        }
                    }
                }
            }
        }
        // A page left for another keeps its place in its list, its month and its filter for when Back returns to it (the
        // owner's rule, 2026-12-24). The Add tab starts afresh each time.
        if (page == null && tab == Tab.ADD) screen() else kept.SaveableStateProvider(stack.ifEmpty { tab.name }, screen)
    }
    if (askingKind) KindSheet(onDismiss = { askingKind = false }, onPick = startAdd)
}

/** The pages of the stack [before] that [now] no longer holds, each as the stack that led to it ("people|person/1"). */
internal fun closedPages(before: String, now: String): List<String> {
    fun each(stack: String): List<String> {
        val pages = stack.split("|").filter { it.isNotEmpty() }
        return pages.indices.map { pages.take(it + 1).joinToString("|") }
    }
    return each(before) - each(now).toSet()
}

/** "pay=1&amount=2" as the entry form's query. */
internal fun askOf(query: String): Map<String, String> =
    query.split("&").mapNotNull { part -> part.split("=", limit = 2).takeIf { it.size == 2 }?.let { it[0] to it[1] } }.toMap()
