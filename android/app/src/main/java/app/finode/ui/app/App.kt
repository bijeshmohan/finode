package app.finode.ui.app

import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.padding
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.material3.ExperimentalMaterial3ExpressiveApi
import androidx.compose.material3.Scaffold
import androidx.compose.material3.ShortNavigationBar
import androidx.compose.material3.ShortNavigationBarItem
import androidx.compose.material3.ShortNavigationBarItemDefaults
import androidx.compose.material3.SnackbarHost
import androidx.compose.material3.SnackbarHostState
import androidx.compose.material3.rememberWideNavigationRailState
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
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
import androidx.compose.ui.hapticfeedback.HapticFeedbackType
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.platform.LocalHapticFeedback
import androidx.compose.ui.unit.dp
import androidx.lifecycle.Lifecycle
import androidx.lifecycle.compose.LocalLifecycleOwner
import androidx.lifecycle.repeatOnLifecycle
import app.finode.data.api.Api
import app.finode.data.api.ApiError
import app.finode.data.api.Prefetch
import app.finode.data.api.ProfileRead
import app.finode.data.api.SessionRead
import app.finode.data.api.savedCopy
import app.finode.data.books.unsent
import app.finode.lock.AppLock
import app.finode.money.groupingFor
import app.finode.ui.accounts.AccountScreen
import app.finode.ui.accounts.AccountsScreen
import app.finode.ui.categories.CategoriesScreen
import app.finode.ui.categories.CategoryScreen
import app.finode.ui.components.Books
import app.finode.ui.components.Centered
import app.finode.ui.components.Done
import app.finode.ui.components.LoadError
import app.finode.ui.components.LocalMenu
import app.finode.ui.components.LocalTokens
import app.finode.ui.components.Open
import app.finode.ui.entry.AddButton
import app.finode.ui.entry.AddScreen
import app.finode.ui.envelopes.EnvelopeScreen
import app.finode.ui.envelopes.EnvelopesScreen
import app.finode.ui.contacts.ContactsScreen
import app.finode.ui.contacts.ContactScreen
import app.finode.ui.settings.SettingsScreen
import app.finode.ui.settings.SyncScreen
import app.finode.ui.settings.TwoStepScreen
import app.finode.ui.tags.TagsScreen
import app.finode.ui.transactions.EntryScreen
import app.finode.ui.transactions.ToSortScreen
import app.finode.ui.transactions.TransactionsScreen
import app.finode.widget.WidgetFeed
import java.time.Duration
import java.time.ZonedDateTime
import java.util.Currency
import java.util.Locale
import kotlinx.coroutines.async
import kotlinx.coroutines.coroutineScope
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

/** The currency of the phone's region, for books that begin here; Settings changes it. */
private suspend fun regionCurrency(api: Api): String {
    val code = runCatching { Currency.getInstance(Locale.getDefault()).currencyCode }.getOrNull()
    return code?.takeIf { api.currencies().any { c -> c.code == it } } ?: "USD"
}

/** The tabs over the person's books, with the Add button on every screen. Nobody has to sign in: the phone keeps books of
 * its own until sync is turned on. */
