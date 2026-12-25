package app.finode.ui

import app.finode.lock.AppLock
import android.Manifest
import android.os.Build
import androidx.activity.compose.LocalActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.result.contract.ActivityResultContracts
import app.finode.remind.BillReminders
import androidx.compose.ui.platform.LocalContext
import androidx.compose.material3.Switch
import androidx.compose.foundation.background
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.Dp
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.foundation.layout.size
import androidx.compose.material3.Icon
import androidx.compose.ui.res.painterResource
import app.finode.R
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.PaddingValues
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.WindowInsets
import androidx.compose.foundation.layout.consumeWindowInsets
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.LazyListScope
import androidx.compose.foundation.lazy.LazyListState
import androidx.compose.foundation.lazy.itemsIndexed
import androidx.compose.foundation.lazy.rememberLazyListState
import androidx.compose.material3.Text
import androidx.compose.material3.CircularProgressIndicator
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.material3.HorizontalDivider
import androidx.compose.material3.ExperimentalMaterial3Api
import androidx.compose.material3.TextButton
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.unit.dp
import app.finode.api.AccountCard
import app.finode.api.AccountsView
import app.finode.api.Api
import app.finode.api.ApiError
import app.finode.api.savedCopy
import app.finode.api.CategoriesView
import app.finode.money.Sign
import app.finode.money.signOf
import app.finode.money.signedMoney
import androidx.compose.material3.MaterialTheme
import androidx.compose.foundation.layout.RowScope
import androidx.compose.foundation.layout.statusBars
import androidx.compose.foundation.layout.statusBarsPadding
import androidx.compose.foundation.pager.HorizontalPager
import androidx.compose.foundation.pager.rememberPagerState
import androidx.compose.material3.PrimaryTabRow
import androidx.compose.material3.Tab as MaterialTab
import androidx.compose.runtime.rememberCoroutineScope
import kotlinx.coroutines.launch
import androidx.compose.ui.semantics.Role
import androidx.compose.ui.semantics.role
import androidx.compose.ui.semantics.semantics
import androidx.compose.ui.semantics.toggleableState
import androidx.compose.ui.state.ToggleableState

/** Reads a view (again whenever [keys] change) and shows it. The copy the phone kept of it shows at once, and the
 * server's answer replaces it when it comes (2026-12-13: pages open instantly); placeholder shapes only when the phone
 * has no copy yet, the error with Try again only when there is nothing to show. [fresh] waits for the server: for a
 * form whose fields start from what it reads. [gone] is what the page is about ("account") when that can have been
 * deleted meanwhile, with the way back from it. */
@Composable
fun <T : Any> Loaded(
    vararg keys: Any?,
    load: suspend () -> T,
    modifier: Modifier = Modifier,
    fresh: Boolean = false,
    gone: Pair<String, () -> Unit>? = null,
    content: @Composable (T) -> Unit,
) {
    var value by remember { mutableStateOf<T?>(null) }
    var error by remember { mutableStateOf<ApiError?>(null) }
    var attempt by remember { mutableIntStateOf(0) }
    LaunchedEffect(*keys, attempt) {
        error = null
        if (!fresh) savedCopy(load)?.let { value = it }
        try {
            value = load()
        } catch (e: ApiError) {
            // What is showing stays (the phone's copy, offline); the error only where there is nothing.
            if (value == null) error = e
        }
    }
    val v = value
    if (v == null) {
        val failed = error
        Box(modifier.fillMaxSize().statusBarsPadding(), contentAlignment = if (failed == null) Alignment.TopCenter else Alignment.Center) {
            when {
                failed == null -> Placeholder()
                gone != null && failed.status in listOf(404, 422) -> GoneError(gone.first, gone.second)
                else -> LoadError(failed.message.orEmpty()) { attempt++ }
            }
        }
    } else {
        content(v)
    }
}

/** How many rows before the end of a list the next part is asked for, so that the scroll rarely meets the end. */
private const val EARLY = 10

/** The row whose coming into view asks for the next part. */
fun <T> earlyRow(rows: List<T>): T? = rows.getOrNull(rows.size - EARLY)

/** The end of a list with more to come: the next part comes by itself as this comes into view, with nothing to tap (the
 * owner's choice, 2026-12-24, replacing "Show more"). A button only when that failed. [listed] is how many rows there
 * are: each part ends in a new item, which is there only once the person gets that far. */
fun LazyListScope.loadsMore(listed: Int, failed: Boolean, retry: () -> Unit, more: () -> Unit) {
    item(key = "more-$listed") {
        Column(Modifier.fillMaxWidth().padding(16.dp), horizontalAlignment = Alignment.CenterHorizontally) {
            if (failed) {
                Text("Couldn’t load the rest.", color = LocalTokens.current.muted, style = MaterialTheme.typography.bodyMedium)
                TextButton(onClick = retry) { Text("Try again") }
            } else {
                LaunchedEffect(Unit) { more() }
                CircularProgressIndicator(Modifier.size(24.dp), strokeWidth = 2.dp)
            }
        }
    }
}