@Composable
fun App(api: Api) {
    val locked by AppLock.locked.collectAsState()
    if (locked) {
        LockScreen()
        return
    }
    val signedIn by api.signedIn.collectAsState()
    var books by remember { mutableStateOf<Books?>(null) }
    var who by remember { mutableStateOf(Who(null)) }
    var error by remember { mutableStateOf<String?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    LaunchedEffect(attempt, signedIn) {
        error = null
        // Who is signed in and how they write money. A saved session's day may be days old: the phone's own date
        // stands in until the server answers.
        fun take(session: SessionRead, profile: ProfileRead, saved: Boolean) {
            val currency = profile.currency
            val today = if (saved) maxOf(session.today, java.time.LocalDate.now().toString()) else session.today
            books = Books(today, currency, groupingFor(currency))
            who = Who(session.email)
        }
        if (!api.open { regionCurrency(api) }) {
            if (books == null) error = "Your books on this phone don’t open right now. Unlock the phone, then try again."
            return@LaunchedEffect
        }
        // The tabs open at once on what the phone has, and take the server's answer when it comes (2026-12-13); the two
        // are read side by side.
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
                take(s, p, saved)
            }
        } catch (e: ApiError) {
            if (books == null) error = e.message
        }
    }
    // finode can stay open for days: "Today" and "Yesterday" move on when it comes back in front, and at midnight while it
    // is there.
    val lifecycle = LocalLifecycleOwner.current.lifecycle
    LaunchedEffect(lifecycle) {
        lifecycle.repeatOnLifecycle(Lifecycle.State.RESUMED) {
            while (true) {
                val day = api.day()
                books?.on(day)?.let { books = it }
                val now = ZonedDateTime.now()
                val midnight = now.toLocalDate().plusDays(1).atStartOfDay(now.zone)
                delay(Duration.between(now, midnight).toMillis() + 1_000)
            }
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
    Tabs(api, ready, who, signedIn) { attempt++ }
}

/** The Add page: a new entry, which starts as an expense. */
const val RECORD = "add"

private data class Who(val email: String?)

// The navigation of the Android design (Material 3 Expressive): a short navigation bar with the four places, the Add button
// floating above it on every screen (the owner's choice, 2026-12-07: next to the bar, not in it), and the panel that the ≡
// at the top left opens, with every place and Settings (2026-12-27).
@OptIn(ExperimentalMaterial3ExpressiveApi::class)
@Composable
private fun Tabs(api: Api, books: Books, who: Who, signedIn: Boolean, onProfileChanged: () -> Unit) {
    var tab by rememberSaveable { mutableStateOf(Tab.BUDGETS) }
    // Pages opened over the tab, newest last ("contacts", "account/<id>"…), joined by "|" so they survive a rotation.
    var stack by rememberSaveable { mutableStateOf("") }
    val pages = stack.split("|").filter { it.isNotEmpty() }
    val page = pages.lastOrNull()
    // Bumped after a save, so the lists read the books again.
    var changes by rememberSaveable { mutableIntStateOf(0) }
    val snackbar = remember { SnackbarHostState() }
    val scope = rememberCoroutineScope()
    val t = LocalTokens.current
    // What the tag whose page is on screen is called now: it was opened by the name it had then.
    var tagHere by rememberSaveable { mutableStateOf("") }
    // The + opens the Add page, full screen, as an expense (the owner's choice, 2027-01-02), with the page on screen filled
    // in. Closing or saving it comes back to that page.
    val startAdd: () -> Unit = { stack = (pages + newEntryOn(page, tagHere)).joinToString("|") }
    val pageRoute = (page ?: "").substringBefore("/")
    // Add and Edit fill the screen: no navigation bar and no + over them.
    val bare = pageRoute == "add" || pageRoute == "edit"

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
            "add" -> stack = RECORD
            "budgets" -> { stack = ""; tab = Tab.BUDGETS }
            "transactions" -> { stack = ""; tab = Tab.TRANSACTIONS }
            else -> return@LaunchedEffect
        }
        Shortcuts.taken()
    }

    val online = rememberOnline()
    CrashQuestion(api, online)
    var wasOffline by remember { mutableStateOf(false) }
    val made = rememberChanges(api)
    val unsent = made.unsent()
    val stuck = made.filter { it.stuck != null }
    // Too old to sync with the server: said in the place of what could not be saved, which nothing can be done about now.
    val tooOld by api.old.collectAsState()
    val old = tooOld.takeIf { signedIn }
    var deciding by remember { mutableStateOf(false) }
    // What is done on the phone goes to the server right away; the background job stands by for when it can't. In its own
    // scope, so that doing the next thing does not cut off the sending of this one.
    LaunchedEffect(online, signedIn, unsent.size) {
        if (online && signedIn && unsent.isNotEmpty()) scope.launch { runCatching { api.sendWaiting() } }
    }
    // Stuck, decided on, or all sent: the pages (and the widgets) read the books again.
    var before by remember { mutableStateOf(stuck.size to unsent.isEmpty()) }
    LaunchedEffect(stuck.size, unsent.isEmpty()) {
        val now = stuck.size to unsent.isEmpty()
        if (stuck.size != before.first || (now.second && !before.second)) changes++
        before = now
    }
    if (deciding) stuck.firstOrNull()?.let { StuckDialog(api, books, it) { deciding = false } }
    LaunchedEffect(online, signedIn) {
        if (!signedIn) return@LaunchedEffect
        if (!online) {
            wasOffline = true
            return@LaunchedEffect
        }
        // Online (at the start, or back): bring the books on the phone up to date, what was done here first.
        if (wasOffline) {
            wasOffline = false
            changes++ // back online: read the books again
        }
        Prefetch.run(api)
        api.forgetOldCopies()
    }
    // Another day: what was ahead may have come, so the pages read the books again.
    var day by remember { mutableStateOf(books.today) }
    LaunchedEffect(books.today) {
        if (books.today != day) changes++
        day = books.today
    }
    // Sync was turned on or off: the pages show the books there are now.
    var synced by rememberSaveable { mutableStateOf(signedIn) }
    LaunchedEffect(signedIn) {
        if (signedIn != synced) changes++
        synced = signedIn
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

    val rail = rememberWideNavigationRailState()
    PlacesRail(
        rail,
        current = tab.takeIf { page == null },
        go = {
            stack = ""
            tab = it
        },
        settings = { stack = "settings" },
    )
    val openMenu: () -> Unit = { scope.launch { rail.expand() } }
    val barred = stuck.isNotEmpty() && old == null

    Scaffold(
        containerColor = t.bg,
        topBar = { if (barred) StuckBar(stuck.size) { deciding = true } },
        snackbarHost = { SnackbarHost(snackbar) },
        floatingActionButton = {
            if (pageRoute !in ALONE && !bare) AddButton(startAdd)
        },
        bottomBar = {
            if (!bare) Column {
                if (old != null && pageRoute !in ALONE) OldBar(old)
                ShortNavigationBar(containerColor = t.container) {
                    Tab.entries.filter { it.inBar }.forEach { item ->
                        val on = tab == item && page == null
                        ShortNavigationBarItem(
                            selected = on,
                            onClick = {
                                stack = ""
                                tab = item
                            },
                            icon = { TabIcon(item, if (on) t.onInk else t.muted, says = item.label) },
                            // Icons alone (the owner's choice, 2026-12-28): the side panel names every place.
                            label = null,
                            colors = ShortNavigationBarItemDefaults.colors().copy(selectedIndicatorColor = t.text),
                        )
                    }
                }
            }
        },
    ) { padding ->
        // The bar over the pages has the status bar behind it; else a page's own top bar runs up behind the clock.
        val inside = PaddingValues(top = if (barred) padding.calculateTopPadding() else 0.dp, bottom = padding.calculateBottomPadding())
        val modifier = Modifier.padding(inside).consumeWindowInsets(padding.takeIf { barred } ?: inside)
        val full = Modifier.padding(padding).consumeWindowInsets(padding)
        // Every save and delete ends here: a firm tap under the finger (2026-12-12), then the snackbar.
        val haptics = LocalHapticFeedback.current
        val done: Done = { message ->
            changes++
            haptics.performHapticFeedback(HapticFeedbackType.Confirm)
            scope.launch { snackbar.showSnackbar(message) }
        }
        // A main page has the ≡ at its top left; one opened from it has Back there.
        val main: @Composable (@Composable () -> Unit) -> Unit = { CompositionLocalProvider(LocalMenu provides openMenu, content = it) }
        val screen: @Composable (String) -> Unit = { place ->
            // Two pages are on screen while one slides over the other. Only the one that stays opens and closes pages, so a
            // second tap on a page already leaving does nothing.
            fun here() = place == placesOf(tab.name, stack.split("|").filter { it.isNotEmpty() }).last()
            val open: Open = { route -> if (here()) stack = if (stack.isEmpty()) route else "$stack|$route" }
            val back: () -> Unit = { if (here()) stack = stack.substringBeforeLast("|", "") }
            val saved: (String) -> Unit = { message ->
                back()
                done(message)
            }
            // And a page that is leaving stays as it was: one just deleted has nothing left to read.
            val read = remember { intArrayOf(changes) }
            if (here()) read[0] = changes
            val changes = read[0]
            val route = place.substringAfterLast("|").substringBefore("/")
            val id = place.substringAfterLast("|").substringAfter("/", "")
            when (route) {
                "settings" -> SettingsScreen(api, books, who.email, signedIn, old != null, changes, modifier, open, back, onProfileChanged, done)
                "sync" -> SyncScreen(api, who.email, signedIn, unsent.size, stuck.size, online, old, modifier, open, back, done)
                "two-step" -> TwoStepScreen(api, modifier, back, saved)
                // "sign-in", or "sign-in/up" to begin with a new account. Both end where they began: at the tab.
                "sign-in" -> SignInScreen(api, id == "up", modifier, back) { message ->
                    stack = ""
                    done(message)
                }
                "tag" -> TransactionsScreen(api, books, changes, modifier, open, back, tag = id, done = done, onTag = { tagHere = it })
                "entry" -> key(changes) { EntryScreen(api, books, id, modifier, back, open) { saved("Deleted") } }
                // A new entry: from the +, or started from somewhere (Pay bill: "add/pay=<card>&amount=<bill>").
                "add" -> AddScreen(api, books, full, ask = askOf(id), onBack = back, open = open, onSaved = saved)
                "edit" -> AddScreen(api, books, full, editId = id, onBack = back, open = open, onSaved = saved)
                "account" -> AccountScreen(api, books, id, changes, modifier, open, back, done)
                "category" -> CategoryScreen(api, books, id, changes, modifier, open, back, done)
                "envelope" -> EnvelopeScreen(api, books, id, changes, modifier, open, back, done)
                "contacts" -> ContactsScreen(api, books, changes, modifier, open, back, done)
                "contact" -> ContactScreen(api, books, id, changes, modifier, open, back, done)
                "todo" -> TodoScreen(api, books, changes, modifier, open, back)
                "to-sort" -> ToSortScreen(api, books, changes, modifier, open, back)
                Tab.BUDGETS.name -> main { EnvelopesScreen(api, books, changes, modifier, open, done) }
                Tab.ACCOUNTS.name -> main { AccountsScreen(api, books, changes, modifier, open, done) }
                Tab.TRANSACTIONS.name -> main { TransactionsScreen(api, books, changes, modifier, open, onBack = null) }
                Tab.CATEGORIES.name -> main { CategoriesScreen(api, changes, modifier, open, done) }
                Tab.CONTACTS.name -> main { ContactsScreen(api, books, changes, modifier, open, onBack = null, done) }
                Tab.TAGS.name -> main { TagsScreen(api, books, changes, modifier, open, done) }
            }
        }
        PageStack(
            tabs = Tab.entries.map { it.name },
            tab = tab.name,
            pages = pages,
            onBack = { if (stack.isEmpty()) tab = Tab.BUDGETS else stack = stack.substringBeforeLast("|", "") },
            content = screen,
        )
    }
}

/** The pages the + is not over: there is nothing to record from them. */
private val ALONE = setOf("settings", "sync", "two-step", "sign-in")

/** The Add page as the + opens it over [page]: an account's, a category's, an envelope's or a tag's page is filled in (the
 * owner's rule, 2027-01-02). The form leaves out what it does not offer: a closed one, or Credit Dues. [tag]: what the tag
 * whose page it is is called now. */
internal fun newEntryOn(page: String?, tag: String): String {
    val (kind, id) = page.orEmpty().let { it.substringBefore("/") to it.substringAfter("/", "") }
    return when (kind) {
        "account", "category", "envelope" -> "$RECORD/$kind=$id"
        "tag" -> "$RECORD/tag=$tag"
        else -> RECORD
    }
}

/** "pay=1&amount=2" as the entry form's query. */
internal fun askOf(query: String): Map<String, String> =
    query.split("&").mapNotNull { part -> part.split("=", limit = 2).takeIf { it.size == 2 }?.let { it[0] to it[1] } }.toMap()