/** A page ([Page]) that is one scrolling list, with room at the bottom for the Add button. */
@Composable
fun PageList(
    modifier: Modifier,
    title: String,
    sub: String? = null,
    onBack: (() -> Unit)? = null,
    actions: @Composable RowScope.() -> Unit = {},
    state: LazyListState = rememberLazyListState(),
    content: LazyListScope.() -> Unit,
) {
    Page(modifier, title, sub, onBack, actions) {
        LazyColumn(Modifier.fillMaxSize(), state = state) {
            content()
            item { Spacer(Modifier.height(96.dp)) }
        }
    }
}

/** A balance signed as it stands for the person: "+" held, "−" owed (and the other way once past zero). */
fun owedSign(balance: String, owed: Boolean): Sign {
    val sign = signOf(balance)
    if (!owed || sign == Sign.NONE) return sign
    return if (sign == Sign.IN) Sign.OUT else Sign.IN
}

// ---------------------------------------------------------------- Accounts

/** What each type holds, said before the first account. */
private val TYPE_SAYS = mapOf(
    "assets.cash" to "Bank accounts, cash and wallets",
    "liabilities.cards" to "Credit cards",
    "assets.investment" to "Funds, shares, deposits, EPF",
    "liabilities.loan" to "Home, car and other loans",
)

/** No account at all, closed ones and people's included. */
private fun isNew(v: AccountsView) = v.pinned.isEmpty() && v.kinds.all { it.cards.isEmpty() && signOf(it.people ?: "0") == Sign.NONE }

/** Accounts: net worth as the hero, then the accounts under their types in the person's order. Before the first account
 * the four types stand there instead, each saying what it holds and opening the form on it (the owner's choice,
 * 2026-12-25). */
@Composable
fun AccountsScreen(api: Api, books: Books, changes: Int, modifier: Modifier, open: Open, avatar: @Composable () -> Unit, done: Done) {
    // The type a new account's form starts on; empty: none yet; null: no form.
    var adding by rememberSaveable { mutableStateOf<String?>(null) }
    var showClosed by rememberSaveable { mutableStateOf(false) }
    var explaining by remember { mutableStateOf(false) }
    adding?.let { type -> NewAccountSheet(api, { adding = null }, done, startType = type.ifEmpty { null }) }
    Loaded(changes, load = { api.accounts() }, modifier = modifier) { v: AccountsView ->
        val t = LocalTokens.current
        PageList(
            modifier,
            "Accounts",
            actions = {
                ActionButton("plus", "New account") { adding = "" }
                avatar()
            },
        ) {
            if (isNew(v)) {
                item {
                    Text(
                        "Add the places your money is. Pick one to start; you can add the rest later.",
                        color = t.muted,
                        style = MaterialTheme.typography.bodyLarge,
                        modifier = Modifier.padding(start = 16.dp, end = 16.dp, bottom = 16.dp),
                    )
                }
                itemsIndexed(v.kinds, key = { _, kind -> "new-${kind.type}" }) { i, kind ->
                    ListPiece(i, v.kinds.size) {
                        ListCell(
                            onClick = { adding = kind.type },
                            leading = { TypeIcon(kind.icon, kind.inBudget ?: true) },
                            supporting = { Text(TYPE_SAYS[kind.type].orEmpty()) },
                            trailing = { FinIcon("plus", tint = t.muted) },
                        ) { Text(kind.name) }
                    }
                }
                return@PageList
            }
            item {
                Column(Modifier.padding(horizontal = 16.dp)) {
                    HeroCard {
                        Row(verticalAlignment = Alignment.CenterVertically) {
                            Text("Net worth", color = t.muted, style = MaterialTheme.typography.bodyLarge)
                            if (v.netWorthLines.isNotEmpty()) CaretButton("How net worth is worked out") { explaining = true }
                        }
                        HeroFigure(signedMoney(v.netWorth, books.grouping, books.currency, signOf(v.netWorth)))
                        val inBudget = v.inBudget
                        val outside = v.outsideBudget
                        if (inBudget != null && outside != null) {
                            // The key (the owner's choice, 2026-12-14): a blue dot for the budget, a grey one for
                            // Reserve and Loan; the type icons below take the same colours.
                            Column(verticalArrangement = Arrangement.spacedBy(2.dp)) {
                                KeyLine(budgetColour(true), "Budget " + signedMoney(inBudget, books.grouping, books.currency, signOf(inBudget)))
                                KeyLine(budgetColour(false), "Savings and loans " + signedMoney(outside, books.grouping, books.currency, signOf(outside)))
                            }
                        } else {
                            val held = signedMoney(v.inAccounts, books.grouping, books.currency, signOf(v.inAccounts)) + " in your accounts"
                            val cards = if (signOf(v.owedOnCards) == Sign.NONE) "" else
                                " · " + signedMoney(v.owedOnCards, books.grouping, books.currency, owedSign(v.owedOnCards, true)) + " on cards"
                            Text(held + cards, color = t.muted, style = MaterialTheme.typography.bodyMedium)
                        }
                    }
                }
            }
            // Transactions has no tab: this is the way to it (2026-12-23, when Home was put off).
            item(key = "transactions") {
                ListPiece(0, 1, Modifier.padding(top = 12.dp)) {
                    ListRow(icon = null, title = "All transactions", line = null, onClick = { open("transactions") })
                }
            }
            if (v.pinned.isNotEmpty()) {
                item(key = "pinned") { SectionHeading("Pinned", Modifier.padding(horizontal = 16.dp)) }
                itemsIndexed(v.pinned, key = { _, x -> "p-" + x.id }) { i, card ->
                    ListPiece(i, v.pinned.size) { AccountRow(card, books, withIcon = true) { open("account/${card.id}") } }
                }
            }
            v.kinds.filter { showClosed || !it.allClosed }.forEach { kind ->
                item(key = "k-${kind.type}") {
                    // The type's Material Symbol leads its heading, once, blue for the budget's types and grey for the
                    // rest (the owner's choice, 2026-12-14); the accounts under it are just names and balances.
                    SectionHeading(kind.name, Modifier.padding(horizontal = 16.dp), leading = { TypeIcon(kind.icon, kind.inBudget ?: true) }) {
                        Text(
                            signedMoney(kind.total, books.grouping, books.currency, owedSign(kind.total, kind.owed)),
                            color = t.muted,
                            fontFamily = FigureFont,
                            style = MaterialTheme.typography.bodyMedium,
                        )
                    }
                }
                val cards = kind.cards.filter { showClosed || !it.closed }
                // What people owe you (or you owe them) counts in the total: one last row that opens People, so the rows
                // add up (the owner's choice, 2026-12-22).
                val people = kind.people?.takeUnless { signOf(it) == Sign.NONE }
                val rows = cards.size + if (people == null) 0 else 1
                itemsIndexed(cards, key = { _, x -> x.id }) { i, card ->
                    ListPiece(i, rows) { AccountRow(card, books) { open("account/${card.id}") } }
                }
                if (people != null) {
                    item(key = "people-${kind.type}") {
                        ListPiece(cards.size, rows) {
                            ListRow(
                                icon = null,
                                title = "People",
                                line = null,
                                figure = signedMoney(people, books.grouping, books.currency, owedSign(people, kind.owed)),
                                onClick = { open("people") },
                            )
                        }
                    }
                }
            }
            if (v.hasClosed) {
                item(key = "closed") {
                    Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.Center) {
                        TextButton(onClick = { showClosed = !showClosed }) { Text(if (showClosed) "Hide closed accounts" else "Load more") }
                    }
                }
            }
        }
        if (explaining) NetWorthSheet(v, books) { explaining = false }
    }
}

/** The sum behind net worth: what is owned, less what is owed. */
@Composable
private fun NetWorthSheet(v: AccountsView, books: Books, onDismiss: () -> Unit) {
    val t = LocalTokens.current
    ActionSheet("Net worth", onDismiss) {
        Text("Every account at what was paid, Reserve, Loan and people included.", color = t.muted, style = MaterialTheme.typography.bodyMedium)
        v.netWorthLines.forEach { line ->
            Row(Modifier.fillMaxWidth()) {
                Text((if (line.owed) "less " else "") + line.name, color = t.text, style = MaterialTheme.typography.bodyLarge, modifier = Modifier.weight(1f))
                Text(signedMoney(line.amount, books.grouping, books.currency, if (line.owed) Sign.OUT else signOf(line.amount)), color = t.text, fontFamily = FigureFont, style = MaterialTheme.typography.bodyLarge)
            }
        }
        HorizontalDivider()
        Row(Modifier.fillMaxWidth()) {
            Text("Net worth", color = t.text, fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
            Text(signedMoney(v.netWorth, books.grouping, books.currency, signOf(v.netWorth)), color = t.text, fontFamily = FigureFont, fontWeight = FontWeight.SemiBold)
        }
    }
}

@Composable
private fun AccountRow(card: AccountCard, books: Books, withIcon: Boolean = false, onClick: () -> Unit) {
    val icon = card.icon
    ListRow(
        icon = null,
        leading = if (withIcon && icon != null) ({ TypeIcon(icon, card.inBudget ?: true) }) else null,
        title = card.name + if (card.closed) " · closed" else "",
        line = null, // name and balance only: a card's bill is on its own page (the owner's choice, 2026-12-15)
        figure = signedMoney(card.balance, books.grouping, books.currency, owedSign(card.balance, card.owed)),
        onClick = onClick,
    )
}

/** The budget's colour and the rest's (the owner's choice, 2026-12-14): the blue tile ink for Cash and Credit, the slate
 * (grey) one for Reserve and Loan. */
@Composable
fun budgetColour(inBudget: Boolean): Color {
    val t = LocalTokens.current
    return t.tints[if (inBudget) "blue" else "slate"]?.second ?: t.muted
}

/** An account type's Material Symbol (res/drawable/ic_type_*), bare, in the budget's colour or the rest's. The server
 * names the type by its icon in the shared set (category-icons.json `types`); here each becomes the platform's own. */
@Composable
fun TypeIcon(icon: String, inBudget: Boolean, size: Dp = 22.dp, tint: Color = budgetColour(inBudget)) {
    val drawable = when (icon) {
        "banknote" -> R.drawable.ic_type_cash
        "credit-card" -> R.drawable.ic_type_credit
        "trending-up" -> R.drawable.ic_type_reserve
        "landmark" -> R.drawable.ic_type_loan
        else -> null
    }
    if (drawable == null) {
        FinIcon(icon, size = size, tint = tint)
    } else {
        Icon(painterResource(drawable), contentDescription = null, tint = tint, modifier = Modifier.size(size))
    }
}

/** A line of the key under net worth: a small dot in its colour, then what it stands for and its total. */
@Composable
private fun KeyLine(colour: Color, text: String) {
    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(6.dp)) {
        Box(Modifier.size(7.dp).clip(CircleShape).background(colour))
        Text(text, color = LocalTokens.current.muted, style = MaterialTheme.typography.bodyMedium)
    }
}

// ---------------------------------------------------------------- Categories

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

// ---------------------------------------------------------------- Settings

/** A row of Settings: its icon, what it is, and what it is set to. */
@Composable
fun SettingRow(icon: String, label: String, value: String, first: Boolean, last: Boolean, onClick: (() -> Unit)? = null) {
    val index = if (first) 0 else 1
    Piece(index, if (last) index + 1 else index + 2) {
        ListCell(
            onClick = onClick,
            leading = { IconTile(icon) },
            trailing = if (value.isEmpty()) null else ({ Text(value, color = LocalTokens.current.muted, style = MaterialTheme.typography.bodyMedium) }),
        ) { Text(label) }
    }
}

/** A setting that is on or off: the whole row turns its switch. */
@Composable
private fun SwitchRow(icon: String, label: String, line: String, on: Boolean, modifier: Modifier = Modifier, onChange: (Boolean) -> Unit) {
    ListPiece(0, 1, modifier) {
        ListCell(
            onClick = { onChange(!on) },
            modifier = Modifier.semantics {
                role = Role.Switch
                toggleableState = ToggleableState(on)
            },
            leading = { IconTile(icon) },
            supporting = { Text(line) },
            trailing = { Switch(checked = on, onCheckedChange = null) },
        ) { Text(label) }
    }
}

/** The app lock's switch: shown only where the phone has a fingerprint, face or screen lock to ask for. */
@Composable
internal fun LockSetting() {
    val context = LocalContext.current
    val activity = LocalActivity.current
    if (!AppLock.available(context)) return
    var on by remember { mutableStateOf(AppLock.enabled(context)) }
    SwitchRow("key", "Lock finode", "Ask for your fingerprint, face or screen lock when finode opens", on, Modifier.padding(vertical = 12.dp)) {
        on = it
        AppLock.setEnabled(context, it)
        activity?.let(AppLock::hideFromRecents)
    }
}

/** Card-bill reminders: a notification each morning for a card bill due within two days or overdue. Turning it on asks
 * the phone for leave to notify (Android 13 and later). */
@Composable
internal fun BillReminderSetting() {
    val context = LocalContext.current
    var on by remember { mutableStateOf(BillReminders.enabled(context) && BillReminders.allowed(context)) }
    val ask = rememberLauncherForActivityResult(ActivityResultContracts.RequestPermission()) { granted ->
        on = granted
        BillReminders.setEnabled(context, granted)
    }
    SwitchRow("bell", "Card bill reminders", "A morning reminder when a card bill is due within two days or overdue", on) { wanted ->
        if (wanted && !BillReminders.allowed(context) && Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            ask.launch(Manifest.permission.POST_NOTIFICATIONS)
        } else {
            on = wanted
            BillReminders.setEnabled(context, wanted)
        }
    }
}
